#!/bin/bash
# Builds Clock.app into ~/Applications and starts it. Needs only Apple's swiftc (Command Line Tools).
# WEB=<web build> (default ../scene/out/gpu/web: run.sh sprites, copied from the GPU box) is bundled as Resources/web.
set -euo pipefail
cd "$(dirname "$0")"
APP="$HOME/Applications/Clock.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
echo "macOS $(sw_vers -productVersion), $(uname -m)"
# build for macOS 13 explicitly, so the binary's minimum system matches LSMinimumSystemVersion below (launch error -10825 otherwise)
swiftc -target "$(uname -m)-apple-macos13.0" Mode.swift test_mode.swift -o /tmp/clock_test_mode -framework Cocoa && /tmp/clock_test_mode   # window level/frame per mode
swiftc -O -target "$(uname -m)-apple-macos13.0" main.swift Mode.swift -o "$APP/Contents/MacOS/Clock" -framework Cocoa -framework WebKit -framework ServiceManagement
WEB=${WEB:-../scene/out/gpu/web}
[ -f "$WEB/index.html" ] && [ -f "$WEB/sprites/meta.js" ] || { echo "ASSERT: no web build at $WEB (run scene/gpurender/run.sh sprites)"; exit 1; }
cp -R "$WEB" "$APP/Contents/Resources/web"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Clock</string>
<key>CFBundleIdentifier</key><string>local.clock.wallpaper</string>
<key>CFBundleExecutable</key><string>Clock</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
plutil -lint "$APP/Contents/Info.plist"
codesign --force --deep -s - "$APP"
pkill -x Clock || true
open "$APP"
echo "Built and started $APP"
