"""Updates the app from the public GitHub releases. No account or token is needed."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from src import __version__
from src.updater import version_tuple

API = "https://api.github.com"
REPO = "x7zf/MediaFetch"
ASSET = "MediaFetch-Setup.exe"
# Small installer without FFmpeg and Deno. Raise the number (also in installer.iss)
# when a release needs newer copies of them, so old installs take the full installer.
UPDATE_ASSET = "MediaFetch-Update-r1.exe"
CAN_INSTALL = os.name == "nt"  # elsewhere the download page is opened instead
CONNECTIONS = 4


@dataclass
class Release:
    version: str
    asset_url: str
    digest: str  # "sha256:..." or empty
    size: int


def _open(url: str, accept: str, extra: dict | None = None):
    headers = {"Accept": accept, "User-Agent": "MediaFetch", **(extra or {})}
    request = urllib.request.Request(url, headers=headers)
    try:
        return urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as error:
        messages = {
            403: "GitHub is limiting requests right now. Try again later.",
            404: "No published release was found.",
        }
        raise RuntimeError(messages.get(error.code, f"GitHub error {error.code}.")) from error


def check() -> Release | None:
    """The newer release, or None if this version is current."""
    url = f"{API}/repos/{REPO}/releases/latest"
    with _open(url, "application/vnd.github+json") as response:
        data = json.load(response)
    version = str(data.get("tag_name", "")).lstrip("vV")
    if version_tuple(version) <= version_tuple(__version__):
        return None
    if not CAN_INSTALL:
        return Release(version, data.get("html_url") or f"https://github.com/{REPO}/releases", "", 0)
    assets = {a.get("name"): a for a in data.get("assets", [])}
    names = [UPDATE_ASSET, ASSET] if _has_bundled_tools() else [ASSET]
    for name in names:
        if name in assets:
            asset = assets[name]
            return Release(version, asset["url"], asset.get("digest") or "", asset.get("size") or 0)
    raise RuntimeError(f"Version {version} is still being built. Try again in a few minutes.")


def _has_bundled_tools() -> bool:
    folder = getattr(sys, "_MEIPASS", None)
    return bool(folder) and (Path(folder) / "bin" / "ffmpeg.exe").is_file()


def _fetch_range(url: str, target: Path, start: int, end: int) -> None:
    with _open(url, "application/octet-stream", {"Range": f"bytes={start}-{end}"}) as response:
        if response.status != 206:
            raise RuntimeError("The server does not allow downloading in parts.")
        with target.open("r+b") as output:
            output.seek(start)
            while chunk := response.read(1 << 18):
                output.write(chunk)


def _fetch(release: Release, target: Path) -> None:
    """Several connections at once if possible, otherwise one."""
    if release.size > 4 << 20:
        step = release.size // CONNECTIONS + 1
        try:
            with target.open("wb") as output:
                output.truncate(release.size)
            with ThreadPoolExecutor(CONNECTIONS) as pool:
                list(pool.map(lambda start: _fetch_range(
                    release.asset_url, target, start, min(start + step, release.size) - 1),
                    range(0, release.size, step)))
            return
        except (OSError, RuntimeError) as error:
            print(f"Downloading in one piece instead: {error}")
    with _open(release.asset_url, "application/octet-stream") as response, target.open("wb") as output:
        while chunk := response.read(1 << 20):
            output.write(chunk)


def download(release: Release) -> Path:
    """Download the installer and verify it."""
    target = Path(tempfile.mkdtemp(prefix="MediaFetch-update-")) / ASSET
    _fetch(release, target)
    digest = hashlib.sha256()
    with target.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    wrong_size = release.size and target.stat().st_size != release.size
    wrong_hash = release.digest and release.digest != f"sha256:{digest.hexdigest()}"
    if wrong_size or wrong_hash:
        target.unlink()
        raise RuntimeError("The downloaded installer is damaged. Please try again.")
    return target


def run_installer(path: Path, relaunch: str) -> None:
    """Start a silent install that reopens the app. relaunch: 'show' or 'background'."""
    command = [str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS",
               f"/RELAUNCH={relaunch}"]
    # Without this, a PyInstaller app started by its own updater reuses the old process settings.
    environment = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(command, env=environment, creationflags=flags, close_fds=True)
