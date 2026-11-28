"""蓝色导航线与小地图感知、路线跟随控制测试。"""

from __future__ import annotations

import unittest

import cv2
import numpy as np

from aracing.config import ControlConfig, PerceptionConfig, RouteConfig
from aracing.control.driver import Driver
from aracing.perception.road import RoadDetector, RoadState
from aracing.perception.route import MinimapDetector, RouteDetector, RouteState
from aracing.sim import render_road
from aracing.telemetry import ForzaTelemetry

_BLUE_BGR = (220, 140, 30)


def _route_frame(offset_px: int = 0) -> np.ndarray:
    frame = render_road(seed=21)
    x = 320 + offset_px
    cv2.line(frame, (x - 10, 82), (x + 10, 42), _BLUE_BGR, 6, cv2.LINE_AA)
    cv2.line(frame, (x - 12, 62), (x + 8, 30), _BLUE_BGR, 5, cv2.LINE_AA)
    return frame


class RouteDetectorTests(unittest.TestCase):
    def test_detects_blue_route(self) -> None:
        state = RouteDetector(RouteConfig()).update(_route_frame())
        self.assertTrue(state.valid, state.reason)
        self.assertGreater(state.pixels, 100)
        self.assertGreater(state.confidence, 0.22)

    def test_offset_sign_follows_route(self) -> None:
        right = RouteDetector(RouteConfig()).update(_route_frame(offset_px=45))
        left = RouteDetector(RouteConfig()).update(_route_frame(offset_px=-45))
        self.assertTrue(right.valid, right.reason)
        self.assertTrue(left.valid, left.reason)
        self.assertGreater(right.offset, 0.03)
        self.assertLess(left.offset, -0.03)

    def test_green_scene_has_no_route(self) -> None:
        frame = np.full((360, 640, 3), (30, 140, 30), np.uint8)
        state = RouteDetector(RouteConfig()).update(frame)
        self.assertFalse(state.valid)
        self.assertEqual(state.reason, "no_route")

    def test_minimap_offset(self) -> None:
        minimap = np.zeros((320, 320, 3), np.uint8)
        cv2.line(minimap, (230, 120), (210, 40), _BLUE_BGR, 8, cv2.LINE_AA)
        state = MinimapDetector(RouteConfig()).update(minimap)
        self.assertTrue(state.valid, state.reason)
        self.assertGreater(state.offset, 0.1)


class RoadReferenceTests(unittest.TestCase):
    def test_green_scene_rejected(self) -> None:
        frame = np.full((360, 640, 3), (30, 140, 30), np.uint8)
        state = RoadDetector(PerceptionConfig()).update(frame)
        self.assertFalse(state.valid)
        self.assertEqual(state.reason, "no_reference")


class RouteDriverTests(unittest.TestCase):
    @staticmethod
    def _route(offset: float = 0.3, confidence: float = 0.8) -> RouteState:
        return RouteState(valid=True, offset=offset, confidence=confidence, curvature=0.0)

    def test_route_only_keeps_moving_and_steers(self) -> None:
        driver = Driver(
            ControlConfig(steer_smoothing=0.0, speed_smoothing=0.0),
            route_cfg=RouteConfig(),
        )
        command = driver.update(
            RoadState(valid=False, reason="no_reference"),
            ForzaTelemetry(speed_mps=10.0),
            0.016,
            route=self._route(offset=0.4),
        )
        self.assertEqual(command.reason, "route_only")
        self.assertGreater(command.steer, 0.05)
        self.assertGreater(command.throttle, 0.0)
        self.assertEqual(command.brake, 0.0)
        self.assertTrue(command.route_valid)

    def test_route_blend_overrides_road(self) -> None:
        driver = Driver(
            ControlConfig(steer_smoothing=0.0, speed_smoothing=0.0),
            route_cfg=RouteConfig(),
        )
        road = RoadState(valid=True, offset=0.0, fit=(0.0, 0.0, 0.0), confidence=1.0, road_ratio=0.3)
        command = driver.update(road, ForzaTelemetry(speed_mps=20.0), 0.016, route=self._route(0.4))
        self.assertEqual(command.reason, "route_blend")
        self.assertGreater(command.steer, 0.1)

    def test_wide_road_mask_defers_to_route(self) -> None:
        driver = Driver(
            ControlConfig(steer_smoothing=0.0, speed_smoothing=0.0),
            route_cfg=RouteConfig(blend=0.5),
        )
        road = RoadState(valid=True, offset=0.0, fit=(0.0, 0.0, 0.0), confidence=1.0, road_ratio=0.9)
        command = driver.update(road, ForzaTelemetry(speed_mps=20.0), 0.016, route=self._route(0.4))
        self.assertGreater(command.steer, 0.2)

    def test_low_confidence_route_falls_back_to_lost(self) -> None:
        driver = Driver(ControlConfig(), route_cfg=RouteConfig())
        command = driver.update(
            RoadState(valid=False, reason="no_reference"),
            ForzaTelemetry(speed_mps=10.0),
            0.016,
            route=self._route(confidence=0.05),
        )
        self.assertIn("lost_road", command.reason)
        self.assertGreater(command.brake, 0.0)

    def test_minimap_only_is_last_resort(self) -> None:
        from aracing.perception.route import MinimapState

        driver = Driver(ControlConfig(steer_smoothing=0.0), route_cfg=RouteConfig())
        command = driver.update(
            RoadState(valid=False, reason="no_reference"),
            ForzaTelemetry(speed_mps=5.0),
            0.016,
            minimap=MinimapState(valid=True, offset=0.5, confidence=0.9),
        )
        self.assertEqual(command.reason, "minimap_only")
        self.assertGreater(command.steer, 0.0)


if __name__ == "__main__":
    unittest.main()
