"""键盘输入：SendInput + 扫描码，兼容大多数 DirectInput 游戏。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from ..config import ConfigError, InputConfig
from .base import InputBackend

_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_SCANCODE = 0x0008
_INPUT_KEYBOARD = 1

_NAMED_VK = {
    "space": 0x20,
    "enter": 0x0D,
    "shift": 0x10,
    "ctrl": 0x11,
    "alt": 0x12,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def _vk_from_name(name: str) -> int:
    name = name.strip().lower()
    if name in _NAMED_VK:
        return _NAMED_VK[name]
    if len(name) == 1 and name.isalnum():
        return ord(name.upper())
    if name.startswith("f") and name[1:].isdigit():
        index = int(name[1:])
        if 1 <= index <= 24:
            return 0x70 + index - 1
    raise ConfigError(f"不支持的按键名: {name}")


class KeyboardInput(InputBackend):
    def __init__(self, cfg: InputConfig) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
        self._user32.SendInput.restype = wintypes.UINT
        self._user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
        self._user32.MapVirtualKeyW.restype = wintypes.UINT

        self._threshold = cfg.keyboard_threshold
        self._vk = {role: _vk_from_name(name) for role, name in cfg.keys.items()}
        self._pressed: set[int] = set()

    @property
    def name(self) -> str:
        return "keyboard"

    def _send(self, vk: int, up: bool) -> None:
        scan = self._user32.MapVirtualKeyW(vk, 0)
        if scan == 0:
            scan = vk
        flags = _KEYEVENTF_SCANCODE
        if up:
            flags |= _KEYEVENTF_KEYUP
        inp = _INPUT(type=_INPUT_KEYBOARD)
        inp.ki = _KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
        if self._user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT)) != 1:
            raise OSError(f"SendInput 失败，错误码 {ctypes.get_last_error()}")

    def _set_pressed(self, desired: set[int]) -> None:
        for vk in self._pressed - desired:
            self._send(vk, up=True)
        for vk in desired - self._pressed:
            self._send(vk, up=False)
        self._pressed = desired

    def apply(self, steer: float, throttle: float, brake: float) -> None:
        desired: set[int] = set()
        if throttle >= self._threshold:
            desired.add(self._vk["throttle"])
        if brake >= self._threshold:
            desired.add(self._vk["brake"])
        if steer >= self._threshold:
            desired.add(self._vk["right"])
        elif steer <= -self._threshold:
            desired.add(self._vk["left"])
        self._set_pressed(desired)

    def neutral(self) -> None:
        self._set_pressed(set())

    def close(self) -> None:
        self.neutral()
