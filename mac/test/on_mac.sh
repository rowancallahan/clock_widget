#!/bin/bash
# After an install, on a Mac: Clock.app keeps running, the saver loads and draws; screenshots go to shots/ (used by .github/workflows/mac.yml).
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p shots; sleep 30
pgrep -x Clock || { echo "ASSERT: Clock.app is not running"; cat ~/Library/Logs/DiagnosticReports/Clock*.ips 2>/dev/null | head -c 6000; exit 1; }
screencapture -x shots/desktop.png
T=$(mktemp -d); cp ../Mode.swift "$T"; cp paste.swift "$T/main.swift"; swiftc "$T/Mode.swift" "$T/main.swift" -o "$T/paste" -framework Cocoa
"$T/paste"; if "$T/paste" nomenu; then echo "ASSERT: the paste test passes without the menu too: it tests nothing"; exit 1; fi
swiftc ../saver/try_saver.swift -o /tmp/try_saver -framework ScreenSaver -framework WebKit
/tmp/try_saver shots/saver.png
pgrep -x Clock > /dev/null || { echo "ASSERT: Clock.app stopped"; exit 1; }
for f in desktop saver; do sips -Z 900 -s format jpeg -s formatOptions 60 shots/$f.png --out shots/$f.jpg > /dev/null; echo "PIC $f $(base64 -i shots/$f.jpg | tr -d '\n')"; done
echo ON_MAC_OK
