"""驾驶控制器：视觉横向控制 + 基于曲率/车速的纵向控制。

横向优先级：路面拟合 + 蓝色导航线融合 > 仅导航线 > 仅小地图方向 > 丢失路面。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..config import ControlConfig, RouteConfig
from ..perception.road import RoadState
from ..perception.route import MinimapState, RouteState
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
    route_valid: bool = False
    route_confidence: float = 0.0
    route_offset: float = 0.0
    minimap_valid: bool = False
    route_mode: str = ""


class Driver:
    def __init__(
        self,
        cfg: ControlConfig,
        planner: TrackPlanner | None = None,
        route_cfg: RouteConfig | None = None,
    ) -> None:
        self.cfg = cfg
        self._planner = planner
        self.route_cfg = route_cfg or RouteConfig()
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
        route: RouteState | None = None,
        minimap: MinimapState | None = None,
    ) -> DriveCommand:
        if telemetry is not None and not telemetry.is_race_on:
            self._target_speed = 0.0
            return DriveCommand(reason="race_off")

        route_cfg = self.route_cfg
        route_ok = (
            route_cfg.enabled
            and route is not None
            and route.valid
            and route.confidence >= route_cfg.min_confidence
        )
        minimap_ok = (
            route_cfg.enabled
            and route_cfg.minimap_enabled
            and minimap is not None
            and minimap.valid
            and minimap.confidence >= route_cfg.min_confidence
        )
        route_fields = {
            "route_valid": route_ok,
            "route_confidence": route.confidence if route is not None else 0.0,
            "route_offset": route.offset if route is not None else 0.0,
            "minimap_valid": minimap_ok,
        }

        if not road.valid and not route_ok and not minimap_ok:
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
                route_mode="lost",
                **route_fields,
            )

        self._lost_time = 0.0
        cfg = self.cfg
        route_only = not road.valid

        curvature = road.curvature if road.valid else 0.0
        if route_ok and route is not None:
            if road.valid:
                if abs(route.curvature) > abs(curvature):
                    curvature = route.curvature
            else:
                curvature = route.curvature
        curvature = max(-4.0, min(4.0, curvature))

        if route_only:
            if route_ok:
                base = route_cfg.only_speed_kmh
                if route is not None:
                    # 导航线置信度越低，速度越保守
                    base *= 0.7 + 0.3 * min(1.0, route.confidence)
                planned = base
                mode = "route_only"
            else:
                planned = route_cfg.minimap_speed_kmh
                mode = "minimap_only"
        else:
            planned = cfg.max_speed_kmh / (1.0 + cfg.curvature_speed_gain * abs(curvature))
            planned = max(cfg.min_speed_kmh, min(cfg.max_speed_kmh, planned))
            if road.confidence < cfg.low_confidence:
                planned = min(planned, cfg.low_confidence_speed_kmh)
            mode = "route_blend" if route_ok else "closed_loop"

        map_plan = TrackPlan()
        if self._planner is not None and telemetry is not None:
            map_plan = self._planner.plan(telemetry)
            if map_plan.available:
                planned = min(planned, map_plan.speed_kmh)

        # 横向 G 反馈：实际过弯 G 超限时继续降速，避免推头/打滑
        if telemetry is not None and abs(telemetry.lateral_g) > cfg.max_lateral_g:
            planned = min(planned, max(cfg.min_speed_kmh, telemetry.speed_kmh * 0.92))

        alpha = 1.0 - cfg.speed_smoothing
        smoothed = self._target_speed + (planned - self._target_speed) * alpha
        if map_plan.available and map_plan.speed_kmh < smoothed:
            # 赛道地图要求更低速度时立即制动，不走平滑
            smoothed = map_plan.speed_kmh
        self._target_speed = smoothed

        if road.valid:
            x_road = _road_target(road, telemetry, cfg)
            if route_ok and route is not None and route_cfg.blend > 0.0:
                blend = route_cfg.blend
                if road.road_ratio > 0.65:
                    # 路面掩码覆盖了太多画面，通常说明把草地/景物也算了进去，此时只信导航线
                    blend = 1.0
                x_target = blend * route.offset + (1.0 - blend) * x_road
            else:
                x_target = x_road
            steer_raw = cfg.steer_lookahead_gain * x_target
        elif route_ok and route is not None:
            steer_raw = cfg.steer_lookahead_gain * route_cfg.route_gain * route.offset
        else:
            assert minimap is not None
            steer_raw = route_cfg.minimap_gain * minimap.offset

        steer_raw = max(-cfg.max_steer, min(cfg.max_steer, steer_raw))
        # 侧滑补偿：速度方向与车头夹角越大，越需要反打方向（默认关闭，需实机校准符号）
        if telemetry is not None and cfg.slip_compensation > 0.0:
            slip = math.radians(max(-45.0, min(45.0, telemetry.slip_angle_deg)))
            compensation = cfg.slip_compensation * slip
            compensation = max(
                -cfg.max_slip_compensation, min(cfg.max_slip_compensation, compensation)
            )
            steer_raw = max(-cfg.max_steer, min(cfg.max_steer, steer_raw - compensation))
        self._steer += (steer_raw - self._steer) * (1.0 - cfg.steer_smoothing)
        self._steer = max(-cfg.max_steer, min(cfg.max_steer, self._steer))

        if telemetry is None:
            if route_only:
                throttle, brake = 0.35, 0.0
            elif abs(curvature) < 0.35:
                throttle, brake = 0.45, 0.0
            else:
                throttle, brake = 0.0, 0.25
            return DriveCommand(
                steer=self._steer,
                throttle=throttle,
                brake=brake,
                target_speed_kmh=self._target_speed,
                reason=mode,
                route_mode=mode,
                **route_fields,
            )

        predicted_speed = (
            telemetry.speed_kmh + telemetry.accel_mps2 * 3.6 * cfg.accel_feedforward_s
        )
        error = self._target_speed - predicted_speed
        if error > cfg.speed_deadband_kmh:
            throttle = min(1.0, error * cfg.throttle_gain)
            brake = 0.0
        elif error < -cfg.speed_deadband_kmh:
            throttle = 0.0
            brake = min(1.0, -error * cfg.brake_gain)
        else:
            throttle = 0.15
            brake = 0.0
        if telemetry.engine_rpm > cfg.rpm_limit and throttle > 0.0:
            throttle *= cfg.rpm_throttle_cut

        return DriveCommand(
            steer=self._steer,
            throttle=throttle,
            brake=brake,
            target_speed_kmh=self._target_speed,
            reason=mode,
            map_available=map_plan.available,
            map_limit_kmh=map_plan.speed_kmh,
            map_progress_m=map_plan.progress_m,
            map_error_m=map_plan.error_m,
            route_mode=mode,
            **route_fields,
        )


def _road_target(road: RoadState, telemetry: ForzaTelemetry | None, cfg: ControlConfig) -> float:
    """按车速在路面拟合曲线上取预瞄点横向偏差。"""
    if road.fit is None:
        return float(np.clip(road.offset, -1.5, 1.5))
    speed_ref = telemetry.speed_kmh if telemetry is not None else cfg.fallback_speed_kmh
    u_look = cfg.lookahead_u_min + cfg.lookahead_u_per_kmh * speed_ref
    u_look = max(cfg.lookahead_u_min, min(cfg.lookahead_u_max, u_look))
    a, b, c = road.fit
    return float(np.clip(a * u_look * u_look + b * u_look + c, -1.5, 1.5))
