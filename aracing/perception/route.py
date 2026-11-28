"""蓝色导航线识别：路面导航箭头（地面路线）与小地图路线。

FH5 设置目的地后，路面上会出现蓝色导航箭头/连线，左下角小地图也有蓝色路线。
本模块只做颜色分割与几何拟合；是否采用、如何融合由控制器决定。
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..config import RouteConfig

# 车身可能本身就是蓝色，排除车尾附近区域，避免把车漆当成导航线；
# 范围不能太大，否则会把车前方近处的导航箭头一起排除
_CAR_EXCLUDE = (0.38, 0.55, 0.62, 1.00)
_BAND_MIN_U = 0.06
_BAND_MAX_U = 0.96
_BAND_COUNT = 24
_MAX_LINK_STEP = 0.22


@dataclass
class RouteState:
    valid: bool = False
    offset: float = 0.0
    heading: float = 0.0
    curvature: float = 0.0
    confidence: float = 0.0
    pixels: int = 0
    points: tuple[tuple[float, float], ...] = ()
    fit: tuple[float, float, float] | None = None
    u_min: float = 0.0
    u_max: float = 0.0
    crop: tuple[int, int, int, int] | None = None
    mask: np.ndarray | None = None
    reason: str = "init"


@dataclass
class MinimapState:
    valid: bool = False
    offset: float = 0.0
    confidence: float = 0.0
    pixels: int = 0
    mask: np.ndarray | None = None
    reason: str = "init"


class RouteDetector:
    """从抓屏画面中提取地面蓝色导航线。"""

    def __init__(self, cfg: RouteConfig) -> None:
        self.cfg = cfg
        self._open_kernel = np.ones((3, 3), np.uint8)
        self._close_kernel = np.ones((3, 5), np.uint8)

    def reset(self) -> None:
        """导航线检测无内部标定状态，保留接口与路面检测一致。"""

    def update(self, frame_bgr: np.ndarray) -> RouteState:
        cfg = self.cfg
        height, width = frame_bgr.shape[:2]
        x0, y0, x1, y1 = _crop_box(width, height, cfg.ground_crop)
        crop = frame_bgr[y0:y1, x0:x1]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(
            hsv,
            np.array([cfg.blue_h_min, cfg.blue_s_min, cfg.blue_v_min], np.uint8),
            np.array([cfg.blue_h_max, 255, 255], np.uint8),
        )
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self._open_kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self._close_kernel)

        crop_h, crop_w = mask.shape[:2]
        car_x0 = int(_CAR_EXCLUDE[0] * width) - x0
        car_y0 = int(_CAR_EXCLUDE[1] * height) - y0
        car_x1 = int(_CAR_EXCLUDE[2] * width) - x0
        car_y1 = int(_CAR_EXCLUDE[3] * height) - y0
        cx0, cy0 = max(0, car_x0), max(0, car_y0)
        cx1, cy1 = min(crop_w, car_x1), min(crop_h, car_y1)
        if cx1 > cx0 and cy1 > cy0:
            mask[cy0:cy1, cx0:cx1] = 0

        mask = _filter_components(mask)
        pixels = int((mask > 0).sum())
        if pixels < cfg.min_pixels:
            return RouteState(pixels=pixels, crop=(x0, y0, x1, y1), reason="no_route")

        # 统一到整帧坐标，方便覆盖层绘制和控制器使用同一套 u 定义
        full_mask = np.zeros((height, width), np.uint8)
        full_mask[y0:y1, x0:x1] = mask
        points = _band_points(full_mask)
        if len(points) < 2:
            # 单个蓝色斑块无法判断走向，宁可不用，避免把蓝色招牌当成导航线
            return RouteState(pixels=pixels, crop=(x0, y0, x1, y1), reason="too_few_bands")

        us = np.array([p[0] for p in points], dtype=np.float64)
        xs = np.array([p[1] for p in points], dtype=np.float64)
        counts = np.array([p[2] for p in points], dtype=np.float64)
        weights = np.sqrt(np.maximum(counts, 1.0))

        line = _fit_line(us, xs, weights)
        quad = _fit_quad(us, xs, weights) if len(points) >= 5 else None
        u_min = float(us.min())
        u_max = float(us.max())
        span = u_max - u_min

        # 取最近可见点上方一点作为预瞄点，避免向车身方向外推导致跑偏
        u_ref = min(u_max, u_min + 0.08)
        if line is not None:
            offset = float(line[0] * u_ref + line[1])
        else:
            offset = float(np.median(xs))
        offset = float(np.clip(offset, -1.5, 1.5))

        heading = float(np.clip(line[0], -2.0, 2.0)) if line is not None else 0.0
        curvature = 0.0
        if quad is not None and span >= 0.08:
            curvature = float(np.clip(2.0 * quad[0], -cfg.max_curvature, cfg.max_curvature))

        coverage = len(points) / _BAND_COUNT
        pixel_score = min(1.0, pixels / max(cfg.min_pixels * 3.0, 1.0))
        span_score = min(1.0, span / 0.25)
        residual_score = 1.0
        if line is not None:
            predicted = line[0] * us + line[1]
            rms = float(np.sqrt(np.average((predicted - xs) ** 2, weights=weights)))
            residual_score = float(np.exp(-rms * 6.0))
        confidence = 0.30 * coverage + 0.30 * pixel_score + 0.20 * span_score + 0.20 * residual_score
        if span < 0.06:
            # 只看到一小段箭头时无法判断走向，降低置信度
            confidence *= 0.6
        confidence = float(np.clip(confidence, 0.0, 1.0))

        return RouteState(
            valid=True,
            offset=offset,
            heading=heading,
            curvature=curvature,
            confidence=confidence,
            pixels=pixels,
            points=tuple((p[0], p[1]) for p in points),
            fit=(0.0, float(line[0]), float(line[1])) if line is not None else None,
            u_min=u_min,
            u_max=u_max,
            crop=(x0, y0, x1, y1),
            mask=full_mask,
            reason="ok",
        )


class MinimapDetector:
    """小地图蓝色路线：仅在路面与地面导航线都丢失时作为弱方向提示。"""

    def __init__(self, cfg: RouteConfig) -> None:
        self.cfg = cfg
        self._open_kernel = np.ones((3, 3), np.uint8)

    def reset(self) -> None:
        """无状态。"""

    def update(self, minimap_bgr: np.ndarray) -> MinimapState:
        cfg = self.cfg
        if minimap_bgr.size == 0:
            return MinimapState(reason="empty")
        hsv = cv2.cvtColor(minimap_bgr, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(
            hsv,
            np.array([cfg.blue_h_min, cfg.minimap_s_min, cfg.minimap_v_min], np.uint8),
            np.array([cfg.blue_h_max, 255, 255], np.uint8),
        )
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self._open_kernel)
        mask = _filter_components(mask)
        pixels = int((mask > 0).sum())
        if pixels < cfg.minimap_min_pixels:
            return MinimapState(pixels=pixels, reason="no_route", mask=mask)

        height, width = mask.shape[:2]
        # 车头通常朝上：优先用上半部的路线判断左右
        ys, xs = np.nonzero(mask)
        ahead = ys < height * 0.55
        if int(ahead.sum()) >= max(10, cfg.minimap_min_pixels // 3):
            xs = xs[ahead]
        center_x = (width - 1) / 2.0
        offset = float(np.clip((float(np.median(xs)) - center_x) / center_x, -1.5, 1.5))
        confidence = min(1.0, pixels / max(cfg.minimap_min_pixels * 3.0, 1.0))
        return MinimapState(
            valid=True,
            offset=offset,
            confidence=float(confidence),
            pixels=pixels,
            mask=mask,
            reason="ok",
        )


def _crop_box(
    width: int, height: int, ratios: tuple[float, float, float, float]
) -> tuple[int, int, int, int]:
    x0 = max(0, min(width - 2, int(round(ratios[0] * width))))
    y0 = max(0, min(height - 2, int(round(ratios[1] * height))))
    x1 = max(x0 + 2, min(width, int(round(ratios[2] * width))))
    y1 = max(y0 + 2, min(height, int(round(ratios[3] * height))))
    return x0, y0, x1, y1


def _filter_components(mask: np.ndarray) -> np.ndarray:
    """去掉过大的蓝色连通域（天空、蓝色车漆、蓝色招牌等）。"""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return mask
    height, width = mask.shape[:2]
    area_limit = 0.15 * float(width * height)
    output = np.zeros_like(mask)
    for index in range(1, count):
        x, y, w, h, area = stats[index]
        if area < 8:
            continue
        if area > area_limit:
            continue
        if w > width * 0.55 and h > height * 0.30:
            continue
        if w > width * 0.80:
            continue
        output[labels == index] = 255
    return output


def _band_points(mask: np.ndarray) -> list[tuple[float, float, float]]:
    """按水平带找蓝色块，并沿连续性挑出最可信的一条导航线。"""
    height, width = mask.shape[:2]
    bands = np.linspace(_BAND_MIN_U, _BAND_MAX_U, _BAND_COUNT)
    half_window = max(2, int(height * 0.012))
    candidates: list[tuple[float, list[tuple[float, float]]]] = []
    for u in bands:
        y_center = int(round((1.0 - u) * (height - 1)))
        y0 = max(0, y_center - half_window)
        y1 = min(height, y_center + half_window + 1)
        if y1 - y0 < 2:
            continue
        band = mask[y0:y1] > 0
        columns = band.any(axis=0)
        if not columns.any():
            continue
        diff = np.diff(np.concatenate(([0], columns.astype(np.int8), [0])))
        starts = np.flatnonzero(diff == 1)
        ends = np.flatnonzero(diff == -1)
        clusters: list[tuple[float, float]] = []
        for start, end in zip(starts, ends):
            count = float(band[:, start:end].sum())
            if count < 3:
                continue
            center = (start + end - 1) / 2.0
            x_norm = center / (width - 1) * 2.0 - 1.0
            clusters.append((float(x_norm), count))
        if clusters:
            candidates.append((float(u), clusters))

    if not candidates:
        return []

    # 从蓝色像素最多的一段开始，向上/向下按位置连续性串成一条线
    seed_index = max(
        range(len(candidates)),
        key=lambda i: max(c[1] for c in candidates[i][1]),
    )
    seed_u, seed_clusters = candidates[seed_index]
    seed_x, seed_count = max(seed_clusters, key=lambda item: item[1])
    selected: list[tuple[float, float, float]] = [(seed_u, float(seed_x), float(seed_count))]

    last_x = seed_x
    for index in range(seed_index + 1, len(candidates)):
        u, clusters = candidates[index]
        choice = min(clusters, key=lambda item: abs(item[0] - last_x))
        if abs(choice[0] - last_x) > _MAX_LINK_STEP:
            continue
        selected.append((float(u), float(choice[0]), float(choice[1])))
        last_x = choice[0]

    last_x = seed_x
    for index in range(seed_index - 1, -1, -1):
        u, clusters = candidates[index]
        choice = min(clusters, key=lambda item: abs(item[0] - last_x))
        if abs(choice[0] - last_x) > _MAX_LINK_STEP:
            continue
        selected.append((float(u), float(choice[0]), float(choice[1])))
        last_x = choice[0]

    selected.sort(key=lambda item: item[0])
    return selected


def _fit_line(
    us: np.ndarray, xs: np.ndarray, weights: np.ndarray
) -> tuple[float, float] | None:
    if us.size < 2:
        return None
    design = np.stack([us, np.ones_like(us)], axis=1) * weights[:, None]
    try:
        coef, _, _, _ = np.linalg.lstsq(design, xs * weights, rcond=None)
    except np.linalg.LinAlgError:
        return None
    return float(coef[0]), float(coef[1])


def _fit_quad(
    us: np.ndarray, xs: np.ndarray, weights: np.ndarray
) -> tuple[float, float, float] | None:
    if us.size < 5:
        return None
    design = np.stack([us * us, us, np.ones_like(us)], axis=1) * weights[:, None]
    try:
        coef, _, _, _ = np.linalg.lstsq(design, xs * weights, rcond=None)
    except np.linalg.LinAlgError:
        return None
    return float(coef[0]), float(coef[1]), float(coef[2])
