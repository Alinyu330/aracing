"""只读 HTTP 状态服务，供 Android 伴侣 App 轮询。"""

from __future__ import annotations

import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlparse


class ControlQueue:
    """本地控制指令队列：GUI 通过 HTTP 控制子进程。"""

    _ACTIONS = {"pause", "resume", "quit", "recalibrate"}

    def __init__(self) -> None:
        self._queue: queue.SimpleQueue[str] = queue.SimpleQueue()

    def push(self, action: str) -> bool:
        action = str(action).lower()
        if action not in self._ACTIONS:
            return False
        self._queue.put(action)
        return True

    def drain(self) -> list[str]:
        items: list[str] = []
        while True:
            try:
                items.append(self._queue.get_nowait())
            except queue.Empty:
                return items


class StatusState:
    """线程安全的状态快照。"""

    def __init__(self, version: str) -> None:
        self._lock = threading.Lock()
        self._data: dict = {
            "app": "ARacing",
            "version": version,
            "time": time.time(),
            "frame": 0,
            "paused": False,
            "focused": True,
            "race_on": False,
            "telemetry": False,
            "input_backend": "unknown",
            "dry_run": False,
            "speed_kmh": 0.0,
            "target_speed_kmh": 0.0,
            "steer": 0.0,
            "throttle": 0.0,
            "brake": 0.0,
            "road_valid": False,
            "road_confidence": 0.0,
            "route_valid": False,
            "route_confidence": 0.0,
            "route_offset": 0.0,
            "route_pixels": 0,
            "minimap_valid": False,
            "reference_chroma": 0.0,
            "mode": "init",
            "map_available": False,
            "map_limit_kmh": 0.0,
            "map_progress_m": 0.0,
            "track_length_m": 0.0,
            "track_closed": False,
            "track_source": "",
            "memory_valid": False,
            "memory_speed_kmh": 0.0,
            "memory_message": "未启用",
            "memory_candidates": 0,
            "accel_mps2": 0.0,
            "lateral_g": 0.0,
            "slip_angle_deg": 0.0,
        }

    def update(self, **values) -> None:
        with self._lock:
            self._data.update(values)
            self._data["time"] = time.time()

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._data)


class StatusServer:
    def __init__(
        self,
        host: str,
        port: int,
        provider: Callable[[], dict],
        control: Callable[[str], bool] | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._provider = provider
        self._control = control
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        provider = self._provider
        control = self._control

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args) -> None:  # noqa: A003
                pass

            def _send(self, code: int, body: bytes, content_type: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                if path == "/status":
                    payload = json.dumps(provider(), ensure_ascii=False).encode("utf-8")
                    self._send(200, payload, "application/json; charset=utf-8")
                elif path == "/health":
                    self._send(200, b'{"ok": true}', "application/json")
                elif path == "/":
                    page = (
                        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
                        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
                        "<title>ARacing 状态</title>"
                        "<style>body{font-family:system-ui,sans-serif;background:#111;color:#eee;"
                        "padding:24px;line-height:1.6}pre{background:#1d1d1d;padding:16px;"
                        "border-radius:8px;overflow:auto}a{color:#6cf}</style></head><body>"
                        "<h2>ARacing 状态</h2><p>JSON 接口：<a href=\"/status\">/status</a></p>"
                        "<pre id=\"s\">loading...</pre><script>"
                        "async function tick(){try{const r=await fetch('/status');"
                        "document.getElementById('s').textContent=JSON.stringify(await r.json(),null,2)}"
                        "catch(e){document.getElementById('s').textContent=String(e)}}"
                        "tick();setInterval(tick,1000);</script></body></html>"
                    ).encode("utf-8")
                    self._send(200, page, "text/html; charset=utf-8")
                else:
                    self._send(404, b'{"error":"not found"}', "application/json")

            def do_POST(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path != "/control":
                    self._send(404, b'{"error":"not found"}', "application/json")
                    return
                if control is None:
                    self._send(503, b'{"error":"control disabled"}', "application/json")
                    return
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    self._send(403, b'{"error":"control is localhost only"}', "application/json")
                    return
                action = (parse_qs(parsed.query).get("action") or [""])[0]
                if not action:
                    try:
                        length = int(self.headers.get("Content-Length") or 0)
                        body = self.rfile.read(min(length, 4096)) if length else b"{}"
                        payload = json.loads(body.decode("utf-8", errors="replace") or "{}")
                        action = str(payload.get("action", ""))
                    except Exception:
                        action = ""
                if control(action):
                    self._send(200, b'{"ok": true}', "application/json")
                else:
                    self._send(400, b'{"error":"invalid action"}', "application/json")

        self._server = ThreadingHTTPServer((self._host, self._port), Handler)
        self._server.daemon_threads = True
        self._port = int(self._server.server_address[1])
        self._thread = threading.Thread(target=self._server.serve_forever, name="status-server", daemon=True)
        self._thread.start()

    @property
    def port(self) -> int:
        return self._port

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
