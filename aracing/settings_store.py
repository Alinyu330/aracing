"""用户设置持久化：配置分层、自动备份与历史版本数据目录。

设计：
- 安装目录的 config.default.yaml 是当前版本基线（随版本更新）。
- 用户设置保存在 ~/.aracing/config.yaml，更新/回退/卸载重装都不会删除。
- 有效配置 = 基线 + 用户设置（只保留当前版本存在的字段，兼容新旧版本）。
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import yaml

from .config import Config, RouteConfig, read_effective_raw, read_yaml_mapping

USER_DIR = Path.home() / ".aracing"
USER_CONFIG = USER_DIR / "config.yaml"
BACKUP_DIR = USER_DIR / "backups"
VERSIONS_DIR = USER_DIR / "versions"
DOWNLOADS_DIR = USER_DIR / "downloads"
GUI_SETTINGS = USER_DIR / "gui_settings.json"
_SETTINGS_HEADER = (
    "# ARacing 用户设置（设置页保存；也可手动编辑）\n"
    "# 完整字段说明见安装目录的 config.default.yaml 或 README。\n"
    "# 更新/回退版本时本文件不会被覆盖；启动时自动备份到 ~/.aracing/backups。\n\n"
)
# v0.7.0 随安装包分发的导航线参数。整组保持原值时（用户没有改过），
# 升级到 v0.8.0 自动换成新的识别参数，否则旧值会覆盖默认值、继续漏检导航线。
_LEGACY_ROUTE_DEFAULTS = {
    "blue_h_min": 85,
    "blue_h_max": 135,
    "blue_s_min": 80,
    "blue_v_min": 100,
    "ground_crop": [0.03, 0.01, 0.97, 0.58],
    "minimap_crop": [0.0, 0.58, 0.24, 1.0],
    "minimap_s_min": 55,
    "minimap_v_min": 85,
    "min_pixels": 120,
    "minimap_min_pixels": 40,
    "min_confidence": 0.22,
    "blend": 0.85,
}


def ensure_user_dir() -> None:
    for path in (USER_DIR, BACKUP_DIR, VERSIONS_DIR, DOWNLOADS_DIR):
        path.mkdir(parents=True, exist_ok=True)


def default_config_path(app_dir: str | Path) -> Path:
    app_dir = Path(app_dir)
    candidate = app_dir / "config.default.yaml"
    if candidate.exists():
        return candidate
    return app_dir / "config.yaml"


def app_config_path(app_dir: str | Path) -> Path:
    return Path(app_dir) / "config.yaml"


def load_gui_settings() -> dict:
    try:
        if GUI_SETTINGS.exists():
            data = json.loads(GUI_SETTINGS.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"auto_update": True, "skipped_version": "", "floating_window": False}


def save_gui_settings(data: dict) -> None:
    try:
        ensure_user_dir()
        _atomic_write_text(
            GUI_SETTINGS,
            json.dumps(data, ensure_ascii=False, indent=2),
        )
    except OSError:
        pass


def prepare_config(app_dir: str | Path) -> tuple[Path, Path]:
    """准备有效配置：迁移旧配置到用户目录，并做每日备份。

    返回 (基线配置路径, 用户配置路径)。
    """
    ensure_user_dir()
    default_path = default_config_path(app_dir)
    app_config = app_config_path(app_dir)

    if not USER_CONFIG.exists():
        source = None
        if app_config.exists() and app_config != USER_CONFIG:
            source = app_config
        elif default_path.exists():
            source = default_path
        if source is not None:
            try:
                USER_CONFIG.write_bytes(source.read_bytes())
            except OSError:
                pass

    if not app_config.exists() and USER_CONFIG.exists():
        try:
            shutil.copyfile(USER_CONFIG, app_config)
        except OSError:
            pass

    if USER_CONFIG.exists():
        _migrate_user_config(USER_CONFIG)
        _daily_backup(USER_CONFIG)
    return default_path, USER_CONFIG


def _migrate_route_defaults(raw: dict) -> bool:
    """把未被用户修改的 v0.7.0 导航线参数升级为当前默认值。"""
    route = raw.get("route")
    if not isinstance(route, dict):
        return False
    if any(route.get(key) != value for key, value in _LEGACY_ROUTE_DEFAULTS.items()):
        return False
    defaults = RouteConfig()
    changed = False
    for key in _LEGACY_ROUTE_DEFAULTS:
        value = getattr(defaults, key)
        if isinstance(value, tuple):
            value = list(value)
        if route.get(key) != value:
            route[key] = value
            changed = True
    return changed


def _migrate_user_config(path: Path) -> None:
    try:
        raw = read_yaml_mapping(path)
    except Exception:
        return
    if not _migrate_route_defaults(raw):
        return
    try:
        _write_yaml(path, raw)
    except OSError:
        pass


def load_effective_config(app_dir: str | Path) -> tuple[Config, Path, Path]:
    """返回 (配置对象, 基线路径, 用户配置路径)。"""
    default_path, user_path = prepare_config(app_dir)
    cfg = Config.load_effective(default_path, user_path)
    return cfg, default_path, user_path


def read_effective(app_dir: str | Path) -> dict:
    default_path, user_path = prepare_config(app_dir)
    return read_effective_raw(default_path, user_path)


def save_user_config(raw: dict, app_dir: str | Path, backup: bool = True) -> Path:
    """校验后原子写入用户配置，并同步一份到安装目录方便查看。"""
    Config.from_raw(raw)  # 提前校验，避免写入坏配置
    ensure_user_dir()
    if backup and USER_CONFIG.exists():
        backup_file(USER_CONFIG, label="save")
    _write_yaml(USER_CONFIG, raw)

    mirror = app_config_path(app_dir)
    try:
        if mirror.resolve() != USER_CONFIG.resolve():
            _write_yaml(mirror, raw, header=False)
    except OSError:
        pass
    return USER_CONFIG


def restore_defaults(app_dir: str | Path) -> Path:
    """用当前版本的基线覆盖用户配置（先备份）。"""
    default_path = default_config_path(app_dir)
    raw = read_yaml_mapping(default_path)
    return save_user_config(raw, app_dir, backup=True)


def backup_file(path: str | Path, label: str = "config") -> Path | None:
    path = Path(path)
    if not path.exists():
        return None
    ensure_user_dir()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    target = BACKUP_DIR / f"{path.stem}_{label}_{stamp}{path.suffix or '.yaml'}"
    counter = 1
    while target.exists():
        target = BACKUP_DIR / f"{path.stem}_{label}_{stamp}_{counter}{path.suffix or '.yaml'}"
        counter += 1
    try:
        shutil.copyfile(path, target)
    except OSError:
        return None
    _prune_backups()
    return target


def list_backups(limit: int = 20) -> list[Path]:
    if not BACKUP_DIR.exists():
        return []
    items = sorted(BACKUP_DIR.glob("*.yaml"), key=lambda p: p.stat().st_mtime, reverse=True)
    return items[:limit]


def _daily_backup(path: Path) -> None:
    day = time.strftime("%Y%m%d")
    target = BACKUP_DIR / f"config_daily_{day}.yaml"
    if target.exists():
        return
    try:
        shutil.copyfile(path, target)
    except OSError:
        return
    _prune_backups()


def _prune_backups(keep: int = 20) -> None:
    items = []
    for path in BACKUP_DIR.glob("*.yaml"):
        try:
            items.append((path.stat().st_mtime, path))
        except OSError:
            continue
    items.sort(reverse=True)
    for _, path in items[keep:]:
        try:
            path.unlink()
        except OSError:
            pass


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temp, path)


def _write_yaml(path: Path, raw: dict, header: bool = True) -> None:
    body = yaml.safe_dump(raw, allow_unicode=True, sort_keys=False, default_flow_style=False)
    text = (_SETTINGS_HEADER if header else "") + body
    _atomic_write_text(path, text)
