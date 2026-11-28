"""CLI 与入口导入冒烟测试。"""

from __future__ import annotations

import unittest

from aracing.cli import build_parser
from aracing.app import RacingApp  # noqa: F401  # 确保主循环模块可导入


class CliTests(unittest.TestCase):
    def test_parser_builds(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["track", "info", "--map", "x.json"])
        self.assertEqual(args.track_command, "info")
        args = parser.parse_args(["run", "--dry-run"])
        self.assertTrue(args.dry_run)
        args = parser.parse_args(["gui"])
        self.assertEqual(args.command, "gui")
        args = parser.parse_args(["update", "--open"])
        self.assertTrue(args.open)
        args = parser.parse_args(["history", "install", "0.3.0", "--launch"])
        self.assertEqual(args.command, "history")
        self.assertEqual(args.history_command, "install")
        self.assertEqual(args.version, "0.3.0")
        self.assertTrue(args.launch)
        args = parser.parse_args(["history", "download", "--all"])
        self.assertTrue(args.all)


if __name__ == "__main__":
    unittest.main()
