# MediaFetch

A Windows desktop interface for yt-dlp. Private project.

## Install
Download `MediaFetch-Setup.exe` from the repository's **Releases** page and run it.

## In-app updates
1. On GitHub: Settings, Developer settings, Fine-grained tokens, Generate new token.
2. Repository access: only this repository. Permissions: Contents, Read-only.
3. In MediaFetch: Settings, App updates. Enter `username/repository` and the token.

Never put the token in the project files. Create a new one when it expires.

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
    git clone https://github.com/YOUR-USERNAME/MediaFetch.git
Run `git pull` before you start and `git push` when you finish.

## Progress
- [x] Interface, clipboard, downloads, queue, trimming, history, settings
- [x] FFmpeg and Deno bundled, installer
- [x] GitHub Actions
- [x] In-app updates
- [x] Playlists, retry, notifications, trim previews, drag and drop, history search
- [x] Tray background mode, popup at the mouse, quick download
