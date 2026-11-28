"""配置定义、加载与校验。"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    """配置文件不合法。"""


_ALLOWED_TOP_LEVEL = {
    "capture", "perception", "route", "control", "telemetry",
    "track", "companion", "input", "safety", "memory", "debug", "dry_run",
}


def read_yaml_mapping(path: str | Path) -> dict:
    """读取 YAML 键值表；文件不存在时返回空表。"""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"配置文件 YAML 解析失败: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("配置文件顶层必须是键值表")
    return raw


def deep_merge(base: dict, override: dict) -> dict:
    """递归合并：override 中的值覆盖 base，字典继续向下合并，列表整体替换。"""
    result = dict(base)
    for key, value in override.items():
        if isinstance(result.get(key), dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def prune_to_schema(data: dict, schema: dict) -> dict:
    """只保留 schema 中存在的键，避免旧版本读到新版本字段而报错。"""
    result: dict = {}
    for key, value in data.items():
        if key not in schema:
            continue
        reference = schema[key]
        if isinstance(reference, dict) and isinstance(value, dict):
            result[key] = prune_to_schema(value, reference)
        else:
            result[key] = value
    return result


def read_effective_raw(
    default_path: str | Path,
    *override_paths: str | Path,
) -> dict:
    """默认配置 + 用户覆盖层，按顺序合并并裁剪到当前版本的配置结构。"""
    base = read_yaml_mapping(default_path)
    merged = base
    for path in override_paths:
        if not path:
            continue
        path = Path(path)
        if not path.exists():
            continue
        merged = deep_merge(merged, prune_to_schema(read_yaml_mapping(path), base))
    return merged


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


def _ratios(
    data: dict, key: str, default: tuple[float, float, float, float], section: str
) -> tuple[float, float, float, float]:
    value = data.get(key, default)
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ConfigError(f"{section}.{key} 必须是 [x0, y0, x1, y1]")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value):
        raise ConfigError(f"{section}.{key} 必须全部是数字")
    ratios = tuple(float(v) for v in value)
    if not all(0.0 <= v <= 1.0 for v in ratios):
        raise ConfigError(f"{section}.{key} 的比例应在 0~1 之间")
    if ratios[2] <= ratios[0] or ratios[3] <= ratios[1]:
        raise ConfigError(f"{section}.{key} 必须满足 x1 > x0 且 y1 > y0")
    return ratios  # type: ignore[return-value]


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
    # 自动采样的路面参考色上限：色度过高说明采到了草地/菜单/天空，宁可本帧不采样
    max_reference_chroma: float = 26.0
    min_reference_luma: float = 18.0
    max_reference_luma: float = 235.0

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
        if self.max_reference_chroma <= 0:
            raise ConfigError("perception.max_reference_chroma 必须大于 0")
        if not 0.0 <= self.min_reference_luma < self.max_reference_luma <= 255.0:
            raise ConfigError("perception 参考亮度范围不合法")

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
            max_reference_chroma=_num(data, "max_reference_chroma", 26.0, "perception"),
            min_reference_luma=_num(data, "min_reference_luma", 18.0, "perception"),
            max_reference_luma=_num(data, "max_reference_luma", 235.0, "perception"),
        )


@dataclass
class RouteConfig:
    """蓝色导航线（地面路线 + 小地图）识别与跟随参数。"""

    enabled: bool = True
    # 只有检测到导航线（地面或小地图）才接管控制；未选点时保持空挡
    require_route: bool = True
    # OpenCV HSV 阈值：H 0~179，S/V 0~255
    blue_h_min: int = 80
    blue_h_max: int = 140
    blue_s_min: int = 100
    blue_v_min: int = 120
    # 地面导航线搜索区域 [x0, y0, x1, y1]，相对抓屏画面比例
    ground_crop: tuple[float, float, float, float] = (0.02, 0.0, 0.98, 0.70)
    # 小地图区域 [x0, y0, x1, y1]，相对抓屏画面比例
    minimap_crop: tuple[float, float, float, float] = (0.0, 0.58, 0.25, 1.0)
    minimap_s_min: int = 45
    minimap_v_min: int = 70
    minimap_enabled: bool = True
    # 最少蓝色像素数，过少视为没有导航线
    min_pixels: int = 80
    minimap_min_pixels: int = 30
    # 低于该置信度不参与跟随
    min_confidence: float = 0.15
    # 路面与导航线同时有效时的融合权重（0~1，越大越偏向导航线）
    blend: float = 0.95
    # 只看到导航线、看不到路面时的目标速度
    only_speed_kmh: float = 60.0
    # 只跟随导航线时的转向增益倍数（路线在远处，需要略强于路面跟随）
    route_gain: float = 1.15
    # 只有小地图方向可用时的目标速度
    minimap_speed_kmh: float = 30.0
    minimap_gain: float = 0.6
    max_curvature: float = 4.0

    def __post_init__(self) -> None:
        if not 0 <= self.blue_h_min < self.blue_h_max <= 179:
            raise ConfigError("route 蓝色 H 范围不合法（0~179）")
        for name in ("blue_s_min", "blue_v_min", "minimap_s_min", "minimap_v_min"):
            value = getattr(self, name)
            if not 0 <= value <= 255:
                raise ConfigError(f"route.{name} 应在 0~255 之间")
        for name in ("ground_crop", "minimap_crop"):
            x0, y0, x1, y1 = getattr(self, name)
            if not (0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
                raise ConfigError(f"route.{name} 的比例不合法")
        if self.min_pixels < 10:
            raise ConfigError("route.min_pixels 至少为 10")
        if self.minimap_min_pixels < 5:
            raise ConfigError("route.minimap_min_pixels 至少为 5")
        if not 0.0 <= self.min_confidence <= 1.0:
            raise ConfigError("route.min_confidence 应在 0~1 之间")
        if not 0.0 <= self.blend <= 1.0:
            raise ConfigError("route.blend 应在 0~1 之间")
        if self.only_speed_kmh <= 0 or self.minimap_speed_kmh <= 0:
            raise ConfigError("route 速度目标必须大于 0")
        if self.route_gain <= 0:
            raise ConfigError("route.route_gain 必须大于 0")
        if self.minimap_gain <= 0:
            raise ConfigError("route.minimap_gain 必须大于 0")
        if self.max_curvature <= 0:
            raise ConfigError("route.max_curvature 必须大于 0")

    @classmethod
    def from_dict(cls, data: Any) -> "RouteConfig":
        _check_keys(data, cls, "route")
        data = data or {}
        return cls(
            enabled=_bool(data, "enabled", True, "route"),
            require_route=_bool(data, "require_route", True, "route"),
            blue_h_min=_int(data, "blue_h_min", 80, "route"),
            blue_h_max=_int(data, "blue_h_max", 140, "route"),
            blue_s_min=_int(data, "blue_s_min", 100, "route"),
            blue_v_min=_int(data, "blue_v_min", 120, "route"),
            ground_crop=_ratios(data, "ground_crop", (0.02, 0.0, 0.98, 0.70), "route"),
            minimap_crop=_ratios(data, "minimap_crop", (0.0, 0.58, 0.25, 1.0), "route"),
            minimap_s_min=_int(data, "minimap_s_min", 45, "route"),
            minimap_v_min=_int(data, "minimap_v_min", 70, "route"),
            minimap_enabled=_bool(data, "minimap_enabled", True, "route"),
            min_pixels=_int(data, "min_pixels", 80, "route"),
            minimap_min_pixels=_int(data, "minimap_min_pixels", 30, "route"),
            min_confidence=_num(data, "min_confidence", 0.15, "route"),
            blend=_num(data, "blend", 0.95, "route"),
            only_speed_kmh=_num(data, "only_speed_kmh", 60.0, "route"),
            route_gain=_num(data, "route_gain", 1.15, "route"),
            minimap_speed_kmh=_num(data, "minimap_speed_kmh", 30.0, "route"),
            minimap_gain=_num(data, "minimap_gain", 0.6, "route"),
            max_curvature=_num(data, "max_curvature", 4.0, "route"),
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
    # 加速度前馈：按当前加速度预测未来速度，提前收油/补油
    accel_feedforward_s: float = 0.30
    # 侧滑补偿：按速度方向与车头夹角反打方向，抑制漂移；需实机校准符号
    slip_compensation: float = 0.0
    max_slip_compensation: float = 0.35
    # 横向 G 限速
    max_lateral_g: float = 1.35
    # 发动机转速保护（接近红线时收油）
    rpm_limit: float = 7800.0
    rpm_throttle_cut: float = 0.75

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
        if not 0.0 <= self.accel_feedforward_s <= 2.0:
            raise ConfigError("control.accel_feedforward_s 应在 0~2 之间")
        if not 0.0 <= self.slip_compensation <= 2.0:
            raise ConfigError("control.slip_compensation 应在 0~2 之间")
        if not 0.0 <= self.max_slip_compensation <= 1.0:
            raise ConfigError("control.max_slip_compensation 应在 0~1 之间")
        if self.max_lateral_g <= 0:
            raise ConfigError("control.max_lateral_g 必须大于 0")
        if self.rpm_limit <= 0:
            raise ConfigError("control.rpm_limit 必须大于 0")
        if not 0.0 <= self.rpm_throttle_cut <= 1.0:
            raise ConfigError("control.rpm_throttle_cut 应在 0~1 之间")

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
            accel_feedforward_s=_num(data, "accel_feedforward_s", 0.30, "control"),
            slip_compensation=_num(data, "slip_compensation", 0.0, "control"),
            max_slip_compensation=_num(data, "max_slip_compensation", 0.35, "control"),
            max_lateral_g=_num(data, "max_lateral_g", 1.35, "control"),
            rpm_limit=_num(data, "rpm_limit", 7800.0, "control"),
            rpm_throttle_cut=_num(data, "rpm_throttle_cut", 0.75, "control"),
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
class MemoryConfig:
    """实验性：从游戏进程内存读取车辆数据。

    默认关闭。开启后按 Data Out 速度动态扫描进程内存，自动定位速度字段；
    在线模式使用可能触发反作弊，风险由使用者承担。
    """

    enabled: bool = False
    process_names: list[str] = field(
        default_factory=lambda: ["ForzaHorizon5.exe", "ForzaHorizon4.exe"]
    )
    scan_enabled: bool = True
    scan_chunk_mb: int = 32
    max_candidates: int = 8
    read_interval_s: float = 0.08
    speed_tolerance: float = 0.15

    def __post_init__(self) -> None:
        if not self.process_names or not all(name.strip() for name in self.process_names):
            raise ConfigError("memory.process_names 不能为空")
        if not 1 <= self.scan_chunk_mb <= 256:
            raise ConfigError("memory.scan_chunk_mb 应在 1~256 之间")
        if not 1 <= self.max_candidates <= 64:
            raise ConfigError("memory.max_candidates 应在 1~64 之间")
        if self.read_interval_s <= 0:
            raise ConfigError("memory.read_interval_s 必须大于 0")
        if self.speed_tolerance <= 0:
            raise ConfigError("memory.speed_tolerance 必须大于 0")

    @classmethod
    def from_dict(cls, data: Any) -> "MemoryConfig":
        _check_keys(data, cls, "memory")
        data = data or {}
        names = data.get("process_names", ["ForzaHorizon5.exe", "ForzaHorizon4.exe"])
        if not isinstance(names, (list, tuple)) or not all(
            isinstance(item, str) for item in names
        ):
            raise ConfigError("memory.process_names 必须是字符串列表")
        return cls(
            enabled=_bool(data, "enabled", False, "memory"),
            process_names=[str(item) for item in names],
            scan_enabled=_bool(data, "scan_enabled", True, "memory"),
            scan_chunk_mb=_int(data, "scan_chunk_mb", 32, "memory"),
            max_candidates=_int(data, "max_candidates", 8, "memory"),
            read_interval_s=_num(data, "read_interval_s", 0.08, "memory"),
            speed_tolerance=_num(data, "speed_tolerance", 0.15, "memory"),
        )


@dataclass
class Config:
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    perception: PerceptionConfig = field(default_factory=PerceptionConfig)
    route: RouteConfig = field(default_factory=RouteConfig)
    control: ControlConfig = field(default_factory=ControlConfig)
    telemetry: TelemetryConfig = field(default_factory=TelemetryConfig)
    track: TrackConfig = field(default_factory=TrackConfig)
    companion: CompanionConfig = field(default_factory=CompanionConfig)
    input: InputConfig = field(default_factory=InputConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    debug: bool = False
    dry_run: bool = False

    @classmethod
    def from_raw(cls, raw: dict) -> "Config":
        """从已合并的原始键值表构建配置（严格校验未知项）。"""
        if not isinstance(raw, dict):
            raise ConfigError("配置文件顶层必须是键值表")
        unknown = sorted(set(raw) - _ALLOWED_TOP_LEVEL)
        if unknown:
            raise ConfigError(f"配置中存在未知顶层项: {', '.join(unknown)}")
        return cls(
            capture=CaptureConfig.from_dict(raw.get("capture")),
            perception=PerceptionConfig.from_dict(raw.get("perception")),
            route=RouteConfig.from_dict(raw.get("route")),
            control=ControlConfig.from_dict(raw.get("control")),
            telemetry=TelemetryConfig.from_dict(raw.get("telemetry")),
            track=TrackConfig.from_dict(raw.get("track")),
            companion=CompanionConfig.from_dict(raw.get("companion")),
            input=InputConfig.from_dict(raw.get("input")),
            safety=SafetyConfig.from_dict(raw.get("safety")),
            memory=MemoryConfig.from_dict(raw.get("memory")),
            debug=bool(raw.get("debug", False)),
            dry_run=bool(raw.get("dry_run", False)),
        )

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        path = Path(path)
        if not path.exists():
            raise ConfigError(f"配置文件不存在: {path}")
        raw = read_yaml_mapping(path)
        return cls.from_raw(raw)

    @classmethod
    def load_effective(
        cls,
        default_path: str | Path,
        user_path: str | Path | None = None,
    ) -> "Config":
        """加载“默认配置 + 用户设置”，用户配置中旧版本不存在的字段会被忽略。"""
        raw = read_effective_raw(default_path, user_path) if user_path else read_yaml_mapping(default_path)
        return cls.from_raw(raw)
