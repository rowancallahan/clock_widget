#!/bin/bash
# Builds Clock Scene.app into ~/Applications and starts it. Needs only Apple's swiftc (Command Line Tools).
# WEB=<web build> (default ../scene/out/gpu/web: run.sh sprites, copied from the GPU box) is bundled as Resources/web.
set -euo pipefail
cd "$(dirname "$0")"
xcrun --find swiftc > /dev/null 2>&1 || { echo "ASSERT: Apple's command line tools are missing. Run: xcode-select --install   then run this again. Nothing was changed."; exit 1; }
DEST="$HOME/Applications/Clock Scene.app"; STAGE=$(mktemp -d); APP="$STAGE/Clock Scene.app"   # built aside: a failure leaves the installed app alone
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
echo "macOS $(sw_vers -productVersion), $(uname -m)"
# build for macOS 13 explicitly, so the binary's minimum system matches LSMinimumSystemVersion below (launch error -10825 otherwise)
T=$(mktemp -d); cp Mode.swift "$T"; cp test_mode.swift "$T/main.swift"   # top-level code is only allowed in main.swift
swiftc -target "$(uname -m)-apple-macos13.0" "$T/Mode.swift" "$T/main.swift" -o "$T/test_mode" -framework Cocoa   # window level/frame per mode
"$T/test_mode"
swiftc -O -target "$(uname -m)-apple-macos13.0" main.swift Mode.swift -o "$APP/Contents/MacOS/ClockScene" -framework Cocoa -framework WebKit -framework ServiceManagement
WEB=${WEB:-../scene/out/gpu/web}
[ -f "$WEB/index.html" ] && [ -f "$WEB/sprites/meta.js" ] || { echo "ASSERT: no web build at $WEB (run scene/gpurender/run.sh sprites)"; exit 1; }
cp -R "$WEB" "$APP/Contents/Resources/web"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Clock Scene</string>
<key>CFBundleIdentifier</key><string>local.clockscene.wallpaper</string>
<key>CFBundleExecutable</key><string>ClockScene</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
plutil -lint "$APP/Contents/Info.plist"
codesign --force --deep -s - "$APP"
pkill -f "$HOME/Applications/Clock( Scene)?.app/Contents/MacOS/" || true   # ours only: Apple's own Clock is in /System/Applications
old() { [ "$(defaults read "$1/Contents/Info" CFBundleIdentifier 2>/dev/null)" = "$2" ] && rm -rf "$1" && echo "removed the old $1" || true; }   # before the rename
old "$HOME/Applications/Clock.app" local.clock.wallpaper; old "$HOME/Library/Screen Savers/Clock.saver" local.clock.saver
mkdir -p "$HOME/Applications"; rm -rf "$DEST"; mv "$APP" "$DEST"; rmdir "$STAGE"; APP="$DEST"
open "$APP"
echo "Built and started $APP"
