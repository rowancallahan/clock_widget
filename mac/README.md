# Clock.app (macOS)

`bash mac/build.sh` (needs Apple's `swiftc`, Command Line Tools) builds `~/Applications/Clock.app` from `main.swift` + `Mode.swift`, bundles the web build
(`WEB=`, default `../scene/out/gpu/web` from `scene/gpurender/run.sh sprites`) as `Resources/web`, and starts it. It first compiles and runs
`test_mode.swift`, which asserts the window level, frame, click-through and Spaces behaviour of each mode.

Menu-bar item (🕰):
- **Desktop**: one borderless window per screen at the desktop-window level (icons on top, clicks go to the desktop), on every Space.
- **Full screen** (⌘F in the menu): a normal-level borderless window over the main screen, menu bar and Dock hidden; **Esc** returns to Desktop.
- **Calendar link…**: secret iCal address in `~/Clock/ical.txt`; the app downloads it every 5 min and passes the text to the page (`setCalendarICS`).
- **Start at login**, **Quit**.

The mode is remembered (`UserDefaults` key `mode`). `main.swift` also asserts at runtime that each window's level and frame match `spec()`.

**Untested:** none of the Swift here has been compiled or run (the sessions that wrote it ran on Linux without `swiftc`). It was checked by review only,
until the user builds it on their Mac.
