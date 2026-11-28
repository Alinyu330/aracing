"""赛道建图、定位与弯前制动测试。"""

from __future__ import annotations

import csv
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from aracing.config import ControlConfig, TrackConfig
from aracing.control.driver import Driver
from aracing.perception.road import RoadState
from aracing.telemetry import ForzaTelemetry
from aracing.track import BuildParams, TrackMap, TrackPlanner, build_track_from_csv

_A = 160.0
_B = 90.0


def _ellipse_perimeter(a: float, b: float) -> float:
    theta = np.linspace(0.0, 2.0 * math.pi, 20000, endpoint=False)
    x = a * np.cos(theta)
    z = b * np.sin(theta)
    return float(np.sum(np.hypot(np.diff(np.r_[x, x[0]]), np.diff(np.r_[z, z[0]]))))


def _write_ellipse_log(path: Path, laps: int = 2, speed_kmh: float = 72.0) -> float:
    perimeter = _ellipse_perimeter(_A, _B)
    samples = max(200, int(round(perimeter / 1.0)))
    rng = np.random.default_rng(42)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "unix_time", "is_race_on", "pos_x", "pos_y", "pos_z", "speed_kmh", "lap",
        ])
        t = 0.0
        for lap in range(1, laps + 1):
            for i in range(samples):
                theta = 2.0 * math.pi * i / samples
                x = _A * math.cos(theta) + rng.normal(0.0, 0.08)
                z = _B * math.sin(theta) + rng.normal(0.0, 0.08)
                writer.writerow([f"{t:.3f}", 1, f"{x:.3f}", 0, f"{z:.3f}", speed_kmh, lap])
                t += 0.05
    return perimeter


class TrackBuildTests(unittest.TestCase):
    def test_build_closed_ellipse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "session.csv"
            perimeter = _write_ellipse_log(log)
            track, stats = build_track_from_csv(log, BuildParams())
            self.assertTrue(track.closed)
            self.assertTrue(stats["closed"])
            self.assertAlmostEqual(track.length_m, perimeter, delta=perimeter * 0.03)
            self.assertGreater(track.count, 200)
            self.assertGreater(float(track.speed_kmh.max()), float(track.speed_kmh.min()))
            self.assertAlmostEqual(track.s[0], 0.0)

    def test_build_rejects_short_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "short.csv"
            with log.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["unix_time", "is_race_on", "pos_x", "pos_z", "speed_kmh"])
                for i in range(30):
                    writer.writerow([i * 0.05, 1, i * 1.0, 0, 30])
            with self.assertRaises(ValueError):
                build_track_from_csv(log, BuildParams())

    def test_speed_profile_slows_in_corners(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "session.csv"
            _write_ellipse_log(log)
            track, _ = build_track_from_csv(log, BuildParams())
            abs_k = np.abs(track.curvature)
            tight = int(np.argmax(abs_k))
            easy = int(np.argmin(abs_k))
            self.assertLess(track.speed_kmh[tight], track.speed_kmh[easy])
            self.assertLess(abs(track.curvature[tight]), 0.5)

    def test_projection_near_track(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "session.csv"
            _write_ellipse_log(log, laps=1)
            track, _ = build_track_from_csv(log, BuildParams())
            i = int(np.argmin(np.abs(track.curvature)))
            i = min(max(i, 1), track.count - 2)
            tx = track.x[i + 1] - track.x[i - 1]
            tz = track.z[i + 1] - track.z[i - 1]
            norm = math.hypot(tx, tz)
            nx, nz = -tz / norm, tx / norm
            px = float(track.x[i] + nx * 3.0)
            pz = float(track.z[i] + nz * 3.0)
            projection = track.project(px, pz)
            self.assertAlmostEqual(projection.distance, 3.0, delta=0.5)
            self.assertLess(abs(projection.s - float(track.s[i])), 4.0)

    def test_save_and_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "session.csv"
            _write_ellipse_log(log)
            track, _ = build_track_from_csv(log, BuildParams())
            path = Path(tmp) / "track.json"
            track.save(path)
            loaded = TrackMap.load(path)
            self.assertEqual(loaded.count, track.count)
            self.assertEqual(loaded.closed, track.closed)
            np.testing.assert_allclose(loaded.x, track.x, atol=0.01)
            np.testing.assert_allclose(loaded.speed_kmh, track.speed_kmh, atol=0.05)
            np.testing.assert_allclose(loaded.curvature, track.curvature, atol=0.001)

    def test_braking_preview(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "session.csv"
            _write_ellipse_log(log)
            track, _ = build_track_from_csv(log, BuildParams())
            cfg = TrackConfig(enabled=True, map=str(log), brake_horizon_s=2.5, brake_accel_mps2=12.0)
            tight = int(np.argmax(np.abs(track.curvature)))
            corner_s = float(track.s[tight])
            far_s = (corner_s - 130.0) % track.length_m
            near_s = (corner_s - 15.0) % track.length_m
            far = track.plan_speed_kmh(far_s, 180.0, cfg)
            near = track.plan_speed_kmh(near_s, 180.0, cfg)
            self.assertLess(near, far)
            self.assertLess(far, 220.0)
            self.assertGreater(near, 0.0)


class TrackPlannerTests(unittest.TestCase):
    def test_planner_caps_vision_speed(self) -> None:
        x = np.arange(0.0, 200.0, 2.0)
        z = np.zeros_like(x)
        s = np.arange(0.0, 200.0, 2.0)
        track = TrackMap(
            x=x,
            z=z,
            s=s,
            heading=np.zeros_like(x),
            curvature=np.zeros_like(x),
            speed_kmh=np.full_like(x, 60.0),
            length_m=198.0,
            closed=False,
            spacing_m=2.0,
        )
        cfg = TrackConfig(enabled=True, map="synthetic", brake_horizon_s=2.5, brake_accel_mps2=12.0)
        planner = TrackPlanner(track, cfg)
        driver = Driver(ControlConfig(speed_smoothing=0.0), planner)
        telemetry = ForzaTelemetry(
            is_race_on=True,
            speed_mps=30.0,
            position_x=20.0,
            position_z=0.0,
        )
        road = RoadState(valid=True, curvature=0.0, confidence=1.0, fit=(0.0, 0.0, 0.0))
        command = driver.update(road, telemetry, 0.016)
        self.assertTrue(command.map_available)
        self.assertLessEqual(command.target_speed_kmh, 61.0)
        self.assertLess(command.map_error_m, 1.0)

    def test_planner_rejects_far_off_track(self) -> None:
        x = np.arange(0.0, 200.0, 2.0)
        track = TrackMap(
            x=x,
            z=np.zeros_like(x),
            s=np.arange(0.0, 200.0, 2.0),
            heading=np.zeros_like(x),
            curvature=np.zeros_like(x),
            speed_kmh=np.full_like(x, 80.0),
            length_m=198.0,
            closed=False,
            spacing_m=2.0,
        )
        cfg = TrackConfig(enabled=True, map="synthetic", max_localization_error_m=10.0)
        plan = TrackPlanner(track, cfg).plan(
            ForzaTelemetry(position_x=100.0, position_z=40.0)
        )
        self.assertFalse(plan.available)
        self.assertGreater(plan.error_m, 10.0)


if __name__ == "__main__":
    unittest.main()
