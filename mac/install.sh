#!/bin/bash
# The one command on the Mac after the GPU run:  bash mac/install.sh ~/Downloads/study_render.tgz
# Unpacks, asserts the web build (scene/gpurender/web_files.txt, the same list run.sh verify checks), then builds and installs
# Clock Scene.app (~/Applications, via build.sh, which also starts it) and Clock Scene.saver (~/Library/Screen Savers). Needs only swiftc.
# SKIP_BUILD=1: unpack + verify only (runs on Linux).
set -euo pipefail
TGZ="$(cd "$(dirname "${1:?usage: install.sh study_render.tgz (or a folder that holds web/)}")" && pwd)/$(basename "$1")"
[ -e "$TGZ" ] || { echo "ASSERT: no $TGZ"; exit 1; }
cd "$(dirname "$0")"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
if [ -d "$TGZ" ]; then WEB="$TGZ/web"; else tar xzf "$TGZ" -C "$T"; WEB="$T/web"; fi
while read -r f; do [ -s "$WEB/$f" ] || { echo "ASSERT: web/$f missing or empty in $TGZ"; exit 1; }; done < ../scene/gpurender/web_files.txt
grep -q "window.setCalendarICS" "$WEB/app.js" || { echo "ASSERT: app.js has no setCalendarICS (old web build?)"; exit 1; }
echo "web build ok: $(du -sh "$WEB" | cut -f1), $(find "$WEB/sprites" -path '*/movie/*.js' | wc -l | tr -d ' ') movie frames"
[ "${SKIP_BUILD:-0}" = 1 ] && { echo "SKIP_BUILD=1: stopping before swiftc"; exit 0; }

WEB="$WEB" bash build.sh

SDEST="$HOME/Library/Screen Savers/Clock Scene.saver"; SAVER="$T/Clock Scene.saver"
mkdir -p "$SAVER/Contents/MacOS" "$SAVER/Contents/Resources"
swiftc -O -target "$(uname -m)-apple-macos13.0" -module-name ClockSceneSaver -emit-library saver/ClockSaver.swift \
  -o "$SAVER/Contents/MacOS/ClockSceneSaver" -framework ScreenSaver -framework WebKit
cp -R "$WEB" "$SAVER/Contents/Resources/web"
cat > "$SAVER/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Clock Scene</string>
<key>CFBundleIdentifier</key><string>local.clockscene.saver</string>
<key>CFBundleExecutable</key><string>ClockSceneSaver</string>
<key>CFBundlePackageType</key><string>BNDL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>NSPrincipalClass</key><string>ClockSceneSaverView</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
</dict></plist>
PLIST
plutil -lint "$SAVER/Contents/Info.plist"
codesign --force --deep -s - "$SAVER"
mkdir -p "$(dirname "$SDEST")"; rm -rf "$SDEST"; mv "$SAVER" "$SDEST"; SAVER="$SDEST"
pkill -x legacyScreenSaver || true   # it keeps an old copy of the saver loaded; not running is fine

cat <<EOF

Installed $HOME/Applications/Clock Scene.app (running now) and $SAVER.
Next:
  1. System Settings > Screen Saver: pick "Clock Scene".
  2. Calendar: put your secret iCal address in ~/Clock/ical.txt (or menu bar clock > Calendar link...).
     The saver shows the calendar Clock Scene.app last downloaded.
  3. Clock Scene.app is running; to start it at login: menu bar clock > Start at login (or System Settings > General > Login Items).
EOF
