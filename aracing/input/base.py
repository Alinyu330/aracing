"""输入后端基类与工厂。"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from ..config import InputConfig

log = logging.getLogger(__name__)


class InputBackend(ABC):
    """把归一化控制量发送到游戏。steer>0 向右，throttle/brake 为 0..1。"""

    @property
    def name(self) -> str:
        return type(self).__name__.lower()

    @abstractmethod
    def apply(self, steer: float, throttle: float, brake: float) -> None:
        raise NotImplementedError

    @abstractmethod
    def neutral(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        self.neutral()


def create_input(cfg: InputConfig) -> InputBackend:
    backend = cfg.backend.lower()
    if backend == "gamepad":
        from .gamepad import GamepadInput

        try:
            return GamepadInput(cfg)
        except RuntimeError as exc:
            if not cfg.fallback_to_keyboard:
                raise
            from .keyboard import KeyboardInput

            log.warning("虚拟手柄不可用，已回退键盘（%s）", exc)
            return KeyboardInput(cfg)
    if backend == "keyboard":
        from .keyboard import KeyboardInput

        return KeyboardInput(cfg)
    if backend == "mock":
        from .mock import MockInput

        return MockInput()
    raise ValueError(f"未知输入后端: {cfg.backend}")
