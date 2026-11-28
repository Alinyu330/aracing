"""感知方向与置信度测试。"""

from __future__ import annotations

import unittest

from aracing.config import PerceptionConfig
from aracing.perception.road import RoadDetector
from aracing.sim import detect_single, render_road


class PerceptionTests(unittest.TestCase):
    def test_straight_road(self) -> None:
        state = detect_single()
        self.assertTrue(state.valid)
        self.assertLess(abs(state.offset), 0.08)
        self.assertGreater(state.confidence, 0.5)
        self.assertGreater(state.road_ratio, 0.2)

    def test_offset_sign(self) -> None:
        right = detect_single(car_offset=2.0)
        left = detect_single(car_offset=-2.0)
        self.assertTrue(right.valid)
        self.assertTrue(left.valid)
        self.assertLess(right.offset, -0.02)
        self.assertGreater(left.offset, 0.02)

    def test_curvature_sign(self) -> None:
        right = detect_single(curvature=0.003)
        left = detect_single(curvature=-0.003)
        self.assertTrue(right.valid)
        self.assertTrue(left.valid)
        self.assertGreater(right.curvature, 0.05)
        self.assertLess(left.curvature, -0.05)

    def test_heading_is_removed_from_curvature(self) -> None:
        # 纯航向偏差在直路上不应被误判成明显曲率
        state = detect_single(heading=0.08)
        self.assertTrue(state.valid)
        self.assertLess(abs(state.curvature), 0.5)

    def test_reference_reuse(self) -> None:
        detector = RoadDetector(PerceptionConfig())
        first = detector.update(render_road(seed=1))
        second = detector.update(render_road(car_offset=0.5, seed=2))
        self.assertTrue(first.valid)
        self.assertTrue(second.valid)
        self.assertIsNotNone(first.reference_lab)
        self.assertIsNotNone(second.reference_lab)


if __name__ == "__main__":
    unittest.main()
