"""配置加载测试。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from aracing.config import Config, ConfigError


class ConfigTests(unittest.TestCase):
    def test_load_default_config(self) -> None:
        cfg = Config.load(Path(__file__).resolve().parents[1] / "config.yaml")
        self.assertEqual(cfg.input.backend, "gamepad")
        self.assertEqual(cfg.telemetry.port, 5300)
        self.assertEqual(cfg.capture.process_width, 640)
        self.assertTrue(cfg.companion.enabled)
        self.assertEqual(cfg.companion.port, 8765)
        self.assertEqual(cfg.input.gamepad_type, "xbox360")
        self.assertTrue(cfg.input.fallback_to_keyboard)
        self.assertGreater(cfg.control.lookahead_u_max, cfg.control.lookahead_u_min)
        self.assertTrue(cfg.route.enabled)
        self.assertTrue(cfg.route.minimap_enabled)
        self.assertAlmostEqual(cfg.route.blend, 0.95)
        self.assertTrue(cfg.route.require_route)
        self.assertGreater(cfg.route.ground_crop[3], cfg.route.ground_crop[1])
        self.assertGreater(cfg.route.minimap_crop[3], cfg.route.minimap_crop[1])
        self.assertGreater(cfg.perception.max_reference_chroma, 0)

    def test_invalid_route_crop_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("route:\n  ground_crop: [0.5, 0.1, 0.4, 0.6]\n", encoding="utf-8")
            with self.assertRaises(ConfigError):
                Config.load(path)

    def test_unknown_key_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("capture:\n  target_fps: 60\n  nope: 1\n", encoding="utf-8")
            with self.assertRaises(ConfigError):
                Config.load(path)

    def test_invalid_backend_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("input:\n  backend: mouse\n", encoding="utf-8")
            with self.assertRaises(ConfigError):
                Config.load(path)


if __name__ == "__main__":
    unittest.main()
