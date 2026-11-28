"""将遥测与视觉控制量记录为 CSV，供后续赛道建模与调参。"""

from __future__ import annotations

import csv
import time
from pathlib import Path

from .config import TelemetryConfig
from .control.driver import DriveCommand
from .perception.road import RoadState
from .perception.route import MinimapState, RouteState
from .telemetry import ForzaTelemetry

_HEADER = [
    "unix_time",
    "is_race_on",
    "pos_x", "pos_y", "pos_z",
    "speed_kmh",
    "vel_x", "vel_y", "vel_z",
    "yaw", "pitch", "roll",
    "lap", "race_position", "gear",
    "game_throttle", "game_brake", "game_steer",
    "vision_offset", "vision_heading", "vision_curvature", "vision_confidence",
    "target_speed_kmh", "cmd_steer", "cmd_throttle", "cmd_brake",
    "map_available", "map_limit_kmh", "map_progress_m", "map_error_m",
    "route_valid", "route_offset", "route_confidence", "minimap_valid", "minimap_offset",
]


class SessionLogger:
    def __init__(self, cfg: TelemetryConfig) -> None:
        self.path: Path | None = None
        self._file = None
        self._writer: csv.writer | None = None
        self._next_write = 0.0
        self._rows = 0
        if cfg.log_enabled:
            log_dir = Path(cfg.log_dir)
            log_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            self.path = log_dir / f"session_{stamp}.csv"
            self._file = self.path.open("w", newline="", encoding="utf-8")
            self._writer = csv.writer(self._file)
            self._writer.writerow(_HEADER)

    def log(
        self,
        telemetry: ForzaTelemetry | None,
        road: RoadState,
        cmd: DriveCommand,
        now: float,
        route: RouteState | None = None,
        minimap: MinimapState | None = None,
    ) -> None:
        if self._writer is None or telemetry is None:
            return
        if now < self._next_write:
            return
        self._next_write = now + 0.05
        self._writer.writerow([
            f"{time.time():.3f}",
            1 if telemetry.is_race_on else 0,
            f"{telemetry.position_x:.3f}",
            f"{telemetry.position_y:.3f}",
            f"{telemetry.position_z:.3f}",
            f"{telemetry.speed_kmh:.2f}",
            f"{telemetry.velocity_x:.3f}",
            f"{telemetry.velocity_y:.3f}",
            f"{telemetry.velocity_z:.3f}",
            f"{telemetry.yaw:.4f}",
            f"{telemetry.pitch:.4f}",
            f"{telemetry.roll:.4f}",
            telemetry.lap_number,
            telemetry.race_position,
            telemetry.gear,
            f"{telemetry.throttle:.3f}",
            f"{telemetry.brake:.3f}",
            f"{telemetry.steer:.3f}",
            f"{road.offset:.4f}",
            f"{road.heading:.4f}",
            f"{road.curvature:.4f}",
            f"{road.confidence:.3f}",
            f"{cmd.target_speed_kmh:.2f}",
            f"{cmd.steer:.4f}",
            f"{cmd.throttle:.3f}",
            f"{cmd.brake:.3f}",
            1 if cmd.map_available else 0,
            f"{cmd.map_limit_kmh:.2f}",
            f"{cmd.map_progress_m:.2f}",
            f"{cmd.map_error_m:.2f}",
            1 if (route is not None and route.valid) else 0,
            f"{route.offset if route is not None else 0.0:.4f}",
            f"{route.confidence if route is not None else 0.0:.3f}",
            1 if (minimap is not None and minimap.valid) else 0,
            f"{minimap.offset if minimap is not None else 0.0:.4f}",
        ])
        self._rows += 1
        if self._rows % 20 == 0:
            self._file.flush()

    def close(self) -> None:
        if self._file is not None:
            try:
                self._file.flush()
                self._file.close()
            finally:
                self._file = None
                self._writer = None
