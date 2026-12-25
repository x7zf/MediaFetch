"""Updates yt-dlp without pip, so it also works inside the finished EXE.

The new version is downloaded from PyPI into the user's AppData folder and is
used instead of the built-in one from the next start.
"""
import hashlib
import importlib.metadata
import json
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from PySide6.QtCore import QStandardPaths

PYPI = "https://pypi.org/pypi/{}/json"


def _root() -> Path:
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    return Path(folder) / "yt-dlp"


def version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text))


def _bundled_version() -> str | None:
    try:
        return importlib.metadata.version("yt-dlp")
    except importlib.metadata.PackageNotFoundError:
        return None


def _downloaded_version() -> str | None:
    try:
        version = (_root() / "current.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return version if (_root() / version / "yt_dlp").is_dir() else None


def activate() -> None:
    """Call once at startup, before yt_dlp is imported."""
    downloaded, bundled = _downloaded_version(), _bundled_version()
    if downloaded and (not bundled or version_tuple(downloaded) > version_tuple(bundled)):
        sys.path.insert(0, str(_root() / downloaded))


def installed_version() -> str:
    """The newest version on this PC, including one waiting for a restart."""
    # Read from the package information, because importing yt_dlp would slow startup.
    versions = [v for v in (_bundled_version(), _downloaded_version()) if v]
    if not versions:
        from yt_dlp.version import __version__

        return __version__
    return max(versions, key=version_tuple)


def _metadata(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=20) as response:
        return json.load(response)


def latest_version() -> str | None:
    """The newer version that can be installed, or None if up to date."""
    latest = _metadata(PYPI.format("yt-dlp"))["info"]["version"]
    return latest if version_tuple(latest) > version_tuple(installed_version()) else None


def _unpack_wheel(files: list[dict], target: Path, temp: Path) -> None:
    wheel = next(f for f in files if f["filename"].endswith("-py3-none-any.whl"))
    archive = temp / wheel["filename"]
    with urllib.request.urlopen(wheel["url"], timeout=60) as response, archive.open("wb") as output:
        shutil.copyfileobj(response, output)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != wheel["digests"]["sha256"]:
        raise RuntimeError("The downloaded file is damaged. Please try again.")
    with zipfile.ZipFile(archive) as package:
        package.extractall(target)


def install_latest() -> str:
    """Download the newest yt-dlp (and its matching helper scripts)."""
    release = _metadata(PYPI.format("yt-dlp"))
    version = release["info"]["version"]
    root = _root()
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as temp_name:
        temp = Path(temp_name)
        staging = temp / "package"
        _unpack_wheel(release["urls"], staging, temp)
        for requirement in release["info"].get("requires_dist") or []:
            match = re.match(r"yt-dlp-ejs==([\d.]+)", requirement)
            if match:
                helper = _metadata(f"https://pypi.org/pypi/yt-dlp-ejs/{match[1]}/json")
                _unpack_wheel(helper["urls"], staging, temp)
        target = root / version
        shutil.rmtree(target, ignore_errors=True)
        staging.rename(target)
    (root / "current.txt").write_text(version, encoding="utf-8")
    return version
