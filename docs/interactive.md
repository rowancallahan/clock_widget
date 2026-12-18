# Interactive version: asset pipeline and budgets

The wallpaper/screensaver stays a pre-rendered photoreal image and its player and render path are not touched.
This is the asset side of a future interactive mode (clock zoom, Pomodoro, moving camera) that runs in the browser and in a
macOS WKWebView on WebGL2 (WebGPU later). `scene/interactive/viewer/` is a minimal viewer that proves the assets load and fit.

## Pipeline

```
build.py (unchanged)  ->  study.blend
export_lod.py (bpy)   ->  scene/out/interactive_raw/   raw glb parts, baked PNG atlases, pano_HHMM.hdr, manifest.json
pack.mjs (node)       ->  scene/interactive/viewer/assets/{default,low}/   meshopt glb + KTX2 textures + tier.json
test_viewer.mjs       ->  headless Chromium load test + screenshots in viewer/shots/
```

Commands (from the repo root; the venv needs `bpy==5.3.1 pillow pyproj rasterio scipy`):

```
LAYOUT=headon2 WAINSCOT=b python scene/build.py --time 20:30 --materials --grime \
  --ext sky,hills,vineyard,settlements,meadow,alps,coherence,aerial --int furniture,details,coherence \
  --samples 1 --no-render --out scene/out/study.png
(cd scene/interactive && npm ci)
LAYOUT=headon2 WAINSCOT=b python scene/interactive/export_lod.py --blend scene/out/study.blend
(cd scene/interactive && node test_viewer.mjs)
```

`export_lod.py --inspect` prints the classification and tri counts only; `--fast` runs the whole chain at a quarter of the
texture size and 8 samples (a smoke test, about 10 min; its output is not for shipping); `--reuse` keeps the panoramas and
near strip already in the raw folder; `--resume` also skips parts already exported (`state.json` in the raw
folder is written after hero, shell and props), so a container restart costs one part rather than the whole run. A full run takes about 40 min on 4 CPU cores, nearly all of it Cycles bakes.

### What export_lod.py does

1. **Classify** every rendered mesh by its bbox centre: inside the room box (walls included) is interior, the rest exterior.
   Interior groups: `hero` (clock, desk, chair, desk lamp, cork board), `shell` (walls, plaster, rails, beams, windows,
   cotto floor), `lod1` (everything else: bookcase, books, details). Curves, text and geometry-node instances are converted to meshes.
2. **Panoramas**: an equirect Cycles render from the camera position with the interior hidden, saved as Radiance HDR,
   one per `--times` entry (default 20:30, 17:00, 12:00). Other times move the sun lamp, sky texture and sun disc; the haze
   tints of the exterior modules stay at the build time. The camera orientation is fixed so the image uses three.js's
   equirect convention for glTF axes (measured: Blender +X at u 0.5, +Y at u 0.25).
3. **Near layer**: the same view clipped at 30 m with a transparent film (meadow, vineyard, wall, track) becomes one
   cylinder strip of radius 14 m around the eye with an RGBA texture whose UVs follow the equirect mapping, so from the
   eye it lines up with the panorama and gives some parallax when the camera moves. Nothing beyond 30 m is geometry.
4. **Prune**: exterior meshes beyond 40 m are deleted before baking (each bake re-syncs the scene and the 1.5 M-poly trees
   cost ~20 s a sync). If one of them blocks the sun from the eye, the bakes run without direct sun.
5. **Decimate** to fixed tri targets with one shared collapse ratio per part (objects under 300 tris are kept):
   hero 95k (the clock hands, pendulum and dial are never decimated), shell 60k, lod1 150k.
6. **Join-safe shaders**: group-unique copies of the materials, then object-space coordinates and the per-object random
   value are stored as mesh attributes (`_objco`, `_objrnd`) and the shaders read those, so a group can be joined into
   one mesh and baked in one pass (one scene sync instead of one per object) without moving its procedural textures.
7. **Bake** (Cycles, CPU) into one smart-projected atlas per group: `DIFFUSE COLOR` (albedo) and
   `DIFFUSE DIRECT+INDIRECT` (lightmap, i.e. the light the wallpaper render sees at the build time), 24 samples, then a
   firefly clamp (3× the local mean) and a coverage-masked Gaussian (σ 1.2 texels); Blender's OIDN cannot run on bakes here
   (its compositor needs a GPU context). Groups with alpha-tested materials (clock dial, wall/floor decals) get an alpha
   mask baked as emission into the albedo atlas and render with `alphaTest 0.5`; objects shaded with a Transparent BSDF
   (one desk plant) are dropped.
   Shell and lod1 also get a tangent normal map baked from the undecimated copies. The lightmap is divided by its
   98th percentile (`lightmap` in tier.json) and stored sRGB-encoded in 8 bits.
8. **Export** glTF: the lightmap goes in `occlusionTexture` (glTF has no lightmap slot) and the viewer moves it to
   `lightMap`. The clock keeps `Clock_HourHand`, `Clock_MinuteHand`, `Clock_SecondHand`, `Clock_Pendulum`, `Clock_Dial`
   as separate nodes; tier.json lists their rotation axis (node-local) and the angle baked into the node.
9. **pack.mjs** per tier: dedup/weld, meshopt simplify (low tier only), KTX2 textures (ETC1S for colour and lightmaps,
   UASTC for normal maps, UASTC HDR for panoramas), meshopt + quantisation for geometry, then asserts the budgets.

## Budgets (asserted)

| | default | low (older Macs) |
|---|---|---|
| total triangles | ≤ 400k | ≤ 150k |
| download (all glb + panoramas of the tier) | ≤ 40 MB | ≤ 15 MB |
| textures | power of two, ≤ 4096 | power of two, ≤ 1024 |
| panoramas | all times | build time only |
| hero / shell / lod1 simplify | 1 / 1 / 1 | 0.5 / 0.5 / 0.35 |

`pack.mjs` fails if a tier is over budget or a texture is not a power of two; `export_lod.py` fails if decimation misses its
target by more than 15 %. Measured numbers for the current scene are in `viewer/assets/*/tier.json`.

## Viewer

`scene/interactive/viewer/index.html` + `main.js`, three.js r170 vendored in `viewer/vendor/three/` (pinned in
`scene/interactive/package.json`). Serve the `viewer/` folder over HTTP (modules and wasm do not load from `file://`)
and open `index.html?tier=default` or `?tier=low`, `&pano=1` for another time of day.

- Every surface is `MeshBasicMaterial` with albedo × baked lightmap (`lightMapIntensity = π · lmax`); no lights,
  no realtime GI, AgX tone mapping with the build's exposure. The normal maps ship in the glb for a later specular pass
  and are not used by the basic material.
- Orbit-limited camera: drag turns around a target 2 m in front of the eye (±0.6 rad azimuth, -0.35/+0.3 rad polar),
  a small dolly range, and the camera is clamped inside the room box.
- FPS counter top left; `requestAnimationFrame` only while the page is visible and not paused;
  `window.__setPaused(true|false)`; the device pixel ratio drops by 20 % per second spent under 50 fps (floor 0.5).
- `window.__stats` exposes fps, frames, dpr, drawn tris, scene tris, draw calls, assets loaded and errors.

## Walk volume and visibility (requirements for the next pass)

- **Walk volume**, in room-local `LAYOUT=headon2` coordinates (Blender, metres; x = depth, window wall at x = −1.7;
  y along the window wall; z up): x −1.2..1.6, y −1.4..1.2, eye height z 1.0..1.8, yaw ±70°, pitch ±25° from the
  default view. The viewer currently clamps to the room box inset by 0.25 m (`clampToRoom` in `viewer/main.js`) and
  limits the orbit angles. It does not enforce this volume yet. A bounds stub should clamp the eye to this box and the
  look angles to these limits; real collision (desk, chair, clock) is not needed while the box keeps the eye clear of them.
- **Visibility rule**: LOD tiers, decimation targets, atlas texel shares and culling must come from the visibility
  report of `scene-gpu-plate2` (`visibility.py`, all poses of the walk volume plus reflections), never from the single
  default camera. Today `export_lod.py` uses fixed per-group targets and the near strip and panoramas are rendered from
  the default eye only. That is acceptable for small moves; for the full volume the near-layer radius and the panorama
  parallax have to be checked against the report.

## Hooking in a Pomodoro / zoom UI

- **Time source**: the clock reads `window.__timeSource()` (returns a `Date`) every frame; default is the wall clock.
  The web player is adding a pluggable time source on `scene-webapp2`; assign it here
  (`window.__timeSource = player.timeSource.now`) so the wallpaper and the interactive mode show the same time, including
  any simulated or accelerated time.
- **Clock animation**: each hand node turns about its tier.json `axis` by `(angle(now) − angle(build_time)) · 2π`, the
  pendulum swings ±0.06 rad with a 2 s period. A Pomodoro mode can drive the same nodes (e.g. sweep the minute hand over
  the 25 min block) or add an overlay ring on `Clock_Dial`.
- **Zoom**: animate `camera.position`/`controls.target` towards the dial (the clock nodes give its world position) and
  narrow the FOV; keep it inside `clampToRoom`. The hero atlases are 2k, so a full-screen dial wants a 4k clock atlas or a
  separate dial texture; that is the first thing to raise if zoom looks soft.
- **Pausing**: the host (WKWebView / wallpaper player) should call `__setPaused(true)` whenever the interactive view is not
  on screen; the viewer then renders nothing.
- **Time of day**: lightmaps are baked for the build time only. Other panoramas are available (`&pano=`), but the interior
  lighting does not follow them; a day cycle needs one lightmap set per time (≈ +3 MB per time at the default tier)
  blended in the shader.

## Not done / known limits

- One lighting state (the build time). Panoramas for other times are exterior only.
- Emission (the desk lamp bulb) is not in the lightmap atlases; the basic material ignores it.
- No glass in the windows, no glossy reflections; normal maps are shipped but unused.
- No WebGPU path yet (three's WebGPURenderer can load the same assets; untested).
- `ObjectInfo.Random` is replaced by a hash of the object name, so per-object colour variation differs slightly from the wallpaper.
