"""实验性游戏内存读取。

不依赖固定偏移：先用 Data Out 遥测速度作为参考，在游戏进程的私有可读内存中
动态搜索匹配的 float，多帧收敛后锁定速度字段，再持续读取并与遥测融合。

限制：
- 仅 Windows；需要与游戏相同的权限（通常无需管理员，反作弊可能拒绝）。
- 只自动定位速度字段；位置/朝向等仍来自 Data Out。
- 在线模式使用可能触发反作弊，风险由使用者承担。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import dataclasses
import struct
import threading
import time
from dataclasses import dataclass

from .config import MemoryConfig

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
TH32CS_SNAPPROCESS = 0x00000002
MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
PAGE_GUARD = 0x100
PAGE_NOACCESS = 0x01
READABLE_PROTECT = 0x02 | 0x04 | 0x20 | 0x40 | 0x80


@dataclass(slots=True)
class MemoryState:
    process: str = ""
    valid: bool = False
    speed_mps: float = 0.0
    candidates: int = 0
    scanned_mb: float = 0.0
    message: str = "未启用"
    updated_at: float = 0.0


class _MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wt.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wt.DWORD),
        ("Protect", wt.DWORD),
        ("Type", wt.DWORD),
    ]


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class GameMemoryReader:
    def __init__(self, cfg: MemoryConfig) -> None:
        self.cfg = cfg
        self._lock = threading.Lock()
        self._state = MemoryState(message="等待游戏进程")
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._reference: tuple[float, float] | None = None
        self._handle: int | None = None
        self._pid = 0
        self._process_name = ""
        self._candidates: list[int] = []
        self._locked = False
        self._scanned_mb = 0.0

    # ---------- 生命周期 ----------

    def start(self) -> None:
        if self._thread is not None:
            return
        if not hasattr(ctypes, "windll"):
            self._set(message="当前系统不支持内存读取", valid=False)
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="game-memory")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        self._close()

    def update_reference(self, speed_mps: float) -> None:
        with self._lock:
            self._reference = (float(speed_mps), time.monotonic())

    def get(self) -> MemoryState:
        with self._lock:
            return dataclasses.replace(self._state)

    # ---------- 内部 ----------

    def _set(self, **values) -> None:
        with self._lock:
            for key, value in values.items():
                setattr(self._state, key, value)
            self._state.updated_at = time.monotonic()

    def _reference_value(self, max_age: float = 0.8) -> float | None:
        with self._lock:
            reference = self._reference
        if reference is None:
            return None
        value, timestamp = reference
        if time.monotonic() - timestamp > max_age:
            return None
        return value

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                if self._handle is None:
                    self._attach()
                if self._handle is None:
                    self._stop.wait(1.5)
                    continue
                if self._locked:
                    self._read_locked()
                elif self._candidates:
                    self._verify_candidates()
                else:
                    self._scan()
            except Exception as exc:  # pragma: no cover - 依赖游戏进程
                self._set(message=f"内存读取异常：{exc}", valid=False)
                self._close()
                self._stop.wait(2.0)
            self._stop.wait(max(self.cfg.read_interval_s, 0.05))

    # ---------- 进程 ----------

    def _attach(self) -> None:
        kernel32 = ctypes.windll.kernel32
        snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snapshot == -1:
            self._set(message="无法枚举进程", valid=False)
            return
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        names = {name.lower() for name in self.cfg.process_names}
        pid = 0
        name = ""
        try:
            if kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
                while True:
                    if entry.szExeFile.lower() in names:
                        pid = int(entry.th32ProcessID)
                        name = str(entry.szExeFile)
                        break
                    if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                        break
        finally:
            kernel32.CloseHandle(snapshot)
        if not pid:
            self._set(message="未找到游戏进程，等待启动", valid=False)
            return
        handle = kernel32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
        if not handle:
            self._set(message=f"无法打开 {name}（权限或被反作弊拒绝）", valid=False)
            return
        self._handle = int(handle)
        self._pid = pid
        self._process_name = name
        self._set(process=name, message="已连接，等待遥测速度作为扫描参考", valid=False,
                  candidates=0, scanned_mb=0.0)
        self._candidates = []
        self._locked = False
        self._scanned_mb = 0.0

    def _close(self) -> None:
        if self._handle:
            try:
                ctypes.windll.kernel32.CloseHandle(self._handle)
            except Exception:
                pass
        self._handle = None
        self._pid = 0
        self._process_name = ""
        self._candidates = []
        self._locked = False

    # ---------- 内存 ----------

    def _read_memory(self, address: int, size: int) -> bytes | None:
        if not self._handle or size <= 0:
            return None
        buffer = ctypes.create_string_buffer(size)
        read = ctypes.c_size_t(0)
        ok = ctypes.windll.kernel32.ReadProcessMemory(
            self._handle, ctypes.c_void_p(address), buffer, size, ctypes.byref(read)
        )
        if not ok or read.value == 0:
            return None
        return buffer.raw[: read.value]

    def _read_float(self, address: int) -> float | None:
        data = self._read_memory(address, 4)
        if not data or len(data) < 4:
            return None
        return struct.unpack("<f", data[:4])[0]

    def _scan(self) -> None:
        reference = self._reference_value()
        if reference is None:
            self._set(message="等待遥测速度作为扫描参考", valid=False)
            self._stop.wait(0.5)
            return
        if not self.cfg.scan_enabled:
            self._set(message="扫描已关闭且没有候选地址", valid=False)
            self._stop.wait(1.0)
            return
        self._set(message="正在扫描游戏内存 ...", valid=False, scanned_mb=0.0)
        target = reference
        tolerance = self.cfg.speed_tolerance
        chunk = max(1, self.cfg.scan_chunk_mb) * 1024 * 1024
        limit = self.cfg.max_candidates * 256
        found: list[int] = []
        address = 0
        scanned = 0
        kernel32 = ctypes.windll.kernel32
        mbi = _MEMORY_BASIC_INFORMATION()
        while not self._stop.is_set() and len(found) < limit:
            if kernel32.VirtualQueryEx(
                self._handle, ctypes.c_void_p(address), ctypes.byref(mbi), ctypes.sizeof(mbi)
            ) == 0:
                break
            base = int(mbi.BaseAddress or 0)
            size = int(mbi.RegionSize)
            protect = int(mbi.Protect)
            if (
                int(mbi.State) == MEM_COMMIT
                and int(mbi.Type) == MEM_PRIVATE
                and protect & READABLE_PROTECT
                and not protect & PAGE_GUARD
                and not protect & PAGE_NOACCESS
                and size > 0
            ):
                offset = 0
                while offset < size and not self._stop.is_set() and len(found) < limit:
                    length = min(chunk, size - offset)
                    data = self._read_memory(base + offset, length)
                    if data:
                        scanned += len(data)
                        found.extend(
                            self._find_floats(data, base + offset, target, tolerance, limit - len(found))
                        )
                    offset += length
                if scanned % (256 * 1024 * 1024) < chunk:
                    self._set(scanned_mb=round(scanned / 1048576, 1), valid=False)
            address = base + size if size > 0 else address + 0x1000
        self._scanned_mb = round(scanned / 1048576, 1)
        if found:
            self._candidates = found
            self._set(
                candidates=len(found),
                scanned_mb=self._scanned_mb,
                message=f"找到 {len(found)} 个候选，等待多帧校验",
                valid=False,
            )
        else:
            self._set(
                candidates=0,
                scanned_mb=self._scanned_mb,
                message="本轮未找到匹配，继续扫描",
                valid=False,
            )

    @staticmethod
    def _find_floats(
        data: bytes, base_address: int, target: float, tolerance: float, limit: int
    ) -> list[int]:
        if limit <= 0:
            return []
        addresses: list[int] = []
        alignment = base_address % 4
        start = (4 - alignment) % 4
        for offset in range(start, len(data) - 3, 4):
            (value,) = struct.unpack_from("<f", data, offset)
            if abs(value - target) <= tolerance:
                addresses.append(base_address + offset)
                if len(addresses) >= limit:
                    break
        return addresses

    def _verify_candidates(self) -> None:
        reference = self._reference_value()
        if reference is None:
            self._set(message="等待遥测速度校验候选", valid=False)
            return
        tolerance = self.cfg.speed_tolerance * 2.0
        kept = []
        for address in self._candidates:
            value = self._read_float(address)
            if value is None:
                continue
            if abs(value - reference) <= tolerance:
                kept.append(address)
        if not kept:
            self._candidates = []
            self._set(candidates=0, message="候选全部失效，重新扫描", valid=False)
            return
        self._candidates = kept
        if len(kept) <= self.cfg.max_candidates:
            self._locked = True
            self._set(candidates=len(kept), message="已锁定速度地址", valid=True)
        else:
            self._set(candidates=len(kept), message=f"候选收敛中（{len(kept)}）", valid=False)

    def _read_locked(self) -> None:
        values = []
        for address in self._candidates:
            value = self._read_float(address)
            if value is not None and abs(value) < 200:
                values.append(value)
        if not values:
            self._locked = False
            self._candidates = []
            self._set(candidates=0, valid=False, message="速度地址失效，重新扫描")
            self._close()
            return
        values.sort()
        speed = values[len(values) // 2]
        self._set(
            valid=True,
            speed_mps=speed,
            candidates=len(self._candidates),
            message="内存读取正常",
        )
