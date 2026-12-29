"""Checks that the bundled tools work. Used after building: MediaFetch.exe --selftest."""
import os
import subprocess
from pathlib import Path

from src import __version__
from src.ffmpeg import deno_path, ffmpeg_folder


def run(report_path: str) -> int:
    lines, ok = [f"MediaFetch {__version__}"], True

    def check(name, function):
        nonlocal ok
        try:
            lines.append(f"OK    {name}: {function()}")
        except Exception as error:
            ok = False
            lines.append(f"FAIL  {name}: {error}")

    def tool(path, argument):
        if not path:
            raise RuntimeError("not found")
        result = subprocess.run(
            [str(path), argument], capture_output=True, text=True, timeout=60, check=True,
            stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return f"{result.stdout.splitlines()[0]}  [{path}]"

    folder, suffix = ffmpeg_folder(), ".exe" if os.name == "nt" else ""
    for name in ("ffmpeg", "ffprobe"):
        check(name, lambda: tool(folder and Path(folder) / f"{name}{suffix}", "-version"))
    check("deno", lambda: tool(deno_path(), "--version"))

    def yt_dlp_version():
        import yt_dlp
        import yt_dlp_ejs  # noqa: F401  (needed for YouTube)

        return f"{yt_dlp.version.__version__}  [{yt_dlp.__file__}]"

    check("yt-dlp", yt_dlp_version)

    def interface():
        from PySide6.QtGui import QImageReader
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        import ui.main_window  # noqa: F401  (loads every part of the interface)

        formats = {bytes(f).decode() for f in QImageReader.supportedImageFormats()}
        missing = {"jpg", "png", "webp", "ico", "svg"} - formats
        if missing:
            raise RuntimeError(f"missing image formats: {sorted(missing)}")
        return app.platformName()

    check("interface", interface)

    def secure_connection():
        import urllib.request

        with urllib.request.urlopen("https://pypi.org/simple/yt-dlp/", timeout=30) as response:
            return response.status

    check("https", secure_connection)
    Path(report_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if ok else 1
