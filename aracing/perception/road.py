"""道路感知：颜色分割 + 多带扫描 + 二次曲线拟合。

输出归一化横向偏移、航向偏差和曲率，供控制器使用。
图像坐标系：x 向右为正，u=0 为画面底部，u=1 为画面顶部。
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..config import PerceptionConfig

# 路面参考采样块 (x, y, w, h)，相对抓屏画面比例
# 中央前方一小块最可靠；车身两侧用于补充。位置需避开画面中央的车身和道路外侧的草地
REFERENCE_PATCHES = (
    (0.42, 0.22, 0.16, 0.08),
    (0.24, 0.68, 0.12, 0.18),
    (0.64, 0.68, 0.12, 0.18),
)

_BAND_SCAN_MIN_U = 0.06
_BAND_SCAN_MAX_U = 0.92
_BAND_COLUMN_THRESHOLD = 0.35
# 降低亮度权重，使隧道/阴影等光照变化不至于让路面整体丢失
_LUMINANCE_WEIGHT = 0.35


@dataclass
class RoadState:
    valid: bool = False
    offset: float = 0.0
    heading: float = 0.0
    curvature: float = 0.0
    confidence: float = 0.0
    road_ratio: float = 0.0
    band_points: tuple[tuple[float, float], ...] = ()
    fit: tuple[float, float, float] | None = None
    mask: np.ndarray | None = None
    reference_lab: tuple[float, float, float] | None = None
    reference_chroma: float = 0.0
    roi_top: int = 0
    reason: str = "init"


class RoadDetector:
    def __init__(self, cfg: PerceptionConfig) -> None:
        self.cfg = cfg
        self._ref: np.ndarray | None = None
        self._ref_chroma = 0.0
        if cfg.road_lab is not None:
            self._ref = np.asarray(cfg.road_lab, dtype=np.float32)
            self._ref_chroma = float(np.hypot(self._ref[1] - 128.0, self._ref[2] - 128.0))
        self._open_kernel = np.ones((3, 3), np.uint8)
        self._close_kernel = np.ones((3, 9), np.uint8)

    def reset(self) -> None:
        """清空参考色，下一帧重新自动采样。"""
        self._ref = None
        self._ref_chroma = 0.0
        if self.cfg.road_lab is not None:
            self._ref = np.asarray(self.cfg.road_lab, dtype=np.float32)
            self._ref_chroma = float(np.hypot(self._ref[1] - 128.0, self._ref[2] - 128.0))

    def update(self, frame_bgr: np.ndarray) -> RoadState:
        height, width = frame_bgr.shape[:2]
        roi_top = int(height * self.cfg.roi_top_ratio)
        roi_top = max(0, min(roi_top, height - 2))
        roi = frame_bgr[roi_top:]
        lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)

        if self._ref is None:
            sampled = self._sample_reference(lab, height, width, roi_top)
            if sampled is None:
                return self._invalid(None, roi_top, "no_reference")
            self._ref, self._ref_chroma = sampled

        dl = lab[:, :, 0] - self._ref[0]
        da = lab[:, :, 1] - self._ref[1]
        db = lab[:, :, 2] - self._ref[2]
        dist_sq = _LUMINANCE_WEIGHT * dl * dl + da * da + db * db
        tolerance = self.cfg.color_tolerance
        mask = np.where(dist_sq <= tolerance * tolerance, 255, 0).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self._open_kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self._close_kernel)

        road_ratio = float((mask > 0).mean())
        if road_ratio < self.cfg.min_road_ratio:
            return self._invalid(mask, roi_top, "low_road_ratio", road_ratio)

        roh, row = mask.shape
        bands = np.linspace(_BAND_SCAN_MIN_U, _BAND_SCAN_MAX_U, self.cfg.num_bands)
        half_window = max(2, int(roh / self.cfg.num_bands * 0.55))
        candidates: list[list[tuple[float, float]]] = []
        for u in bands:
            y_center = int(round((1.0 - float(u)) * (roh - 1)))
            candidates.append(self._band_candidates(mask > 0, y_center, half_window, u))

        if sum(1 for c in candidates if c) < self.cfg.min_bands:
            return self._invalid(mask, roi_top, "too_few_bands", road_ratio)

        # 第一次：每带取最宽的连通段
        us: list[float] = []
        xs: list[float] = []
        ws: list[float] = []
        for u, cand in zip(bands, candidates):
            if not cand:
                continue
            x, w = max(cand, key=lambda item: item[1])
            us.append(float(u))
            xs.append(x)
            ws.append(w * (0.4 + float(u)))

        coef = self._fit(us, xs, ws)
        if coef is None:
            return self._invalid(mask, roi_top, "fit_failed", road_ratio)

        # 迭代：用拟合预测值从多候选中挑最接近的，抑制车身/景物干扰
        selected: list[tuple[float, float, float]] = []
        for _ in range(2):
            selected = []
            for u, cand in zip(bands, candidates):
                if not cand:
                    continue
                pred = coef[0] * u * u + coef[1] * u + coef[2]
                x, w = min(cand, key=lambda item: abs(item[0] - pred))
                if abs(x - pred) <= 0.45:
                    selected.append((float(u), x, w * (0.4 + float(u))))
            if len(selected) < self.cfg.min_bands:
                return self._invalid(mask, roi_top, "too_few_bands", road_ratio)
            new_coef = self._fit(
                [s[0] for s in selected],
                [s[1] for s in selected],
                [s[2] for s in selected],
            )
            if new_coef is None:
                break
            coef = new_coef

        coverage = len(selected) / self.cfg.num_bands
        required = max(self.cfg.min_bands / self.cfg.num_bands, 0.30)
        if coverage < required:
            return self._invalid(mask, roi_top, "low_coverage", road_ratio)

        a, b, c = (float(coef[0]), float(coef[1]), float(coef[2]))
        pred = np.array([a * s[0] ** 2 + b * s[0] + c for s in selected], dtype=np.float32)
        actual = np.array([s[1] for s in selected], dtype=np.float32)
        weights = np.array([s[2] for s in selected], dtype=np.float32)
        rms = float(np.sqrt(np.average((pred - actual) ** 2, weights=weights)))
        residual_score = float(np.exp(-rms * 3.0))
        ratio_score = float(np.clip(road_ratio / 0.30, 0.0, 1.0))
        confidence = 0.55 * coverage + 0.25 * residual_score + 0.20 * ratio_score

        u_eval = 0.05
        offset = float(np.clip(a * u_eval * u_eval + b * u_eval + c, -1.5, 1.5))
        # 用近/中/远三点的二阶差分估计曲率，可消去航向造成的线性项
        u_near, u_far = 0.12, 0.68
        u_mid = 0.5 * (u_near + u_far)
        x_near = a * u_near * u_near + b * u_near + c
        x_mid = a * u_mid * u_mid + b * u_mid + c
        x_far = a * u_far * u_far + b * u_far + c
        bend = x_far - 2.0 * x_mid + x_near
        half_span = 0.5 * (u_far - u_near)
        curvature = float(np.clip(2.0 * bend / (half_span * half_span), -self.cfg.max_curvature, self.cfg.max_curvature))
        heading = float(np.clip((x_far - x_near) / (u_far - u_near), -2.0, 2.0))

        return RoadState(
            valid=True,
            offset=offset,
            heading=heading,
            curvature=curvature,
            confidence=float(np.clip(confidence, 0.0, 1.0)),
            road_ratio=road_ratio,
            band_points=tuple((s[0], s[1]) for s in selected),
            fit=(a, b, c),
            mask=mask,
            reference_lab=tuple(float(v) for v in self._ref),
            reference_chroma=float(self._ref_chroma),
            roi_top=roi_top,
            reason="ok",
        )

    def _sample_reference(
        self, lab: np.ndarray, height: int, width: int, roi_top: int
    ) -> tuple[np.ndarray, float] | None:
        """从中央前方和车身两侧采样路面颜色，拒绝草地/天空/菜单等彩色区域。"""
        best: tuple[float, np.ndarray] | None = None
        for x_ratio, y_ratio, w_ratio, h_ratio in REFERENCE_PATCHES:
            x0 = int(x_ratio * width)
            x1 = min(width, int((x_ratio + w_ratio) * width))
            y0 = int(y_ratio * height) - roi_top
            y1 = min(lab.shape[0], int((y_ratio + h_ratio) * height) - roi_top)
            if x1 - x0 < 4 or y1 - y0 < 4:
                continue
            patch = lab[max(0, y0):y1, x0:x1].reshape(-1, 3)
            if patch.size == 0:
                continue
            median = np.median(patch, axis=0)
            chroma = float(np.hypot(median[1] - 128.0, median[2] - 128.0))
            luma = float(median[0])
            if not self.cfg.min_reference_luma <= luma <= self.cfg.max_reference_luma:
                continue
            if chroma > self.cfg.max_reference_chroma:
                continue
            if best is None or chroma < best[0]:
                best = (chroma, median)
        if best is None:
            return None
        return best[1].astype(np.float32), best[0]

    def _band_candidates(
        self, mask: np.ndarray, y_center: int, half_window: int, u: float
    ) -> list[tuple[float, float]]:
        height, width = mask.shape
        y0 = max(0, y_center - half_window)
        y1 = min(height, y_center + half_window + 1)
        if y1 - y0 < 2:
            return []
        band = mask[y0:y1]
        column_ratio = band.mean(axis=0)
        columns = (column_ratio >= _BAND_COLUMN_THRESHOLD).astype(np.uint8)
        if not columns.any():
            return []
        columns = cv2.morphologyEx(
            columns.reshape(1, -1) * 255, cv2.MORPH_CLOSE, np.ones((1, 11), np.uint8)
        )[0]
        row = columns > 0
        diff = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        starts = np.flatnonzero(diff == 1)
        ends = np.flatnonzero(diff == -1)
        runs = [(int(s), int(e)) for s, e in zip(starts, ends)]
        if not runs:
            return []

        # 近处车身/车道线会把路面切成两段，按位置合并
        merge_gap = int(width * 0.32) if u < 0.55 else int(width * 0.02)
        merged: list[list[int]] = []
        for s, e in runs:
            if merged and s - merged[-1][1] <= merge_gap:
                merged[-1][1] = e
            else:
                merged.append([s, e])

        min_width = max(6, int(width * 0.015))
        results: list[tuple[float, float]] = []
        for s, e in merged:
            if e - s < min_width:
                continue
            center = (s + e - 1) / 2.0
            x_norm = center / (width - 1) * 2.0 - 1.0
            results.append((float(x_norm), float(e - s) / width))
        return results

    @staticmethod
    def _fit(us: list[float], xs: list[float], ws: list[float]) -> tuple[float, float, float] | None:
        if len(us) < 3:
            return None
        u = np.asarray(us, dtype=np.float64)
        x = np.asarray(xs, dtype=np.float64)
        w = np.sqrt(np.maximum(np.asarray(ws, dtype=np.float64), 1e-6))
        design = np.stack([u * u, u, np.ones_like(u)], axis=1) * w[:, None]
        target = x * w
        try:
            coef, _, _, _ = np.linalg.lstsq(design, target, rcond=None)
        except np.linalg.LinAlgError:
            return None
        return float(coef[0]), float(coef[1]), float(coef[2])

    def _invalid(
        self,
        mask: np.ndarray | None,
        roi_top: int,
        reason: str,
        road_ratio: float = 0.0,
    ) -> RoadState:
        return RoadState(
            valid=False,
            road_ratio=road_ratio,
            mask=mask,
            reference_lab=tuple(float(v) for v in self._ref) if self._ref is not None else None,
            roi_top=roi_top,
            reason=reason,
        )
