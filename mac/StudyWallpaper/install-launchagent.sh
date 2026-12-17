#!/bin/bash
# Fallback start-at-login (use if the menu's "Start at login" fails): bash install-launchagent.sh [uninstall]
set -euo pipefail
L=local.study.wallpaper; P="$HOME/Library/LaunchAgents/$L.plist"; BIN="$HOME/Applications/StudyWallpaper.app/Contents/MacOS/StudyWallpaper"
launchctl bootout "gui/$UID/$L" 2>/dev/null || true
if [ "${1:-}" = uninstall ]; then rm -f "$P"; echo removed; exit 0; fi
[ -x "$BIN" ] || { echo "build the app first: $BIN missing"; exit 1; }
mkdir -p "$(dirname "$P")"
cat > "$P" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$L</string>
<key>ProgramArguments</key><array><string>$BIN</string></array>
<key>RunAtLoad</key><true/><key>ProcessType</key><string>Interactive</string>
</dict></plist>
PLIST
plutil -lint "$P"; launchctl bootstrap "gui/$UID" "$P"; echo "installed $P"
