# Web player (wallpaper) and edit page

`scene/live/`: `player.html` (the wallpaper, becomes `index.html`), `edit.html` (to-dos + calendar), `store.js` (state, `today.json` rules, .ics parser; shared). Pack with `pack.py spritedir outdir framesdir`. Real scene: `make_real.sh workdir packdir` (`LAYOUT=headon2`, 1440x932, 20:30, CPU, 16 spp sprites). Mock frames: `mock_frames.sh workdir framesdir`. Test: `sh test_web.sh packdir`.

## Wallpaper
Only the scene, the clock and the notes: no buttons, panels or text (a failure shows a red `#err` banner). URL params for testing: `fast[=rate]` (default 60x clock), `fade=<s>` (default 4), `fps=15..20` (dust), `anyday`.

| layer | how it is drawn | cost |
|---|---|---|
| background | two `<img>`; the frame for the local clock time is crossfaded with a CSS opacity transition (4 s) | nothing per frame |
| notes, dial sectors | `relight/` crops of the real scene, painted into small overlay canvases (only where they differ from the base crop) when the data, the AM/PM half or the date changes | once per change |
| hands, pendulum | sprite strips as CSS `background`; `background-position` picks the frame | one style write when the frame index changes |
| sunbeam glow | CSS `clip-path` polygon, `mix-blend-mode: screen`, CSS keyframe opacity | compositor |
| dust | one canvas over the beam's bounding box, 15 to 20 fps | small |

One timer (`setTimeout`, 18 fps default) drives pendulum, hands, frame choice and dust; it is cleared while `document.hidden`. No `requestAnimationFrame` loop, no full-frame canvas.

## `frames/frames.json`
```json
{"W": 1440, "H": 932, "frames": [
  {"t": "17:30", "file": "f_1730.jpg", "sun": {"az": 264.5, "el": 36.7},
   "beam": [[0.33, 0.28], [0.58, 0.29], [0.9, 1.1], [0.1, 1.1]],
   "overlays": {"dial": "relight/dial_mask.png", "Note_0": "relight/Note_0_mask.png", "Note_1": "relight/Note_1_mask.png"}} ]}
```
`t` local clock `HH:MM`; the player shows the frame nearest in time (circular over 24 h). Final set: one frame per minute while the sun is low, sparser otherwise. Images need the aspect of W:H, any size. `beam`: screen fractions (may leave 0..1), the window opening plus where its light lands, cut 2.2 m into the room; `[]` = no beam, no dust. `overlays`: per region the mask where notes/dial may be painted on that frame (the player checks every region is listed; the mock frames all share the 1440 px crop masks, and the crops/ink/glaze come from the 20:30 key only, so notes keep the 20:30 lighting).
Mock set: 4 tiny CPU renders (720 px, 8 spp: 17:30, 19:00, 20:00, 20:30), blank notes and dial (`relight/blend_tools.py blank`), beam from `frame_meta.py`.

## Edit page
`edit.html` (served next to `index.html`; the Mac app's "Edit notes" opens it) writes `localStorage` keys `clock.todos`, `clock.ics`, `clock.icsurl`, same origin as the wallpaper, and can export/import `today.json` ([format](today-json.md)). The wallpaper reads them on load and on a `storage` event; a calendar URL is refetched on each load and at midnight. Real calendar data or URLs are never committed.

## Opt-in interactive layer (`?interactive=1`)
`interactive.js` is dynamically imported only with the flag; flag off = never fetched, no listeners, no extra draws. Today it is an empty hook. Planned there, not built yet: click/C/Esc zoom to the clock dial with a close-up plate, and a pluggable time source (real clock default, a Pomodoro clock mapping 25 min onto the frame range, no direct `Date.now()` elsewhere).

## Perf baseline (flag off; `node test_perf.js packdir record|check`, within 2%)
Recorded in `scene/live/perf_baseline.json` from the player before the flag existed (real 1440x932 pack, 4 mock frames, fake clock 17:30 UTC, headless Chromium, median of 3 loads): 2,105,432 bytes loaded, JS heap 1,713,808 B after GC, 1020 dust-canvas clears per minute (measured 20 s x 3). The check also asserts `interactive.js` is requested only with the flag. Re-record when the pack changes (new frames/sprites).
