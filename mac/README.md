# StudyWallpaper (WKWebView first, Metal later)

Menu-bar app (no Dock icon) that shows the live study player as the desktop wallpaper, one borderless window per screen
at desktop level (below icons, click-through, all Spaces). Code: `StudyWallpaper/Sources/StudyWallpaper/` (`main.swift`, `Power.swift`).
Not compiled in the authoring container (no macOS SDK); first build on a Mac may need small fixes.
(The older `main.swift` / `build.sh` in this folder are the separate "Clock" app.)

## Build and run (macOS 13+, Xcode Command Line Tools: `xcode-select --install`)
```bash
cd mac/StudyWallpaper
# 1. web folder = a directory with index.html and sprites/ (base.jpg, hour.png, ..., meta.json)
bash build.sh path/to/web                       # e.g. the scene-webapp folder
#    or no argument: stages scene/live/player.html + $SPRITES (default scene/out/gpu/web/sprites)
```
This runs `swift build -c release`, assembles `~/Applications/StudyWallpaper.app` (Info.plist, `LSUIElement`), signs ad hoc, and starts it.
Look for the clock icon in the menu bar. Re-run `build.sh` after changing the web folder (it is copied into the bundle).

## Menu
- **Edit notes…**: opens `index.html#notes` in a normal window. It uses the default `WKWebsiteDataStore`, so notes in localStorage are shared with the wallpaper. *Assumes the web player opens its notes panel on `#notes`; adjust `editNotes()` to match scene-webapp.*
- **Mode: desk / basic**; **FPS cap 30/60/120** (cap applies in desk); **Pause on battery**; **Start at login**; **Quit**.
- Settings persist in `UserDefaults`.

## Page contract (what the app injects/uses)
- DOM ids `mode`, `cap` (the current player's controls); the control bar is hidden and `#wrap`/`canvas` are aspect-filled (`object-fit: cover`), so a 2880x1864 Air display is filled without distortion.
- `window.__setPaused(bool)` exists in every page: `requestAnimationFrame` is wrapped, so no page work happens while paused.
- `window.ICAL_URL` is set from `~/Clock/ical.txt` (one `https://` line) if the file exists. The app does not fetch it; the page does. Never commit a real URL.

## Power behaviour
Rendering is paused when: screen locked (`com.apple.screenIsLocked`), fast-user-switched away, displays asleep, system asleep, or every wallpaper window is fully occluded (`NSWindow.occlusionState`), e.g. a full-screen app covers the desktop. On battery the mode is forced to basic; with "Pause on battery" on, rendering stops entirely on battery.

## Start at login
Menu → Start at login uses `SMAppService.mainApp.register()` (macOS may ask you to allow it in System Settings → General → Login Items). If registration throws, the app logs it and writes `~/Library/LaunchAgents/local.study.wallpaper.plist`. Alternatively: `bash StudyWallpaper/install-launchagent.sh` (and `... uninstall`).

## Measuring power
- Activity Monitor → Energy tab: *Energy Impact* and *Avg Energy Impact* for StudyWallpaper **and** "StudyWallpaper Graphics and Media" / WebContent (the WKWebView renders in a helper process). Compare desk vs basic, and locked/covered (should fall near 0).
- Terminal: `sudo powermetrics --samplers cpu_power,gpu_power -i 5000 -n 12` while idle on the desktop, once per mode/cap; compare CPU/GPU/combined power (mW). Run on battery for realistic numbers; take a baseline with the app quit.

## Later: Metal
Replace the WKWebView with a `CAMetalLayer` view that ports `scene/live/player_gl.html` (textures for base and strips, instanced mote quads with state computed from seed and time, one beam pass, scissored redraws in basic mode, `CVDisplayLink`/`CADisplayLink` capped by the FPS menu). The pause policy in `Power.swift` carries over unchanged.
