"""赛道参考线与速度剖面。

- 从遥测 CSV 构建赛道地图（降噪、去重、按圈切分、闭合检测、重采样、曲率、速度剖面）
- JSON 存取
- 实时定位（投影到参考线）
- 弯前制动预览：根据当前速度与前方限速计算此刻允许的最高车速
"""

from __future__ import annotations

import csv
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .config import TrackConfig
from .telemetry import ForzaTelemetry

TRACK_VERSION = 1
_G = 9.81


@dataclass(slots=True)
class Projection:
    index: int
    s: float
    lateral_error: float
    distance: float


@dataclass(slots=True)
class BuildParams:
    spacing_m: float = 2.0
    smooth_m: float = 6.0
    max_lateral_g: float = 1.3
    accel_mps2: float = 7.0
    brake_mps2: float = 12.0
    max_speed_kmh: float = 200.0
    min_speed_kmh: float = 30.0
    jump_m: float = 40.0
    gap_s: float = 1.5
    close_gap_m: float = 50.0
    min_length_m: float = 150.0


@dataclass(slots=True)
class TrackPlan:
    available: bool = False
    speed_kmh: float = 0.0
    progress_m: float = 0.0
    error_m: float = 0.0


@dataclass
class TrackMap:
    x: np.ndarray
    z: np.ndarray
    s: np.ndarray
    heading: np.ndarray
    curvature: np.ndarray
    speed_kmh: np.ndarray
    length_m: float
    closed: bool
    spacing_m: float
    source: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        self.x = np.asarray(self.x, dtype=np.float64)
        self.z = np.asarray(self.z, dtype=np.float64)
        self.s = np.asarray(self.s, dtype=np.float64)
        self.heading = np.asarray(self.heading, dtype=np.float64)
        self.curvature = np.asarray(self.curvature, dtype=np.float64)
        self.speed_kmh = np.asarray(self.speed_kmh, dtype=np.float64)
        self.length_m = float(self.length_m)
        self.spacing_m = float(self.spacing_m)
        self.closed = bool(self.closed)
        count = self.x.size
        if count < 3:
            raise ValueError("赛道地图至少需要 3 个点")
        if not all(
            arr.size == count
            for arr in (self.z, self.s, self.heading, self.curvature, self.speed_kmh)
        ):
            raise ValueError("赛道地图数组长度不一致")
        if self.length_m <= 0 or self.spacing_m <= 0:
            raise ValueError("赛道长度/间距必须大于 0")

    @property
    def count(self) -> int:
        return int(self.x.size)

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        if str(path.parent) not in ("", "."):
            path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": TRACK_VERSION,
            "source": self.source,
            "created_at": self.created_at,
            "length_m": round(self.length_m, 3),
            "closed": self.closed,
            "spacing_m": round(self.spacing_m, 4),
            "x": [round(float(v), 3) for v in self.x],
            "z": [round(float(v), 3) for v in self.z],
            "s": [round(float(v), 3) for v in self.s],
            "heading": [round(float(v), 4) for v in self.heading],
            "curvature": [round(float(v), 5) for v in self.curvature],
            "speed_kmh": [round(float(v), 2) for v in self.speed_kmh],
        }
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path) -> "TrackMap":
        path = Path(path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("赛道地图 JSON 顶层必须是对象")
        required = {"x", "z", "s", "heading", "curvature", "speed_kmh", "length_m", "closed", "spacing_m"}
        missing = required - set(raw)
        if missing:
            raise ValueError(f"赛道地图缺少字段: {', '.join(sorted(missing))}")
        return cls(
            x=raw["x"],
            z=raw["z"],
            s=raw["s"],
            heading=raw["heading"],
            curvature=raw["curvature"],
            speed_kmh=raw["speed_kmh"],
            length_m=raw["length_m"],
            closed=raw["closed"],
            spacing_m=raw["spacing_m"],
            source=str(raw.get("source", "")),
            created_at=str(raw.get("created_at", "")),
        )

    def project(self, px: float, pz: float) -> Projection:
        """把世界坐标投影到参考线，返回弧长、横向偏差和离参考线距离。"""
        n = self.count
        dx = px - self.x
        dz = pz - self.z
        nearest = int(np.argmin(dx * dx + dz * dz))

        best: tuple[float, float, float, int] | None = None
        for segment in (nearest - 1, nearest):
            if self.closed:
                a = segment % n
                b = (a + 1) % n
                s_next = self.length_m if b == 0 else float(self.s[b])
                seg_len = s_next - float(self.s[a])
            else:
                if segment < 0 or segment >= n - 1:
                    continue
                a = segment
                b = a + 1
                seg_len = float(self.s[b] - self.s[a])
                s_next = float(self.s[b])

            ax, az = float(self.x[a]), float(self.z[a])
            bx, bz = float(self.x[b]), float(self.z[b])
            vx, vz = bx - ax, bz - az
            norm2 = vx * vx + vz * vz
            if norm2 <= 1e-12 or seg_len <= 0:
                continue
            t = ((px - ax) * vx + (pz - az) * vz) / norm2
            t = max(0.0, min(1.0, t))
            qx = ax + t * vx
            qz = az + t * vz
            distance = math.hypot(px - qx, pz - qz)
            if best is not None and distance >= best[0]:
                continue
            norm = math.sqrt(norm2)
            tx, tz = vx / norm, vz / norm
            # 左法向为 (-tz, tx)
            lateral = (px - qx) * (-tz) + (pz - qz) * tx
            s_value = float(self.s[a]) + t * seg_len
            if s_value >= self.length_m:
                s_value -= self.length_m
            best = (distance, s_value, lateral, a)

        if best is None:
            return Projection(index=nearest, s=0.0, lateral_error=0.0, distance=float("inf"))
        return Projection(index=best[3], s=best[1], lateral_error=best[2], distance=best[0])

    def _index_at(self, s: float) -> int:
        if self.closed:
            s = s % self.length_m
        else:
            s = max(0.0, min(self.length_m, s))
        index = int(np.searchsorted(self.s, s, side="right") - 1)
        return max(0, min(index, self.count - 1))

    def curvature_at(self, s: float) -> float:
        i = self._index_at(s)
        if i >= self.count - 1:
            return float(self.curvature[i])
        s0, s1 = float(self.s[i]), float(self.s[i + 1])
        if s1 <= s0:
            return float(self.curvature[i])
        t = (s - s0) / (s1 - s0) if not self.closed else ((s % self.length_m) - s0) / (s1 - s0)
        t = max(0.0, min(1.0, t))
        return float(self.curvature[i] * (1 - t) + self.curvature[i + 1] * t)

    def speed_limit_at(self, s: float) -> float:
        i = self._index_at(s)
        if i >= self.count - 1:
            return float(self.speed_kmh[i])
        s0, s1 = float(self.s[i]), float(self.s[i + 1])
        if s1 <= s0:
            return float(self.speed_kmh[i])
        base = s % self.length_m if self.closed else s
        t = max(0.0, min(1.0, (base - s0) / (s1 - s0)))
        return float(self.speed_kmh[i] * (1 - t) + self.speed_kmh[i + 1] * t)

    def plan_speed_kmh(self, s: float, current_kmh: float, cfg: TrackConfig) -> float:
        """计算此刻允许的最高车速：扫描前方限速，并用制动距离折算。"""
        n = self.count
        start = self._index_at(s)
        horizon = max(60.0, current_kmh / 3.6 * cfg.brake_horizon_s)
        max_steps = int(horizon / max(self.spacing_m, 0.5)) + 1
        best = float("inf")
        for k in range(max_steps + 1):
            if self.closed:
                index = (start + k) % n
                ds = k * self.spacing_m
            else:
                index = start + k
                if index >= n:
                    break
                ds = float(self.s[index] - self.s[start])
            limit = float(self.speed_kmh[index]) / 3.6
            allowed = math.sqrt(limit * limit + 2.0 * cfg.brake_accel_mps2 * max(ds, 0.0))
            if allowed < best:
                best = allowed
            if not self.closed and index >= n - 1:
                break
        return max(0.0, best * 3.6)


class TrackPlanner:
    def __init__(self, track: TrackMap, cfg: TrackConfig) -> None:
        self.track = track
        self.cfg = cfg

    def plan(self, telemetry: ForzaTelemetry | None) -> TrackPlan:
        if telemetry is None:
            return TrackPlan()
        projection = self.track.project(telemetry.position_x, telemetry.position_z)
        if projection.distance > self.cfg.max_localization_error_m:
            return TrackPlan(False, 0.0, projection.s, projection.distance)
        speed = self.track.plan_speed_kmh(projection.s, telemetry.speed_kmh, self.cfg)
        return TrackPlan(True, speed, projection.s, projection.distance)


def _gaussian_smooth(values: np.ndarray, sigma_samples: float, closed: bool) -> np.ndarray:
    if sigma_samples <= 0.15:
        return values.astype(np.float64, copy=True)
    radius = max(1, int(round(sigma_samples * 3)))
    kernel_x = np.arange(-radius, radius + 1)
    kernel = np.exp(-0.5 * (kernel_x / sigma_samples) ** 2)
    kernel /= kernel.sum()
    if closed:
        padded = np.concatenate([values[-radius:], values, values[:radius]])
        out = np.convolve(padded, kernel, mode="same")
        return out[radius:radius + values.size]
    padded = np.pad(values, radius, mode="edge")
    out = np.convolve(padded, kernel, mode="same")
    return out[radius:radius + values.size]


def _curvature(x: np.ndarray, z: np.ndarray, closed: bool) -> np.ndarray:
    n = x.size
    if closed:
        xm, zm = np.roll(x, 1), np.roll(z, 1)
        xp, zp = np.roll(x, -1), np.roll(z, -1)
    else:
        xm = np.concatenate([[x[0]], x[:-1]])
        zm = np.concatenate([[z[0]], z[:-1]])
        xp = np.concatenate([x[1:], [x[-1]]])
        zp = np.concatenate([z[1:], [z[-1]]])
    ax = x - xm
    az = z - zm
    bx = xp - x
    bz = zp - z
    cx = xp - xm
    cz = zp - zm
    cross = ax * bz - az * bx
    denom = np.sqrt(ax * ax + az * az) * np.sqrt(bx * bx + bz * bz) * np.sqrt(cx * cx + cz * cz)
    k = np.zeros(n, dtype=np.float64)
    valid = denom > 1e-9
    k[valid] = 2.0 * cross[valid] / denom[valid]
    if not closed:
        k[0] = k[1]
        k[-1] = k[-2]
    return k


def _speed_profile(
    s: np.ndarray,
    curvature: np.ndarray,
    length: float,
    closed: bool,
    params: BuildParams,
) -> np.ndarray:
    grip = params.max_lateral_g * _G
    speed = np.sqrt(grip / np.maximum(np.abs(curvature), 1e-4))
    speed = np.minimum(speed, params.max_speed_kmh / 3.6)
    speed = np.maximum(speed, params.min_speed_kmh / 3.6)
    n = speed.size

    def forward() -> None:
        for i in range(1, n):
            ds = float(s[i] - s[i - 1])
            speed[i] = min(speed[i], math.sqrt(speed[i - 1] ** 2 + 2.0 * params.accel_mps2 * ds))
        if closed:
            ds = length - float(s[-1])
            speed[0] = min(speed[0], math.sqrt(speed[-1] ** 2 + 2.0 * params.accel_mps2 * ds))

    def backward() -> None:
        for i in range(n - 2, -1, -1):
            ds = float(s[i + 1] - s[i])
            speed[i] = min(speed[i], math.sqrt(speed[i + 1] ** 2 + 2.0 * params.brake_mps2 * ds))
        if closed:
            ds = length - float(s[-1])
            speed[-1] = min(speed[-1], math.sqrt(speed[0] ** 2 + 2.0 * params.brake_mps2 * ds))

    for _ in range(3 if closed else 1):
        forward()
        backward()
    return speed * 3.6


@dataclass(slots=True)
class _Row:
    t: float
    x: float
    z: float
    lap: int
    speed: float


def _load_rows(path: Path) -> list[_Row]:
    rows: list[_Row] = []
    with path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields = set(reader.fieldnames or [])
        if not {"pos_x", "pos_z"} <= fields:
            raise ValueError("CSV 缺少 pos_x / pos_z 列，请用本程序生成的 session_*.csv")
        for raw in reader:
            try:
                x = float(raw["pos_x"])
                z = float(raw["pos_z"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(x) or not math.isfinite(z):
                continue
            try:
                speed = float(raw.get("speed_kmh") or 0.0)
            except (TypeError, ValueError):
                speed = 0.0
            try:
                race_on = int(float(raw.get("is_race_on") or 1))
            except (TypeError, ValueError):
                race_on = 1
            if race_on == 0:
                continue
            if abs(x) < 1e-3 and abs(z) < 1e-3 and speed < 1.0:
                continue
            try:
                t = float(raw.get("unix_time") or 0.0)
            except (TypeError, ValueError):
                t = 0.0
            try:
                lap = int(float(raw.get("lap") or 0))
            except (TypeError, ValueError):
                lap = 0
            rows.append(_Row(t, x, z, lap, speed))
    return rows


def _split_segments(rows: list[_Row], params: BuildParams) -> list[list[_Row]]:
    segments: list[list[_Row]] = []
    current: list[_Row] = []
    for row in rows:
        if current:
            prev = current[-1]
            step = math.hypot(row.x - prev.x, row.z - prev.z)
            dt = row.t - prev.t if row.t > 0 and prev.t > 0 else 0.0
            lap_changed = prev.lap > 0 and row.lap > 0 and row.lap != prev.lap
            if lap_changed or step > params.jump_m or (dt > params.gap_s and step > 3.0):
                segments.append(current)
                current = []
        if current:
            prev = current[-1]
            if math.hypot(row.x - prev.x, row.z - prev.z) < 0.05:
                current[-1] = row
                continue
        current.append(row)
    if current:
        segments.append(current)
    return segments


def _segment_length(segment: list[_Row]) -> float:
    return sum(
        math.hypot(b.x - a.x, b.z - a.z) for a, b in zip(segment, segment[1:])
    )


def build_track_from_csv(log_path: str | Path, params: BuildParams | None = None) -> tuple[TrackMap, dict]:
    params = params or BuildParams()
    path = Path(log_path)
    if not path.exists():
        raise FileNotFoundError(f"日志不存在: {path}")

    rows = _load_rows(path)
    if len(rows) < 20:
        raise ValueError(
            "日志中可用遥测点太少。请确认 FH5 已开启 Data Out，并完整驾驶至少一圈。"
        )
    segments = _split_segments(rows, params)
    lengths = [_segment_length(seg) for seg in segments]
    if not segments:
        raise ValueError("没有找到连续行驶段")
    best_index = int(np.argmax(lengths))
    segment = segments[best_index]
    raw_length = lengths[best_index]
    if raw_length < params.min_length_m:
        raise ValueError(
            f"最长连续段只有 {raw_length:.0f} m，至少需要 {params.min_length_m:.0f} m；"
            "请记录完整一圈，并避免回放/传送。"
        )

    xs = [row.x for row in segment]
    zs = [row.z for row in segment]
    gap = math.hypot(xs[-1] - xs[0], zs[-1] - zs[0])
    closed = gap < params.close_gap_m and raw_length > max(300.0, params.min_length_m * 2.0)
    if closed and gap >= 0.05:
        xs.append(xs[0])
        zs.append(zs[0])

    raw_s = [0.0]
    for i in range(1, len(xs)):
        raw_s.append(raw_s[-1] + math.hypot(xs[i] - xs[i - 1], zs[i] - zs[i - 1]))
    total = raw_s[-1]
    if total <= 1e-6:
        raise ValueError("轨迹长度为零")

    spacing = max(0.5, params.spacing_m)
    if closed:
        count = max(16, int(round(total / spacing)))
        s_new = np.arange(count, dtype=np.float64) * (total / count)
    else:
        count = max(2, int(round(total / spacing)))
        s_new = np.linspace(0.0, total, count + 1)
    x_new = np.interp(s_new, np.asarray(raw_s), np.asarray(xs))
    z_new = np.interp(s_new, np.asarray(raw_s), np.asarray(zs))

    sigma = max(0.6, params.smooth_m / spacing / 2.0)
    x_s = _gaussian_smooth(x_new, sigma, closed)
    z_s = _gaussian_smooth(z_new, sigma, closed)

    if closed:
        steps = np.hypot(np.diff(x_s), np.diff(z_s))
        closing = math.hypot(x_s[0] - x_s[-1], z_s[0] - z_s[-1])
        s = np.concatenate([[0.0], np.cumsum(steps)])
        length = float(s[-1] + closing)
        spacing_actual = length / max(len(x_s), 1)
    else:
        steps = np.hypot(np.diff(x_s), np.diff(z_s))
        s = np.concatenate([[0.0], np.cumsum(steps)])
        length = float(s[-1])
        spacing_actual = length / max(len(x_s) - 1, 1)

    curvature = _curvature(x_s, z_s, closed)
    curvature = _gaussian_smooth(curvature, max(1.0, 8.0 / max(spacing_actual, 0.5)), closed)
    curvature = np.clip(curvature, -0.5, 0.5)
    speed_kmh = _speed_profile(s, curvature, length, closed, params)

    if closed:
        dx = np.roll(x_s, -1) - np.roll(x_s, 1)
        dz = np.roll(z_s, -1) - np.roll(z_s, 1)
    else:
        dx = np.concatenate([[x_s[1] - x_s[0]], x_s[2:] - x_s[:-2], [x_s[-1] - x_s[-2]]])
        dz = np.concatenate([[z_s[1] - z_s[0]], z_s[2:] - z_s[:-2], [z_s[-1] - z_s[-2]]])
    heading = np.arctan2(dz, dx)

    track = TrackMap(
        x=x_s,
        z=z_s,
        s=s,
        heading=heading,
        curvature=curvature,
        speed_kmh=speed_kmh,
        length_m=length,
        closed=closed,
        spacing_m=spacing_actual,
        source=path.name,
        created_at=time.strftime("%Y-%m-%d %H:%M:%S"),
    )
    stats = {
        "raw_rows": len(rows),
        "segments": len(segments),
        "segment_length_m": raw_length,
        "points": track.count,
        "length_m": length,
        "closed": closed,
        "min_speed_kmh": float(np.min(speed_kmh)),
        "max_speed_kmh": float(np.max(speed_kmh)),
        "spacing_m": spacing_actual,
    }
    return track, stats


def render_track_png(track: TrackMap, path: str | Path, size: tuple[int, int] = (1200, 900)) -> Path:
    width, height = size
    margin = 50
    x_min, x_max = float(np.min(track.x)), float(np.max(track.x))
    z_min, z_max = float(np.min(track.z)), float(np.max(track.z))
    span_x = max(x_max - x_min, 1e-6)
    span_z = max(z_max - z_min, 1e-6)
    scale = min((width - 2 * margin) / span_x, (height - 2 * margin) / span_z)
    draw_w = span_x * scale
    draw_h = span_z * scale
    origin_x = (width - draw_w) / 2.0
    origin_y = (height - draw_h) / 2.0

    def to_px(x: float, z: float) -> tuple[int, int]:
        px = origin_x + (x - x_min) * scale
        py = height - origin_y - (z - z_min) * scale
        return int(px), int(py)

    canvas = np.full((height, width, 3), 28, np.uint8)
    v_min = float(np.min(track.speed_kmh))
    v_max = float(np.max(track.speed_kmh))
    span_v = max(v_max - v_min, 1.0)
    count = track.count
    for i in range(count if track.closed else count - 1):
        j = (i + 1) % count
        value = (float(track.speed_kmh[i]) + float(track.speed_kmh[j])) / 2.0
        t = (value - v_min) / span_v
        color = (0, int(70 + 160 * t), int(255 * (1.0 - t)))
        cv2.line(canvas, to_px(float(track.x[i]), float(track.z[i])),
                 to_px(float(track.x[j]), float(track.z[j])), color, 2, cv2.LINE_AA)

    start = to_px(float(track.x[0]), float(track.z[0]))
    cv2.circle(canvas, start, 7, (0, 255, 0), -1, cv2.LINE_AA)
    ahead = min(10, track.count - 1)
    cv2.arrowedLine(canvas, start, to_px(float(track.x[ahead]), float(track.z[ahead])),
                    (0, 255, 0), 2, cv2.LINE_AA, tipLength=0.3)
    cv2.putText(canvas, "START", (start[0] + 10, start[1] - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1, cv2.LINE_AA)

    lines = [
        f"length {track.length_m:.0f} m   points {track.count}   "
        f"{'closed' if track.closed else 'open'}   spacing {track.spacing_m:.2f} m",
        f"speed {v_min:.0f}-{v_max:.0f} km/h   (red=slow, green=fast)",
        f"source {track.source or 'unknown'}",
    ]
    for index, text in enumerate(lines):
        cv2.putText(canvas, text, (16, 24 + index * 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 230), 1, cv2.LINE_AA)

    path = Path(path)
    if str(path.parent) not in ("", "."):
        path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), canvas):
        raise OSError(f"保存赛道图失败: {path}")
    return path
