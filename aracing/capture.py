"""屏幕捕获：优先 DXGI(bettercam)，失败时回退 mss。"""

from __future__ import annotations

import ctypes
import logging
import time

import cv2
import numpy as np

from .config import CaptureConfig

log = logging.getLogger(__name__)


def _enable_dpi_awareness() -> None:
    """让抓屏/标定使用物理像素，避免 150% 缩放下坐标错位。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class ScreenCapture:
    """按配置区域抓取屏幕，并缩放到统一的处理分辨率。"""

    def __init__(self, cfg: CaptureConfig) -> None:
        self.cfg = cfg
        self._sct = None
        self._cam = None
        self._monitor: dict | None = None
        self._region: dict | None = None
        self._dxgi_region: tuple[int, int, int, int] | None = None
        self._last_frame: np.ndarray | None = None
        self._backend = "mss"

    def open(self) -> None:
        _enable_dpi_awareness()
        try:
            import mss
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("缺少 mss，请执行: py -3.13 -m pip install -r requirements.txt") from exc

        self._sct = mss.mss()
        if not 1 <= self.cfg.monitor < len(self._sct.monitors):
            count = len(self._sct.monitors) - 1
            self._sct.close()
            self._sct = None
            raise RuntimeError(f"capture.monitor={self.cfg.monitor} 无效，当前共 {count} 个显示器")
        mon = self._sct.monitors[self.cfg.monitor]
        self._monitor = mon

        if self.cfg.region is not None:
            left, top, width, height = self.cfg.region
            if width <= 0 or height <= 0:
                raise RuntimeError("capture.region 的宽高必须大于 0")
            if left < mon["left"] or top < mon["top"]:
                raise RuntimeError("capture.region 超出了显示器范围")
            if left + width > mon["left"] + mon["width"] or top + height > mon["top"] + mon["height"]:
                raise RuntimeError("capture.region 超出了显示器范围")
        else:
            # 全屏宽度 + 屏幕下方 65%：既要看到前方蓝色导航线，也要保留左下角小地图
            top_ratio = 0.35
            left = mon["left"]
            width = mon["width"]
            top = mon["top"] + int(mon["height"] * top_ratio)
            height = mon["height"] - int(mon["height"] * top_ratio)

        self._region = {"left": left, "top": top, "width": width, "height": height}
        self._dxgi_region = (
            left - mon["left"],
            top - mon["top"],
            left - mon["left"] + width,
            top - mon["top"] + height,
        )

        if self.cfg.backend != "mss":
            self._try_bettercam()
        log.info("抓屏后端: %s", self._backend)

    def _try_bettercam(self) -> None:
        try:
            import bettercam
        except ImportError as exc:
            if self.cfg.backend == "bettercam":
                raise RuntimeError("缺少 bettercam，请执行: py -3.13 -m pip install -r requirements.txt") from exc
            log.info("未安装 bettercam，使用 mss 抓屏")
            return

        cam = None
        try:
            cam = bettercam.create(output_idx=max(0, self.cfg.monitor - 1), output_color="BGR")
            if cam is None:
                raise RuntimeError("bettercam.create 返回 None")
            assert self._dxgi_region is not None
            left, top, right, bottom = self._dxgi_region
            if not (cam.width >= right > left >= 0 and cam.height >= bottom > top >= 0):
                raise RuntimeError(f"抓屏区域超出 DXGI 输出 {cam.width}x{cam.height}")
            self._cam = cam
            self._backend = "bettercam"
        except Exception as exc:
            if cam is not None:
                try:
                    cam.release()
                except Exception:
                    pass
            if self.cfg.backend == "bettercam":
                raise RuntimeError(f"DXGI 抓屏初始化失败: {exc}") from exc
            log.warning("DXGI 抓屏不可用，回退 mss: %s", exc)

    @property
    def region(self) -> dict:
        if self._region is None:
            raise RuntimeError("ScreenCapture 尚未 open()")
        return dict(self._region)

    @property
    def monitor(self) -> dict:
        if self._monitor is None:
            raise RuntimeError("ScreenCapture 尚未 open()")
        return dict(self._monitor)

    @property
    def backend(self) -> str:
        return self._backend

    def grab_raw(self) -> np.ndarray:
        """抓取一帧原始分辨率 BGR 图像（抓屏区域内，不做缩放）。"""
        if self._region is None:
            raise RuntimeError("ScreenCapture 尚未 open()")

        if self._cam is not None:
            assert self._dxgi_region is not None
            frame = self._cam.grab(region=self._dxgi_region)
            if frame is None:
                if self._last_frame is None:
                    deadline = time.perf_counter() + 0.5
                    while frame is None and time.perf_counter() < deadline:
                        time.sleep(0.002)
                        frame = self._cam.grab(region=self._dxgi_region)
                    if frame is None:
                        raise RuntimeError("DXGI 抓屏长时间没有新帧")
                else:
                    return self._last_frame
            self._last_frame = frame
            return frame

        if self._sct is None or self._region is None:
            raise RuntimeError("ScreenCapture 尚未 open()")
        shot = self._sct.grab(self._region)
        arr = np.asarray(shot, dtype=np.uint8)
        return cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)

    def process(self, raw: np.ndarray) -> np.ndarray:
        """把原始帧缩放到统一的处理分辨率。"""
        pw, ph = self.cfg.process_width, self.cfg.process_height
        if raw.shape[1] == pw and raw.shape[0] == ph:
            return raw
        return cv2.resize(raw, (pw, ph), interpolation=cv2.INTER_AREA)

    def crop(
        self,
        raw: np.ndarray,
        ratios: tuple[float, float, float, float],
        size: tuple[int, int],
    ) -> np.ndarray:
        """按相对比例裁剪原始帧并缩放到指定尺寸，用于小地图等局部区域。"""
        height, width = raw.shape[:2]
        x0 = max(0, min(width - 2, int(round(ratios[0] * width))))
        y0 = max(0, min(height - 2, int(round(ratios[1] * height))))
        x1 = max(x0 + 2, min(width, int(round(ratios[2] * width))))
        y1 = max(y0 + 2, min(height, int(round(ratios[3] * height))))
        region = raw[y0:y1, x0:x1]
        if region.size == 0:
            raise RuntimeError("裁剪区域为空，请检查 route.minimap_crop")
        return cv2.resize(region, size, interpolation=cv2.INTER_AREA)

    def grab(self) -> np.ndarray:
        """抓取一帧，返回 process_width x process_height 的 BGR 图像。"""
        return self.process(self.grab_raw())

    def grab_monitor(self) -> np.ndarray:
        """抓取整个显示器原始分辨率，用于标定。"""
        if self._sct is None or self._monitor is None:
            raise RuntimeError("ScreenCapture 尚未 open()")
        shot = self._sct.grab(self._monitor)
        arr = np.asarray(shot, dtype=np.uint8)
        return cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)

    def close(self) -> None:
        if self._cam is not None:
            try:
                self._cam.release()
            finally:
                self._cam = None
        if self._sct is not None:
            try:
                self._sct.close()
            finally:
                self._sct = None
        self._last_frame = None
