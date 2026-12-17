#!/bin/bash
# Copies the app to ~/Applications and installs a LaunchAgent (fallback for the in-app "Start at login" item).
set -euo pipefail
cd "$(dirname "$0")"
test -d build/StudyWallpaper.app || { echo "run ./build.sh first" >&2; exit 1; }
DEST="$HOME/Applications/StudyWallpaper.app"
mkdir -p "$HOME/Applications" "$HOME/Library/LaunchAgents"
pkill -x StudyWallpaper || true
rm -rf "$DEST"; cp -R build/StudyWallpaper.app "$DEST"
PLIST="$HOME/Library/LaunchAgents/local.study.wallpaper.plist"
sed "s|__EXE__|$DEST/Contents/MacOS/StudyWallpaper|" launchagent/local.study.wallpaper.plist > "$PLIST"
plutil -lint "$PLIST"
launchctl bootout "gui/$(id -u)/local.study.wallpaper" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "installed; running now and at every login. Remove: launchctl bootout gui/$(id -u)/local.study.wallpaper && rm $PLIST"
