#!/bin/bash
# Builds Clock.app into ~/Applications and starts it. Needs only Apple's swiftc (Command Line Tools).
set -euo pipefail
cd "$(dirname "$0")"
APP="$HOME/Applications/Clock.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O main.swift -o "$APP/Contents/MacOS/Clock" -framework Cocoa -framework WebKit -framework ServiceManagement
cp clock-desktop.html "$APP/Contents/Resources/"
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
codesign --force --deep -s - "$APP"
pkill -x Clock || true
open "$APP"
echo "Built and started $APP"
