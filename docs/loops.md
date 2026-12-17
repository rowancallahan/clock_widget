# Subtle motion on the still ("loops")

Goal: grass, vines, clouds, dust and light that look alive, for almost no runtime cost (no full-frame 60 Hz redraw, a few % GPU at most on a MacBook Air) and cheap to bake once.
Read with `realtime-overlays.md` (branch `scene-rt-research`). That doc sets the principle: **power is set by what wakes up, not by shader ALU**.
Numbers marked (est) are estimates. Nothing here was measured on a Mac: this was written on a 4-core Linux box with Blender 5.3.1 (pip `bpy`) and headless Chromium (SwiftShader).

## Measured here

| What | Number |
|---|---|
| Mask render (`--aov-loops`), 2880×1864, 16 spp emission-only, CPU | **34 s** (beauty draft at the same size: 145 s) |
| Mask render at 960 wide | ~15 s |
| Swaying region (bbox of sway > 0, padded) | 617×784 px = **0.48 Mpx = 9 % of the frame** |
| Max displacement, coordinate-plate test, 40 frames over 60 s | **3.16 px** (bounds: 2 px everywhere, 3.5 px for tall near tips, at 2880) |
| Pixels moving ≥ 1 px | ~6 % of the canvas on average (lulls included), 8–18 % of the near meadow |
| Frame time in SwiftShader (CPU rasteriser) | 15 ms. Not representative; a Mac GPU does 0.48 Mpx × ~7 fetches in well under 0.1 ms (est) |

The masks do not depend on the sun: **one mask per camera/layout**, shared by every minute still.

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
- **Leaf dapple on the sill:** only plausible where something outside casts it (the sill geranium, the vine). Use a blurred, slowly translating dapple texture with `mix-blend-mode: multiply` (±5 %) over the sill rect. Mask it by the sunlit area from the sun light group (`no-rerender-tricks.md`), per lighting key. This is a CSS animation, ~0 mW (est). Prototyped in `loops.js` (see below).

## (a) as implemented

**Masks** (`python scene/build.py ... --aov-loops` writes `<out>_loops.png` and `<out>_loops.json` after the beauty render):
- R = sway weight = `k(material) · clamp(height above terrain / href, 0, 1)^1.5`. Height above terrain comes from `terrain_h` baked into a 1024² float texture, so instanced grass, vines and Poly Haven trees all work without per-object data. `k`/`href` per material class: grass 1.0/0.8 m, flowers 0.8/0.6 m, geranium 0.5, vine leaves 0.6/1.8 m, tree foliage 0.35/12 m. Everything else, and interior plants, is 0.
- G = class/8 (0 static, 1 grass, 2 flowers, 3 vine, 4 tree, 5 sill = dapple receiver (inner sill board + meadow `SillStone`), 6 cloud, 7 sky).
- B = log2(1 + distance m)/11, 1 = sky.
- JSON: camera hfov (88° here) and size, so the shader can put pixels back on the ground plane.
- How: every material's shader leaves are swapped for one emission node group; Mix/Transparent nodes stay, so alpha-cut cards keep their shape. Glass is hidden from camera. The view transform is Raw, there is 1 bounce, no denoise and no compositor. True Cycles AOVs would need a multilayer EXR reader in the web pipeline; an 8-bit PNG is what the browser texture gets anyway.
- Masks can be redone from the saved `<out>.blend` without the beauty render: open it and call `loops_aov.render(build, png)` (36 s at 2880).
- Class names are matched by regex in `CLASSES`: a new exterior module must name its foliage materials to match (or add a row), otherwise it is static.

**Wind model** (`web/loops.js`; test page `web/loops.html?plate=..&mask=..&meta=..[&plate2=..]`):
- Each pixel is put back on the ground plane from its depth and the hfov (lateral, forward in metres, camera frame).
- A 2-octave noise field (7 m and 2.5 m cells) is advected downwind at 2 m/s (`speed`, asserted to be 1–3 m/s). Gusts are coherent patches that travel across the field and get smaller and faster on screen with perspective.
- Tips lag the base by 0.6 s × weight. A whole-field lull envelope (1D noise of time, ~20–40 s) drops motion to 20 %. A small smooth-noise flutter keeps calm grass from freezing.
- Bend goes downwind with a slight dip of the tips. Grass > vines > trees comes from the per-material `k` in the mask.
- Bounds: `maxPx2880` = 2 px everywhere; `tipPx2880` = 3.5 px for tall blades (weight > 0.55) nearer than 12–25 m. Here the tall foreground grass is at 11–33 m, not the 3–8 m one might guess. Asserted `maxPx <= tipPx <= 4`; the direction vector is normalised, so the bound holds by construction. **Measured: max 3.16 px over 40 samples across 60 s (coordinate plate); ~6 % of canvas pixels move ≥ 1 px on average, 8–18 % of the near meadow.**
- Visibility: at 2 px the far field reads as "breathing", not wind. The 3.5 px foreground tips are what sell it (see `loops_meadow2x.mp4`). For scale, real grass at 15 m swaying 15 cm is ~15 px at this focal length, so even 3.5 px is understated. Raising `tipPx2880` toward 4 is the knob, if wanted.
- Weight is dilated 2 px (max of 4 taps) so blade edges also pull over the ground behind them.
- Occluder guard: a displaced sample is rejected if it is static and nearer than the pixel (mullion, fence post, pot). Frames never smear into grass (frame area max diff 1/255 in the capture). Sky is passed through untouched.
- 24 fps via `setTimeout` + `requestAnimationFrame`, stopped on `visibilitychange`; `powerPreference: 'low-power'`; `alpha:false`. Errors throw (no WebGL, plate/mask/meta mismatch, empty mask, no sill pixels, bounds, shader compile).

**Crossfade:** `loops.setPlate(img, seconds)` uploads the next minute's plate into a second texture. The shader mixes the two, and the textures swap when the fade ends; it returns a Promise. The host fades its base `<img>` over the same time (`loops.html` does both). This was tested in the capture: a 15:00 → 15:20 plate fade over 3 s, and the Promise resolved.

**Sill dapple (CSS, no per-frame JS):**
- The receiver area is class 5, eroded 3 px. Anti-aliased sky/frame edges average to the same G value, so the raw class test picks up the whole window outline.
- It is intersected with "sunlit": plate luma above 150, ramped. That becomes an alpha mask (`mask-image` data URL).
- Inside: two tiling layers of blurred leaf blobs (generated once on a canvas), moved by Web Animations `transform` keyframes with irregular timing (5.3 s and 3.1 s, ±9 and ±5 plate px). The layer is `mix-blend-mode: multiply` at 35 %.
- Transform-only animation should stay on the compositor. **Verify in WKWebView**: `mask-image` + `mix-blend-mode` may force repaints, in which case switch to a pre-multiplied PNG and plain opacity.
- Limits: the dapple is a soft generic texture, and the luma threshold is per still. Per lighting key it should come from the sun light group (`no-rerender-tricks.md`), not from luma.

**Still to do for production:**
1. In WKWebView, also pause on `NSWindow.occlusionState` and screen sleep; `visibilitychange` alone does not fire for a covered desktop window.
2. Measure with `powermetrics` (A/B/A, `realtime-overlays.md` §7). If 24 Hz costs > ~30 mW, drop to 15 Hz.
3. Sunlit mask for the dapple from the sun light group per lighting key, and the dapple direction from the sun azimuth.
4. Optional: render masks at final quality once per layout change, and commit them next to the stills.

**Previews** (`scene/previews/`):
- `loops_window.mp4`: 6 s at 1:1, full window region. Contains the crossfade (15:00 → 15:20 plate, from 2 s to 5 s) and the sill dapple.
- `loops_meadow2x.mp4`: 6 s, 2× nearest-neighbour crop of the near meadow.
- `loops_frames.png`: 6 frames, ⅓ s apart, plus |frame − frame0|×4.
- `loops_masks.png`: still with the crop box | R sway | G class.

The previews were rendered headless (Chromium/SwiftShader) with a deterministic clock, so frame pacing is exact, not live.
