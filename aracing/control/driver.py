"""驾驶控制器：视觉横向控制 + 基于曲率/车速的纵向控制。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config import ControlConfig
from ..perception.road import RoadState
from ..telemetry import ForzaTelemetry
from ..track import TrackPlan, TrackPlanner


@dataclass(slots=True)
class DriveCommand:
    steer: float = 0.0
    throttle: float = 0.0
    brake: float = 0.0
    target_speed_kmh: float = 0.0
    reason: str = "init"
    map_available: bool = False
    map_limit_kmh: float = 0.0
    map_progress_m: float = 0.0
    map_error_m: float = 0.0


class Driver:
    def __init__(self, cfg: ControlConfig, planner: TrackPlanner | None = None) -> None:
        self.cfg = cfg
        self._planner = planner
        self._steer = 0.0
        self._target_speed = cfg.min_speed_kmh
        self._lost_time = 0.0

    def reset(self) -> None:
        self._steer = 0.0
        self._target_speed = self.cfg.min_speed_kmh
        self._lost_time = 0.0

    def update(
        self,
        road: RoadState,
        telemetry: ForzaTelemetry | None,
        dt: float,
    ) -> DriveCommand:
        if telemetry is not None and not telemetry.is_race_on:
            self._target_speed = 0.0
            return DriveCommand(reason="race_off")

        if not road.valid:
            self._lost_time += max(dt, 0.0)
            self._target_speed = 0.0
            self._steer *= 0.5
            # 低速时不踩刹车，避免在 FH5 中触发倒车
            can_brake = telemetry is None or telemetry.speed_kmh > 4.0
            brake = (0.15 if self._lost_time < 1.0 else 0.35) if can_brake else 0.0
            return DriveCommand(
                steer=self._steer,
                throttle=0.0,
                brake=brake,
                target_speed_kmh=0.0,
                reason=f"lost_road:{road.reason}",
            )

        self._lost_time = 0.0
        cfg = self.cfg
        curvature = max(-4.0, min(4.0, road.curvature))

        planned = cfg.max_speed_kmh / (1.0 + cfg.curvature_speed_gain * abs(curvature))
        planned = max(cfg.min_speed_kmh, min(cfg.max_speed_kmh, planned))
        if road.confidence < cfg.low_confidence:
            planned = min(planned, cfg.low_confidence_speed_kmh)

        map_plan = TrackPlan()
        if self._planner is not None and telemetry is not None:
            map_plan = self._planner.plan(telemetry)
            if map_plan.available:
                planned = min(planned, map_plan.speed_kmh)

        alpha = 1.0 - cfg.speed_smoothing
        smoothed = self._target_speed + (planned - self._target_speed) * alpha
        if map_plan.available and map_plan.speed_kmh < smoothed:
            # 赛道地图要求更低速度时立即制动，不走平滑
            smoothed = map_plan.speed_kmh
        self._target_speed = smoothed

        steer_raw = road.offset * cfg.steer_lookahead_gain
        if road.fit is not None:
            speed_ref = telemetry.speed_kmh if telemetry is not None else cfg.fallback_speed_kmh
            u_look = cfg.lookahead_u_min + cfg.lookahead_u_per_kmh * speed_ref
            u_look = max(cfg.lookahead_u_min, min(cfg.lookahead_u_max, u_look))
            a, b, c = road.fit
            x_look = a * u_look * u_look + b * u_look + c
            steer_raw = cfg.steer_lookahead_gain * float(np.clip(x_look, -1.5, 1.5))
        steer_raw = max(-cfg.max_steer, min(cfg.max_steer, steer_raw))
        self._steer += (steer_raw - self._steer) * (1.0 - cfg.steer_smoothing)
        self._steer = max(-cfg.max_steer, min(cfg.max_steer, self._steer))

        if telemetry is None:
            if abs(road.curvature) < 0.35:
                throttle, brake = 0.45, 0.0
            else:
                throttle, brake = 0.0, 0.25
            return DriveCommand(
                steer=self._steer,
                throttle=throttle,
                brake=brake,
                target_speed_kmh=self._target_speed,
                reason="open_loop",
            )

        error = self._target_speed - telemetry.speed_kmh
        if error > cfg.speed_deadband_kmh:
            throttle = min(1.0, error * cfg.throttle_gain)
            brake = 0.0
        elif error < -cfg.speed_deadband_kmh:
            throttle = 0.0
            brake = min(1.0, -error * cfg.brake_gain)
        else:
            throttle = 0.15
            brake = 0.0

        return DriveCommand(
            steer=self._steer,
            throttle=throttle,
            brake=brake,
            target_speed_kmh=self._target_speed,
            reason="closed_loop",
            map_available=map_plan.available,
            map_limit_kmh=map_plan.speed_kmh,
            map_progress_m=map_plan.progress_m,
            map_error_m=map_plan.error_m,
        )
