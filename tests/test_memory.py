"""内存读取模块的纯函数与配置测试（不访问游戏进程）。"""

from __future__ import annotations

import struct
import unittest

from aracing.config import Config, MemoryConfig
from aracing.game_memory import GameMemoryReader


class MemoryTests(unittest.TestCase):
    def test_find_floats_matches_value(self) -> None:
        data = struct.pack("<4f", 1.0, 10.0, 2.0, 30.0)
        found = GameMemoryReader._find_floats(data, 0x1000, 10.0, 0.1, 10)
        self.assertEqual(found, [0x1004])

    def test_find_floats_respects_limit(self) -> None:
        data = struct.pack("<4f", 10.0, 10.0, 10.0, 10.0)
        found = GameMemoryReader._find_floats(data, 0x2000, 10.0, 0.1, 2)
        self.assertEqual(len(found), 2)

    def test_find_floats_handles_alignment(self) -> None:
        data = b"\x00\x00\x00" + struct.pack("<f", 42.0)
        found = GameMemoryReader._find_floats(data, 0x1001, 42.0, 0.1, 5)
        self.assertEqual(found, [0x1004])

    def test_memory_config_defaults(self) -> None:
        config = MemoryConfig()
        self.assertFalse(config.enabled)
        self.assertIn("ForzaHorizon5.exe", config.process_names)
        self.assertGreater(config.scan_chunk_mb, 0)

    def test_config_parses_memory_section(self) -> None:
        config = Config.from_raw({"memory": {"enabled": True, "speed_tolerance": 0.2}})
        self.assertTrue(config.memory.enabled)
        self.assertAlmostEqual(config.memory.speed_tolerance, 0.2)


if __name__ == "__main__":
    unittest.main()
