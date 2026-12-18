# Clock.app (macOS)

`bash mac/build.sh` (needs Apple's `swiftc`, Command Line Tools) builds `~/Applications/Clock.app` from `main.swift` + `Mode.swift`, bundles the web build
(`WEB=`, default `../scene/out/gpu/web` from `scene/gpurender/run.sh sprites`) as `Resources/web`, and starts it. It first compiles and runs
`test_mode.swift`, which asserts the window level, frame, click-through and Spaces behaviour of each mode.

Menu-bar item (🕰):
- **Desktop**: one borderless window per screen at the desktop-window level (icons on top, clicks go to the desktop), on every Space.
- **Full screen** (⌘F in the menu): a normal-level borderless window over the main screen, menu bar and Dock hidden; **Esc** returns to Desktop.
- **Start 25 min / Break 5 min / Long break 15 min / Stop**: a Pomodoro, drawn on the dial as an outer-band wedge from now to its end (it shrinks); in full screen **P** starts/pauses, **B** starts a break, **Esc** stops it (Esc again leaves full screen). State in `UserDefaults` (`pomodoro`), handed to the page after every load (`setPomodoro`) and written to `pomodoro.json` next to `calendar.ics` for the saver; at the end a notification, the Glass sound and an offer of the break.
- **Calendar link…**: secret iCal address in `~/Clock/ical.txt`; the app downloads it every 5 min and passes the text to the page (`setCalendarICS`).
- **Start at login**, **Quit**.

The mode is remembered (`UserDefaults` key `mode`). `main.swift` also asserts at runtime that each window's level and frame match `spec()`.

**Untested:** none of the Swift here has been compiled or run (the sessions that wrote it ran on Linux without `swiftc`). It was checked by review only,
until the user builds it on their Mac.

`mac/sample/study_render_tiny288.tgz` (3 MB): the tiny 288×186 CPU dry-run web build (`web/`, with a 4-frame movie and 5 sprite light keys), in the
layout of `run.sh all`'s tarball, to try the install flow before the GPU run. It is noisy (1–4 spp) and has no `frames/` keys.
Calendar handoff to the screensaver: after each good download the app writes the .ics text to `~/Library/Application Support/Clock/calendar.ics`
and to the same path under `~/Library/Containers/com.apple.ScreenSaver.Engine.legacyScreenSaver/Data/` (macOS may ask once to allow access).
