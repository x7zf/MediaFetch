#!/usr/bin/env bash
# Run by GitHub Actions: install the package, self-test, start in the background, quit.
set -euo pipefail
work="$(mktemp -d)"
if [ "$(uname)" = "Darwin" ]; then
    brew uninstall --ignore-dependencies ffmpeg 2>/dev/null || true   # the app must not need it
    hdiutil attach dist/*.dmg -mountpoint "$work/dmg" -nobrowse >/dev/null
    cp -R "$work/dmg/MediaFetch.app" "$work/"
    hdiutil detach "$work/dmg" >/dev/null
    apps=("$work/MediaFetch.app/Contents/MacOS/MediaFetch")
    data="$HOME/Library/Application Support/MediaFetch"
    autostart="$HOME/Library/LaunchAgents/io.github.x7zf.mediafetch.plist"
else
    sudo apt-get install -y ./dist/MediaFetch-Linux-amd64.deb >/dev/null
    chmod +x dist/*.AppImage
    export APPIMAGE_EXTRACT_AND_RUN=1
    apps=(/usr/bin/mediafetch "$PWD/dist/MediaFetch-Linux-x86_64.AppImage")
    data="${XDG_DATA_HOME:-$HOME/.local/share}/MediaFetch"
    autostart="$HOME/.config/autostart/mediafetch.desktop"
fi
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"

for app in "${apps[@]}"; do
    echo "== $app"
    "$app" --selftest "$work/report.txt" || { cat "$work/report.txt"; exit 1; }
    cat "$work/report.txt"

    mkdir -p "$data"
    echo '{"autostart": true, "check_updates": false}' > "$data/settings.json"
    rm -f "$autostart"
    "$app" --background > "$work/app.log" 2>&1 &
    pid=$!
    sleep 20
    kill -0 $pid || { echo "The app stopped"; cat "$work/app.log"; exit 1; }
    test -f "$autostart" || { echo "No startup entry"; exit 1; }
    "$app" --quit
    sleep 5
    if kill -0 $pid 2>/dev/null; then echo "The app did not quit"; cat "$work/app.log"; exit 1; fi
    cat "$work/app.log"
done
echo "Package test passed"
