"""物理手柄/方向盘枚举与轴读取（pygame/SDL）。

用于 GUI 的设备诊断；不参与自动驾驶的输入注入。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

_WHEEL_KEYWORDS = (
    "wheel",
    "steering",
    "g29",
    "g920",
    "g923",
    "t300",
    "t500",
    "fanatec",
    "moza",
    "simagic",
    "simucube",
    "thrustmaster",
    "direct drive",
    "csl",
    "dd pro",
)


@dataclass(slots=True)
class PhysicalDevice:
    index: int
    name: str
    guid: str
    axes: int
    buttons: int
    hats: int
    is_wheel: bool
    source: str = "SDL"


def _is_wheel(name: str) -> bool:
    lowered = name.lower()
    return any(keyword in lowered for keyword in _WHEEL_KEYWORDS)


def _import_pygame():
    import pygame

    if not pygame.joystick.get_init():
        pygame.joystick.init()
    return pygame


def list_physical_devices() -> tuple[list[PhysicalDevice], str | None]:
    """返回 (设备列表, 警告信息)。无设备时列表为空，不视为错误。"""
    try:
        pygame = _import_pygame()
    except Exception as exc:
        return [], f"pygame 不可用：{exc}"
    try:
        pygame.joystick.quit()
        pygame.joystick.init()
        devices: list[PhysicalDevice] = []
        for index in range(pygame.joystick.get_count()):
            joystick = pygame.joystick.Joystick(index)
            try:
                joystick.init()
            except Exception:
                pass
            name = joystick.get_name() or f"Joystick {index}"
            guid = ""
            try:
                guid = joystick.get_guid()
            except Exception:
                pass
            devices.append(
                PhysicalDevice(
                    index=index,
                    name=name,
                    guid=guid,
                    axes=joystick.get_numaxes(),
                    buttons=joystick.get_numbuttons(),
                    hats=joystick.get_numhats(),
                    is_wheel=_is_wheel(name),
                )
            )
        return devices, None
    except Exception as exc:
        return [], f"SDL 枚举失败：{exc}"


def read_axes(index: int) -> list[float]:
    """读取指定设备的全部轴；失败时返回空列表。"""
    try:
        pygame = _import_pygame()
        try:
            pygame.event.pump()
        except Exception:
            pass
        joystick = pygame.joystick.Joystick(index)
        if not joystick.get_init():
            joystick.init()
        return [float(joystick.get_axis(axis)) for axis in range(joystick.get_numaxes())]
    except Exception:
        return []


def read_buttons(index: int) -> list[int]:
    try:
        pygame = _import_pygame()
        try:
            pygame.event.pump()
        except Exception:
            pass
        joystick = pygame.joystick.Joystick(index)
        if not joystick.get_init():
            joystick.init()
        return [int(joystick.get_button(button)) for button in range(joystick.get_numbuttons())]
    except Exception:
        return []
