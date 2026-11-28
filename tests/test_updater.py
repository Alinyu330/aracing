"""更新检查测试。"""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aracing import updater


class VersionTests(unittest.TestCase):
    def test_parse_version(self) -> None:
        self.assertEqual(updater.parse_version("v0.3.0"), (0, 3, 0))
        self.assertEqual(updater.parse_version("0.2"), (0, 2, 0))
        self.assertEqual(updater.parse_version("v1.2.3-beta"), (1, 2, 3))

    def test_is_newer(self) -> None:
        self.assertTrue(updater.is_newer("0.2.0", "v0.3.0"))
        self.assertFalse(updater.is_newer("0.3.0", "v0.3.0"))
        self.assertFalse(updater.is_newer("0.4.0", "v0.3.9"))


class ParseTests(unittest.TestCase):
    def test_static(self) -> None:
        info = updater._parse_static(
            {
                "version": "0.3.0",
                "release_url": "https://example.com/release",
                "download_url": "https://example.com/setup.exe",
            }
        )
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual(info.version, "0.3.0")
        self.assertTrue(info.mirror_url.startswith("https://gh-proxy.com/"))

    def test_api(self) -> None:
        info = updater._parse_api(
            {
                "tag_name": "v0.4.0",
                "html_url": "https://example.com/release",
                "body": "notes",
                "assets": [
                    {"name": "ARacing-0.4.0-win64-setup.exe", "browser_download_url": "https://example.com/setup.exe"},
                ],
            }
        )
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual(info.version, "0.4.0")
        self.assertEqual(info.download_url, "https://example.com/setup.exe")
        self.assertEqual(info.notes, "notes")

    def test_static_reads_checksum(self) -> None:
        info = updater._parse_static(
            {
                "version": "0.8.0",
                "release_url": "https://example.com/release",
                "download_url": "/download/setup",
                "sha256": "A" * 64,
                "size": 123,
            }
        )
        assert info is not None
        self.assertEqual(info.sha256, "a" * 64)
        self.assertEqual(info.size, 123)
        self.assertTrue(info.download_url.startswith("https://"))

    def test_api_reads_digest(self) -> None:
        info = updater._parse_api(
            {
                "tag_name": "v0.8.0",
                "html_url": "https://example.com/release",
                "assets": [
                    {
                        "name": "ARacing-0.8.0-win64-setup.exe",
                        "browser_download_url": "https://example.com/setup.exe",
                        "digest": "sha256:" + "b" * 64,
                        "size": 456,
                    }
                ],
            }
        )
        assert info is not None
        self.assertEqual(info.sha256, "b" * 64)
        self.assertEqual(info.size, 456)


class DownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.payload = b"ARacing installer payload" * 1000
        self.source = self.tmp / "source.exe"
        self.source.write_bytes(self.payload)
        self.digest = hashlib.sha256(self.payload).hexdigest()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_download_verifies_checksum(self) -> None:
        dest = self.tmp / "out" / "ARacing-setup.exe"
        seen: list[tuple[int, int]] = []
        result = updater.download_update(
            self.source.as_uri(),
            dest,
            self.digest,
            progress=lambda done, total: seen.append((done, total)),
        )
        self.assertEqual(result, dest)
        self.assertEqual(dest.read_bytes(), self.payload)
        self.assertFalse(dest.with_suffix(".exe.part").exists())
        self.assertTrue(seen)
        self.assertEqual(seen[-1][0], len(self.payload))

    def test_download_rejects_wrong_checksum(self) -> None:
        dest = self.tmp / "ARacing-setup.exe"
        with self.assertRaises(updater.UpdateError):
            updater.download_update(self.source.as_uri(), dest, "0" * 64)
        self.assertFalse(dest.exists())
        self.assertFalse(dest.with_suffix(".exe.part").exists())


class CheckTests(unittest.TestCase):
    def test_picks_highest_version(self) -> None:
        static = {
            "version": "0.3.0",
            "release_url": "https://example.com/0.3.0",
            "download_url": "https://example.com/0.3.0.exe",
        }
        api = {
            "tag_name": "v0.4.0",
            "html_url": "https://example.com/0.4.0",
            "assets": [{"name": "ARacing-0.4.0-win64-setup.exe", "browser_download_url": "https://example.com/0.4.0.exe"}],
        }

        def fake(url: str, timeout: float) -> dict:
            if "update.json" in url:
                return static
            return api

        with patch.object(updater, "_fetch_json", side_effect=fake):
            info = updater.check_for_update("0.2.0")
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual(info.version, "0.4.0")

    def test_latest_returns_none(self) -> None:
        payload = {
            "version": "0.3.0",
            "release_url": "https://example.com/0.3.0",
            "download_url": "https://example.com/0.3.0.exe",
        }
        with patch.object(updater, "_fetch_json", return_value=payload):
            self.assertIsNone(updater.check_for_update("0.3.0"))

    def test_all_sources_fail(self) -> None:
        with patch.object(updater, "_fetch_json", side_effect=OSError("offline")):
            with self.assertRaises(updater.UpdateError):
                updater.check_for_update("0.2.0")


if __name__ == "__main__":
    unittest.main()
