"""GUI 模块导入冒烟测试（不创建窗口）。"""

from __future__ import annotations

import unittest

from aracing.gui import _default_config_path, main


class GuiTests(unittest.TestCase):
    def test_default_config_path(self) -> None:
        self.assertEqual(_default_config_path().name, "config.yaml")

    def test_main_is_callable(self) -> None:
        self.assertTrue(callable(main))


if __name__ == "__main__":
    unittest.main()
