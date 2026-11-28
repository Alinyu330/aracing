"""空输入后端：用于 dry-run 与离线测试。"""

from __future__ import annotations

from .base import InputBackend


class MockInput(InputBackend):
    def __init__(self) -> None:
        self.last = (0.0, 0.0, 0.0)
        self.applied = 0

    @property
    def name(self) -> str:
        return "mock"

    def apply(self, steer: float, throttle: float, brake: float) -> None:
        self.last = (steer, throttle, brake)
        self.applied += 1

    def neutral(self) -> None:
        self.last = (0.0, 0.0, 0.0)
