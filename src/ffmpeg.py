"""Finds the helper programs: the bin folder (in the project or inside the EXE), then PATH."""
import os
import shutil
import sys
from pathlib import Path


def _bin() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "bin"


def deno_path() -> str | None:
    """JavaScript runtime that yt-dlp needs for YouTube."""
    bundled = _bin() / ("deno.exe" if os.name == "nt" else "deno")
    if bundled.is_file():
        return str(bundled)
    try:
        import deno  # installed by requirements.txt when running from source

        return deno.find_deno_bin()
    except (ImportError, FileNotFoundError):
        return shutil.which("deno")


def ffmpeg_folder() -> str | None:
    suffix = ".exe" if os.name == "nt" else ""
    if all((_bin() / f"{name}{suffix}").is_file() for name in ("ffmpeg", "ffprobe")):
        return str(_bin())
    found = shutil.which("ffmpeg")
    if found and shutil.which("ffprobe"):
        return str(Path(found).parent)
    return None
