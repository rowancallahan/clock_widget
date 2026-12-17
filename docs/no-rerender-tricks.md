# Changing the room without re-rendering it

Status: research, no code. Read with `farm-study-scene.md`, `scene/gpurender/README.md`, `scene/live/player.html`.
Frame: 2880×1864 = 5.37 Mpx. Numbers marked (est) are my arithmetic or judgement, not measured; test them on the preflight render.

Facts to settle first:
- The README renders **8** times of day; `farm-study-scene.md` plans **~102** (every 10 min). Section 2 shows 8 is not enough for the sun and 102 full frames is wasteful. The plan at the end splits them.
- `player.html` mixes 8-bit sRGB (`base.jpg`) in a 2D canvas. Every trick below that changes brightness or tint needs **linear HDR** data and a shader (Metal now, WebGL/WebGPU for the browser player).

## 1. Albedo swap (dial sectors, notes)

Cycles beauty is `(DiffDir + DiffInd) × DiffCol + Gloss* + Transmission* + Emit` (+ volume). So
`new = beauty + (DiffDir + DiffInd) × (new_col − old_col)`. No division is needed, so it is exact where the surface is diffuse and nothing else depends on the changed colour.

Where it breaks:
| Case | Effect | Fix |
|---|---|---|
| Glossy or coated surface (varnished dial, paper sheen, glass over the dial) | specular is unchanged by DiffCol; a tinted lacquer should tint the highlight | store `Gloss*` too; for tinted metal use `GlossCol`. Dial paint is matte: fine |
| Colour bleeding | a recoloured patch also lights its neighbours. A 5 cm sector on a 40 cm dial changes nearby bounce by well under 1% (est) | ignore for sectors and notes. Book spines recoloured en masse (shelf bounce) would show: re-render that region (section 4) |
| Shadow of changed geometry | pixel maths cannot move shadows | never swap geometry; only colour |
| Glass in front of the dial | does Cycles record DiffCol through specular glass? I believe colour passes continue through delta glass, but data passes (Normal, Depth, Cryptomatte) stop at it | assert on the preflight frame: swap a sector and diff against a real re-render |
| Denoise mismatch | passes are noisy, beauty is denoised, so the delta adds noise | render passes at the full 1024 spp, denoise the delta region, or store crops of denoised passes (Denoise node in the compositor) |
| Edges and text | DiffCol is anti-aliased in linear light, so edge mixing is right if you blend in linear | do the swap in linear float, then tone-map |

Only the dial, notes and board need passes at crop size; do not store full-frame Dir/Ind for everything. Whole-frame use is for light groups (section 3).
Sources: [Blender Cycles light groups commit (passes by group)](https://developer.blender.org/rBad35453cd19); [Blender manual, render passes](https://docs.blender.org/manual/en/latest/render/layers/passes.html) (not fetched here).

## 2. Smooth time of day

**Linear mixing is exact; shadows are the problem.** Light adds linearly, so `image = Σ w_g × group_g` is physically right for brightness, tint, a lamp, a dimmed sky. What is *not* linear is anything that moves: the sun patch and shadows slide with the sun.

Size of the problem (est): the sun moves ~15°/h in azimuth. A shadow edge cast ~2 m moves ~8 cm per 10 min. At ~1 px per mm that is ~80 px. The sun's 0.5° disc gives a ~1.7 cm (~17 px) penumbra. A cross-fade between two frames 80 px apart gives **two half-bright patches**, not one moving patch. So 10-min frames are not invisible; invisible would need ≲ 1–2 min spacing (hundreds of frames). Interpolation has to move the edge:

| Method | How | Cost | Limit |
|---|---|---|---|
| A. Plain cross-fade | blend neighbours | free | double edges on the sun patch, window frame shadows, clock shadow |
| B. Flow warp of the sun group | optical flow (RAFT, FILM, RIFE) between neighbouring `sun` passes; warp both, then blend. Use Depth/Normal/Position as guides | flow computed offline once per pair, stored as 2×16f (~11 MB raw per pair) (est); live warp is one texture lookup | fails where a patch appears from nothing (sun entering the window) and at thin occluders (mullions); needs ≤20-min pairs |
| C. **Sun time map (my idea, untested)** | direct sun = `V(t) × max(n·s(t),0) × sun_colour(t) × albedo`. `n` is the Normal pass and `s(t)` is known from the sun table. `V(t)` (0..1 sun visibility) per pixel is a 1-D signal across the day. Render 102 *cheap* visibility frames (white diffuse, sun only, ~32 spp, denoised), then store per pixel enter/exit times and penumbra width (3 channels, ~16 MB) | one shader evaluating a smoothstep per pixel; shadows move exactly and edges stay sharp | visible geometry only (fine: occluders are the window frame and clock, all in the frame); glossy sun highlights and sun-bounce still need crossfade (they are smooth, so fine); pixels lit twice in a day (rare) need a second interval |
| D. Keep 102 sun frames | existing plan; plain blend between 10-min pairs | 102 × sun group | 80 px ghosting remains; add B to fix |

Everything except the sun is smooth and can be sparse: `sky` changes with elevation only, so **8–12 keyframes**, denser at dawn and dusk (place by sun elevation: 0°, 3°, 8°, 15°, 30°, 45°, 60°, peak, then mirrored). Artificial lights do not change at all (section 3).
Interpolating with frame-interpolation networks: [RIFE](https://github.com/hzwer/ECCV2022-RIFE), [FILM](https://github.com/google-research/frame-interpolation) (recalled, not fetched; both pre-2023 but standard). Treat flow as an offline pre-warp only: no network runs on the Mac at wallpaper time.

## 3. Light groups (the main tool)

Cycles (3.2+) renders a pass per group. Python: `view_layer.lightgroups.add(name="sun")`; set `light.lightgroup = "sun"` per light/object and `world.lightgroup = "sky"`. Per-group variants exist for Combined, Diffuse/Glossy/Transmission Direct+Indirect, Emission, Environment and Volume passes (see the commit and the [Blender manual](https://docs.blender.org/manual/en/latest/render/layers/light_groups.html), not fetched here).
Constraints I found: a light belongs to **one** group only, so the groups sum to the Combined pass; a World texture is one group. There are bugs around deleting groups ([#117586](https://projects.blender.org/blender/blender/issues/117586), [#103507](https://developer.blender.org/T103507)): create the groups once, never rename, and check the sum.
Overviews: [Blender light-group workflow (RebusFarm)](https://rebusfarm.net/blog/blender-light-groups-a-step-by-step-workflow), [Poliigon](https://blog.poliigon.com/blog/4-simple-steps-to-set-up-light-groups-in-blender), [Blender Artists: limits of light groups](https://blenderartists.org/t/upgrading-cycles-light-groups-for-feature-film-compositing/1648523).

Proposed groups:
| Group | Contents | Varies with time? |
|---|---|---|
| `sun` | Sun light object (turn **off** `sun_disc` in the Sky Texture, or the sun is stuck in the world group with the sky) | yes: 10-min frames or the time map |
| `sky` | World sky + visible clouds | slowly: 8–12 frames |
| `lamp` | desk lamp (shade, bulb emission) | **no**: render once |
| `fill` | ceiling light | **no**: render once |
| `clock` | dial lamp | **no**: render once |
| `haze` | `Volume` pass of a thin haze volume (sun shafts, dust) | with `sun` |

**Big saving:** artificial lights are the same at 07:00 and 21:00, and the daylight bounce is linear, so the lamp groups need **one** render each with the world and sun off, not 8–102. Dusk lamp-on is then `w_lamp: 0→1` over minutes; no re-render, no pop. Costs: each group adds a pass (+~10–20% render time and memory, est); per-group noise adds, so weights above 1 amplify noise: render the artificial groups at higher spp.
Cloud passing the sun: the sun disc is tiny, so a cloud over it scales the `sun` group (and its bounce) as one scalar with a soft 10–30 s ramp. Overcast: `w_sun→0`, `w_sky` up and slightly cooler. Both exact in linear light. Render sun frames with no cloud in front of the sun.
Check at render time: `assert max|Σ groups − Combined| / mean < 1e-3`.

## 4. Region re-render (border render)

Use for real object changes (new book, moved plant). In Cycles set `scene.render.use_border = True`, `border_min/max_x/y` (and `use_crop_to_border = False` to get a full-size frame with only that region filled). Keep **the same seed and sample count**: the sampler is per-pixel, so unchanged pixels should come out identical (verify by diffing an unchanged object, test is cheap).
Finding the region: render old and new scenes at 32 spp, diff, threshold, dilate by ~64 px; shadows and GI footprint show in the diff, so the box includes them. Render the box plus a margin (≥ 64 px), then composite with a ~32 px feathered mask in linear light. Repeat for each light group and keyframe: cost ∝ area (a 300×300 box ≈ 1.7% of the frame, est). Large changes (a lamp, a window) or any change near the sun patch force a full-frame re-render of that group only, not of everything. Then rebuild the compressed textures.
Seam risk: noise pattern differs at the border if seed or spp differ; GI change from the new object leaks outside the box (tiny); keep that in mind when the object is big or bright.

## 5. Neural and learned tricks

| Trick | Verdict | Why |
|---|---|---|
| Neural relighting (IC-Light, ICLR 2025; [PI-Light 2601.22135](https://arxiv.org/abs/2601.22135); [LightCtrl 2603.15555](https://arxiv.org/abs/2603.15555); [indoor latent-intrinsics 2412.00177](https://arxiv.org/abs/2412.00177)) | **No** | We have exact physical passes. These models change albedo and fine detail, are not temporally consistent, and the papers themselves report failures on complex indoor scenes |
| Intrinsic decomposition | **No** | Cycles gives DiffCol and light exactly |
| 3D Gaussian splatting / NeRF baked from renders | **Not now** | Needs 100–300 views per lighting state, and lighting is baked into the splats (relighting splats is research). Compressed mobile splat renderers exist ([Mobile-GS, ICLR 2026](https://iclr.cc/virtual/2026/poster/10006810); [FlexGaussian](https://arxiv.org/abs/2507.06671)) but a 3M-splat scene is hundreds of MB and the GPU stays busy. For a wallpaper |
| Cheap parallax instead | **Maybe later** | Depth + Normal passes already stored; a mesh or 2.5D warp from the depth pass gives a few pixels of parallax for cursor movement at trivial GPU cost. Disocclusions need a background plate: render the room once from 2 camera positions ±3 cm if wanted (1 keyframe, not 8) |
| Real-ESRGAN / Topaz-style upscaling | Offline only, with a catch | Core ML ports exist ([Real-ESRGAN Core ML](https://huggingface.co/mlboydaisuke/Real-ESRGAN-x4-CoreML), [upstream paper](https://arxiv.org/abs/2107.10833)). The tile model hallucinates differently per frame, so **cross-fading keyframes flickers detail**. Our render is already native 2880×1864 at 1024 spp, so there is little to gain. Topaz is a paid desktop tool; I did not check its current price |
| Generative detail on top | Only on **albedo** | If enhanced once on `DiffCol` (static across all times) every keyframe stays consistent, and light multiplies it. Needs the recombine-from-passes pipeline for the whole frame. Medium effort, uncertain gain, do it after everything else |

Cost summary: none of these should run live. Offline per frame on an M-series Mac: seconds to a minute for the upscalers (est), minutes of GPU per scene for splat training.

## 6. Live screen-space layers (all cheap, all in the shader)

| Effect | Method | Needs from the render |
|---|---|---|
| Cloud shadows | scrolling soft noise texture multiplied into **`sun` only**, inside the *outdoor sunlit* mask (field, tree); inside the room a single scalar (the sun disc is small) | window-opening mask, outdoor mask (Cryptomatte/Object Index) |
| God rays | the `haze` volume pass scaled by `w_sun`, plus the existing player's shaft mask and dust | `haze` pass or the beam mask per time (player already has `meta.beam`) |
| Dust motes | existing particle code; mask = `V(t)` of the sun (section 2C) or the beam mask | sun-lit mask |
| Heat shimmer | UV offset from scrolling noise, only on the far field, amplitude by sun elevation | window mask, Depth |
| Window rain | droplet normal-map refracts the exterior plate and blurs it; sky `w` down, `w_sun` → 0 | glass mask, exterior plate = window region of `sky` group (clean, no glass reflection) |
| Lens grime, vignette, grain | already in player; grain hides 8-bit banding of the tone-mapped output | none |
Rain and shimmer need the window region's pixels as a texture: crop it from `sky` group frames (included in section 7).

## 7. Storage and formats at 2880×1864

Per full-frame texture (5,368,320 px):
| Format | bits/px | Size | Notes |
|---|---|---|---|
| RGBA16F, RGB9E5 raw | 64 / 32 | 43 / 21.5 MB | what you would get without compression |
| ASTC HDR 4×4 | 8 | 5.4 MB | Metal `astc_4x4_hdr`; Apple GPUs from A13/M1; best for light groups |
| ASTC HDR/LDR 6×6 | 3.56 | 2.4 MB | smooth passes (sky, lamps); visible blocking on sharp sun edges |
| ASTC LDR 4×4 | 8 | 5.4 MB | albedo, masks; use sRGB variant for colour |
| BC6H (HDR), BC7 (LDR) | 8 | 5.4 MB | Mac GPUs only; check `MTLDevice.supportsBCTextureCompression` |
| HEIC / AVIF 10-bit | ~0.2–1.5 | 0.15–1 MB | **not** GPU-sampled: decoded to RGBA16F (43 MB VRAM per texture), so keep for archive and download only |
| EXR (ZIP/DWAA) | ~25–60 | 15–25 MB | source of truth, not for runtime |
Apple capability pages: [Metal feature tables](https://developer.apple.com/metal/capabilities/), [MTLPixelFormat](https://developer.apple.com/documentation/metal/mtlpixelformat), [Apple forum: BC on macOS](https://developer.apple.com/forums/thread/693265). Encode with Arm [astcenc](https://github.com/ARM-software/astc-encoder) or Apple `texturetool`. The browser player can't use ASTC reliably; keep a PNG/WebP fallback there.

Budget (est):
| Item | Count | Each | Total |
|---|---|---|---|
| `sky` group, ASTC HDR 4×4 | 12 | 5.4 MB | 65 MB |
| `sun` group (+ haze) at 30 min, with flow, or the time map | 34 | 5.4 MB | 184 MB (or ~16 MB + 3 frames) |
| `lamp`, `fill`, `clock` | 3 | 5.4 MB | 16 MB |
| DiffCol, GlossCol, Normal (RG), Position/Depth (16F), masks | 1 each | 2–11 MB | ~40 MB |
| Dial/notes crops (Dir+Ind+Col) | 34 | <1 MB | ~25 MB |
| Hand and pendulum sprites | ~9,000 | small | existing; ASTC atlas per lighting key |
| **Runtime total** | | | **~330–400 MB on disk** |
VRAM: one frame's 5 groups + albedo etc. ≈ 50 MB resident; stream only the two neighbouring keyframes. Cap decoded-in-RAM layers: load on demand, never all 100 at once. Source EXRs: 8 × 6 groups × ~20 MB ≈ 1 GB plus sun frames; keep offline.

## Ranked plan: add to the GPU run now

1. **Light groups `sun`, `sky`, `lamp`, `fill`, `clock`, `haze`** in the render script, with `sun_disc` off and a real Sun light. Save Combined per group (linear half-float EXR) + assert the sum. *Enables sections 2, 3, 6; saves a render per lamp change.*
2. **Lamps as one render each** (world and sun off, higher spp). Cuts cost vs. repeating them in every keyframe.
3. **Split cadence:** `sky` at ~12 keyframes by sun elevation; `sun` at 10 min **at low spp + denoise** (sun direct converges fast) *or* the cheap 102-frame visibility series for the time map. Do both visibility frames and 30-min sun frames; they cost minutes each.
4. **Extra data passes on every keyframe:** Position (world), Normal, Depth, DiffCol, GlossCol, Alpha, Cryptomatte, plus **mask frames once**: window opening, glass, outdoor sunlit region, dial, notes, board, shade. Position + Normal are what let the shader compute sun shading and reprojection.
5. **Dial/notes crops** with DiffDir, DiffInd, DiffCol, GlossDir, GlossInd at every 30-min lighting key (already planned). Add one unmodified-vs-swapped reference check (section 1).
6. **Clean exterior plate:** one frame of the window region with no glass reflection (glass hidden to camera) for rain and shimmer.
7. **Optional, cheap:** a second camera ±3 cm for one keyframe (parallax disocclusion plate); render `haze` volume at 2 densities if beams matter.
8. **Seed and settings record:** store seed, spp, sample count and a hash of the scene in the run log so a border render later reproduces the same pixels.
Do **not** spend render time on: more beauty-only keyframes, weather variants as separate renders (use weights), neural relighting, splat training.
Open tests before committing the full run: (a) groups sum to Combined; (b) DiffCol through the dial glass; (c) border render reproduces unchanged pixels; (d) sun time map vs a real 10-min frame at the patch edge; (e) ASTC HDR 4×4 error on the `sun` edge.
