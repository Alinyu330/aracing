"""只读 HTTP 状态服务，供 Android 伴侣 App 轮询。"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable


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
            "speed_kmh": 0.0,
            "target_speed_kmh": 0.0,
            "steer": 0.0,
            "throttle": 0.0,
            "brake": 0.0,
            "road_valid": False,
            "road_confidence": 0.0,
            "mode": "init",
            "map_available": False,
            "map_limit_kmh": 0.0,
            "map_progress_m": 0.0,
            "track_length_m": 0.0,
            "track_closed": False,
            "track_source": "",
        }

    def update(self, **values) -> None:
        with self._lock:
            self._data.update(values)
            self._data["time"] = time.time()

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._data)


class StatusServer:
    def __init__(self, host: str, port: int, provider: Callable[[], dict]) -> None:
        self._host = host
        self._port = port
        self._provider = provider
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        provider = self._provider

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
