# Lens study: mildly telephoto window wall

Code: `scene/camera_fx.py` (presets, DOF, back-wall visibility, post chain), `scene/lens_options.py` (options sheet), build flag `--lens <preset>`.
Sheet: `scene/previews/lens_options.png` (1440 px, 24 spp, DOF on, no post).

## Research (what the sources support, and what they don't)
- Interior photographers rarely go wider than 24 mm full-frame unless the room is tiny; 16-35 mm is the usual range; extreme wide distorts foreground objects. [ArchDaily](https://www.archdaily.com/900362/what-are-the-best-lenses-for-architectural-photography-including-mobile/), [Fstoppers](https://fstoppers.com/architecture/two-essential-lenses-shooting-interiors-619172), [Photofocus](https://photofocus.com/2018/08/01/five-tips-to-photograph-architectural-interiors/), [Digital Photography School](https://digital-photography-school.com/?p=131170)
- Tilt-shift (19/24 mm, longer 90 mm when backing far away) keeps verticals parallel; software correction is the cheap alternative. [Fstoppers](https://fstoppers.com/lenses-architectural-photography)
- Blender: lens shift keeps lines straight, unlike rotating the camera, and equals rendering a larger FOV and cropping off-centre; `aperture_fstop`, `blades`, `rotation` shape the bokeh. [Blender manual, cameras](https://docs.blender.org/manual/fi/5.0/render/cameras.html), [Cycles camera (2.79)](https://docs.blender.org/manual/en/2.79/render/cycles/camera.html)
- Hiding a wall: set only *Camera* ray visibility off; turning *Diffuse* off lets environment light into the room. [Blender manual, object visibility](https://docs.blender.org/manual/en/4.0/render/cycles/object_settings/object_data.html), [issue 43117](https://projects.blender.org/blender/blender/issues/43117). Other renderers' "section plane" tricks cut the light too, which is why ray visibility is used here.
- Veiling glare is measured as a glare spread function (ISO 9358) or whole-camera flare (ISO 18844). [Imatest](https://imatest.com/docs/veilingglare), [Image Engineering](https://www.image-engineering.de/en/resources/image-quality-factors/flare)
- No source found for "stepping back through a doorway to compress a small room" as a named technique. It follows from geometry: perspective depends only on camera position; focal length only sets the crop. The cos^4 vignette law, lateral CA magnitude and the PSF weights below are textbook/own choices, not taken from a cited measurement.

## Options (same wall footprint: clock-left to north corner spans 64 % of the width in all four)
| preset | hfov / mm | camera x,y,z (room) | note |
|---|---|---|---|
| `wide82` | 82 / 21 | 1.62, -0.50, 1.40 | current; yaw 6 |
| `tele60` | 60 / 31 | 3.36, -0.37, 1.40 | 1.6 m behind the back wall (hidden) |
| `tele50` | 50 / 39 | 4.55, 0.53, 1.40 | 2.9 m behind it; yaw -4.8 skews the wall slightly |
| `shift50` | 50 / 39 | 4.59, 0.38, 1.10 | yaw 0, pitch 0, `shift_x -0.074`, `shift_y 0.051`; wall plane stays parallel |

Same footprint forces the camera out of the 3.4 m deep room for anything below ~80 degrees, so every tele option needs the hidden back wall. The side walls become long compressed strips; the south window (bright bar at left) is much larger than the sliver in `wide82`. Moving the camera to hide it needs y > 2 m (outside the house) or large yaw, so it was accepted. Exterior framing through the window changes with camera position (parallax), not only with the lens.
Back wall = objects matching `BACK_RE` in `camera_fx.py`; `visible_camera=False` only. Asserted: all of them lie within 0.15 m of x = +hx, clock/board/desk/window stay inside the frame.

## Depth of field
36 mm sensor, f/5.6, 7 blades rotated 18 degrees, focus plane x = -1.50 (between clock face and board), measured along the axis. Blur circle at 2880 px wide for the far exterior: `wide82` 2.0 px, `tele60` 2.9, `tele50`/`shift50` 3.5; room contents (bookcase, desk, chair) stay under 1 px. That is "touch of softness", not blur. At this size the 7-gon shape of a bokeh disc is barely resolved: **not verified on a real sun glint** (none in frame at 15:00). Use f/4 if more softness is wanted (about 4.9 px).

## Post chain (`camera_fx.build_compositor`, final quality only; one owner, replaces build.py's compositor and merges scene-shading's CA/grain/vignette)
1. Veiling glare: 4 Gaussian blurs (sigma 0.4/1.5/5/16 % of width, weights .35/.30/.22/.13) mixed at 2.5 % energy, no threshold, so halo strength follows scene radiance. Replaces Fog Glow + threshold.
2. Lateral CA: Lens Distortion dispersion set so R and B are 1.3 px apart at the corner of the render (node scale measured: 0.37 of half-diagonal per unit).
3. Vignette: cos^4 law to the power 0.25 (scene-shading's choice) times mechanical vignetting `1 - 0.2*clip((8-N)/6.2)*r^2.5` (gone by f/8). About -0.3 EV at the corner at f/5.6 / 50 degrees (measured 0.93 ratio in the 1440 test).
4. Grain: scene-shading's luminance-dependent per-channel sigma `0.012*ISO/800*(L+0.03)^-0.5`, ISO 800, generated at half resolution.
- Distortion: none (rectilinear architectural lens; barrel in the compositor needs overscan, node measured +0.02 = 0.9 % at the corner, positive = barrel).
- Lens flare ghost: **not added**. The sun is not in frame, so there is nothing real to test it on.
- Verified: 1440 px, 24 spp, `shift50` with and without the post; effects are visible only as a faint halo, edge colour fringes, corner falloff and grain. **Not rendered at final quality (2880 px, 512 spp)**: roughly 2 h on 4 CPU cores. Post blur sizes derive from the resolution when built, so build it after the final resolution is set (`render_blend.py` at another size needs a rebuild).

## Impact on live overlays when the camera changes
Anything projected with `world_to_camera_view` is invalidated: `scene/live/sprites.py` (sprites, positions, pack), `scene/overlay/geo.py` (beam polygon and note/clock geometry), `scene/overlay/comp.py`, `notes_events_demo.py`, `region_rerender.py`, `live/post.py`/`pack.py` and `player*.html` data derived from them. Re-run them after choosing a preset, and before the final render. Additional effects: DOF softens the exterior and sun beam region, so overlay sprites composited over rendered plates need the same lens post (glare/grain/vignette) or they look pasted-on; `overlay/camera_view.py` sets its own lens/pose and does not know the shift or DOF. Hidden back wall: beam/dust volumes or sprites anchored on that wall are no longer visible.

## Recommendation
`shift50`: verticals and the wall plane stay parallel, 50 degrees compresses the room and makes the window view larger, all furniture stays sharp.

## Mountains: in-scene magnification vs a second-camera plate (reasoned, not rendered)
Requested by the parent session; the room-camera recommendation above does not depend on it. `scene-ext-alps` (ALPS_ZOOM ~2.5) and `scene-gpu-plate2` were not available to render here, so this is analysis only.
- **In-scene angular magnification** (far layer scaled about the camera): parallax and occlusion through the window stay correct for the room camera, DOF and the post chain apply to everything at once, and nothing needs compositing. Risk: scaling is only valid for the far layer; mid-ground layers must keep their scale or the horizon-to-hill ratios break. At ~2.5x the effective view is that of a ~100 mm lens on the mountains only.
- **Second long-lens plate composited through the window**: gives a true 100 mm look, but the plate has a fixed viewpoint, so it has no parallax when the room camera moves or shifts (`shift50` moves the view through the window by tens of cm). It must be masked by the window opening, matched in exposure, and run through the same glare/CA/grain/vignette as one image (glare from the plate's sun must bleed onto the frame and mullions, which only works if the plate is composited before the post chain). The window mullions occlude it correctly only if rendered as a holdout/mask from the room pass.
- **Verdict (judgement, unverified):** for a still wallpaper both can look right; the in-scene scaling is more natural because glare, DOF and mullion occlusion come out of one render. Use the plate only if the in-scene scaling breaks mid-ground proportions.
- Exterior defocus: a parallel critique (`scene-photoreal-research`) says not to defocus the exterior. Here it is 2-3.5 px at 2880 px (f/5.6). If that reads as tilt-shift on the village, raise `fstop` to 8 in `BASE` (about 2.5 px at 50 degrees).
