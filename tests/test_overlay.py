"""调试覆盖层渲染测试。"""

from __future__ import annotations

import unittest

from aracing.control.driver import DriveCommand
from aracing.overlay import render_debug
from aracing.perception.road import RoadDetector, RoadState
from aracing.config import PerceptionConfig
from aracing.sim import render_road
from aracing.telemetry import ForzaTelemetry


class OverlayTests(unittest.TestCase):
    def test_render_with_valid_road(self) -> None:
        frame = render_road(seed=3)
        road = RoadDetector(PerceptionConfig()).update(frame)
        command = DriveCommand(steer=-0.2, throttle=0.6, brake=0.0, target_speed_kmh=120.0, reason="closed_loop")
        canvas = render_debug(frame, road, command, ForzaTelemetry(speed_mps=25.0), 59.0)
        self.assertEqual(canvas.shape, frame.shape)
        self.assertFalse((canvas == frame).all())

    def test_render_without_mask(self) -> None:
        frame = render_road(seed=4)
        road = RoadState(valid=False, reason="low_road_ratio")
        command = DriveCommand(reason="lost_road")
        canvas = render_debug(frame, road, command, None, 30.0, paused=True)
        self.assertEqual(canvas.shape, frame.shape)


if __name__ == "__main__":
    unittest.main()
