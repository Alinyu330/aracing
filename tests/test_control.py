"""控制器方向与速度规划测试。"""

from __future__ import annotations

import unittest

from aracing.config import ControlConfig
from aracing.control.driver import Driver
from aracing.perception.road import RoadState
from aracing.telemetry import ForzaTelemetry


def _road(fit=(0.0, 0.0, 0.0), curvature: float = 0.0, confidence: float = 0.9) -> RoadState:
    return RoadState(
        valid=True,
        offset=fit[2],
        curvature=curvature,
        confidence=confidence,
        fit=fit,
    )


class DriverTests(unittest.TestCase):
    def test_steering_follows_lookahead(self) -> None:
        driver = Driver(ControlConfig(steer_smoothing=0.0))
        left = driver.update(_road(fit=(0.0, 0.0, -0.3)), ForzaTelemetry(speed_mps=20.0), 0.016)
        self.assertLess(left.steer, -0.05)

        driver.reset()
        right = driver.update(_road(fit=(0.0, 0.0, 0.3)), ForzaTelemetry(speed_mps=20.0), 0.016)
        self.assertGreater(right.steer, 0.05)

    def test_lookahead_moves_farther_with_speed(self) -> None:
        slow_driver = Driver(ControlConfig(steer_smoothing=0.0))
        fast_driver = Driver(ControlConfig(steer_smoothing=0.0))
        fit = (0.4, 0.0, 0.0)
        slow = slow_driver.update(_road(fit=fit), ForzaTelemetry(speed_mps=10.0), 0.016)
        fast = fast_driver.update(_road(fit=fit), ForzaTelemetry(speed_mps=50.0), 0.016)
        self.assertGreater(fast.steer, slow.steer)

    def test_curve_slows_down(self) -> None:
        driver = Driver(ControlConfig(speed_smoothing=0.0))
        fast = driver.update(_road(curvature=0.05), ForzaTelemetry(speed_mps=30.0), 0.016)
        driver.reset()
        slow = driver.update(_road(curvature=1.0), ForzaTelemetry(speed_mps=30.0), 0.016)
        self.assertLess(slow.target_speed_kmh, fast.target_speed_kmh)

    def test_low_confidence_caps_speed(self) -> None:
        driver = Driver(ControlConfig(speed_smoothing=0.0))
        command = driver.update(
            _road(curvature=0.0, confidence=0.1), ForzaTelemetry(speed_mps=30.0), 0.016
        )
        self.assertLessEqual(command.target_speed_kmh, 70.0)

    def test_race_off_is_neutral(self) -> None:
        driver = Driver(ControlConfig())
        command = driver.update(_road(), ForzaTelemetry(is_race_on=False, speed_mps=0.0), 0.016)
        self.assertEqual(command.throttle, 0.0)
        self.assertEqual(command.brake, 0.0)
        self.assertEqual(command.target_speed_kmh, 0.0)

    def test_accel_feedforward_reduces_throttle(self) -> None:
        cfg = ControlConfig(
            speed_smoothing=0.0, max_speed_kmh=100.0, min_speed_kmh=40.0,
            accel_feedforward_s=0.5, throttle_gain=0.05,
        )
        base = Driver(cfg).update(_road(), ForzaTelemetry(speed_mps=20.0), 0.016)
        accel = Driver(cfg).update(
            _road(), ForzaTelemetry(speed_mps=20.0, accel_mps2=5.0), 0.016
        )
        self.assertLess(accel.throttle, base.throttle)

    def test_rpm_limit_cuts_throttle(self) -> None:
        cfg = ControlConfig(
            speed_smoothing=0.0, max_speed_kmh=150.0, min_speed_kmh=40.0,
            rpm_limit=7000.0, rpm_throttle_cut=0.5,
        )
        driver = Driver(cfg)
        command = driver.update(
            _road(), ForzaTelemetry(speed_mps=20.0, engine_rpm=7600.0), 0.016
        )
        self.assertLessEqual(command.throttle, 0.5)

    def test_lateral_g_limits_target_speed(self) -> None:
        cfg = ControlConfig(
            speed_smoothing=0.0, max_speed_kmh=180.0, min_speed_kmh=40.0,
            max_lateral_g=1.0,
        )
        command = Driver(cfg).update(
            _road(), ForzaTelemetry(speed_mps=50.0, lateral_g=1.5), 0.016
        )
        self.assertLess(command.target_speed_kmh, 180.0)

    def test_lost_road_brakes(self) -> None:
        driver = Driver(ControlConfig())
        command = driver.update(RoadState(valid=False, reason="low_road_ratio"), None, 0.016)
        self.assertEqual(command.throttle, 0.0)
        self.assertGreater(command.brake, 0.0)
        self.assertIn("lost_road", command.reason)

    def test_speed_error_drives_throttle_and_brake(self) -> None:
        driver = Driver(ControlConfig(speed_smoothing=0.0, max_speed_kmh=180.0))
        accelerating = driver.update(_road(), ForzaTelemetry(speed_mps=10.0), 0.016)
        self.assertGreater(accelerating.throttle, 0.5)
        self.assertEqual(accelerating.brake, 0.0)

        driver.reset()
        braking = driver.update(_road(), ForzaTelemetry(speed_mps=55.0), 0.016)
        self.assertGreater(braking.brake, 0.1)
        self.assertEqual(braking.throttle, 0.0)


if __name__ == "__main__":
    unittest.main()
