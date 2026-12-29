"""Builds the app and its installer for the system it runs on.

Windows (use build.bat): dist/MediaFetch-Setup.exe and MediaFetch-Update-r1.exe
Linux: dist/MediaFetch-Linux-x86_64.AppImage and MediaFetch-Linux-amd64.deb
macOS: dist/MediaFetch-macOS-<processor>.dmg
"""
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from src import __version__

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "bin"
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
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
    elif MAC and platform.machine() == "arm64":
        for name in ("ffmpeg", "ffprobe"):
            found = shutil.which(name)
            if not found:
                raise SystemExit(f"{name} is not installed. Install it with: brew install ffmpeg")
            shutil.copy2(found, BIN / name)  # PyInstaller collects the libraries it needs
        prefix = Path(shutil.which("ffmpeg")).resolve().parent.parent
        texts = sorted(prefix.glob("COPYING*")) + sorted(prefix.glob("LICENSE*"))
        (BIN / "FFMPEG-LICENSE.txt").write_text(
            "FFmpeg from Homebrew (https://formulae.brew.sh/formula/ffmpeg).\n\n"
            + "\n\n".join(t.read_text(errors="replace") for t in texts), encoding="utf-8")
    elif not all((BIN / n).is_file() for n in ("ffmpeg", "ffprobe", "FFMPEG-LICENSE.txt")):
        run(sys.executable, ROOT / "get_ffmpeg.py")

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


DESKTOP = """[Desktop Entry]
Type=Application
Name=MediaFetch
Comment=Download video and audio
Exec=mediafetch
Icon=mediafetch
Terminal=false
Categories=AudioVideo;Network;
StartupWMClass=MediaFetch
"""


def size_of(path: Path) -> str:
    return f"Build OK: {path}  ({path.stat().st_size / 1024 ** 2:.0f} MB)"


def linux_icon(target: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    image = QImage(str(ROOT / "assets" / "icon.ico"))
    image = image.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    if not image.save(str(target), "PNG"):
        raise SystemExit("Could not create the icon.")


def package_linux(app: Path) -> None:
    dist = ROOT / "dist"
    with tempfile.TemporaryDirectory() as temp_name:
        temp = Path(temp_name)
        # .deb package for Debian, Ubuntu, Mint and similar
        deb = temp / "deb"
        for folder in ("DEBIAN", "opt", "usr/bin", "usr/share/applications",
                       "usr/share/icons/hicolor/256x256/apps"):
            (deb / folder).mkdir(parents=True, exist_ok=True)
        shutil.copytree(app, deb / "opt" / "mediafetch", symlinks=True)
        shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", deb / "opt" / "mediafetch")
        (deb / "usr/bin/mediafetch").symlink_to("/opt/mediafetch/MediaFetch")
        (deb / "usr/share/applications/mediafetch.desktop").write_text(DESKTOP, encoding="utf-8")
        linux_icon(deb / "usr/share/icons/hicolor/256x256/apps/mediafetch.png")
        (deb / "DEBIAN/control").write_text(
            f"Package: mediafetch\nVersion: {__version__}\nArchitecture: amd64\n"
            "Maintainer: x7zf <x7zf@users.noreply.github.com>\nSection: video\nPriority: optional\n"
            "Depends: libc6, libegl1, libgl1, libfontconfig1, libdbus-1-3, libxkbcommon-x11-0, "
            "libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1\n"
            "Description: Download video and audio with yt-dlp\n", encoding="utf-8")
        package = dist / "MediaFetch-Linux-amd64.deb"
        run("dpkg-deb", "--root-owner-group", "--build", deb, package)
        print(size_of(package))

        # AppImage: one file that runs on most distributions without installing
        appdir = temp / "MediaFetch.AppDir"
        shutil.copytree(app, appdir / "app", symlinks=True)
        shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", appdir / "app")
        (appdir / "AppRun").symlink_to("app/MediaFetch")
        (appdir / "mediafetch.desktop").write_text(DESKTOP, encoding="utf-8")
        linux_icon(appdir / "mediafetch.png")
        tool = temp / "appimagetool"
        urllib.request.urlretrieve(
            "https://github.com/AppImage/appimagetool/releases/download/continuous/"
            "appimagetool-x86_64.AppImage", tool)
        tool.chmod(0o755)
        image = dist / "MediaFetch-Linux-x86_64.AppImage"
        subprocess.run([str(tool), "--appimage-extract-and-run", str(appdir), str(image)],
                       check=True, env=dict(os.environ, ARCH="x86_64"))
        print(size_of(image))


def package_mac() -> None:
    dist = ROOT / "dist"
    chip = "AppleSilicon" if platform.machine() == "arm64" else "Intel"
    image = dist / f"MediaFetch-macOS-{chip}.dmg"
    with tempfile.TemporaryDirectory() as temp_name:
        temp = Path(temp_name)
        shutil.copytree(dist / "MediaFetch.app", temp / "MediaFetch.app", symlinks=True)
        (temp / "Applications").symlink_to("/Applications")  # drag the app onto this
        shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", temp)
        run("hdiutil", "create", "-volname", "MediaFetch", "-srcfolder", temp,
            "-ov", "-format", "UDZO", image)
    print(size_of(image))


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
    if MAC:
        command += ["--osx-bundle-identifier", "io.github.x7zf.mediafetch"]
    for file in prepare_bin():
        command += ["--add-binary", f"{file}{os.pathsep}bin"]
    run(*command, ROOT / "main.py")

    app = ROOT / "dist" / "MediaFetch"
    output = app / f"MediaFetch{EXE}"
    if WINDOWS:
        prune(app)
    elif MAC:
        output = ROOT / "dist" / "MediaFetch.app" / "Contents" / "MacOS" / "MediaFetch"
    print("\nChecking the built app...")
    with tempfile.TemporaryDirectory() as temp:
        report = Path(temp) / "selftest.txt"
        result = subprocess.run([str(output), "--selftest", str(report)], timeout=300)
        print(report.read_text(encoding="utf-8") if report.is_file() else "No report written.")
    if result.returncode != 0:
        raise SystemExit("BUILD FAILED the self-test.")
    print(f"App built: {output}")

    if MAC:
        package_mac()
        return
    if not WINDOWS:
        package_linux(app)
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
