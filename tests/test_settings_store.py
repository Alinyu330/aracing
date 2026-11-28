"""用户设置分层、持久化与备份测试。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from aracing import settings_store
from aracing.config import Config, deep_merge, prune_to_schema, read_effective_raw


def _default_config() -> Path:
    return Path(__file__).resolve().parents[1] / "config.default.yaml"


class ConfigLayerTests(unittest.TestCase):
    def test_prune_drops_unknown_and_keeps_known(self) -> None:
        schema = {"a": 1, "section": {"x": 1, "y": 2}}
        user = {"a": 9, "section": {"x": 8, "z": 7}, "future": 1}
        pruned = prune_to_schema(user, schema)
        self.assertEqual(pruned, {"a": 9, "section": {"x": 8}})

    def test_deep_merge_keeps_defaults(self) -> None:
        merged = deep_merge({"a": {"x": 1, "y": 2}}, {"a": {"y": 5}})
        self.assertEqual(merged, {"a": {"x": 1, "y": 5}})

    def test_read_effective_ignores_newer_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "default.yaml"
            user = Path(tmp) / "user.yaml"
            base.write_text(
                "control:\n  max_speed_kmh: 180\n  min_speed_kmh: 45\n"
                "route:\n  enabled: true\n  blend: 0.85\n",
                encoding="utf-8",
            )
            user.write_text(
                "control:\n  max_speed_kmh: 120\n"
                "route:\n  blend: 0.5\n"
                "future_section:\n  value: 1\n",
                encoding="utf-8",
            )
            raw = read_effective_raw(base, user)
            self.assertEqual(raw["control"]["max_speed_kmh"], 120)
            self.assertEqual(raw["control"]["min_speed_kmh"], 45)
            self.assertEqual(raw["route"]["blend"], 0.5)
            self.assertNotIn("future_section", raw)


class SettingsStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.app_dir = root / "app"
        self.user_dir = root / "user"
        self.app_dir.mkdir()
        self.default_path = self.app_dir / "config.default.yaml"
        self.default_path.write_bytes(_default_config().read_bytes())
        (self.app_dir / "config.yaml").write_bytes(_default_config().read_bytes())
        self.patches = patch.multiple(
            settings_store,
            USER_DIR=self.user_dir,
            USER_CONFIG=self.user_dir / "config.yaml",
            BACKUP_DIR=self.user_dir / "backups",
            VERSIONS_DIR=self.user_dir / "versions",
            DOWNLOADS_DIR=self.user_dir / "downloads",
            GUI_SETTINGS=self.user_dir / "gui_settings.json",
        )
        self.patches.start()

    def tearDown(self) -> None:
        self.patches.stop()
        self.tmp.cleanup()

    def test_migrates_and_loads_effective(self) -> None:
        cfg, default_path, user_path = settings_store.load_effective_config(self.app_dir)
        self.assertTrue(user_path.exists())
        self.assertEqual(default_path.name, "config.default.yaml")
        self.assertEqual(cfg.control.max_speed_kmh, 180.0)
        self.assertTrue(cfg.route.enabled)

        data = yaml.safe_load(user_path.read_text(encoding="utf-8"))
        data["control"]["max_speed_kmh"] = 123
        data["route"]["blend"] = 0.4
        user_path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

        cfg2, _, _ = settings_store.load_effective_config(self.app_dir)
        self.assertEqual(cfg2.control.max_speed_kmh, 123.0)
        self.assertAlmostEqual(cfg2.route.blend, 0.4)

    def test_upgrades_legacy_route_defaults(self) -> None:
        data = yaml.safe_load(_default_config().read_text(encoding="utf-8"))
        data["route"].update(settings_store._LEGACY_ROUTE_DEFAULTS)
        user_path = settings_store.USER_CONFIG
        user_path.parent.mkdir(parents=True, exist_ok=True)
        user_path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

        cfg, _, _ = settings_store.load_effective_config(self.app_dir)
        self.assertEqual(cfg.route.blue_s_min, 100)
        self.assertEqual(cfg.route.blue_v_min, 120)
        self.assertAlmostEqual(cfg.route.min_confidence, 0.15)
        self.assertEqual(cfg.route.ground_crop, (0.02, 0.0, 0.98, 0.70))
        saved = yaml.safe_load(user_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["route"]["blue_s_min"], 100)
        self.assertEqual(saved["route"]["ground_crop"][3], 0.70)

    def test_keeps_custom_route_values(self) -> None:
        data = yaml.safe_load(_default_config().read_text(encoding="utf-8"))
        data["route"].update(settings_store._LEGACY_ROUTE_DEFAULTS)
        data["route"]["blue_s_min"] = 150
        user_path = settings_store.USER_CONFIG
        user_path.parent.mkdir(parents=True, exist_ok=True)
        user_path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

        cfg, _, _ = settings_store.load_effective_config(self.app_dir)
        self.assertEqual(cfg.route.blue_s_min, 150)
        self.assertEqual(cfg.route.min_pixels, 120)

    def test_save_creates_backup_and_mirror(self) -> None:
        raw = settings_store.read_effective(self.app_dir)
        raw["control"]["max_speed_kmh"] = 150
        path = settings_store.save_user_config(raw, self.app_dir)
        self.assertTrue(path.exists())
        backups = settings_store.list_backups()
        self.assertTrue(backups)
        mirror = yaml.safe_load((self.app_dir / "config.yaml").read_text(encoding="utf-8"))
        self.assertEqual(mirror["control"]["max_speed_kmh"], 150)
        cfg = Config.load(path)
        self.assertEqual(cfg.control.max_speed_kmh, 150.0)

    def test_restore_defaults(self) -> None:
        raw = settings_store.read_effective(self.app_dir)
        raw["control"]["max_speed_kmh"] = 99
        settings_store.save_user_config(raw, self.app_dir)
        path = settings_store.restore_defaults(self.app_dir)
        cfg = Config.load_effective(self.default_path, path)
        self.assertEqual(cfg.control.max_speed_kmh, 180.0)


if __name__ == "__main__":
    unittest.main()
