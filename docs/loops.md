# Subtle motion on the still ("loops")

Goal: grass, vines, clouds, dust and light that look alive, for almost no runtime cost (no full-frame 60 Hz redraw, a few % GPU at most on a MacBook Air) and cheap to bake once.
Read with `realtime-overlays.md` (branch `scene-rt-research`). That doc sets the principle: **power is set by what wakes up, not by shader ALU**.
Numbers marked (est) are estimates. Nothing here was measured on a Mac: this was written on a 4-core Linux box with Blender 5.3.1 (pip `bpy`) and headless Chromium (SwiftShader).

## Measured here

| What | Number |
|---|---|
| Mask render (`--aov-loops`), 2880×1864, 16 spp emission-only, CPU | **34 s** (beauty draft at the same size: 145 s) |
| Sun mask (`<out>_sun.png`), half size, 32 spp direct sun only | **25 s** (95 s at full size, no visible gain) |
| Masks redone from a saved `<out>.blend` (sun + mask) | 62 s |
| Canvas (bbox of swaying + solid sill pixels, padded) | 1006×1120 px = **1.13 Mpx = 21 % of the frame** (grass alone: 0.48 Mpx) |
| Max displacement, coordinate-plate test, 40 frames over 60 s | **3.16 px** (bounds: 2 px everywhere, 3.5 px for tall near tips, at 2880) |
| Pixels moving ≥ 1 px | ~3–6 % of the canvas on average (lulls included), 8–18 % of the near meadow |
| Same mask rendered at 15:00 and 15:20 | differs by ≤ 4/255 in 0.13 % of pixels (sampling noise) |
| Frame time in SwiftShader (CPU rasteriser) | 15 ms. Not representative; a Mac GPU does ~1 Mpx × 3–9 fetches in well under 0.2 ms (est) |

The sway/class/depth mask does not depend on the sun: **one per camera/layout**, shared by every minute still. The sun mask is per lighting key (per still).

## Options compared

| | (a) 2D displacement from baked masks | (b) Rendered seamless loop of the window | (c) Separate cloud layer | (d) Dust motes as sprites |
|---|---|---|---|---|
| What moves | grass, vine leaves, tree tips, flowers | anything, incl. real parallax and lighting | clouds only | motes |
| Bake cost | one 16 spp mask render (34 s at 2880), **once** | 48–144 frames × Cycles final × **every lighting key** (the sun changes each minute, so the loop's lighting must match). Hours per key (est) | one sky render without clouds + one cloud layer with alpha per ~10 min of sun time | none (or a beam mask per lighting key, already in the light passes) |
| Storage | one 8-bit RGB PNG (~1 MB) | 1–3 MB per key per 4 s HEVC-alpha loop (est); × hundreds of keys | 0.2–0.5 MB per cloud layer (est) | ~0 |
| Runtime work | 1 small WebGL canvas (0.48 Mpx) at 20–24 Hz | continuous video decode + composite at 24 Hz | CSS/CA transform animation, **no app wakeups** | ~30–60 points at 15–20 Hz in a small rect, or CSS animations |
| Power delta (est, from `realtime-overlays.md` §7) | 20–50 mW at 24 Hz; ~1–2 % GPU | 40–100 mW (hardware HEVC decode is cheap, the 24 Hz present is not) | 0–5 mW | 5–15 mW (CSS) / 15–40 mW (canvas) |
| Fits the minute crossfade | yes: feed both plates to the shader and mix | no: the loop's light jumps unless re-rendered per key | yes: clouds drift on wall time, independent of the base | yes |
| Main limits | no parallax or disocclusion (fine at ≤ 2 px); baked shadows move with the blades | cost; WebM alpha (VP9) is not hardware-decoded in Safari/WKWebView, only HEVC-with-alpha is | clouds must be removed from the beauty sky and clipped by the sky mask (G = 7/8) | must stay inside the beam polygon; HG-phase brightness per mote |

### Recommendation per element

- **Grass, flowers, vine leaves, tree tips: (a).** Implemented: `scene/loops_aov.py` + `web/loops.js`. The only option whose bake cost does not multiply by lighting keys.
- **Clouds: (c).** Render the beauty sky with clouds held out, render clouds once per ~10 min with alpha, and slide them with a CSS `transform` animation clipped by the mask's sky class. 20–40 px per minute, phase locked to wall time. Crossfade cloud layers when their lighting changes. A single layer is enough: at kilometres there is no visible parallax between cloud decks over a 60 s drift; two decks at different speeds if cirrus + cumulus are both used.
- **Dust motes: (d)** as ~40 absolutely positioned CSS elements with compositor-only `transform`/`opacity` keyframe animations, clipped to the beam polygon (`clip-path`). This avoids app wakeups (verify with the `realtime-overlays.md` §7 protocol). Use canvas at 15–20 Hz only if the motes need per-frame beam-mask lookups.
- **(b) rendered loops: reject** for all of these. The only defensible use is one hero object that needs real 3D motion and has no strong sun dependence (none in this scene).
- **Heat haze: skip.** The far hills are 1–3° of the view and sit in the low-depth-resolution band. Any shimmer visible at ≤ 0.5 px reads as compression noise. If wanted, it is a 5-line addition to the (a) shader: tiny vertical `off` gated by `B > 0.75`, so no new bake.
- **Leaf dapple on the sill:** only plausible where something outside casts it (the sill geranium, the vine). Use a blurred, slowly translating dapple texture with `mix-blend-mode: multiply` (±5 %) over the sill rect. Mask it by the sunlit area from a sun-only render, per lighting key. Implemented inside the loops WebGL canvas (see below), not as CSS, to avoid WKWebView repaints.

## (a) as implemented

**Bake** (`python scene/build.py ... --aov-loops`; after the beauty render it writes three files next to `<out>.png`):

| File | Per | Content |
|---|---|---|
| `<out>_loops.png` | layout | 8-bit RGB, linear. R = sway weight `k(material) · clamp(height above terrain / href, 0, 1)^1.5`. G = class/8 (0 static, 1 grass, 2 flowers, 3 vine, 4 tree, 5 sill = dapple receiver, 6 cloud, 7 sky). B = log2(1 + distance m)/11, 1 = sky |
| `<out>_loops.json` | layout | `{hfov, w, h}` (hfov 88° here) |
| `<out>_sun.png` | lighting key | 8-bit grey, half size, linear: sun visibility × cos(incidence) |

- **Sway weight:** height above terrain comes from `terrain_h` baked into a 1024² float texture, so instanced grass, vines and Poly Haven trees work without per-object data. `k`/`href` per material class: grass 1.0/0.8 m, flowers 0.8/0.6 m, geranium 0.5, vine leaves 0.6/1.8 m, tree foliage 0.35/12 m. Everything else, and interior plants, is 0.
- **Sun mask:** every surface is white diffuse, the sun lamp alone runs at strength π (other lights off, world black, no bounces). That is the sun light group's direct diffuse divided by albedo and sun colour. It keeps alpha-cut leaf shadows (the geranium's shadow on the ledge is in it) and the mullion shadows, and replaces the earlier luma threshold.
- **How:** each pass swaps every material's surface-shader leaves for one node (white diffuse, then the mask emission group). Mix and Transparent nodes stay, Add becomes a 50/50 mix, and Principled alpha is kept, so cutouts survive. Glass is hidden from camera and shadow. The view is Raw, with no denoise and no compositor. True Cycles AOVs would need a multilayer EXR reader in the web pipeline; 8-bit PNGs are what the browser texture gets anyway.
- **Re-bake without the beauty:** open the saved `<out>.blend` and call `loops_aov.render(build, "<out>_loops.png")`.
- Class names are matched by regex in `CLASSES` (`loops_aov.py`).
  - The bake collects every material on objects outside the room box. That includes instances, and large meshes whose origin is in the room (terrain, vine rows).
  - It fails, listing the names, if any of them matches no `CLASSES` row and is not in the `STATIC` allowlist (base names; a `.001` suffix is ignored).
  - So a new exterior material is either added to `CLASSES` (it moves) or to `STATIC` (it does not); it can no longer end up static silently.
- The bake also asserts that the `.blend`'s floor size matches the build module's layout constants. That catches a missing `LAYOUT=headon2`, which would shift the terrain-height lookup.
- `Win_Sill` (object name, hard-coded) gets its own material copy in the mask pass because it shares the frame material.

**Wind** (shader, grass/vine/tree pixels):
- Each pixel goes back on the ground plane from its depth and the hfov (lateral, forward in metres, camera frame).
- A 2-octave noise field (7 m and 2.5 m cells, weights 0.7/0.3) is advected downwind at 2 m/s (`speed`, asserted 1–3 m/s). Gusts travel across the field and get smaller and faster on screen with perspective.
- Tips lag the base by 0.6 s × weight. A whole-field lull envelope (~20–40 s) drops motion to 20 %. A small flutter (±0.05, phase varying over ~40 px) keeps calm grass from freezing.
- **Low-pass (after the user's "shimmering is a bit much" note):** weight and depth come from a 3×3 tap average 3 px apart (depth averaged over swaying taps only), so neighbouring blades and the ground between them share one displacement. The old per-pixel flutter (±0.12, phase changing every few pixels) is gone. Measured on the coordinate plate at the same mean displacement (~1.04 px): spatial roughness (|Δdx| between horizontal neighbours) 0.58 → 0.36 px, frame-to-frame change 0.14 → 0.05 px per frame. The re-recorded MP4s are about half their previous size, which is consistent with that.
- Bend goes downwind with a slight dip of the tips. Grass > vines > trees comes from `k` in the mask.
- **Bounds:** `maxPx2880` = 2 px everywhere; `tipPx2880` = 3.5 px for tall blades nearer than 12–25 m (the tall grass here is at 11–33 m). Asserted `maxPx <= tipPx <= 4`. The direction is normalised, so the bound holds by construction; measured max 3.16 px. **Held at 3.5 px until the user comments.**
- Occluder guard: a displaced sample is rejected if it is static and nearer than the pixel (mullion, fence post, pot). The frame area is unchanged in captures (max diff 1/255). Sky passes through.

**Leaf dapple** (shader, sill pixels; replaces the CSS version, so there is no `mask-image`/`mix-blend-mode` repaint risk in WKWebView):
- Only on class 5 pixels whose 3 px neighbours are also class 5. Anti-aliased sky/frame edges average to the same G value, so the raw test also hits the window outline.
- `colour *= 1 − dapple · sun · leaf`. `sun` comes from the sun mask (crossfaded with the plate). `leaf` is sparse, soft-edged 3-octave noise in sill pixels (~24 px blobs, rotated octaves to hide the value-noise grid), shifted by the same gust signal and lulls as the grass. `dapple` = 0.25 (asserted ≤ 0.6).
- Result: leaf shadows only where the sun actually lands (they stop at the mullion shadows), and they sway with the wind (`loops_sill2x.mp4`).
- Cost: the canvas grows from 0.48 to 1.13 Mpx because the sill sits below the grass. Pixels that are neither grass nor sill cost 1–2 fetches and return the plate. If the measured power is too high, split into two canvases (grass, sill); the shader is the same.

**Crossfade:** `setKey({plate, sun}, seconds)` uploads into the B textures, mixes plate and sun mask in the shader, swaps A/B at the end and returns a Promise. The host fades its base `<img>` over the same seconds. Tested 15:00 → 15:20 over 3 s.

**Pausing:**
- Own timer: `setTimeout(1000/fps)` → `requestAnimationFrame` → draw, cleared on `visibilitychange`.
- `startLoops` chains onto `window.__setPaused(bool)`. The Mac app on `scene-macapp` (`mac/StudyWallpaper/.../main.swift`) already calls that hook from `NSWindow.didChangeOcclusionStateNotification`, `NSWorkspace.screensDidSleep/Wake` and screen lock, and its user script also holds rAF callbacks while paused.
- So no Swift change is needed: occluded, display asleep or locked means the timer is cleared and nothing wakes. The previous `__setPaused` is still called, and `stop()` restores it.
- Tested headless: pause stops the loop, resume restarts it, the host's hook is still called. Not yet run in the real app.

## Integration into the web player (`scene-webapp2`, `scene/live/player.html`): done on this branch

`origin/scene-webapp2` is merged into `scene-loops`. What changed:
- `scene/live/player.html`: optional loops layer (only if `frames.json` has `"loops"`).
  - `loops.js` is loaded with a dynamic `import()`. The canvas gets id `#loops` and sits after the two background `<img>`, before glow, dust, sprites and notes.
  - It is drawn from the player's single 18 fps `tick()` (`ownTimer: false`).
  - `showFrame` calls `setKey` with the same `--fade` duration and awaits the previous crossfade before starting the next.
  - The page now wraps `window.__setPaused` (the Mac app's occlusion/sleep/lock hook) and stops its `setTimeout` timer. Before this, the app's hook only held rAF callbacks, which this page never used, so the player kept running while occluded.
- `scene/live/mock_frames.sh`: env `FW` (frame width; 1440 here), `EXT` (`--ext` modules) and `LOOPS=1`. With `LOOPS=1` it bakes `s_HHMM.png` per frame and `loops_mask.png/.json` once, via the new `scene/loops_bake.py`, which works on a saved `.blend` with no beauty render.
- `scene/live/manifest.py`: adds `"loops"` and per-frame `"sun_mask"` when the mask is there.
- `scene/live/pack.py`: copies `web/loops.js` next to `index.html`.
- `scene/live/test_loops.js` (`node test_loops.js packdir outdir`), on a fake clock:
  - layer order
  - 15–20 draws/s from the page timer
  - `__setPaused(true)` stops all drawing and still calls the host's hook; `false` resumes
  - hidden page stops drawing
  - the 19:00 → 20:00 frame change is captured
  - no page errors
  - It writes 6 s of full-page frames.
- The existing `test_web.js` still passes with the loops layer on.

**headon2 bake** (`LAYOUT=headon2`, 1440×932, `--ext meadow,vineyard`, 4 mock frames at 8 spp):
- hfov 82°, 56 swaying materials.
- Classes in the mask: grass 7.5 k px, flowers 9.3 k, vine 28 k, tree 2.6 k, sill 15.8 k, cloud 5.7 k, sky 32 k.
- `Win_Sill` exists in headon2 and the meadow's `SillStone` is the outer ledge, so the class table needed one fix: headon2's cumulus material `CuDraft` was class 0 and is now class 6.
- The window is small in this layout: canvas 435×247 grid px of 1440×932 (8 % of the frame). The vineyard is far, so the motion is subtle: on a 1440 grid the 2 px-at-2880 cap is 1 grid px.
- Crossfade seam check on the capture: the difference across the canvas border moves smoothly from 17.5 to 16 (the frame edge's own gradient) during the 4 s fade, with no spike.
- Needs the meadow/vineyard modules from `scene-ext-meadow` / `scene-ext-vineyard` in `scene/exterior/`. They are not merged here.

Previews: `scene/previews/loops_wallpaper.mp4` (full page, 6 s across the 19:30 frame change), `loops_wallpaper_window2x.mp4` (window 2×), `loops_wallpaper.png`.

### Integration recipe (as implemented)

The player shows the frame nearest the clock time from `frames/frames.json`, crossfading two `<img>` with a 4 s CSS opacity transition. It runs one `setTimeout` timer at 18 fps that is cleared while `document.hidden`, and uses `LAYOUT=headon2` at 1440×932. Steps:

1. **Bake.** For the layout, render once with `--aov-loops` and keep `<key>_loops.png` + `<key>_loops.json`. For every frame, render with `--aov-loops` (or re-bake from its `.blend`) and keep `<frame>_sun.png`. The masks need the layout's exterior modules (`--ext meadow,vineyard`) to match the frames.
2. **Pack** (`pack.py` / `manifest.py`). Copy them next to the frames and extend `frames.json`:
   ```json
   {"W": 1440, "H": 932,
    "loops": {"mask": "loops_mask.png", "meta": "loops_mask.json"},
    "frames": [{"t": "17:30", "file": "f_1730.jpg", "sun_mask": "s_1730.png", "...": "..."}]}
   ```
   The mask/meta size sets the pixel grid. Plates (`file`) and sun masks may be any size of the same aspect (asserted). The mask is pixel-exact, so keep it at the plate's full resolution.
3. **Files to include:** `web/loops.js` (ES module, no dependencies). Serve it next to `player.html`.
4. **Start** (once the first frame is shown):
   ```js
   import { startLoops } from './loops.js';
   const loops = startLoops(bgHost, { plate: firstImg, sun: firstSunImg }, maskImg, meta, { ownTimer: false });
   ```
   `bgHost` is the positioned element that holds the two background `<img>` at 100 % width. The canvas is appended to it and positioned in %, so it follows any scaling. It sits above both `<img>`, so append it after them and below the notes/hands layers.
5. **Drive from the player's timer:** in the existing 18 fps tick, call `loops.draw(performance.now() / 1000)`. With `ownTimer: false` loops starts no timer of its own, so the player keeps a single timer and its existing `document.hidden` handling covers loops too. The Mac app's `__setPaused` hold on rAF does not reach a `setTimeout` loop, so the player should check `window.__paused` in its tick (or wrap `__setPaused` as loops does).
6. **Frame change:** where the player starts the `<img>` crossfade, also call `loops.setKey({ plate: nextImg, sun: nextSunImg }, fadeSeconds)` with the same duration (4 s). Wait for the Promise before starting another fade (it throws if one is running).
7. **Options:** `maxPx2880` 2, `tipPx2880` 3.5 (≤ 4), `wind` [x, y] direction in the camera's ground plane (default [1, −0.35]: left to right, slightly away), `speed` 1–3 m/s, `dapple` 0–0.6. Night frames: the sun mask is black, so the dapple vanishes; the grass keeps moving under the lull envelope.
8. **Errors:** everything throws (no WebGL, aspect mismatch, empty mask, bounds, shader compile). Let it reach the player's red `#err` banner.

Not done: a Mac `powermetrics` run, and a real (per-minute, final-quality) frame set.

**Still to do for production:**
1. Measure with `powermetrics` (A/B/A, `realtime-overlays.md` §7) in the Mac app. If 18–24 Hz over 1.1 Mpx costs > ~30 mW, split the canvas or drop to 15 Hz.
2. Optional: render the sway mask at final quality once per layout, and commit the masks next to the stills.

**Previews** (`scene/previews/`):
- `loops_window.mp4`: 6 s at 1:1, the whole canvas. Contains the 15:00 → 15:20 crossfade (2–5 s) and the dapple.
- `loops_meadow2x.mp4`: 2× nearest crop of the near meadow.
- `loops_sill2x.mp4`: 2× crop of the sunlit sill with the dapple.
- `loops_frames.png`: 6 frames, ⅓ s apart, plus |frame − frame0|×4.
- `loops_masks.png`: frame | R sway | G class | sun mask.

The previews were rendered headless (Chromium/SwiftShader) with a deterministic clock.
