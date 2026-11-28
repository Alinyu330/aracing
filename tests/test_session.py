"""CSV 日志列一致性测试。"""

from __future__ import annotations

import csv
import tempfile
import time
import unittest
from pathlib import Path

from aracing.config import TelemetryConfig
from aracing.control.driver import DriveCommand
from aracing.perception.road import RoadState
from aracing.session import SessionLogger
from aracing.telemetry import ForzaTelemetry


class SessionLoggerTests(unittest.TestCase):
    def test_row_matches_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = TelemetryConfig(log_enabled=True, log_dir=tmp)
            logger = SessionLogger(cfg)
            try:
                telemetry = ForzaTelemetry(is_race_on=True, speed_mps=30.0, position_x=1.0, position_z=2.0)
                road = RoadState(valid=True, offset=0.1, curvature=0.2, confidence=0.9)
                command = DriveCommand(
                    steer=0.1,
                    throttle=0.5,
                    target_speed_kmh=120.0,
                    map_available=True,
                    map_limit_kmh=110.0,
                    map_progress_m=42.0,
                    map_error_m=1.5,
                )
                logger.log(telemetry, road, command, time.monotonic())
            finally:
                logger.close()
            assert logger.path is not None
            with logger.path.open("r", encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(len(rows), 2)
            self.assertEqual(len(rows[0]), len(rows[1]))
            header = rows[0]
            self.assertIn("is_race_on", header)
            self.assertIn("map_limit_kmh", header)
            self.assertEqual(rows[1][header.index("is_race_on")], "1")
            self.assertAlmostEqual(float(rows[1][header.index("map_limit_kmh")]), 110.0, places=2)


if __name__ == "__main__":
    unittest.main()
