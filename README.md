# clock_widget

A Victorian grandfather clock as a live macOS desktop wallpaper: swinging pendulum, ticking hands driven by a simulated gear train, cuckoo on the hour, and an opened-movement view.

## Build (Mac, macOS 13+)

Needs only Apple's `swiftc` (Xcode Command Line Tools).

```
./build.sh
```

This compiles `main.swift`, packs `clock-desktop.html` into `~/Applications/Clock.app`, signs it locally and starts it. A 🕰 appears in the menu bar: pick Tower / Clock / Movement, turn on **Start at login**, or quit.

## Calendar (optional)

Put your calendar's secret iCal address (Google Calendar → Settings → your calendar → Integrate calendar) in `~/Clock/ical.txt`. With no file there is no calendar. The app downloads it every 5 minutes. Never commit that file: the address gives read access to your calendar.

## Files

- `main.swift`: the app. One borderless window per screen at wallpaper level showing the page in a WKWebView.
- `build.sh`: builds and installs `Clock.app`.
- `clock-desktop.html`: the clock page, self-contained (works offline; fonts fall back to Georgia without internet).
