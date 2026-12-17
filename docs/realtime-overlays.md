# Real-time overlays on the pre-rendered study scene

Status: research, no code, nothing measured on a Mac (this was written on a Linux box). Read with `no-rerender-tricks.md` (light groups, albedo swap, storage), `fast-iteration.md`, `farm-study-scene.md`, `scene/live/player_gl.html`, `scene/overlay/`. There is no `research/` directory.
Numbers marked (est) are my arithmetic or judgement. "Recalled" sources were not fetched this session. Target: ~100 mW above idle on an M-series MacBook Air.

## 0. Principles

1. **Power is set by what wakes up, not by the shader.** The base image changes once a minute; the second hand once a second; only the pendulum and dust need 15–30 Hz. Every full-frame present at 60 Hz costs more than all the shading below combined (est). Design for *zero* app wakeups between events.
2. **Use Core Animation as the animator.** An explicit CA animation (or a CSS transform animation that WebKit maps to one) runs in the render server, so the app process is not woken per frame (recalled; verify with the wakeup count in section 7). Put each moving thing in its own small layer.
3. **Pre-rendered light, live albedo.** Everything that must sit in the room's light uses the pass data we already render (`no-rerender-tricks.md` section 1). No network runs live.
4. **One output-referred finish.** Tone-map, grain and dither once, over the composite, so base and overlays share them.

## 1. Background playback

Frame budget: 2880×1864, ~1 frame/min while the sun is low, sparser at midday.

| Option | Decode / update cost | Storage (est) | Verdict |
|---|---|---|---|
| Still per minute, HEIC/AVIF/PNG, swapped by app | one decode per minute, tens of ms | 0.15–1 MB per HEIC (see `no-rerender-tricks.md` section 7) | **Simplest; best for power.** HEIC must be decoded to RGBA16F, so keep one decoded texture and one incoming |
| Intra-only HEVC Main10 (one I frame per minute), VideoToolbox | hardware, one frame per minute, ~ms | 0.5–1.5 MB per frame (est) | Same power as stills; one file, 10-bit pipeline, sequential access |
| Long-GOP HEVC / AV1 Main10 | decode a GOP from its key frame | 3–5× smaller than intra (est): consecutive minutes are near-identical | Smallest file; seek cost is irrelevant at 1 frame/min. Do not *play* it: use `AVAssetReader`/`VTDecompressionSession` and decode on demand |
| Real-time video playback at 24–30 fps | continuous decoder + compositor | n/a | **Reject.** Waking at 30 Hz for a one-minute change |

- **HEVC vs AV1.** HEVC hardware decode exists on every Apple Silicon Mac ([Jellyfin, VideoToolbox](https://jellyfin.org/docs/general/post-install/transcoding/hardware-acceleration/apple)). AV1 hardware decode only exists on M3 and later, with software fallback below that ([oxideav-videotoolbox](https://docs.rs/crate/oxideav-videotoolbox/latest/source/README.md), [Apple forums](https://developer.apple.com/forums/thread/739953), [FFmpeg #10642](https://trac.ffmpeg.org/ticket/10642)). A software AV1 decode of a 5 Mpx frame once a minute is still cheap, but HEVC Main10 is the safe default. Browser: Safari decodes HEVC; Chrome/Firefox on Mac use VideoToolbox for AV1 on M3+ ([Mozilla bug 1871796](https://bugzilla.mozilla.org/show_bug.cgi?id=1871796)). I found no controlled power comparison of HEVC vs AV1 on M3, so none is claimed.
- **Why a crossfade is enough at 1-minute spacing.** From `no-rerender-tricks.md` section 2: a sun-patch edge moves ~80 px per 10 min, so ~8 px per minute (est), while the 0.5° sun disc gives a ~17 px penumbra. A 50 % blend of two frames 8 px apart is inside the penumbra, so the "double edge" is a slightly wider soft edge. At 10-minute spacing it is two visible half-bright patches. So 1-minute frames need no interpolation; sparse midday frames do (section 2).
- **Update rule.** At each local minute boundary: decode the next frame (off-main), crossfade over 3–6 s (a ~1-frame-per-100-ms step is enough; the change is slow) in a single small shader pass or layer opacity animation, then stop drawing. Across the crossfade do the blend in **linear light**, not on 8-bit sRGB.
- **Bit depth.** Use 10-bit through decode and blend; the panel is 8-bit + dithering in practice. Grow the dither at the final pass (section 3.4), otherwise sky gradients band.
- **Do not draw when nothing is visible.** Pause on `NSWindow.occlusionState` not visible, screen sleep, lock, and optionally Low Power Mode (`ProcessInfo.isLowPowerModeEnabled`). This is the largest saving of all.
- **Colour.** Tag frames Display P3 or sRGB explicitly, and pre-convert; do not rely on WKWebView matching `<video>` vs canvas colour management.

## 2. Frame interpolation between keyframes

Question: which gives invisible minute-to-minute sun motion where keyframes are sparse?

| Method | Handles moving sun patch? | Risk | Live cost |
|---|---|---|---|
| Cross-fade | no beyond ~1–2 min spacing (section 1) | double patches | free |
| **RIFE** ([ECCV22](https://github.com/hzwer/ECCV2022-RIFE)) offline | mostly; real-time class, multi-scale residual flow ([survey](https://arxiv.org/pdf/2506.01061)) | trained on 8-bit natural video; may smear hard-edged light patches; fails when the patch *appears* (sun entering a window) | none if baked |
| **FILM** ([Google](https://github.com/google-research/frame-interpolation)) | designed for large motion via feature pyramid; slower | same domain gap; scored worse than RIFE on DAVIS FID in one comparison (68.9 vs 57.7, [4DiM](https://arxiv.org/pdf/2407.07860)) | none if baked |
| 2024–2026 large-motion and diffusion VFI: [SGM-VFI](https://arxiv.org/pdf/2404.06913), [EDEN, CVPR25](https://cvpr.thecvf.com/virtual/2025/poster/32760), [LDF-VFI](https://arxiv.org/html/2601.14959), [SG-RIFE](https://arxiv.org/pdf/2512.18241) | claims better LPIPS/FID on large motion; no common benchmark across them | generative methods invent texture and are not temporally consistent across the *series* we want. Self-reported numbers only | offline only |
| **Flow-warp of the sun light group** (doc `no-rerender-tricks.md` B) | yes, geometry-guided; warp sun group only, sky is smooth | mullions, appearing patches | one extra texture fetch |
| **Sun time map** (doc C, my idea, untested): per pixel enter/exit time + penumbra, smoothstep in shader | **exact edge motion, sharp** | visible geometry only; glossy highlights still need crossfade | 1 ALU pass per minute |
| **Relit G-buffer**: recompute N·L from the Normal pass and sun direction; shadows from a screen-space march of the Z pass | N·L term: exact. Shadows: only occluders on screen, with Z-pass resolution and step artefacts | contact-shadow march per pixel per update is cheap *once a minute*, but wrong where the occluder is a thin mullion or off-frame, and ignores GI | ~1 pass per minute |

**Answer.** For invisible sun motion: (1) render 1-minute frames wherever the sun patch moves fast; (2) for the sparse midday stretch, use the **sun time map** where it validates, and **flow-warp of the sun group** (RIFE or SGM-VFI on the *sun light group only*, in linear light stored as log-encoded 16-bit) elsewhere; (3) never interpolate beauty with a generative model. Relit G-buffer is good for the *diffuse N·L modulation* (a free refinement of the time map), not for shadow edges.
Validation I would run before trusting any of it: drop every other keyframe, interpolate it, and compare to the held-out true frame with FLIP/LPIPS plus the *edge position error in px* of the sun-patch boundary (target < 1 px, matching the 17 px penumbra). Also run the interpolated sequence as a flip-book and look for shimmer: per-pair networks can change fine texture frame to frame, which is why interpolation is baked offline and the result is reviewed, not run live.

## 3. Relighting the overlays so they sit in the scene's light

### 3.1 Albedo swap with the light passes (use this)
`new = beauty + (DiffDir + DiffInd) × (new_col − old_col)`, derived and caveated in `no-rerender-tricks.md` section 1. For ink on paper, the dial calendar sectors and the notes, the covered surface is matte, so this is exact enough. Store, per lighting key and only for the overlay crops: `D = (DiffDir+DiffInd)×DiffCol` (what the diffuse term contributed) as RGB, plus the old albedo. Then ink with albedo multiplier `m` (0–1): `out = beauty − D × (1 − m)`. No division. If the surface has a sheen, ink keeps its gloss: leave Gloss untouched, or reduce it by ink coverage if ink is matte.

### 3.2 Per-pixel irradiance from a pre-rendered shading pass
Equivalent but explicit: `E = (DiffDir+DiffInd)` (the "irradiance"), a smooth quantity except at shadow edges. Store it at **1/4 resolution**, 8-bit LogLuv or ASTC HDR 6×6 (~0.7 MB per crop, est), interpolated over time with plain linear mixing, because only shadows move and they are low-frequency on paper. Apply as `out = E_up × albedo_new` where the overlay is *replacing* the surface. Choose 3.1 when the overlay is a small change over a visible surface (ink), 3.2 when you draw a whole new surface (a new sticker, a dial sector fill).

### 3.3 Neural relighting / deferred neural shading — not worth it
Papers: neural deferred shading that regresses colour from PBR textures + light ([arXiv 2504.12273](https://arxiv.org/html/2504.12273v2), conv version [2512.19522](https://arxiv.org/pdf/2512.19522)); single-step flow-matching renderer conditioned on a G-buffer ([RenderFlow, 2601.06928](https://arxiv.org/html/2601.06928v1)); diffusion relighting listed in `no-rerender-tricks.md` section 5. Reasons to skip: we already hold the exact passes, so a network only adds error; they are trained to a *different* renderer, so noise, tonemap and GI character would not match Cycles; a conv net over a full frame is orders of magnitude over the whole 100 mW budget if run each update (est: even a small net at 5 Mpx is ~10⁹–10¹¹ MACs per pass; I did not measure any of these papers' networks on Apple hardware); and ink and glass are already handled by 3.1. Only conceivable use: **offline**, to fill passes for a region we cannot re-render, and even then a border render (`fast-iteration.md`) is cheaper and exact.

### 3.4 Matching noise, grain, blur, depth of field
- **Sharpness.** The base image is denoised (OIDN, `fast-iteration.md`) and anti-aliased by Cycles' pixel filter (Blackman-Harris, 1.5 px default width, recalled). An overlay drawn with a crisp 1-px edge will look pasted on. Render glyphs / SDF edges at 2–4× and downsample with the same filter, or widen the SDF edge ramp to ~1.5 px.
- **Depth of field.** If the render camera has DoF, blur notes/dial overlays by the circle of confusion from the Z pass; if the camera is pinhole, skip. Check `scene.camera.data.dof.use_dof` first; I did not.
- **Grain.** The denoised base has little noise, so do not add a lot. Add one final-pass grain of ≤ 1 LSB sigma plus a **static** blue-noise dither (same texture every frame, so nothing shimmers and nothing needs redrawing). Spatiotemporal blue noise ([Wolfe et al., EGSR 2022](https://arxiv.org/abs/2112.09629)) matters only if the grain animates, which for a wallpaper it should not.
- **Colour.** Do all compositing in linear float, tone-map after. Match exposure to the frame's metadata, not to a fixed constant.

## 4. Hands and pendulum

Existing plan (`farm-study-scene.md`, `sprites.py`): pre-rendered sprites per lighting key (pendulum 16 frames, hour 48, minute 60, second 60, with shadows). The atlas is correct by construction but multiplies by lighting keys and cannot show a different light without a re-render.

| Approach | Quality | Memory | Wakeups / GPU | Verdict |
|---|---|---|---|---|
| Sprite atlas, pre-rendered per angle | exact (includes glass, shading, shadow) | ~9,000 sprites per lighting key (est, small each) | per redraw: a few quads | Safe fallback; heaviest to bake |
| **One master sprite + rotation in a CA layer**, shadow as second layer | hand shading is angle-independent in this flat design (check) | 1 sprite + 1 shadow sprite per lighting key | **none per frame** (render-server animation) | **Best for power** |
| Analytic SDF in a fragment shader (segment/polygon SDF + AA via `fwidth`) | crisp at any scale; shadow = same SDF offset and blurred (`smoothstep(−w, w, −sdf(p−d))`) | none | small scissored pass at 1 Hz (second) / 30 Hz (pendulum) | Best if the hand needs per-pixel lighting or the dial is zoomed; needs the app to redraw |

**Baked lighting.** Colour = baked albedo × light read from a tiny 1-D / 2-D LUT (`hand_angle × lighting key`), baked from Cycles by rendering the hand at a few angles. Parallel-light shadows are exact as *the same silhouette translated by `d`* (translation of a rotated shape = rotation about a shifted pivot), so the shadow layer rotates about `pivot + d`; blur it by a constant for hands that sit a few mm off the dial (penumbra ∝ height, nearly constant along a flat hand). Update `d` and opacity per lighting key, not per frame.
**Glass.** Hands are behind the dial glass. The Cycles glass reflection is in the Glossy passes. Bake the reflection of the room on the glass as an **additive overlay on top of the hands**, from the glossy pass masked to the glass via cryptomatte: `out = hands_over(base − R) + R`. Keep `R` low-resolution (it is smooth), per light key. The existing pre-rendered sprites already include `R`; the master-sprite approach must add it back. Pendulum door glass the same way.
**Pendulum motion.** 2 s period, ±4°: a sine. CSS `animation-timing-function: cubic-bezier(.37,0,.63,1)` with `alternate infinite` approximates ease-in-out-sine on the compositor. Phase-lock to wall time on start; no per-frame JS. On macOS native use `CABasicAnimation` on `transform.rotation.z`.

## 5. Dust and god rays

- **Beam.** The `haze` volume pass (`no-rerender-tricks.md` section 3) is already in the base, per sun frame. A live shaft only needs *modulation*: a 1/8-res multiplicative texture with drifting noise at 5–10 Hz (what `player_gl.html` does at 160–640 px). Screen-space radial god rays ([Mitchell, GPU Gems 3 ch. 13](https://developer.nvidia.com/gpugems/gpugems3/part-ii-light-and-shadows/chapter-13-volumetric-light-scattering-post-process), recalled) need ~50–100 taps per pixel and an occlusion mask; on a still image they duplicate what the volume pass already encodes. Skip.
- **Motes.** 30–80 sprites, additive, size 1–3 px, gated by the beam mask `shaft(p)` (the sun's visibility mask, or time-map V(t)). Brightness from the Henyey–Greenstein phase (recalled), `p(θ) = (1−g²) / (4π (1+g²−2g cosθ)^1.5)`, g ≈ 0.6–0.8 for dust: the camera looks toward the window, so forward scatter is strong and nearly constant across the frame; so bake it as a per-mote constant, not per-pixel. Add a slow brightness twinkle with a 2–5 s period; do not use fast flicker.
- **Temporal stability.** If any stochastic per-pixel sampling is kept (jittered shaft taps), use spatiotemporal blue noise ([Wolfe et al.](https://arxiv.org/abs/2112.09629); [NVIDIA blog](https://developer.nvidia.com/blog/rendering-in-real-time-with-spatiotemporal-blue-noise-textures-part-1/)); plain white noise per frame gives crawling grain. Better: no per-pixel noise at all; motes are positions, and their drift is a closed-form function of time (as `player_gl.html` does), so there is no integration state to go unstable.
- **Power.** 60 points at 15–20 Hz in a small scissored rect. A `CAEmitterLayer` is another option (render-server simulated, recalled); it has no phase function, so brightness would be a per-cell constant.

## 6. Handwriting on paper

- **Glyphs.** The repo already uses [Caveat](https://fonts.google.com/specimen/Caveat) (`scene/overlay/Caveat.ttf`, `comp.py`). Draw each note's text once a day (CoreText / canvas 2D) at ≥ 2× the on-screen size, with per-glyph baseline jitter (±2 %), small rotation (±3°), and stroke-width variation; real handwriting tests (a two-weight blend of the font at 400/700) are cheap.
- **Placement.** `comp.py` warps with a 4-corner perspective from `geo.json`. A curled or draped note will not fit a homography; render a Cycles **UV pass** (a standard pass) for the note meshes and sample the ink texture at UV per pixel. That also follows the paper's displacement for free and needs no corner solving.
- **Ink and bleed.** Ink density = blur(glyph mask, σ ≈ 0.5–1 px) → threshold with paper-fibre noise (tileable 256² noise sampled at the UV) → density; add a dark core (a second narrower threshold) for pen pressure. Then 3.1: `out = beauty − D × (1 − m)` with `m = mix(1, ink_albedo, density)`. Multiply, not alpha-over: ink *absorbs the light that reaches the paper*, so a note in sunlight is brighter ink-on-paper than a note in shadow, and ink never glows. SDF text ([Valve 2007](https://cdn.akamai.steamstatic.com/apps/valve/2007/SIGGRAPH2007_AlphaTestedMagnification.pdf), [Red Blob Games](https://www.redblobgames.com/articles/sdf-fonts/)) gives resolution-independent edges and cheap bleed (widen the threshold), but multi-channel SDF is only needed for sharp corners, which handwriting does not have; a plain 8-bit field is enough.
- **Paper texture.** The paper's texture and shading are already in the beauty; the ink must not re-add them. A small additive "ink lift" along paper fibres (ink pools in valleys) is the only extra, from the Normal pass.
- **Lighting.** Use `D` or `E` (3.1/3.2) from the note crop, interpolated over time. The old code (`comp.py`) scaled ink colour by a single luminance sample at the note centre; that misses shadow gradients across the note.
- **Update.** Rebake the note texture once per day, or per calendar change; upload one texture; no per-frame work.

## 7. Power budget

I have **no** direct measurements for these techniques. Numbers are estimates of the *delta above an idle desktop* on an Air-class M-series, to be replaced by the protocol below. Comparable published data points are sparse: [Eclectic Light](https://eclecticlight.co/2025/01/06/power-modes-and-apple-silicon-gpus/) gives GPU `powermetrics` figures at 0.1 s sampling but warns the mW numbers are uncalibrated ([source](https://eclecticlight.co/2025/09/07/last-week-on-my-mac-coming-soon-to-your-macs-neural-engine/)); an [Apple forum thread](https://developer.apple.com/forums/thread/819927) reports `gpu_power` at about a third of system DC power on an M4 Max, so package numbers understate the cost of waking the system.

| Technique | Rate | Est. power delta | Basis |
|---|---|---|---|
| Static base layer, nothing animating | 0 Hz | ~0 mW | no app wakeups; compositor idle |
| Minute change: decode + 4 s crossfade | once per min | 1–5 mW average (est) | ~4 s of full-frame blend each 60 s |
| Hardware HEVC/AV1 decode of one frame | once per min | negligible (est) | ASIC, ~ms |
| Real-time video (30 fps decode + present) | 30 Hz | 150–400 mW (est) | continuous decode + full-frame compositing |
| Second hand, CA layer animation | 1 Hz | < 5 mW (est) | one step per second, render server |
| Pendulum, CA animation | 30–60 Hz render-server | 5–20 mW (est) | small layer; verify the render server, not the app, wakes |
| Pendulum, WebGL scissor redraw | 30 Hz | 30–80 mW (est) | app wakeups + GL context + compositing of its canvas |
| Analytic SDF hand pass | 1–30 Hz | 5–40 mW (est) | small scissored pass; cost is the wakeup, not ALU |
| Dust motes (60 sprites) | 15–20 Hz | 15–40 mW (est) | small rect |
| Beam modulation 160–320 px | 5–10 Hz | 5–15 mW (est) | tiny target + screen blend |
| Albedo-swap/ink relight, minute update | once per min | ≈ 0 mW | one small pass per minute |
| Neural relight (conv net per update) | per minute | ≥ 50–200 mW average (est) | not measured; plausible 1–5 s of GPU/ANE per minute |
| Full-frame 60 Hz WebGL | 60 Hz | 400–1000 mW (est) | reject |

**How to measure** (do this before choosing between rows):
1. Fixed conditions: same screen brightness, battery, no other apps, Low Power Mode noted, wallpaper pinned to one display, 5-minute windows, alternate A/B/A to cancel drift.
2. `sudo powermetrics --samplers cpu_power,gpu_power,ane_power,tasks -i 1000 -n 300` (needs root; units mW; ±uncalibrated, so only compare against the same machine). Watch the `tasks` sampler for wakeups/s of the app *and* of WindowServer and the WebKit GPU process.
3. System-level truth: `ioreg -rn AppleSmartBattery` (Amperage × Voltage) averaged over the window, or a wall meter on MagSafe, since package power omits display and DRAM.
4. Instruments: Energy Log + Metal System Trace (GPU active time per frame) + Core Animation Instruments (Commits, Offscreen passes, "Flash updated regions" to see what repaints).
5. Safari/Web Inspector Timelines (Layers, Energy) for the WKWebView page. Count `requestAnimationFrame` calls per minute: the target for the idle state is zero.

## 8. Recommended pipelines, ranked by quality per milliwatt

### (a) Browser (WebGL2/CSS)
1. **Base image as a still** (`<img>`/canvas) swapped each local minute with a 3–6 s opacity crossfade of a second layer (CSS opacity transition on a composited layer, so no JS frames). Frames: 1-minute where the sun moves fast, offline flow-warped sun-group frames elsewhere. *Best quality per mW.*
2. **Hands and pendulum as DOM layers with CSS transforms** (`will-change: transform`), master sprite + shadow sprite + glass-reflection overlay layer; pendulum `cubic-bezier(.37,0,.63,1)` alternate; second hand steps from a timer once per second.
3. **Notes and dial sectors baked into a texture once per day and composited by a one-shot canvas draw** per lighting key with `D`/`E` crops (albedo swap), not per frame.
4. **Dust + beam in a small WebGL canvas** over the beam's bounding box, capped at 15–20 Hz, paused on `document.hidden` and `IntersectionObserver`. `player_gl.html` already has the shape of this.
5. Final grain + dither baked into the base frames offline (static), so the browser has no full-frame pass.
Reject: full-frame WebGL redraw at rAF, any in-browser ML.

### (b) Metal / native macOS
1. **Base: `CALayer.contents` = a decoded `IOSurface` / `CGImage` per minute**, crossfade via `CABasicAnimation` on opacity. Decode off-main with VideoToolbox (HEVC Main10 intra) or ImageIO. No Metal pass at idle. Pause on occlusion / sleep / lock.
2. **Hands and pendulum: CA layers with explicit animations**, shadow layer rotated about the shifted pivot, glass reflection as an additive layer on top (blend mode `plusL`/`CIAdd` filter costs an offscreen pass; prefer baking the reflection into a layer with premultiplied additive alpha, i.e. alpha 0 and RGB = R).
3. **Notes, dial sectors, relight: one tiny Metal compute/fragment pass per minute/day** writing an `MTLTexture`/`IOSurface` into a sublayer, using `D`/`E` crops and the UV pass. Zero between updates.
4. **Dust + beam modulation: a small `CAMetalLayer` over the beam box**, `CADisplayLink`/timer at 15–20 Hz, Metal heap-allocated, one draw; or `CAEmitterLayer` for motes.
5. Only if (1)–(4) leave margin: analytic SDF hands for a zoomed dial. Skip neural shading.

### Open tests (run before committing)
(a) Does a CSS/CA animated layer run without waking the app? (wakeups/s). (b) Time-map vs flow-warp vs crossfade on a held-out frame, edge error in px. (c) `D` crops recover a swapped-colour reference render (extends the check in `no-rerender-tricks.md`). (d) Glass reflection `R` additive overlay vs the pre-rendered sprite pixel diff. (e) The power table above, replaced with measured numbers.
