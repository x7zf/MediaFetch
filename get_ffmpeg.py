"""Downloads FFmpeg (64-bit, for Windows, Linux or Intel Macs) into the bin folder."""
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# The "shared" build keeps the code in DLLs, so it is much smaller than the static one.
URL = ("https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
       "ffmpeg-master-latest-win64-gpl-shared.zip")


LINUX_URL = URL.replace("win64-gpl-shared.zip", "linux64-gpl.tar.xz")


def linux(target: Path, temp: Path) -> None:
    archive = temp / "ffmpeg.tar.xz"
    with urllib.request.urlopen(LINUX_URL) as response, archive.open("wb") as output:
        shutil.copyfileobj(response, output)
    names = {"ffmpeg": "ffmpeg", "ffprobe": "ffprobe", "LICENSE.txt": "FFMPEG-LICENSE.txt"}
    found = set()
    with tarfile.open(archive) as files:
        for member in files:
            name = member.name.rsplit("/", 1)[-1]
            if member.isfile() and name in names:
                with files.extractfile(member) as source, (target / names[name]).open("wb") as output:
                    shutil.copyfileobj(source, output)
                (target / names[name]).chmod(0o755)
                found.add(name)
    if not {"ffmpeg", "ffprobe"} <= found:
        raise SystemExit("The archive did not contain ffmpeg and ffprobe.")


# Static builds for Intel Macs, linked from ffmpeg.org. Homebrew no longer provides these.
MAC_URL = "https://evermeet.cx/ffmpeg/getrelease/{}/zip"
GPL_URL = "https://raw.githubusercontent.com/FFmpeg/FFmpeg/master/COPYING.GPLv3"


def _get(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "MediaFetch build"})
    with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as output:
        shutil.copyfileobj(response, output)


def mac_intel(target: Path, temp: Path) -> None:
    for name in ("ffmpeg", "ffprobe"):
        archive = temp / f"{name}.zip"
        _get(MAC_URL.format(name), archive)
        with zipfile.ZipFile(archive) as files:
            (target / name).write_bytes(files.read(name))
        (target / name).chmod(0o755)
    _get(GPL_URL, temp / "gpl.txt")
    (target / "FFMPEG-LICENSE.txt").write_text(
        "FFmpeg static build from https://evermeet.cx/ffmpeg/, source: https://ffmpeg.org\n\n"
        + (temp / "gpl.txt").read_text(encoding="utf-8"), encoding="utf-8")


def main() -> None:
    target = Path(__file__).resolve().parent / "bin"
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        print("Downloading FFmpeg (large file, this can take a few minutes)...")
        if os.name != "nt":
            (mac_intel if sys.platform == "darwin" else linux)(target, Path(temp))
            print(f"Done. FFmpeg is in {target}")
            return
        archive = Path(temp) / "ffmpeg.zip"
        with urllib.request.urlopen(URL) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        with zipfile.ZipFile(archive) as files:
            wanted = {}
            for entry in files.namelist():
                parts = entry.split("/")
                name = parts[-1]
                if len(parts) >= 2 and parts[-2] == "bin" and (
                        name in ("ffmpeg.exe", "ffprobe.exe") or name.endswith(".dll")):
                    wanted[name] = entry
                elif name == "LICENSE.txt":
                    wanted["FFMPEG-LICENSE.txt"] = entry
            if not {"ffmpeg.exe", "ffprobe.exe"} <= wanted.keys():
                raise SystemExit("The archive did not contain ffmpeg.exe and ffprobe.exe.")
            for old in [*target.glob("*.dll"), target / "ffmpeg.exe", target / "ffprobe.exe"]:
                old.unlink(missing_ok=True)
            for name, entry in wanted.items():
                with files.open(entry) as source, (target / name).open("wb") as output:
                    shutil.copyfileobj(source, output)
    print(f"Done. FFmpeg is in {target}")


if __name__ == "__main__":
    main()
