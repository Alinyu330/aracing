"""配置定义、加载与校验。"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    """配置文件不合法。"""


def _check_keys(data: Any, cls: type, section: str) -> None:
    if data is None:
        return
    if not isinstance(data, dict):
        raise ConfigError(f"配置节 {section} 必须是键值表")
    allowed = {f.name for f in dataclasses.fields(cls)}
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ConfigError(f"配置节 {section} 存在未知项: {', '.join(unknown)}")


def _num(data: dict, key: str, default: float, section: str) -> float:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{section}.{key} 必须是数字")
    return float(value)


def _int(data: dict, key: str, default: int, section: str) -> int:
    value = data.get(key, default)
    if isinstance(value, bool):
        raise ConfigError(f"{section}.{key} 必须是整数")
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if not isinstance(value, int):
        raise ConfigError(f"{section}.{key} 必须是整数")
    return value


def _bool(data: dict, key: str, default: bool, section: str) -> bool:
    value = data.get(key, default)
    if not isinstance(value, bool):
        raise ConfigError(f"{section}.{key} 必须是 true/false")
    return value


def _str(data: dict, key: str, default: str, section: str) -> str:
    value = data.get(key, default)
    if not isinstance(value, str):
        raise ConfigError(f"{section}.{key} 必须是字符串")
    return value


@dataclass
class CaptureConfig:
    backend: str = "auto"
    monitor: int = 1
    region: tuple[int, int, int, int] | None = None
    target_fps: float = 60.0
    process_width: int = 640
    process_height: int = 360

    def __post_init__(self) -> None:
        if self.backend not in {"auto", "bettercam", "mss"}:
            raise ConfigError("capture.backend 只能是 auto / bettercam / mss")
        if self.monitor < 1:
            raise ConfigError("capture.monitor 从 1 开始编号")
        if not 5 <= self.target_fps <= 240:
            raise ConfigError("capture.target_fps 应在 5~240 之间")
        if self.process_width < 64 or self.process_height < 64:
            raise ConfigError("capture 处理分辨率不能小于 64x64")
        if self.region is not None and (self.region[2] <= 0 or self.region[3] <= 0):
            raise ConfigError("capture.region 的宽高必须大于 0")

    @classmethod
    def from_dict(cls, data: Any) -> "CaptureConfig":
        _check_keys(data, cls, "capture")
        data = data or {}
        region = data.get("region")
        if region is not None:
            if not isinstance(region, (list, tuple)) or len(region) != 4:
                raise ConfigError("capture.region 必须是 [left, top, width, height]")
            region = tuple(int(v) for v in region)
        return cls(
            backend=_str(data, "backend", "auto", "capture").lower(),
            monitor=_int(data, "monitor", 1, "capture"),
            region=region,
            target_fps=_num(data, "target_fps", 60.0, "capture"),
            process_width=_int(data, "process_width", 640, "capture"),
            process_height=_int(data, "process_height", 360, "capture"),
        )


@dataclass
class PerceptionConfig:
    roi_top_ratio: float = 0.0
    num_bands: int = 8
    color_tolerance: float = 30.0
    road_lab: tuple[float, float, float] | None = None
    min_road_ratio: float = 0.12
    min_bands: int = 3
    max_curvature: float = 4.0

    def __post_init__(self) -> None:
        if not 0.0 <= self.roi_top_ratio < 0.9:
            raise ConfigError("perception.roi_top_ratio 应在 [0, 0.9)")
        if not 4 <= self.num_bands <= 20:
            raise ConfigError("perception.num_bands 应在 4~20 之间")
        if not 5.0 <= self.color_tolerance <= 80.0:
            raise ConfigError("perception.color_tolerance 应在 5~80 之间")
        if not 2 <= self.min_bands <= self.num_bands:
            raise ConfigError("perception.min_bands 应在 2~num_bands 之间")
        if self.max_curvature <= 0:
            raise ConfigError("perception.max_curvature 必须大于 0")

    @classmethod
    def from_dict(cls, data: Any) -> "PerceptionConfig":
        _check_keys(data, cls, "perception")
        data = data or {}
        lab = data.get("road_lab")
        if lab is not None:
            if not isinstance(lab, (list, tuple)) or len(lab) != 3:
                raise ConfigError("perception.road_lab 必须是 [L, a, b]")
            lab = tuple(float(v) for v in lab)
        return cls(
            roi_top_ratio=_num(data, "roi_top_ratio", 0.0, "perception"),
            num_bands=_int(data, "num_bands", 8, "perception"),
            color_tolerance=_num(data, "color_tolerance", 30.0, "perception"),
            road_lab=lab,
            min_road_ratio=_num(data, "min_road_ratio", 0.12, "perception"),
            min_bands=_int(data, "min_bands", 3, "perception"),
            max_curvature=_num(data, "max_curvature", 4.0, "perception"),
        )


@dataclass
class ControlConfig:
    max_steer: float = 1.0
    # 预瞄点转向：按车速选择更远的预瞄点，转向 = 增益 * 预瞄点横向偏差
    steer_lookahead_gain: float = 0.75
    lookahead_u_min: float = 0.20
    lookahead_u_max: float = 0.55
    lookahead_u_per_kmh: float = 0.0018
    fallback_speed_kmh: float = 60.0
    steer_smoothing: float = 0.35
    max_speed_kmh: float = 180.0
    min_speed_kmh: float = 45.0
    curvature_speed_gain: float = 0.8
    speed_smoothing: float = 0.25
    throttle_gain: float = 0.03
    brake_gain: float = 0.05
    speed_deadband_kmh: float = 6.0
    low_confidence: float = 0.35
    low_confidence_speed_kmh: float = 70.0

    def __post_init__(self) -> None:
        if not 0.05 <= self.max_steer <= 1.0:
            raise ConfigError("control.max_steer 应在 (0, 1] 之间")
        if not 0.0 <= self.steer_smoothing < 0.95:
            raise ConfigError("control.steer_smoothing 应在 [0, 0.95) 之间")
        if not 0.0 <= self.speed_smoothing < 0.95:
            raise ConfigError("control.speed_smoothing 应在 [0, 0.95) 之间")
        if self.min_speed_kmh <= 0 or self.max_speed_kmh <= self.min_speed_kmh:
            raise ConfigError("control 速度范围不合法")
        if self.curvature_speed_gain <= 0:
            raise ConfigError("control.curvature_speed_gain 必须大于 0")
        if not 0.0 < self.lookahead_u_min < self.lookahead_u_max < 1.0:
            raise ConfigError("control 预瞄区间不合法")
        if self.fallback_speed_kmh <= 0:
            raise ConfigError("control.fallback_speed_kmh 必须大于 0")

    @classmethod
    def from_dict(cls, data: Any) -> "ControlConfig":
        _check_keys(data, cls, "control")
        data = data or {}
        return cls(
            max_steer=_num(data, "max_steer", 1.0, "control"),
            steer_lookahead_gain=_num(data, "steer_lookahead_gain", 0.75, "control"),
            lookahead_u_min=_num(data, "lookahead_u_min", 0.20, "control"),
            lookahead_u_max=_num(data, "lookahead_u_max", 0.55, "control"),
            lookahead_u_per_kmh=_num(data, "lookahead_u_per_kmh", 0.0018, "control"),
            fallback_speed_kmh=_num(data, "fallback_speed_kmh", 60.0, "control"),
            steer_smoothing=_num(data, "steer_smoothing", 0.35, "control"),
            max_speed_kmh=_num(data, "max_speed_kmh", 180.0, "control"),
            min_speed_kmh=_num(data, "min_speed_kmh", 45.0, "control"),
            curvature_speed_gain=_num(data, "curvature_speed_gain", 0.8, "control"),
            speed_smoothing=_num(data, "speed_smoothing", 0.25, "control"),
            throttle_gain=_num(data, "throttle_gain", 0.03, "control"),
            brake_gain=_num(data, "brake_gain", 0.05, "control"),
            speed_deadband_kmh=_num(data, "speed_deadband_kmh", 6.0, "control"),
            low_confidence=_num(data, "low_confidence", 0.35, "control"),
            low_confidence_speed_kmh=_num(data, "low_confidence_speed_kmh", 70.0, "control"),
        )


@dataclass
class TelemetryConfig:
    enabled: bool = True
    port: int = 5300
    timeout_s: float = 1.0
    required: bool = False
    log_enabled: bool = True
    log_dir: str = "logs"

    def __post_init__(self) -> None:
        if not 1 <= self.port <= 65535:
            raise ConfigError("telemetry.port 不合法")
        if self.timeout_s <= 0:
            raise ConfigError("telemetry.timeout_s 必须大于 0")

    @classmethod
    def from_dict(cls, data: Any) -> "TelemetryConfig":
        _check_keys(data, cls, "telemetry")
        data = data or {}
        return cls(
            enabled=_bool(data, "enabled", True, "telemetry"),
            port=_int(data, "port", 5300, "telemetry"),
            timeout_s=_num(data, "timeout_s", 1.0, "telemetry"),
            required=_bool(data, "required", False, "telemetry"),
            log_enabled=_bool(data, "log_enabled", True, "telemetry"),
            log_dir=_str(data, "log_dir", "logs", "telemetry"),
        )


@dataclass
class TrackConfig:
    enabled: bool = False
    map: str = ""
    max_localization_error_m: float = 25.0
    brake_horizon_s: float = 2.5
    brake_accel_mps2: float = 12.0

    def __post_init__(self) -> None:
        if self.enabled and not self.map:
            raise ConfigError("track.enabled=true 时必须指定 track.map")
        if self.max_localization_error_m <= 0:
            raise ConfigError("track.max_localization_error_m 必须大于 0")
        if self.brake_horizon_s <= 0:
            raise ConfigError("track.brake_horizon_s 必须大于 0")
        if self.brake_accel_mps2 <= 0:
            raise ConfigError("track.brake_accel_mps2 必须大于 0")

    @classmethod
    def from_dict(cls, data: Any) -> "TrackConfig":
        _check_keys(data, cls, "track")
        data = data or {}
        return cls(
            enabled=_bool(data, "enabled", False, "track"),
            map=_str(data, "map", "", "track"),
            max_localization_error_m=_num(data, "max_localization_error_m", 25.0, "track"),
            brake_horizon_s=_num(data, "brake_horizon_s", 2.5, "track"),
            brake_accel_mps2=_num(data, "brake_accel_mps2", 12.0, "track"),
        )


@dataclass
class CompanionConfig:
    enabled: bool = True
    bind: str = "0.0.0.0"
    port: int = 8765

    def __post_init__(self) -> None:
        if not 1 <= self.port <= 65535:
            raise ConfigError("companion.port 不合法")
        if not self.bind:
            raise ConfigError("companion.bind 不能为空")

    @classmethod
    def from_dict(cls, data: Any) -> "CompanionConfig":
        _check_keys(data, cls, "companion")
        data = data or {}
        return cls(
            enabled=_bool(data, "enabled", True, "companion"),
            bind=_str(data, "bind", "0.0.0.0", "companion"),
            port=_int(data, "port", 8765, "companion"),
        )


@dataclass
class InputConfig:
    backend: str = "gamepad"
    gamepad_type: str = "xbox360"
    fallback_to_keyboard: bool = True
    steer_deadband: float = 0.02
    keyboard_threshold: float = 0.15
    keys: dict[str, str] = field(
        default_factory=lambda: {"throttle": "w", "brake": "s", "left": "a", "right": "d"}
    )

    def __post_init__(self) -> None:
        if self.backend not in {"gamepad", "keyboard", "mock"}:
            raise ConfigError("input.backend 只能是 gamepad / keyboard / mock")
        if self.gamepad_type not in {"xbox360", "dualshock4"}:
            raise ConfigError("input.gamepad_type 只能是 xbox360 / dualshock4")
        required = {"throttle", "brake", "left", "right"}
        missing = required - set(self.keys)
        if missing:
            raise ConfigError(f"input.keys 缺少: {', '.join(sorted(missing))}")

    @classmethod
    def from_dict(cls, data: Any) -> "InputConfig":
        _check_keys(data, cls, "input")
        data = data or {}
        keys = data.get("keys")
        if keys is None:
            keys = {"throttle": "w", "brake": "s", "left": "a", "right": "d"}
        if not isinstance(keys, dict):
            raise ConfigError("input.keys 必须是键值表")
        keys = {str(k): str(v).lower() for k, v in keys.items()}
        return cls(
            backend=_str(data, "backend", "gamepad", "input").lower(),
            gamepad_type=_str(data, "gamepad_type", "xbox360", "input").lower(),
            fallback_to_keyboard=_bool(data, "fallback_to_keyboard", True, "input"),
            steer_deadband=_num(data, "steer_deadband", 0.02, "input"),
            keyboard_threshold=_num(data, "keyboard_threshold", 0.15, "input"),
            keys=keys,
        )


@dataclass
class SafetyConfig:
    pause_key: str = "F8"
    quit_key: str = "F9"
    debug_key: str = "F10"
    focus_window: str = "Forza Horizon 5"
    max_runtime_s: float = 0.0
    capture_retries: int = 5

    def __post_init__(self) -> None:
        if self.max_runtime_s < 0:
            raise ConfigError("safety.max_runtime_s 不能为负")
        if self.capture_retries < 1:
            raise ConfigError("safety.capture_retries 必须大于 0")

    @classmethod
    def from_dict(cls, data: Any) -> "SafetyConfig":
        _check_keys(data, cls, "safety")
        data = data or {}
        return cls(
            pause_key=_str(data, "pause_key", "F8", "safety").upper(),
            quit_key=_str(data, "quit_key", "F9", "safety").upper(),
            debug_key=_str(data, "debug_key", "F10", "safety").upper(),
            focus_window=_str(data, "focus_window", "Forza Horizon 5", "safety"),
            max_runtime_s=_num(data, "max_runtime_s", 0.0, "safety"),
            capture_retries=_int(data, "capture_retries", 5, "safety"),
        )


@dataclass
class Config:
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    perception: PerceptionConfig = field(default_factory=PerceptionConfig)
    control: ControlConfig = field(default_factory=ControlConfig)
    telemetry: TelemetryConfig = field(default_factory=TelemetryConfig)
    track: TrackConfig = field(default_factory=TrackConfig)
    companion: CompanionConfig = field(default_factory=CompanionConfig)
    input: InputConfig = field(default_factory=InputConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    debug: bool = False
    dry_run: bool = False

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        path = Path(path)
        if not path.exists():
            raise ConfigError(f"配置文件不存在: {path}")
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ConfigError(f"配置文件 YAML 解析失败: {exc}") from exc
        if not isinstance(raw, dict):
            raise ConfigError("配置文件顶层必须是键值表")
        allowed = {"capture", "perception", "control", "telemetry", "track", "companion", "input", "safety", "debug", "dry_run"}
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ConfigError(f"配置中存在未知顶层项: {', '.join(unknown)}")
        return cls(
            capture=CaptureConfig.from_dict(raw.get("capture")),
            perception=PerceptionConfig.from_dict(raw.get("perception")),
            control=ControlConfig.from_dict(raw.get("control")),
            telemetry=TelemetryConfig.from_dict(raw.get("telemetry")),
            track=TrackConfig.from_dict(raw.get("track")),
            companion=CompanionConfig.from_dict(raw.get("companion")),
            input=InputConfig.from_dict(raw.get("input")),
            safety=SafetyConfig.from_dict(raw.get("safety")),
            debug=bool(raw.get("debug", False)),
            dry_run=bool(raw.get("dry_run", False)),
        )
