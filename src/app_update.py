"""Updates the app from the public GitHub releases. No account or token is needed."""
import hashlib
import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from src import __version__
from src.updater import version_tuple

API = "https://api.github.com"
REPO = "x7zf/YTDownloader"
ASSET = "MediaFetch-Setup.exe"


@dataclass
class Release:
    version: str
    asset_url: str
    digest: str  # "sha256:..." or empty
    size: int


def _open(url: str, accept: str):
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "MediaFetch"})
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
    for asset in data.get("assets", []):
        if asset.get("name") == ASSET:
            return Release(version, asset["url"], asset.get("digest") or "", asset.get("size") or 0)
    raise RuntimeError(f"Version {version} is still being built. Try again in a few minutes.")


def download(release: Release) -> Path:
    """Download the installer and verify it."""
    target = Path(tempfile.mkdtemp(prefix="MediaFetch-update-")) / ASSET
    digest, size = hashlib.sha256(), 0
    with _open(release.asset_url, "application/octet-stream") as response, \
            target.open("wb") as output:
        while chunk := response.read(1 << 20):
            output.write(chunk)
            digest.update(chunk)
            size += len(chunk)
    wrong_size = release.size and size != release.size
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
