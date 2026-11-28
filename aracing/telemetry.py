"""Forza 系列 UDP Data Out 遥测接收与解析。

支持：
- 232 字节 Sled（无位置/标量速度）
- 311 字节旧 Dash 布局（Position 232 / Speed 244）
- 323~324 字节 FH4/FH5/FH6 布局（Position 244 / Speed 256）
FH5/FH6 在 Position 前增加了 CarCategory/CarGroup、Smashable 等字段。
"""

from __future__ import annotations

import math
import socket
import struct
import threading
import time
from dataclasses import dataclass, field


@dataclass(slots=True)
class ForzaTelemetry:
    is_race_on: bool = True
    timestamp_ms: int = 0
    speed_mps: float = 0.0
    position_x: float = 0.0
    position_y: float = 0.0
    position_z: float = 0.0
    velocity_x: float = 0.0
    velocity_y: float = 0.0
    velocity_z: float = 0.0
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    engine_rpm: float = 0.0
    lap_number: int = 0
    race_position: int = 0
    gear: int = 0
    throttle: float = 0.0
    brake: float = 0.0
    steer: float = 0.0
    # 由相邻两包推导的动态量
    accel_mps2: float = 0.0
    yaw_rate: float = 0.0
    lateral_g: float = 0.0
    slip_angle_deg: float = 0.0
    raw_length: int = 0
    layout: str = "sled"
    received_at: float = field(default=0.0, repr=False)

    @property
    def speed_kmh(self) -> float:
        return self.speed_mps * 3.6


def _unpack(data: bytes, fmt: str, offset: int):
    return struct.unpack_from(fmt, data, offset)


def parse_forza_packet(data: bytes) -> ForzaTelemetry | None:
    """解析一包遥测；无法识别时返回 None。"""
    size = len(data)
    if size < 232:
        return None

    try:
        (is_race_on,) = _unpack(data, "<i", 0)
        (timestamp_ms,) = _unpack(data, "<I", 4)
        (rpm,) = _unpack(data, "<f", 16)
        vel_x, vel_y, vel_z = _unpack(data, "<fff", 32)
        yaw, pitch, roll = _unpack(data, "<fff", 56)
    except struct.error:
        return None

    speed_mps = math.sqrt(vel_x * vel_x + vel_y * vel_y + vel_z * vel_z)
    telemetry = ForzaTelemetry(
        is_race_on=is_race_on != 0,
        timestamp_ms=timestamp_ms,
        speed_mps=speed_mps,
        position_x=0.0,
        position_y=0.0,
        position_z=0.0,
        velocity_x=vel_x,
        velocity_y=vel_y,
        velocity_z=vel_z,
        yaw=yaw,
        pitch=pitch,
        roll=roll,
        engine_rpm=rpm,
        raw_length=size,
    )

    # Dash 布局：FH4/FH5/FH6 的 324 字节包与 311 字节旧包字段偏移不同
    if size >= 323:
        position_offset, speed_offset, lap_offset = 244, 256, 312
        telemetry.layout = "fh"
    elif size >= 311:
        position_offset, speed_offset, lap_offset = 232, 244, 300
        telemetry.layout = "legacy"
    else:
        position_offset = speed_offset = lap_offset = None

    if position_offset is not None:
        try:
            px, py, pz = _unpack(data, "<fff", position_offset)
            (speed_mps,) = _unpack(data, "<f", speed_offset)
            (lap_number,) = _unpack(data, "<H", lap_offset)
            (race_position,) = _unpack(data, "<B", lap_offset + 2)
            (throttle,) = _unpack(data, "<B", lap_offset + 3)
            (brake,) = _unpack(data, "<B", lap_offset + 4)
            (gear,) = _unpack(data, "<B", lap_offset + 7)
            (steer,) = _unpack(data, "<b", lap_offset + 8)
        except struct.error:
            return None
        telemetry.position_x = px
        telemetry.position_y = py
        telemetry.position_z = pz
        telemetry.speed_mps = speed_mps
        telemetry.lap_number = lap_number
        telemetry.race_position = race_position
        telemetry.throttle = throttle / 255.0
        telemetry.brake = brake / 255.0
        telemetry.gear = gear
        telemetry.steer = steer / 127.0

    if not all(
        math.isfinite(v)
        for v in (
            telemetry.speed_mps,
            telemetry.position_x,
            telemetry.position_y,
            telemetry.position_z,
            telemetry.yaw,
        )
    ):
        return None
    if telemetry.speed_mps < 0 or telemetry.speed_mps > 200:
        return None
    telemetry.received_at = time.monotonic()
    return telemetry


class ForzaListener:
    """后台线程监听 UDP Data Out。"""

    def __init__(self, port: int = 5300, timeout_s: float = 1.0) -> None:
        self.port = port
        self.timeout_s = timeout_s
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._latest: ForzaTelemetry | None = None
        self._packets = 0
        self._lengths: dict[int, int] = {}
        self._last_error: str | None = None

    def start(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", self.port))
        except OSError as exc:
            sock.close()
            raise RuntimeError(f"无法监听 UDP {self.port} 端口（可能被占用）: {exc}") from exc
        sock.settimeout(0.2)
        self._sock = sock
        self._thread = threading.Thread(target=self._loop, name="forza-telemetry", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                data, _ = self._sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError as exc:
                self._last_error = str(exc)
                break
            packet = parse_forza_packet(data)
            if packet is None:
                continue
            with self._lock:
                previous = self._latest
            if previous is not None:
                self._derive(packet, previous)
            with self._lock:
                self._latest = packet
                self._packets += 1
                self._lengths[len(data)] = self._lengths.get(len(data), 0) + 1

    @staticmethod
    def _derive(packet: ForzaTelemetry, previous: ForzaTelemetry) -> None:
        """由上一包推导加速度、yaw rate、横向 G 与侧滑角。"""
        dt = packet.received_at - previous.received_at
        if not 0.001 < dt < 0.5:
            return
        packet.accel_mps2 = (packet.speed_mps - previous.speed_mps) / dt
        dyaw = math.atan2(
            math.sin(packet.yaw - previous.yaw), math.cos(packet.yaw - previous.yaw)
        )
        packet.yaw_rate = dyaw / dt
        packet.lateral_g = packet.speed_mps * packet.yaw_rate / 9.81
        speed = math.hypot(packet.velocity_x, packet.velocity_z)
        if speed > 2.0:
            forward = (
                packet.velocity_x * math.sin(packet.yaw)
                + packet.velocity_z * math.cos(packet.yaw)
            )
            lateral = (
                packet.velocity_x * math.cos(packet.yaw)
                - packet.velocity_z * math.sin(packet.yaw)
            )
            packet.slip_angle_deg = math.degrees(math.atan2(lateral, abs(forward)))

    def get(self) -> ForzaTelemetry | None:
        with self._lock:
            packet = self._latest
        if packet is None:
            return None
        if time.monotonic() - packet.received_at > self.timeout_s:
            return None
        return packet

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            finally:
                self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None

    @property
    def packets_received(self) -> int:
        with self._lock:
            return self._packets

    @property
    def packet_lengths(self) -> dict[int, int]:
        with self._lock:
            return dict(self._lengths)

    @property
    def last_error(self) -> str | None:
        return self._last_error
