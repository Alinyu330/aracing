"""历史版本下载、校验与旁路安装。

历史版本以便携包形式解压到 ~/.aracing/versions/vX.Y.Z，不覆盖当前安装；
安装前会按目标版本的配置结构合并当前用户设置。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import yaml

from .config import ConfigError, deep_merge, prune_to_schema, read_yaml_mapping
from .settings_store import DOWNLOADS_DIR, VERSIONS_DIR, ensure_user_dir, read_effective

Progress = Callable[[str, int, int], None]
_MIRRORS = ("https://gh-proxy.com/", "https://ghproxy.net/", "https://ghfast.top/")
_UA = "ARacing-History/1.0"
_MARKER = ".aracing-install.json"


class HistoryError(RuntimeError):
    """历史版本下载或安装失败。"""


@dataclass(slots=True)
class HistoryAsset:
    name: str
    url: str
    sha256: str = ""
    size: int = 0


@dataclass(slots=True)
class HistoryVersion:
    version: str
    published_at: str = ""
    release_url: str = ""
    summary: str = ""
    notes: tuple[str, ...] = ()
    launch_args: tuple[str, ...] = ("gui",)
    has_gui: bool = True
    config: str = ""
    assets: dict[str, HistoryAsset] = field(default_factory=dict)

    @property
    def portable(self) -> HistoryAsset | None:
        return self.assets.get("portable")

    @property
    def setup(self) -> HistoryAsset | None:
        return self.assets.get("setup")


def manifest_path(app_dir: str | Path) -> Path:
    return Path(app_dir) / "history" / "versions.json"


def load_versions(app_dir: str | Path) -> list[HistoryVersion]:
    path = manifest_path(app_dir)
    if not path.exists():
        raise HistoryError(f"历史版本清单不存在: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HistoryError(f"历史版本清单解析失败: {exc}") from exc
    items = raw.get("versions") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        raise HistoryError("历史版本清单缺少 versions 列表")
    versions: list[HistoryVersion] = []
    for item in items:
        if not isinstance(item, dict) or not item.get("version"):
            continue
        assets: dict[str, HistoryAsset] = {}
        raw_assets = item.get("assets")
        if isinstance(raw_assets, dict):
            for key, value in raw_assets.items():
                if not isinstance(value, dict):
                    continue
                assets[str(key)] = HistoryAsset(
                    name=str(value.get("name", "")),
                    url=str(value.get("url", "")),
                    sha256=str(value.get("sha256", "")).lower(),
                    size=int(value.get("size", 0) or 0),
                )
        versions.append(
            HistoryVersion(
                version=str(item["version"]).lstrip("v"),
                published_at=str(item.get("published_at", "")),
                release_url=str(item.get("release_url", "")),
                summary=str(item.get("summary", "")),
                notes=tuple(str(note) for note in item.get("notes", []) or []),
                launch_args=tuple(str(arg) for arg in item.get("launch_args", ["gui"])),
                has_gui=bool(item.get("has_gui", True)),
                config=str(item.get("config", "")),
                assets=assets,
            )
        )
    versions.sort(key=lambda v: _version_key(v.version), reverse=True)
    return versions


def install_dir(version: str) -> Path:
    return VERSIONS_DIR / f"v{version.lstrip('v')}"


def installed_exe(version: str) -> Path | None:
    exe = install_dir(version) / "ARacing.exe"
    return exe if exe.exists() else None


def install_version(
    version: HistoryVersion,
    app_dir: str | Path,
    *,
    overwrite: bool = False,
    progress: Progress | None = None,
    current_raw: dict | None = None,
) -> Path:
    """下载并旁路安装历史版本，返回可执行文件路径。"""
    ensure_user_dir()
    asset = version.portable
    if asset is None:
        raise HistoryError("该版本没有便携包，无法旁路安装；请使用安装包手动安装。")

    target_dir = install_dir(version.version)
    marker = target_dir / _MARKER
    if target_dir.exists() and not overwrite:
        exe = target_dir / "ARacing.exe"
        if exe.exists() and marker.exists():
            try:
                info = json.loads(marker.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                info = {}
            if info.get("sha256") == asset.sha256 and info.get("version") == version.version:
                if not (target_dir / "config.yaml").exists():
                    _write_compatible_config(version, app_dir, target_dir, current_raw)
                return exe
        raise HistoryError(
            f"v{version.version} 已存在于 {target_dir}。请选择“重新安装”或先删除该目录。"
        )

    archive = _download_asset(asset, progress)
    if progress:
        progress("校验", 0, 1)
    _verify_file(archive, asset)
    if progress:
        progress("校验", 1, 1)

    if target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)
    target_dir.mkdir(parents=True, exist_ok=True)
    _extract_zip(archive, target_dir)

    exe = target_dir / "ARacing.exe"
    if not exe.exists():
        shutil.rmtree(target_dir, ignore_errors=True)
        raise HistoryError("便携包中未找到 ARacing.exe，安装包可能损坏。")

    _write_compatible_config(version, app_dir, target_dir, current_raw)
    marker.write_text(
        json.dumps(
            {
                "version": version.version,
                "sha256": asset.sha256,
                "installed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "archive": str(archive),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    if progress:
        progress("完成", 1, 1)
    return exe


def launch_version(exe: Path, version: HistoryVersion | None = None) -> subprocess.Popen:
    args = list(version.launch_args) if version is not None else ["gui"]
    return subprocess.Popen([str(exe), *args], cwd=str(exe.parent))


def remove_version(version: str) -> bool:
    target = install_dir(version)
    if not target.exists():
        return False
    shutil.rmtree(target)
    return True


def download_version(version: HistoryVersion, progress: Progress | None = None) -> Path:
    asset = version.portable or version.setup
    if asset is None:
        raise HistoryError("该版本没有可下载的安装包。")
    archive = _download_asset(asset, progress)
    _verify_file(archive, asset)
    return archive


def _download_asset(asset: HistoryAsset, progress: Progress | None) -> Path:
    if not asset.url or not asset.name:
        raise HistoryError("下载信息不完整")
    ensure_user_dir()
    target = DOWNLOADS_DIR / asset.name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and _sha256(target) == asset.sha256:
        if progress:
            progress("已缓存", 1, 1)
        return target
    if target.exists():
        try:
            target.unlink()
        except OSError:
            pass

    urls = [asset.url]
    if asset.url.startswith(("http://", "https://")):
        urls += [prefix + asset.url for prefix in _MIRRORS]
    errors: list[str] = []
    for url in urls:
        temp = target.with_suffix(target.suffix + ".part")
        try:
            request = urllib.request.Request(url, headers={"User-Agent": _UA})
            with urllib.request.urlopen(request, timeout=30) as response:
                total = int(response.headers.get("Content-Length") or asset.size or 0)
                done = 0
                if progress:
                    progress("下载", 0, total)
                with temp.open("wb") as fh:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        fh.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress("下载", done, total)
            temp.replace(target)
            if progress:
                progress("下载完成", 1, 1)
            return target
        except Exception as exc:
            errors.append(f"{url}: {exc}")
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
    raise HistoryError("下载失败，请检查网络或改用 Releases 手动下载。\n" + "\n".join(errors[-3:]))


def _verify_file(path: Path, asset: HistoryAsset) -> None:
    actual_size = path.stat().st_size
    if asset.size and actual_size != asset.size:
        try:
            path.unlink()
        except OSError:
            pass
        raise HistoryError(
            f"文件大小不一致（期望 {asset.size}，实际 {actual_size}），已删除。"
        )
    if asset.sha256:
        actual = _sha256(path)
        if actual != asset.sha256:
            try:
                path.unlink()
            except OSError:
                pass
            raise HistoryError("SHA256 校验失败，文件可能被篡改或下载不完整，已删除。")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_zip(archive: Path, target: Path) -> None:
    try:
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in Path(name).parts:
                    raise HistoryError(f"压缩包包含不安全路径: {name}")
            zf.extractall(target)
    except zipfile.BadZipFile as exc:
        raise HistoryError(f"压缩包损坏: {exc}") from exc


def _write_compatible_config(
    version: HistoryVersion,
    app_dir: str | Path,
    target_dir: Path,
    current_raw: dict | None = None,
) -> None:
    """按目标版本结构合并当前设置，生成该版本可读的 config.yaml。"""
    app_dir = Path(app_dir)
    schema_path = (app_dir / "history" / version.config) if version.config else None
    if schema_path is None or not schema_path.exists():
        schema_path = target_dir / "config.yaml"
    if not schema_path.exists():
        return
    try:
        schema = read_yaml_mapping(schema_path)
        current = current_raw if current_raw is not None else read_effective(app_dir)
        merged = deep_merge(schema, prune_to_schema(current, schema))
    except ConfigError:
        return

    body = yaml.safe_dump(merged, allow_unicode=True, sort_keys=False, default_flow_style=False)
    header = (
        f"# ARacing v{version.version} 兼容配置\n"
        "# 由当前版本的设置自动生成；仅保留该历史版本支持的字段。\n\n"
    )
    (target_dir / "config.yaml").write_text(header + body, encoding="utf-8", newline="\n")


def _version_key(text: str) -> tuple[int, int, int]:
    parts = []
    for piece in str(text).lstrip("v").split(".")[:3]:
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)  # type: ignore[return-value]
