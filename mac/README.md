# StudyWallpaper (macOS)

Shows the live study player (`web/`, built from `scene/live/player.html`) as the desktop wallpaper, one window per screen
(desktop window level, all Spaces, clicks pass through). Menu-bar only (`LSUIElement`). The older single-file `Clock.app`
(`main.swift`, `build.sh` in this folder) is unrelated.

Untested on a Mac so far: it was written in a Linux container with no Swift toolchain. Expect to fix a compile error or two.

## Build, install, run
Needs macOS 13+ and Xcode or the Command Line Tools (`xcode-select --install`).

```
cd mac/StudyWallpaper
./build.sh            # -> build/StudyWallpaper.app (web/ copied into Resources/web, ad-hoc signed)
open build/StudyWallpaper.app          # run once from here
./install.sh          # copy to ~/Applications + LaunchAgent: runs now and at every login
```
- Another web folder (it must contain `index.html`): `WEB_DIR=/path/to/folder ./build.sh`.
  For the sprite player: `python3 scene/live/pack.py <spritedir> <outdir>`, then `WEB_DIR=<outdir> ./build.sh`.
- Menu bar 🕰: **Edit notes…** (normal window, same `WKWebsiteDataStore`, so same localStorage; wallpapers reload when it closes),
  **Mode** desk/basic, **FPS cap** 30/60/120, **Pause on battery** (forces basic mode on battery), **Start at login**
  (`SMAppService.mainApp.register()`), **Quit**. Choices persist in UserDefaults.
- `SPRITES=<dir> ./build.sh` stages `scene/live/player.html` + that sprite folder as the web folder. `Power.swift` holds the event-driven power state
  (IOKit plug/unplug callback, lock, fast-user-switch, display and system sleep); all of it pauses rendering. "Edit notes…" opens `index.html#notes`.
- `install-launchagent.sh` (needs the app in `~/Applications`, i.e. after `install.sh`) re-installs only the LaunchAgent; `install-launchagent.sh uninstall` removes it.
- Login item: use either the menu item or `install.sh`, not both. Remove the agent:
  `launchctl bootout gui/$(id -u)/local.study.wallpaper; rm ~/Library/LaunchAgents/local.study.wallpaper.plist`.
- Calendar: if `~/Clock/ical.txt` exists it is passed to the page as `window.STUDY_ICAL` and `localStorage.ical`
  (what `web/src/ical.js` reads). Never commit it (`ical.txt` is gitignored).

## Behaviour
- Aspect-fill: the page's canvas is forced to `object-fit: cover` on the full screen, so 2880x1864 art on other aspect ratios crops instead of letterboxing.
- The player's own controls bar is hidden in the wallpaper; mode and cap are set by driving the page's `#mode` and `#cap` selects.
  The wallpaper pages need those ids (the player has them); without them the settings are ignored.
- Pause = `requestAnimationFrame` is gated by an injected hook (`window.__setPaused`), so the page stops drawing at zero cost.
  Triggers: screen locked (`com.apple.screenIsLocked`), display sleep (`NSWorkspace.screensDidSleep`), window fully covered (`occlusionState`).
- On battery (checked every 30 s via IOKit) with "Pause on battery" on, the player switches to basic mode.
- `allowFileAccessFromFileURLs` is set through KVC (private WebKit key) because the player `fetch()`es `sprites/meta.json` from `file://`.

## Measuring power
1. Activity Monitor > Energy tab: "Energy Impact" and "12 hr Power" for StudyWallpaper and its "WebContent" helper processes. Compare desk vs basic, 30 vs 60 fps, covered vs uncovered.
2. `sudo powermetrics --samplers cpu_power,gpu_power -i 5000` while idle on battery with the wallpaper visible; read CPU and GPU power (mW). Repeat with the app quit as the baseline.
3. Expect near zero when paused (lock the screen or cover the desktop with a full-screen window).

## Later: Metal renderer
The WebView draws the sprite player on a 2D canvas and WebContent costs a process plus compositing. A native `CAMetalLayer`/`MTKView` in the same
windows could draw the same sprite atlas (base + rotated hand/pendulum quads + dust) with a fixed 30 fps `CADisplayLink`, and render only the
changed rects in basic mode. The window, power and menu code here would stay as is. Only `build()` and the pause hook change.
