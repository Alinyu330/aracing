"""历史版本清单、下载校验与兼容配置测试。"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import yaml

from aracing import history as history_mod


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class HistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.app_dir = root / "app"
        self.versions_dir = root / "versions"
        self.downloads_dir = root / "downloads"
        (self.app_dir / "history" / "configs").mkdir(parents=True)
        (self.app_dir / "history" / "configs" / "v0.3.0.yaml").write_text(
            "input:\n  backend: gamepad\n  gamepad_type: xbox360\n"
            "control:\n  max_speed_kmh: 180\n  min_speed_kmh: 45\n",
            encoding="utf-8",
        )
        archive = root / "ARacing-0.3.0-win64-portable.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("ARacing.exe", b"stub")
            zf.writestr("config.yaml", "input:\n  backend: gamepad\n")
            zf.writestr("_internal/app.txt", "ok")
        manifest = {
            "schema": 1,
            "versions": [
                {
                    "version": "0.3.0",
                    "published_at": "2026-11-28",
                    "release_url": "https://example.invalid/v0.3.0",
                    "summary": "test version",
                    "notes": ["note"],
                    "launch_args": ["gui"],
                    "config": "configs/v0.3.0.yaml",
                    "assets": {
                        "portable": {
                            "name": archive.name,
                            "url": archive.as_uri(),
                            "sha256": _sha256(archive),
                            "size": archive.stat().st_size,
                        }
                    },
                },
                {
                    "version": "0.2.0",
                    "published_at": "2026-11-28",
                    "assets": {},
                },
            ],
        }
        (self.app_dir / "history" / "versions.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        self.archive = archive
        self.patches = patch.multiple(
            history_mod,
            VERSIONS_DIR=self.versions_dir,
            DOWNLOADS_DIR=self.downloads_dir,
        )
        self.patches.start()

    def tearDown(self) -> None:
        self.patches.stop()
        self.tmp.cleanup()

    def test_load_versions_sorted_desc(self) -> None:
        versions = history_mod.load_versions(self.app_dir)
        self.assertEqual([v.version for v in versions], ["0.3.0", "0.2.0"])
        self.assertEqual(versions[0].launch_args, ("gui",))
        self.assertEqual(versions[0].portable.name, self.archive.name)

    def test_install_with_compatible_config(self) -> None:
        version = history_mod.load_versions(self.app_dir)[0]
        current = {
            "input": {"backend": "keyboard", "gamepad_type": "dualshock4", "keys": {}},
            "control": {"max_speed_kmh": 111, "min_speed_kmh": 50},
            "route": {"enabled": False, "blend": 0.2},
            "future": {"x": 1},
        }
        exe = history_mod.install_version(version, self.app_dir, current_raw=current)
        self.assertTrue(exe.exists())
        config = yaml.safe_load((exe.parent / "config.yaml").read_text(encoding="utf-8"))
        self.assertEqual(config["input"]["backend"], "keyboard")
        self.assertEqual(config["input"]["gamepad_type"], "dualshock4")
        self.assertEqual(config["control"]["max_speed_kmh"], 111)
        self.assertNotIn("route", config)
        self.assertNotIn("future", config)
        self.assertTrue((self.downloads_dir / self.archive.name).exists())
        again = history_mod.install_version(version, self.app_dir, current_raw=current)
        self.assertEqual(again, exe)
        exe2 = history_mod.install_version(
            version, self.app_dir, overwrite=True, current_raw=current
        )
        self.assertTrue(exe2.exists())

    def test_sha_mismatch_rejected(self) -> None:
        version = history_mod.load_versions(self.app_dir)[0]
        version.assets["portable"].sha256 = "0" * 64
        with self.assertRaises(history_mod.HistoryError):
            history_mod.install_version(version, self.app_dir, overwrite=True, current_raw={})
        self.assertFalse(history_mod.installed_exe("0.3.0"))

    def test_remove_version(self) -> None:
        version = history_mod.load_versions(self.app_dir)[0]
        history_mod.install_version(version, self.app_dir, current_raw={})
        self.assertTrue(history_mod.remove_version("0.3.0"))
        self.assertFalse(history_mod.remove_version("0.3.0"))


class HistoryManifestTests(unittest.TestCase):
    def test_repository_manifest_and_configs(self) -> None:
        root = Path(__file__).resolve().parents[1]
        versions = history_mod.load_versions(root)
        self.assertGreaterEqual(len(versions), 3)
        for version in versions:
            portable = version.portable
            self.assertIsNotNone(portable, version.version)
            assert portable is not None
            self.assertTrue(portable.url.startswith("https://"))
            self.assertEqual(len(portable.sha256), 64)
            self.assertGreater(portable.size, 0)
            schema_path = root / "history" / version.config
            self.assertTrue(schema_path.exists(), schema_path)
            schema = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
            current = {
                "input": {"backend": "keyboard", "gamepad_type": "dualshock4"},
                "control": {"max_speed_kmh": 111, "min_speed_kmh": 40},
                "route": {"enabled": False, "blend": 0.2},
            }
            merged = history_mod.deep_merge(
                schema, history_mod.prune_to_schema(current, schema)
            )
            self.assertEqual(merged["input"]["backend"], "keyboard")
            self.assertEqual(merged["control"]["max_speed_kmh"], 111)
            if "route" not in schema:
                self.assertNotIn("route", merged)


if __name__ == "__main__":
    unittest.main()
