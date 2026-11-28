"""伴侣状态服务测试。"""

from __future__ import annotations

import json
import unittest
import urllib.error
import urllib.request

from aracing.status_server import ControlQueue, StatusServer, StatusState


class StatusServerTests(unittest.TestCase):
    def test_status_and_health(self) -> None:
        state = StatusState("0.2.0")
        state.update(fps=59.2, speed_kmh=123.0, map_available=True)
        server = StatusServer("127.0.0.1", 0, state.snapshot)
        server.start()
        base = f"http://127.0.0.1:{server.port}"
        try:
            with urllib.request.urlopen(base + "/status", timeout=2) as response:
                payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(payload["app"], "ARacing")
            self.assertEqual(payload["version"], "0.2.0")
            self.assertAlmostEqual(payload["fps"], 59.2)
            self.assertTrue(payload["map_available"])

            with urllib.request.urlopen(base + "/health", timeout=2) as response:
                self.assertEqual(json.loads(response.read().decode("utf-8")), {"ok": True})

            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(base + "/missing", timeout=2)
        finally:
            server.stop()

    def test_control_endpoint(self) -> None:
        state = StatusState("0.3.0")
        controls = ControlQueue()
        server = StatusServer("127.0.0.1", 0, state.snapshot, control=controls.push)
        server.start()
        base = f"http://127.0.0.1:{server.port}"
        try:
            request = urllib.request.Request(base + "/control?action=pause", data=b"", method="POST")
            with urllib.request.urlopen(request, timeout=2) as response:
                self.assertEqual(response.status, 200)
            self.assertEqual(controls.drain(), ["pause"])

            request = urllib.request.Request(base + "/control?action=resume", data=b"", method="POST")
            with urllib.request.urlopen(request, timeout=2) as response:
                self.assertEqual(response.status, 200)
            self.assertEqual(controls.drain(), ["resume"])

            request = urllib.request.Request(base + "/control?action=recalibrate", data=b"", method="POST")
            with urllib.request.urlopen(request, timeout=2) as response:
                self.assertEqual(response.status, 200)
            self.assertEqual(controls.drain(), ["recalibrate"])

            request = urllib.request.Request(base + "/control?action=nope", data=b"", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as context:
                urllib.request.urlopen(request, timeout=2)
            self.assertEqual(context.exception.code, 400)
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
