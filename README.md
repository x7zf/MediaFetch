# MediaFetch

A desktop interface for yt-dlp on Windows, Linux and macOS. See `THIRD_PARTY_NOTICES.md` for bundled software.

## Install
Download the file for your system from the **Releases** page.

| System | File | How to install |
|---|---|---|
| Windows | `MediaFetch-Setup.exe` | Run it |
| Ubuntu, Debian, Mint | `MediaFetch-Linux-amd64.deb` | `sudo apt install ./MediaFetch-Linux-amd64.deb` |
| Other Linux | `MediaFetch-Linux-x86_64.AppImage` | `chmod +x` the file, then run it |
| Mac with Apple silicon | `MediaFetch-macOS-AppleSilicon.dmg` | Drag MediaFetch to Applications |
| Mac with Intel | `MediaFetch-macOS-Intel.dmg` | Drag MediaFetch to Applications |

`MediaFetch-Update-r1.exe` is used by the Windows app to update itself; you do not need it.

The Mac app is not signed by Apple. After the first blocked start, open
System Settings, Privacy & Security, and choose **Open Anyway**. It needs macOS 15 or newer.

On Linux with Wayland, links may only be noticed while MediaFetch is in front.
GNOME needs the AppIndicator extension to show the tray icon.

## Updates
On Windows, MediaFetch installs new versions by itself. On Linux and macOS it tells you
about them and opens the download page.
This can be turned off under Settings, App updates.

## Run from source
    py -3.13 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python get_ffmpeg.py
    .venv\Scripts\python main.py

## Build the installer on your PC
    winget install -e --id JRSoftware.InnoSetup
    .\build.bat

The result is `dist\MediaFetch-Setup.exe`.
If the app will not start, check `%APPDATA%\MediaFetch\log.txt`.

## Publish a new version
1. Change `__version__` in `src/__init__.py`, for example to `1.0.1`.
2. Commit and push:

        git add .
        git commit -m "Version 1.0.1"
        git push

3. On GitHub: Releases, Draft a new release, new tag `v1.0.1`, Publish.
4. Wait for the build under Actions. The installer then appears on the release.

## Work on a second PC
    git clone https://github.com/x7zf/MediaFetch.git
Run `git pull` before you start and `git push` when you finish.

## Progress
- [x] Interface, clipboard, downloads, queue, trimming, history, settings
- [x] FFmpeg and Deno bundled, installer
- [x] GitHub Actions
- [x] In-app updates
- [x] Playlists, retry, notifications, trim previews, drag and drop, history search
- [x] Tray background mode, popup at the mouse, quick download
- [x] Floating progress bar, automatic updates, folders per website
