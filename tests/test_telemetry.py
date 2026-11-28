"""遥测解析测试。"""

from __future__ import annotations

import struct
import time
import unittest

from aracing.telemetry import ForzaListener, parse_forza_packet


def _dash_packet(speed_mps: float = 27.78) -> bytes:
    buf = bytearray(311)
    struct.pack_into("<i", buf, 0, 1)
    struct.pack_into("<I", buf, 4, 123456)
    struct.pack_into("<f", buf, 16, 5000.0)
    struct.pack_into("<fff", buf, 32, 1.0, 2.0, 3.0)
    struct.pack_into("<fff", buf, 56, 0.1, 0.2, 0.3)
    struct.pack_into("<fff", buf, 232, 10.0, 20.0, 30.0)
    struct.pack_into("<f", buf, 244, speed_mps)
    struct.pack_into("<H", buf, 300, 3)
    struct.pack_into("<B", buf, 302, 2)
    struct.pack_into("<B", buf, 303, 200)
    struct.pack_into("<B", buf, 304, 50)
    struct.pack_into("<B", buf, 307, 4)
    struct.pack_into("<b", buf, 308, -64)
    return bytes(buf)


def _fh_packet(speed_mps: float = 27.78) -> bytes:
    """FH4/FH5/FH6 的 324 字节包。"""
    buf = bytearray(324)
    struct.pack_into("<i", buf, 0, 1)
    struct.pack_into("<I", buf, 4, 123456)
    struct.pack_into("<f", buf, 16, 5000.0)
    struct.pack_into("<fff", buf, 32, 1.0, 2.0, 3.0)
    struct.pack_into("<fff", buf, 56, 0.1, 0.2, 0.3)
    struct.pack_into("<i", buf, 232, 7)  # CarCategory
    struct.pack_into("<fff", buf, 244, 10.0, 20.0, 30.0)
    struct.pack_into("<f", buf, 256, speed_mps)
    struct.pack_into("<H", buf, 312, 5)
    struct.pack_into("<B", buf, 314, 3)
    struct.pack_into("<B", buf, 315, 180)
    struct.pack_into("<B", buf, 316, 60)
    struct.pack_into("<B", buf, 319, 5)
    struct.pack_into("<b", buf, 320, 32)
    return bytes(buf)


class TelemetryTests(unittest.TestCase):
    def test_derived_dynamics(self) -> None:
        previous = parse_forza_packet(_fh_packet(20.0))
        current = parse_forza_packet(_fh_packet(24.0))
        assert previous is not None and current is not None
        previous.received_at = 100.0
        current.received_at = 100.1
        current.yaw = previous.yaw + 0.05
        ForzaListener._derive(current, previous)
        self.assertAlmostEqual(current.accel_mps2, 40.0, places=1)
        self.assertAlmostEqual(current.yaw_rate, 0.5, places=2)
        self.assertGreater(current.lateral_g, 0.0)
        self.assertNotEqual(current.slip_angle_deg, 0.0)

    def test_dash_packet(self) -> None:
        packet = parse_forza_packet(_dash_packet())
        self.assertIsNotNone(packet)
        assert packet is not None
        self.assertTrue(packet.is_race_on)
        self.assertAlmostEqual(packet.speed_kmh, 100.0, places=1)
        self.assertAlmostEqual(packet.position_x, 10.0)
        self.assertAlmostEqual(packet.position_z, 30.0)
        self.assertEqual(packet.lap_number, 3)
        self.assertEqual(packet.race_position, 2)
        self.assertAlmostEqual(packet.throttle, 200 / 255)
        self.assertAlmostEqual(packet.brake, 50 / 255)
        self.assertEqual(packet.gear, 4)
        self.assertAlmostEqual(packet.steer, -64 / 127)
        self.assertEqual(packet.raw_length, 311)
        self.assertEqual(packet.layout, "legacy")

    def test_sled_uses_velocity_norm(self) -> None:
        buf = bytearray(232)
        struct.pack_into("<i", buf, 0, 1)
        struct.pack_into("<fff", buf, 32, 6.0, 8.0, 0.0)
        packet = parse_forza_packet(bytes(buf))
        self.assertIsNotNone(packet)
        assert packet is not None
        self.assertAlmostEqual(packet.speed_mps, 10.0)
        self.assertAlmostEqual(packet.speed_kmh, 36.0)
        self.assertEqual(packet.position_x, 0.0)
        self.assertEqual(packet.raw_length, 232)

    def test_fh_packet_layout(self) -> None:
        packet = parse_forza_packet(_fh_packet())
        self.assertIsNotNone(packet)
        assert packet is not None
        self.assertEqual(packet.layout, "fh")
        self.assertAlmostEqual(packet.speed_kmh, 100.0, places=1)
        self.assertAlmostEqual(packet.position_x, 10.0)
        self.assertAlmostEqual(packet.position_y, 20.0)
        self.assertAlmostEqual(packet.position_z, 30.0)
        self.assertEqual(packet.lap_number, 5)
        self.assertEqual(packet.race_position, 3)
        self.assertAlmostEqual(packet.throttle, 180 / 255)
        self.assertAlmostEqual(packet.brake, 60 / 255)
        self.assertEqual(packet.gear, 5)
        self.assertAlmostEqual(packet.steer, 32 / 127)

    def test_invalid_packets(self) -> None:
        self.assertIsNone(parse_forza_packet(b"\x00" * 100))

        nan_packet = bytearray(_dash_packet())
        struct.pack_into("<f", nan_packet, 244, float("nan"))
        self.assertIsNone(parse_forza_packet(bytes(nan_packet)))

        too_fast = bytearray(_dash_packet())
        struct.pack_into("<f", too_fast, 244, 300.0)
        self.assertIsNone(parse_forza_packet(bytes(too_fast)))

    def test_race_off_flag(self) -> None:
        buf = bytearray(_dash_packet())
        struct.pack_into("<i", buf, 0, 0)
        packet = parse_forza_packet(bytes(buf))
        self.assertIsNotNone(packet)
        assert packet is not None
        self.assertFalse(packet.is_race_on)

    def test_udp_listener_receives_packet(self) -> None:
        import socket

        port = 55991
        listener = ForzaListener(port=port, timeout_s=1.0)
        listener.start()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.sendto(_fh_packet(), ("127.0.0.1", port))
            deadline = time.monotonic() + 2.0
            packet = None
            while packet is None and time.monotonic() < deadline:
                time.sleep(0.02)
                packet = listener.get()
            self.assertIsNotNone(packet)
            assert packet is not None
            self.assertEqual(packet.layout, "fh")
            self.assertAlmostEqual(packet.speed_kmh, 100.0, places=1)
        finally:
            sock.close()
            listener.stop()


if __name__ == "__main__":
    unittest.main()
