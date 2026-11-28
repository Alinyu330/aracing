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
            left = mon["left"] + int(mon["width"] * 0.10)
            top = mon["top"] + int(mon["height"] * 0.45)
            width = int(mon["width"] * 0.80)
            height = mon["height"] - int(mon["height"] * 0.45)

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

    def grab(self) -> np.ndarray:
        """抓取一帧，返回 process_width x process_height 的 BGR 图像。"""
        if self._region is None:
            raise RuntimeError("ScreenCapture 尚未 open()")
        pw, ph = self.cfg.process_width, self.cfg.process_height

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
            if frame.shape[1] != pw or frame.shape[0] != ph:
                frame = cv2.resize(frame, (pw, ph), interpolation=cv2.INTER_AREA)
            self._last_frame = frame
            return frame

        if self._sct is None or self._region is None:
            raise RuntimeError("ScreenCapture 尚未 open()")
        shot = self._sct.grab(self._region)
        arr = np.asarray(shot, dtype=np.uint8)
        if arr.shape[1] != pw or arr.shape[0] != ph:
            arr = cv2.resize(arr, (pw, ph), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)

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
