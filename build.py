"""Builds the app and its installer. Run it through build.bat on Windows.

Results: dist/MediaFetch/ (the app) and dist/MediaFetch-Setup.exe (installer).
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from src import __version__

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "bin"
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""


def run(*command) -> None:
    subprocess.run([str(part) for part in command], cwd=ROOT, check=True)


def prepare_bin() -> list[Path]:
    """Make sure FFmpeg and Deno are in bin/ and return the files to bundle."""
    BIN.mkdir(exist_ok=True)
    if WINDOWS:
        ffmpeg_ready = (BIN / "ffmpeg.exe").is_file() and any(BIN.glob("avcodec-*.dll"))
        ffmpeg_ready = ffmpeg_ready and (BIN / "FFMPEG-LICENSE.txt").is_file()
        if not ffmpeg_ready:
            run(sys.executable, ROOT / "get_ffmpeg.py")
    else:
        for name in ("ffmpeg", "ffprobe"):
            found = shutil.which(name)
            if not found:
                raise SystemExit(f"{name} is not installed.")
            shutil.copy2(found, BIN / name)

    import deno

    shutil.copy2(deno.find_deno_bin(), BIN / f"deno{EXE}")
    return sorted(p for p in BIN.iterdir() if p.is_file())


def find_inno_setup() -> str | None:
    found = shutil.which("iscc")
    if found:
        return found
    roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")]
    if os.environ.get("LOCALAPPDATA"):
        roots.append(os.path.join(os.environ["LOCALAPPDATA"], "Programs"))
    for root in filter(None, roots):
        for version in (7, 6):
            path = Path(root) / f"Inno Setup {version}" / "ISCC.exe"
            if path.is_file():
                return str(path)
    return None


# Parts of Qt that MediaFetch never uses.
UNUSED = [
    "opengl32sw.dll", "translations", "Qt6Quick*.dll", "Qt6Qml*.dll", "Qt6Pdf.dll",
    "Qt6VirtualKeyboard.dll", "plugins/platforminputcontexts", "plugins/imageformats/qpdf.dll",
    "plugins/networkinformation", "plugins/tls", "plugins/generic",
]


def prune(app: Path) -> None:
    saved = 0
    for pattern in UNUSED:
        for path in (app / "_internal" / "PySide6").glob(pattern):
            files = [path] if path.is_file() else [f for f in path.rglob("*") if f.is_file()]
            saved += sum(f.stat().st_size for f in files)
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    print(f"Removed unused Qt files: {saved / 1024 ** 2:.0f} MB")


def main() -> None:
    shutil.rmtree(ROOT / "dist", ignore_errors=True)  # no leftovers from older builds
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--name", "MediaFetch", "--windowed", "--onedir",
        "--icon", ROOT / "assets" / "icon.ico",
        "--collect-all", "yt_dlp",
        "--collect-all", "yt_dlp_ejs",
        "--copy-metadata", "yt-dlp",  # lets the updater compare versions
    ]
    for file in prepare_bin():
        command += ["--add-binary", f"{file}{os.pathsep}bin"]
    run(*command, ROOT / "main.py")

    prune(ROOT / "dist" / "MediaFetch")
    output = ROOT / "dist" / "MediaFetch" / f"MediaFetch{EXE}"
    print("\nChecking the built app...")
    with tempfile.TemporaryDirectory() as temp:
        report = Path(temp) / "selftest.txt"
        result = subprocess.run([str(output), "--selftest", str(report)], timeout=300)
        print(report.read_text(encoding="utf-8") if report.is_file() else "No report written.")
    if result.returncode != 0:
        raise SystemExit("BUILD FAILED the self-test.")
    print(f"App built: {output}")

    if not WINDOWS:
        return
    compiler = find_inno_setup()
    if not compiler:
        raise SystemExit("Inno Setup was not found. Install it with:\n"
                         "    winget install -e --id JRSoftware.InnoSetup\n"
                         "then run build.bat again.")
    print("\nCreating the installers...")
    for extra, name in (([], "MediaFetch-Setup.exe"), (["/DLite"], "MediaFetch-Update-r1.exe")):
        run(compiler, "/Qp", f"/DAppVersion={__version__}", *extra, ROOT / "installer.iss")
        setup = ROOT / "dist" / name
        print(f"Build OK: {setup}  ({setup.stat().st_size / 1024 ** 2:.0f} MB)")


if __name__ == "__main__":
    main()
