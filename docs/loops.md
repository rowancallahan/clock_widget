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
| Max displacement, coordinate-plate test, 40 frames | **2.0 px** (bound is 2 px at 2880) |
| Pixels moving ≥ 1 px in any frame | ~12 % of the canvas |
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
- **Leaf dapple on the sill:** only plausible where something outside casts it (the sill geranium, the vine). Use a blurred, slowly translating dapple texture with `mix-blend-mode: multiply` (±5 %) over the sill rect. Mask it by the sunlit area from the sun light group (`no-rerender-tricks.md`), per lighting key. This is a CSS animation, ~0 mW (est). Not prototyped.

## (a) as implemented

**Masks** (`python scene/build.py ... --aov-loops` writes `<out>_loops.png` after the beauty render):
- R = sway weight = `k(material) · clamp(height above terrain / href, 0, 1)^1.5`. Height above terrain comes from `terrain_h` baked into a 1024² float texture, so instanced grass, vines and Poly Haven trees all work without per-object data. `k`/`href` per material class: grass 1.0/0.8 m, flowers 0.8/0.6 m, geranium 0.5, vine leaves 0.6/1.8 m, tree foliage 0.35/12 m. Everything else, and interior plants, is 0.
- G = class/8 (0 static, 1 grass, 2 flowers, 3 vine, 4 tree, 6 cloud, 7 sky).
- B = log2(1 + distance m)/11, 1 = sky.
- How: every material's shader leaves are swapped for one emission node group; Mix/Transparent nodes stay, so alpha-cut cards keep their shape. Glass is hidden from camera. The view transform is Raw, there is 1 bounce, no denoise and no compositor. True Cycles AOVs would need a multilayer EXR reader in the web pipeline; an 8-bit PNG is what the browser texture gets anyway.
- Class names are matched by regex in `CLASSES`: a new exterior module must name its foliage materials to match (or add a row), otherwise it is static.

**Runtime** (`web/loops.js`, test page `web/loops.html?plate=..&mask=..`):
- One WebGL canvas sized to the mask's bbox, placed over the still by CSS %.
- Per pixel: wind = slow sine + two octaves of value noise scrolling downwind (gusts travel across the field). `off = dir/max(1,|dir|) · maxpx · weight`, with `maxpx = 2 · width/2880`, so the bound holds by construction. It was checked at 2.0 px with a coordinate-encoded plate.
- Weight is dilated 2 px (max of 4 taps) so blade edges also pull over the ground behind them.
- Occluder guard: a displaced sample is rejected if it is static and nearer than the pixel (mullion, fence post, pot). So frames never smear into grass. Sky is passed through untouched.
- 24 fps via `setTimeout` + `requestAnimationFrame`, stopped on `visibilitychange`; `powerPreference: 'low-power'`; context `alpha:false`.
- Errors throw (no WebGL, mask/plate size mismatch, empty mask, shader compile).

**Still to do for production:**
1. Crossfade: upload the incoming plate as a second texture and `mix` in the shader during the minute fade (one extra fetch). Otherwise the canvas shows the old plate over the new base for the fade's duration.
2. In WKWebView, also pause on `NSWindow.occlusionState` and screen sleep; `visibilitychange` alone does not fire for a covered desktop window.
3. Measure with `powermetrics` (A/B/A, `realtime-overlays.md` §7). If 24 Hz costs > ~30 mW, drop to 15 Hz: grass motion at ≤ 2 px is still smooth at 15 Hz (est).
4. Optional: render masks at final quality only once per layout change. Commit them next to the stills.

Previews: `scene/previews/loops_masks.png` (still with the crop box | R sway | G class) and `scene/previews/loops_frames.png` (6 frames at 0.4 s, plus |frame − frame0|×4).
