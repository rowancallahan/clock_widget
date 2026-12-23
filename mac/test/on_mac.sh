#!/bin/bash
# After an install, on a Mac: Clock Scene.app keeps running, the saver loads and draws; screenshots go to shots/ (used by .github/workflows/mac.yml).
set -euo pipefail
trap 'set +e; echo "ASSERT: line $LINENO failed: $BASH_COMMAND"; tail -8 ~/Library/Logs/"Clock Scene.log"; sleep 10; cat ~/Library/Logs/DiagnosticReports/ClockScene*.ips 2>/dev/null | head -c 9000' ERR
cd "$(dirname "$0")"; mkdir -p shots; sleep 30
pgrep -x ClockScene || { echo "ASSERT: Clock Scene.app is not running"; cat ~/Library/Logs/DiagnosticReports/ClockScene*.ips 2>/dev/null | head -c 6000; exit 1; }
screencapture -x shots/desktop.png
# the page's process dies (as when macOS runs short of memory): the last picture must stay, the page and the app must come back
LOG=~/Library/Logs/"Clock Scene.log"; sleep 5; P=$(pgrep -f com.apple.WebKit.WebContent | tr '\n' ' '); echo "web processes: $P"; kill -9 $P; sleep 0.4; screencapture -x shots/died.png; sleep 12; screencapture -x shots/back.png
grep "PAGE DIED" "$LOG" || { echo "ASSERT: the page's death was not noticed"; cat "$LOG"; exit 1; }
# offline calendar link: the app must live on (it used to quit)
mkdir -p ~/Clock; echo https://calendar.invalid/x.ics > ~/Clock/ical.txt; pkill -x ClockScene; sleep 2; open ~/Applications/"Clock Scene.app"; sleep 20; pgrep -x ClockScene; grep "calendar: code 0" "$LOG"; cat "$LOG"
# drawn by the graphics chip? the page's graphics process must hold Metal (IOAccelerator / AGX) and shared surface (IOSurface) memory
system_profiler SPDisplaysDataType | grep -E "Chipset|Metal" || true
for p in $(pgrep -f com.apple.WebKit.GPU); do echo "graphics process $p"; vmmap -summary $p 2>/dev/null | grep -iE "IOSurface|IOAccel|Metal|CoreAnimation|CG raster" || true; lsof -p $p 2>/dev/null | grep -iE "Metal.*(bundle|framework)" | awk '{print $NF}' | sort -u | head -5 || true; done
# the notes are files: made on the first start, then written by another program
head -3 ~/Clock/note-1.md ~/Clock/note-2.md; printf '# Today\n- [x] email Sam\n- [ ] draft the report\n' > ~/Clock/note-1.md; echo "- [ ] water the plants" >> ~/Clock/note-2.md; sleep 6
grep "notes: read, 47 and 32 characters" "$LOG" || { echo "ASSERT: the notes were not read again"; grep notes "$LOG"; exit 1; }
screencapture -x shots/notes.png; printf 'call\nthe vet\n' > ~/Clock/note-1.md; printf 'pay\nrent\n' > ~/Clock/note-2.md
# a Pomodoro halfway through its day
pkill -x ClockScene; sleep 2; N=$(($(date +%s) * 1000)); defaults write local.clockscene.wallpaper pomodoro -data $(printf '{"kind":"work","start":%s,"end":%s}' $((N - 750000)) $((N + 750000)) | xxd -p | tr -d '\n'); open ~/Applications/"Clock Scene.app"; sleep 86
echo "COST pomodoro: $(grep "first minute" "$LOG" | tail -1)"; screencapture -x shots/pomodoro.png; pkill -x ClockScene; defaults delete local.clockscene.wallpaper pomodoro
# a real download: four short meetings a day, one Outlook zone, one event that cannot be read
echo "https://raw.githubusercontent.com/${GITHUB_REPOSITORY:-rowancallahan/clock_widget}/${GITHUB_SHA:-main}/mac/test/test.ics" > ~/Clock/ical.txt; sleep 2; open ~/Applications/"Clock Scene.app"; sleep 25
grep -E "calendar: [234] meetings in the next 12 hours, 1 not readable" "$LOG" || { echo "ASSERT: the test calendar was not read"; tail -20 "$LOG"; exit 1; }
sudo systemsetup -settimezone Asia/Tokyo > /dev/null 2>&1 || true; date   # daylight in the room
for c in no yes 8; do pkill -x ClockScene; sleep 2; if [ $c = 8 ]; then defaults write local.clockscene.wallpaper strength -float 8; else defaults write local.clockscene.wallpaper rich -bool $c; fi; open ~/Applications/"Clock Scene.app"; sleep 86; echo "COST rich=$c: $(grep "first minute" "$LOG" | tail -1)"; for i in 1 2 3 4 5; do screencapture -x shots/m$i.png; sips -s format bmp shots/m$i.png --out shots/m$i.bmp > /dev/null; sleep 1; done; python3 moves.py rich=$c shots/m?.bmp; grep "movement:" "$LOG" | tail -1; done; defaults delete local.clockscene.wallpaper strength
A=$(ps -axo time=,command= | grep -E "[C]lockScene" | head -1); echo "app cpu: $A"
T=$(mktemp -d); cp ../Mode.swift "$T"; cp paste.swift "$T/main.swift"; swiftc "$T/Mode.swift" "$T/main.swift" -o "$T/paste" -framework Cocoa
"$T/paste"; if "$T/paste" nomenu; then echo "ASSERT: the paste test passes without the menu too: it tests nothing"; exit 1; fi
swiftc ../saver/try_saver.swift -o /tmp/try_saver -framework ScreenSaver -framework WebKit
/tmp/try_saver shots/saver.png
pgrep -x ClockScene > /dev/null || { echo "ASSERT: Clock Scene.app stopped"; exit 1; }
for f in desktop died back saver pomodoro notes; do sips -Z 900 -s format jpeg -s formatOptions 60 shots/$f.png --out shots/$f.jpg > /dev/null; echo "PIC $f $(base64 -i shots/$f.jpg | tr -d '\n')"; done
echo ON_MAC_OK
