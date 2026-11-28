"""调试覆盖层：路面掩码、拟合曲线、控制量。"""

from __future__ import annotations

import cv2
import numpy as np

from .control.driver import DriveCommand
from .perception.road import RoadState
from .telemetry import ForzaTelemetry

_GREEN = (0, 220, 0)
_CYAN = (255, 220, 0)
_YELLOW = (0, 220, 255)
_WHITE = (245, 245, 245)
_DARK = (20, 20, 20)


def _put(canvas: np.ndarray, text: str, x: int, y: int, color=_WHITE, scale: float = 0.45) -> None:
    cv2.putText(canvas, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, _DARK, 3, cv2.LINE_AA)
    cv2.putText(canvas, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def render_debug(
    frame: np.ndarray,
    road: RoadState,
    cmd: DriveCommand,
    telemetry: ForzaTelemetry | None,
    fps: float,
    paused: bool = False,
) -> np.ndarray:
    canvas = frame.copy()
    roi_top = road.roi_top
    height, width = canvas.shape[:2]

    if road.mask is not None:
        mask = road.mask
        roi = canvas[roi_top:roi_top + mask.shape[0]]
        if roi.shape[:2] == mask.shape[:2]:
            sel = mask > 0
            roi[sel] = (roi[sel].astype(np.float32) * 0.6 + np.array([0, 220, 0]) * 0.4).astype(np.uint8)

    if road.fit is not None:
        a, b, c = road.fit
        roi_height = height - roi_top
        points = []
        for u in np.linspace(0.0, 1.0, 24):
            x_norm = a * u * u + b * u + c
            px = int((x_norm + 1.0) / 2.0 * (width - 1))
            py = int(roi_top + (1.0 - u) * (roi_height - 1))
            points.append((px, py))
        cv2.polylines(canvas, [np.array(points, np.int32)], False, _CYAN, 2, cv2.LINE_AA)

    for u, x_norm in road.band_points:
        px = int((x_norm + 1.0) / 2.0 * (width - 1))
        py = int(roi_top + (1.0 - u) * (height - roi_top - 1))
        cv2.circle(canvas, (px, py), 3, _YELLOW, -1, cv2.LINE_AA)

    speed = telemetry.speed_kmh if telemetry is not None else None
    speed_text = f"{speed:5.0f} km/h" if speed is not None else "  -- km/h"
    telem_text = "OK" if telemetry is not None else "--"
    road_color = _GREEN if road.valid else (0, 120, 255)

    _put(canvas, f"FPS {fps:4.1f}   TELEM {telem_text}   ROAD {road.reason}", 8, 18)
    _put(canvas, f"SPEED {speed_text}   TARGET {cmd.target_speed_kmh:5.0f} km/h", 8, 38)
    _put(canvas, f"STEER {cmd.steer:+.2f}   THR {cmd.throttle:.2f}   BRK {cmd.brake:.2f}", 8, 58)
    _put(
        canvas,
        f"CONF {road.confidence:.2f}   OFFSET {road.offset:+.2f}   "
        f"HEAD {road.heading:+.2f}   CURV {road.curvature:+.2f}",
        8,
        78,
        road_color,
    )
    _put(canvas, f"MODE {cmd.reason}", 8, 98)
    if cmd.map_available:
        _put(
            canvas,
            f"MAP {cmd.map_progress_m:6.0f} m   LIMIT {cmd.map_limit_kmh:3.0f} km/h   "
            f"ERR {cmd.map_error_m:4.1f} m",
            8,
            118,
            _CYAN,
        )

    bar_y = height - 18
    cv2.line(canvas, (width // 2 - 100, bar_y), (width // 2 + 100, bar_y), _WHITE, 1, cv2.LINE_AA)
    marker = int(width // 2 + cmd.steer * 100)
    cv2.line(canvas, (marker, bar_y - 7), (marker, bar_y + 7), _YELLOW, 3, cv2.LINE_AA)

    if paused:
        text = "PAUSED  (F8)"
        scale = 1.0
        size, _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)
        _put(canvas, text, (width - size[0]) // 2, height // 2, (0, 200, 255), scale)

    return canvas
