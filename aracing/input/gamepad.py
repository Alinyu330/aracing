"""虚拟 Xbox 手柄输入（需要 ViGEmBus 驱动）。"""

from __future__ import annotations

from ..config import InputConfig
from .base import InputBackend


class GamepadInput(InputBackend):
    def __init__(self, cfg: InputConfig) -> None:
        self._type = cfg.gamepad_type
        try:
            import vgamepad as vg
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("缺少 vgamepad，请执行: py -3.13 -m pip install -r requirements.txt") from exc

        pad_class = vg.VDS4Gamepad if self._type == "dualshock4" else vg.VX360Gamepad
        try:
            self._pad = pad_class()
        except Exception as exc:  # ViGEmBus 未安装或驱动异常
            raise RuntimeError(
                f"无法创建虚拟 {self._type} 手柄，通常是未安装 ViGEmBus 驱动或驱动版本过旧。\n"
                "安装方式（任选其一）：\n"
                "  1) 管理员终端执行: winget install Nefarius.ViGEmBus\n"
                "  2) 从 https://github.com/nefarius/ViGEmBus/releases 下载安装后重启\n"
                "若暂时不想装驱动，可把 config.yaml 的 input.backend 改为 keyboard。"
            ) from exc
        self._deadband = cfg.steer_deadband
        self._last = (0.0, 0.0, 0.0)

    @property
    def name(self) -> str:
        return f"gamepad:{self._type}"

    def apply(self, steer: float, throttle: float, brake: float) -> None:
        steer = 0.0 if abs(steer) < self._deadband else max(-1.0, min(1.0, steer))
        throttle = max(0.0, min(1.0, throttle))
        brake = max(0.0, min(1.0, brake))
        if (abs(steer - self._last[0]) < 0.002
                and abs(throttle - self._last[1]) < 0.002
                and abs(brake - self._last[2]) < 0.002):
            return
        self._last = (steer, throttle, brake)
        self._pad.left_joystick(x_value=int(round(steer * 32767)), y_value=0)
        self._pad.right_trigger(value=int(round(throttle * 255)))
        self._pad.left_trigger(value=int(round(brake * 255)))
        self._pad.update()

    def neutral(self) -> None:
        self._last = (0.0, 0.0, 0.0)
        self._pad.reset()
        self._pad.update()

    def close(self) -> None:
        self.neutral()
