"""合成路况闭环验证：不需要启动游戏，用于检查感知与控制的方向和稳定性。"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .config import ControlConfig, PerceptionConfig
from .control.driver import Driver
from .perception.road import RoadDetector, RoadState
from .telemetry import ForzaTelemetry

_SIM_W = 640
_SIM_H = 360
_HORIZON_RATIO = 0.07
_Z_NEAR_M = 8.0
_Z_FAR_M = 120.0
_ROAD_HALF_WIDTH_M = 5.5
_WHEELBASE_M = 2.6


def render_road(
    curvature: float = 0.0,
    car_offset: float = 0.0,
    heading: float = 0.0,
    seed: int | None = None,
    draw_car: bool = True,
) -> np.ndarray:
    """渲染一张近似第三人称追车视角的合成道路图。

    使用平地针孔投影：直路在图像中保持直线，弯道产生与透视一致的弯曲。
    curvature 单位为 1/m，car_offset 为车辆相对道路中心的横向位移（m，右正），
    heading 为车辆航向相对道路方向的偏差（rad，右正）。
    """
    rng = np.random.default_rng(seed)
    img = np.empty((_SIM_H, _SIM_W, 3), np.uint8)
    horizon = int(_SIM_H * _HORIZON_RATIO)

    sky_top = np.array([245, 220, 180], np.float32)
    sky_bottom = np.array([210, 190, 155], np.float32)
    if horizon > 0:
        blend = np.linspace(0.0, 1.0, horizon)[:, None, None]
        img[:horizon] = (sky_top * (1 - blend) + sky_bottom * blend).astype(np.uint8)
    img[horizon:] = (45, 115, 50)

    ys = np.arange(horizon, _SIM_H)
    u = np.clip((_SIM_H - 1 - ys) / (_SIM_H - 1 - horizon), 0.0, 1.0)
    q_bottom = 1.0 / _Z_NEAR_M
    q_top = 1.0 / _Z_FAR_M
    q = q_bottom + (q_top - q_bottom) * u
    focal = 0.33 * _SIM_W / (_ROAD_HALF_WIDTH_M * q_bottom)
    half_px = focal * _ROAD_HALF_WIDTH_M * q
    projected = 0.5 * curvature / q - np.tan(heading) - car_offset * q
    center = _SIM_W / 2.0 + focal * projected
    left = center - half_px
    right = center + half_px

    left_pts = np.stack([left, ys], axis=1).astype(np.int32)
    right_pts = np.stack([right, ys], axis=1).astype(np.int32)
    polygon = np.concatenate([left_pts, right_pts[::-1]], axis=0)
    cv2.fillPoly(img, [polygon], (118, 118, 118))
    cv2.polylines(img, [left_pts], False, (225, 225, 225), 1, cv2.LINE_AA)
    cv2.polylines(img, [right_pts], False, (225, 225, 225), 1, cv2.LINE_AA)
    for i in range(0, len(ys) - 6, 14):
        cv2.line(
            img,
            (int(center[i]), int(ys[i])),
            (int(center[i + 5]), int(ys[i + 5])),
            (235, 235, 235),
            2,
            cv2.LINE_AA,
        )

    if draw_car:
        car_w = int(_SIM_W * 0.28)
        car_h = int(_SIM_H * 0.18)
        x0 = _SIM_W // 2 - car_w // 2
        y0 = _SIM_H - car_h
        cv2.rectangle(img, (x0, y0), (x0 + car_w - 1, _SIM_H - 1), (32, 32, 150), -1)
        cv2.rectangle(
            img,
            (x0 + int(car_w * 0.16), y0 + int(car_h * 0.16)),
            (x0 + int(car_w * 0.84), y0 + int(car_h * 0.52)),
            (35, 25, 55),
            -1,
        )
        cv2.rectangle(
            img,
            (x0 + int(car_w * 0.05), _SIM_H - int(car_h * 0.35)),
            (x0 + int(car_w * 0.95), _SIM_H - 1),
            (20, 20, 90),
            -1,
        )

    noise = rng.integers(-3, 4, (_SIM_H, _SIM_W, 3), dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return img


def detect_single(
    curvature: float = 0.0,
    car_offset: float = 0.0,
    heading: float = 0.0,
    detector: RoadDetector | None = None,
) -> RoadState:
    detector = detector or RoadDetector(PerceptionConfig())
    return detector.update(render_road(curvature, car_offset, heading, seed=7))


@dataclass
class LaneKeepingResult:
    final_offset_m: float
    last_mean_offset_m: float
    max_offset_m: float
    valid_ratio: float
    steps: int


def run_lane_keeping(
    steps: int = 240,
    speed_mps: float = 14.0,
    curvature: float = 0.0,
    initial_offset_m: float = 1.8,
    initial_heading_rad: float = 0.02,
) -> LaneKeepingResult:
    """用合成图像跑闭环：车辆模型为简化自行车模型，验证视觉控制器能回到车道中心。"""
    detector = RoadDetector(PerceptionConfig())
    control = ControlConfig(
        max_speed_kmh=180.0,
        min_speed_kmh=45.0,
        steer_lookahead_gain=0.75,
        steer_smoothing=0.35,
    )
    driver = Driver(control)

    offset = initial_offset_m
    heading = initial_heading_rad
    dt = 1.0 / 30.0
    offsets: list[float] = []
    valid = 0

    for i in range(steps):
        frame = render_road(curvature, offset, heading, seed=1000 + i)
        road = detector.update(frame)
        telemetry = ForzaTelemetry(is_race_on=True, speed_mps=speed_mps)
        command = driver.update(road, telemetry, dt)

        steer_angle = float(np.clip(command.steer * 0.45, -0.55, 0.55))
        heading += (speed_mps / _WHEELBASE_M * np.tan(steer_angle) - speed_mps * curvature) * dt
        offset += speed_mps * np.sin(heading) * dt

        if road.valid:
            valid += 1
        offsets.append(offset)

    arr = np.asarray(offsets)
    last = arr[-60:]
    return LaneKeepingResult(
        final_offset_m=float(abs(arr[-1])),
        last_mean_offset_m=float(np.mean(np.abs(last))),
        max_offset_m=float(np.max(np.abs(arr[30:]))),
        valid_ratio=valid / steps,
        steps=steps,
    )


def run_simulation(verbose: bool = True) -> bool:
    results: list[tuple[str, bool, str]] = []

    straight = detect_single()
    results.append((
        "直线路面识别",
        straight.valid and abs(straight.offset) < 0.08 and straight.confidence > 0.5,
        f"valid={straight.valid} offset={straight.offset:+.3f} conf={straight.confidence:.2f}",
    ))

    right_offset = detect_single(car_offset=2.0)
    left_offset = detect_single(car_offset=-2.0)
    results.append((
        "横向偏移方向",
        right_offset.valid and right_offset.offset < -0.02
        and left_offset.valid and left_offset.offset > 0.02,
        f"车偏右->offset {right_offset.offset:+.3f}; 车偏左->offset {left_offset.offset:+.3f}",
    ))

    curve_right = detect_single(curvature=0.003)
    curve_left = detect_single(curvature=-0.003)
    results.append((
        "曲率方向",
        curve_right.valid and curve_right.curvature > 0.02
        and curve_left.valid and curve_left.curvature < -0.02,
        f"右弯->curv {curve_right.curvature:+.3f}; 左弯->curv {curve_left.curvature:+.3f}",
    ))

    driver = Driver(ControlConfig(speed_smoothing=0.0))
    slow_curve = RoadState(valid=True, curvature=1.0, confidence=1.0)
    fast_curve = RoadState(valid=True, curvature=0.05, confidence=1.0)
    slow = driver.update(slow_curve, ForzaTelemetry(speed_mps=30.0), 0.016)
    driver.reset()
    fast = driver.update(fast_curve, ForzaTelemetry(speed_mps=30.0), 0.016)
    results.append((
        "弯道降速",
        slow.target_speed_kmh < fast.target_speed_kmh,
        f"大弯目标 {slow.target_speed_kmh:.0f} km/h < 小弯目标 {fast.target_speed_kmh:.0f} km/h",
    ))

    lane = run_lane_keeping()
    results.append((
        "闭环车道保持",
        lane.final_offset_m < 0.8 and lane.last_mean_offset_m < 0.6 and lane.valid_ratio > 0.9,
        f"final={lane.final_offset_m:.2f}m last_mean={lane.last_mean_offset_m:.2f}m "
        f"max={lane.max_offset_m:.2f}m valid={lane.valid_ratio:.0%}",
    ))

    if verbose:
        print("ARacing 合成路况自检")
        print("-" * 64)
        for name, ok, detail in results:
            print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        print("-" * 64)

    return all(ok for _, ok, _ in results)
