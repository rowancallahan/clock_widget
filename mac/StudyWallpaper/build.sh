#!/bin/bash
# Builds StudyWallpaper.app into ~/Applications (macOS 13+, Xcode Command Line Tools or Xcode).
# usage: bash build.sh [WEB_DIR]    WEB_DIR = folder holding index.html + sprites/  (default: stage ../../scene/live/player.html + $SPRITES)
#   SPRITES=path/to/sprites  (folder with base.jpg, *.png strips, meta.json; default ../../scene/out/gpu/web/sprites)
set -euo pipefail
cd "$(dirname "$0")"
APP="$HOME/Applications/StudyWallpaper.app"
WEB="${1:-}"
if [ -z "$WEB" ]; then
  SPR="${SPRITES:-../../scene/out/gpu/web/sprites}"; [ -f "$SPR/meta.json" ] || { echo "no sprites at $SPR (set SPRITES= or pass WEB_DIR)"; exit 1; }
  WEB="$(mktemp -d)"; cp ../../scene/live/player.html "$WEB/index.html"; cp -R "$SPR" "$WEB/sprites"
fi
[ -f "$WEB/index.html" ] || { echo "$WEB/index.html missing"; exit 1; }
swift build -c release
BIN="$(swift build -c release --show-bin-path)/StudyWallpaper"
pkill -x StudyWallpaper || true
rm -rf "$APP"; mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/"; cp -R "$WEB" "$APP/Contents/Resources/web"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>StudyWallpaper</string>
<key>CFBundleIdentifier</key><string>local.study.wallpaper</string>
<key>CFBundleExecutable</key><string>StudyWallpaper</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
plutil -lint "$APP/Contents/Info.plist"
codesign --force --deep -s - "$APP"
open "$APP"; echo "Built and started $APP"
