#!/bin/bash
# Builds build/StudyWallpaper.app. WEB_DIR (default: repo web/) is copied in as Resources/web and must hold index.html.
# For the sprite player: python3 scene/live/pack.py <spritedir> <outdir>; WEB_DIR=<outdir> ./build.sh
set -euo pipefail
cd "$(dirname "$0")"
if [ -n "${SPRITES:-}" ]; then   # SPRITES=<dir with base.jpg, strips, meta.json>: stage scene/live/player.html + sprites as the web folder
  WEB_DIR="$(mktemp -d)"; cp ../../scene/live/player.html "$WEB_DIR/index.html"; cp -R "$SPRITES" "$WEB_DIR/sprites"
fi
WEB_DIR="${WEB_DIR:-$(cd ../../web && pwd)}"
test -f "$WEB_DIR/index.html" || { echo "no index.html in $WEB_DIR" >&2; exit 1; }
APP="$PWD/build/StudyWallpaper.app"
swift build -c release
rm -rf "$APP"; mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$(swift build -c release --show-bin-path)/StudyWallpaper" "$APP/Contents/MacOS/"
cp -R "$WEB_DIR" "$APP/Contents/Resources/web"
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
echo "built $APP"
