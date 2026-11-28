"""全局热键：轮询 GetAsyncKeyState，无需管理员权限。"""

from __future__ import annotations

import ctypes

from .config import ConfigError

_VK = {
    "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73,
    "F5": 0x74, "F6": 0x75, "F7": 0x76, "F8": 0x77,
    "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
    "ESC": 0x1B, "PAUSE": 0x13, "END": 0x23, "HOME": 0x24,
    "INSERT": 0x2D, "DELETE": 0x2E,
}


class Hotkeys:
    def __init__(self, pause_key: str, quit_key: str, debug_key: str) -> None:
        self._names = {"pause": pause_key.upper(), "quit": quit_key.upper(), "debug": debug_key.upper()}
        self._codes: dict[str, int] = {}
        for role, name in self._names.items():
            if name not in _VK:
                raise ConfigError(f"不支持的热键 {name}（{role}），可用: {', '.join(_VK)}")
            if _VK[name] in self._codes.values():
                raise ConfigError("safety 中的热键不能重复")
            self._codes[role] = _VK[name]
        self._prev = {role: False for role in self._codes}
        self._user32 = ctypes.windll.user32

    def poll(self) -> list[str]:
        """返回本次新按下的热键角色列表。"""
        events: list[str] = []
        for role, vk in self._codes.items():
            down = bool(self._user32.GetAsyncKeyState(vk) & 0x8000)
            if down and not self._prev[role]:
                events.append(role)
            self._prev[role] = down
        return events
