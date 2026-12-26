"""Updates the app from the releases of your private GitHub repository."""
import hashlib
import json
import re
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from src import __version__
from src.updater import version_tuple

API = "https://api.github.com"
ASSET = "MediaFetch-Setup.exe"


@dataclass
class Release:
    version: str
    asset_url: str
    digest: str  # "sha256:..." or empty
    size: int


def clean_repo(text: str) -> str:
    """Accepts 'owner/name' or a github.com address."""
    text = re.sub(r"^https?://github\.com/", "", text.strip()).strip("/").removesuffix(".git")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", text):
        raise ValueError("Write the repository as username/repository.")
    return text


def _open(url: str, token: str, accept: str):
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "MediaFetch"})
    # "Unredirected" keeps the token away from the file server GitHub redirects to.
    request.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        return urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as error:
        messages = {
            401: "GitHub rejected the token. It may have expired.",
            403: "GitHub refused the request. Check the token's access, or try again later.",
            404: "Nothing found. Check the repository name, the token's access and that a release exists.",
        }
        raise RuntimeError(messages.get(error.code, f"GitHub error {error.code}.")) from error


def check(repo: str, token: str) -> Release | None:
    """The newer release, or None if this version is current."""
    url = f"{API}/repos/{clean_repo(repo)}/releases/latest"
    with _open(url, token, "application/vnd.github+json") as response:
        data = json.load(response)
    version = str(data.get("tag_name", "")).lstrip("vV")
    if version_tuple(version) <= version_tuple(__version__):
        return None
    for asset in data.get("assets", []):
        if asset.get("name") == ASSET:
            return Release(version, asset["url"], asset.get("digest") or "", asset.get("size") or 0)
    raise RuntimeError(f"Version {version} is still being built. Try again in a few minutes.")


def download(release: Release, token: str) -> Path:
    """Download the installer and verify it."""
    target = Path(tempfile.mkdtemp(prefix="MediaFetch-update-")) / ASSET
    digest, size = hashlib.sha256(), 0
    with _open(release.asset_url, token, "application/octet-stream") as response, \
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
