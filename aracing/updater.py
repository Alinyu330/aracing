"""更新检查与安装包下载（下载后由界面确认安装）。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

REPO_SLUG = "Alinyu330/aracing"
_SITE = "https://aracing.formatforge.asia"
_MIRROR = "https://gh-proxy.com/"
_USER_AGENT = "ARacing-Updater/1.0"

_STATIC_SOURCES = (
    f"{_SITE}/update.json",
    f"https://raw.githubusercontent.com/{REPO_SLUG}/main/update.json",
    f"{_MIRROR}https://raw.githubusercontent.com/{REPO_SLUG}/main/update.json",
    f"https://ghproxy.net/https://raw.githubusercontent.com/{REPO_SLUG}/main/update.json",
)
_API_SOURCES = (
    f"https://api.github.com/repos/{REPO_SLUG}/releases/latest",
    f"{_MIRROR}https://api.github.com/repos/{REPO_SLUG}/releases/latest",
)


class UpdateError(RuntimeError):
    """更新检查失败。"""


@dataclass(slots=True)
class UpdateInfo:
    version: str
    release_url: str
    download_url: str = ""
    mirror_url: str = ""
    notes: str = ""
    published_at: str = ""
    sha256: str = ""
    size: int = 0


def parse_version(text: str) -> tuple[int, int, int]:
    cleaned = str(text).strip().lower().lstrip("v")
    cleaned = re.split(r"[-+]", cleaned, maxsplit=1)[0]
    numbers = [int(part) for part in re.findall(r"\d+", cleaned)[:3]]
    while len(numbers) < 3:
        numbers.append(0)
    return tuple(numbers)  # type: ignore[return-value]


def is_newer(current: str, latest: str) -> bool:
    return parse_version(latest) > parse_version(current)


def _fetch_json(url: str, timeout: float) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read().decode("utf-8", errors="replace")
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("响应不是 JSON 对象")
    return data


def _parse_static(data: dict) -> UpdateInfo | None:
    version = str(data.get("version", "")).strip()
    release_url = str(data.get("release_url", "")).strip()
    if not version or not release_url:
        return None
    download_url = str(data.get("download_url", "")).strip()
    mirror_url = str(data.get("mirror_url", "")).strip()
    if release_url.startswith("/"):
        release_url = _SITE + release_url
    if download_url.startswith("/"):
        download_url = _SITE + download_url
    if download_url and not mirror_url:
        mirror_url = _MIRROR + download_url
    return UpdateInfo(
        version=version.lstrip("v"),
        release_url=release_url,
        download_url=download_url,
        mirror_url=mirror_url,
        notes=str(data.get("notes", "")),
        published_at=str(data.get("published_at", "")),
        sha256=str(data.get("sha256", "")).strip().lower(),
        size=int(data.get("size", 0) or 0),
    )


def _parse_api(data: dict) -> UpdateInfo | None:
    tag = str(data.get("tag_name", "")).strip()
    release_url = str(data.get("html_url", "")).strip()
    if not tag or not release_url:
        return None
    download_url = ""
    sha256 = ""
    size = 0
    for asset in data.get("assets", []) or []:
        name = str(asset.get("name", "")).lower()
        if name.endswith(".exe") and "setup" in name:
            download_url = str(asset.get("browser_download_url", ""))
            digest = str(asset.get("digest", "") or "")
            if digest.startswith("sha256:"):
                sha256 = digest.split(":", 1)[1].strip().lower()
            size = int(asset.get("size", 0) or 0)
            break
    if not download_url:
        for asset in data.get("assets", []) or []:
            name = str(asset.get("name", "")).lower()
            if name.endswith(".exe"):
                download_url = str(asset.get("browser_download_url", ""))
                digest = str(asset.get("digest", "") or "")
                if digest.startswith("sha256:"):
                    sha256 = digest.split(":", 1)[1].strip().lower()
                size = int(asset.get("size", 0) or 0)
                break
    mirror_url = (_MIRROR + download_url) if download_url else ""
    return UpdateInfo(
        version=tag.lstrip("v"),
        release_url=release_url,
        download_url=download_url,
        mirror_url=mirror_url,
        notes=str(data.get("body", "")),
        published_at=str(data.get("published_at", "")),
        sha256=sha256,
        size=size,
    )


def check_for_update(current_version: str, timeout: float = 5.0) -> UpdateInfo | None:
    """返回比 current_version 更新的版本；已是最新返回 None；全部源失败抛 UpdateError。"""
    candidates: list[UpdateInfo] = []
    errors: list[str] = []

    for url in _STATIC_SOURCES:
        try:
            info = _parse_static(_fetch_json(url, timeout))
            if info:
                candidates.append(info)
                break
        except Exception as exc:
            errors.append(f"{url}: {exc}")

    for url in _API_SOURCES:
        try:
            info = _parse_api(_fetch_json(url, timeout))
            if info:
                candidates.append(info)
                break
        except Exception as exc:
            errors.append(f"{url}: {exc}")

    if not candidates:
        raise UpdateError("; ".join(errors[-3:]) or "没有可用的更新源")

    latest = max(candidates, key=lambda info: parse_version(info.version))
    if is_newer(current_version, latest.version):
        return latest
    return None


def download_update(
    url: str,
    dest: str | Path,
    expected_sha256: str = "",
    progress: Callable[[int, int], None] | None = None,
    timeout: float = 30.0,
) -> Path:
    """下载安装包到 dest，校验 SHA256，返回最终路径。"""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix(dest.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    hasher = hashlib.sha256()
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            length = int(response.headers.get("Content-Length") or 0)
            with open(temp, "wb") as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    hasher.update(chunk)
                    total += len(chunk)
                    if progress is not None:
                        progress(total, length)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    digest = hasher.hexdigest().lower()
    if expected_sha256 and digest != expected_sha256.strip().lower():
        temp.unlink(missing_ok=True)
        raise UpdateError("安装包 SHA256 校验失败，已删除下载文件")
    os.replace(temp, dest)
    return dest
