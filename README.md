# clock_widget

A Victorian grandfather clock as a live macOS desktop wallpaper: swinging pendulum, ticking hands driven by a simulated gear train, cuckoo on the hour, and an opened-movement view.

## Build (Mac, macOS 13+)

Needs only Apple's `swiftc` (Xcode Command Line Tools).

```
cd mac && ./build.sh
```

This compiles `main.swift`, packs `clock-desktop.html` into `~/Applications/Clock.app`, signs it locally and starts it. A 🕰 appears in the menu bar: pick Tower / Clock / Movement, turn on **Start at login**, or quit.

## Calendar (optional)

Easiest: 🕰 menu → **Calendar link…**, paste, Save (empty + Save removes it). Or put your calendar's secret iCal address (Google Calendar → Settings → your calendar → Integrate calendar) in `~/Clock/ical.txt`. With no file there is no calendar. The app downloads it every 5 minutes. Never commit that file: the address gives read access to your calendar.

## Layout

- `mac/`: the macOS wallpaper app.
  - `main.swift`: one borderless window per screen at wallpaper level, showing the clock in a WKWebView, with a menu bar item.
  - `build.sh`: builds and installs `~/Applications/Clock.app`.
  - `clock-desktop.html`: the standalone clock page bundled into the app (generated, see below).
- `web/index.html`: the full "Today" page (clock, tower, movement, schedule) as it runs as a Claude artifact with the Google Calendar connector.
- `web/src/`: pieces inlined into the page. `web/index.html` is the source of truth: some later fixes were made only there, so `sim.js` and `cal.js` can lag behind it.
  - `sim.js`: gear train solver.
  - `cal.js`: calendar work.
  - `bird/`: 3D cuckoo, doors, choreography and the cuckoo mechanism.
  - `ical.js`: iCal parser for the desktop copy.
  - `mkdesk.py`: builds the desktop copy: `python3 web/src/mkdesk.py web/index.html web/src/ical.js mac/clock-desktop.html`.
- `web/tools/`: checks.
  - `node web/tools/kin2.js`: gear ratios and mesh phases.
  - `node web/tools/asserts.js <abs path to page>`: loads every view in Chromium and counts failed asserts and errors. Needs Playwright.
- `widget/`: the iPhone widget (Claude app) source: `widget.js`, `widget.json`.
