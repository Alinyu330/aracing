"""物理输入设备枚举测试。"""

from __future__ import annotations

import unittest

from aracing.devices import list_physical_devices, read_axes, read_buttons


class DeviceTests(unittest.TestCase):
    def test_enumeration_is_safe_without_devices(self) -> None:
        devices, warning = list_physical_devices()
        self.assertIsInstance(devices, list)
        self.assertTrue(warning is None or isinstance(warning, str))

    def test_invalid_device_returns_empty(self) -> None:
        self.assertEqual(read_axes(9999), [])
        self.assertEqual(read_buttons(9999), [])


if __name__ == "__main__":
    unittest.main()
