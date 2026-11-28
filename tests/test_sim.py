"""合成路况闭环测试。"""

from __future__ import annotations

import unittest

from aracing.sim import run_lane_keeping, run_simulation


class SimulationTests(unittest.TestCase):
    def test_all_synthetic_checks_pass(self) -> None:
        self.assertTrue(run_simulation(verbose=False))

    def test_lane_keeping_converges(self) -> None:
        result = run_lane_keeping()
        self.assertLess(result.final_offset_m, 0.8)
        self.assertLess(result.last_mean_offset_m, 0.6)
        self.assertGreater(result.valid_ratio, 0.9)


if __name__ == "__main__":
    unittest.main()
