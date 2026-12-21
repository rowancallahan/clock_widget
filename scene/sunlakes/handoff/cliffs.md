# cliffs.py handoff (2026-12-21, ~23:45)

Owner files: `scene/sunlakes/cliffs.py` (about 1100 lines) and `out/cliffs/`. Helper scripts are in `out/cliffs/tools/`.
State: cliffs.py imports and runs. The numpy path was checked after the last edit. The last full bpy builds ran on the
real DEM and the synthetic mesa before the sky-aim fix, and the near shots ran after it. Nothing is committed. The lead commits.

## Done
- **Interface** (see the module docstring): `find_units`, `benchify`, `masks`, `steep_weight`, `synth_mesa`, `build`, `Cam`, `sky_kw_for`.
  build.py calls `C.build(h, dx, origin, lod="far", season=...)` unchanged. With `cam="auto"` it reads data/camera.json.
- **Flows per wall from the lidar's own ledges** (R4.5, R2.2a). `find_units` takes connected steep (>38 deg) areas of 3000 m2 or more, and
  `_ledges` puts flow contacts at local minima of mean slope vs elevation, split or merged into flows of 10-40 m, at most 8 per wall.
  There is no global stack any more. On the real 5 m rect it finds 15 units. Unit 402 (left wall + mesa) has contacts at 29/53/76/90/104/116/128 m.
- **Amplitude-limited benchify** (R1.4, R2.2b). `|hb-h| <= 0.6 m` is asserted. The top 1.5-5 m of each wall is untouched (`rimkeep`), so the skyline does not move.
- **One columnar band per wall** (SPEC 5). The `colk` attribute marks the lowest flow whose riser is mostly steep. The shader draws Voronoi columns only there.
  Ledge treads are lighter and pinch out along strike (140 m noise). This replaced the full-width stripes.
- **2 m DEM inside 1.5 km** (R1.12). When `dx > 2.5` and a camera is present, build samples terrain.py's lidar at 2 m over the camera wedge
  (bbox 1.35 x 1.66 km, 0.56 M verts), and the coarse grid gets a hole there.
- **True 3D rock** (user request). Steep cells become their own mesh `*_rock3d`. Its vertices are pushed horizontally off the heightfield
  (Voronoi column clusters, +-0.8 m), and Cycles adaptive subdivision with displacement "BOTH" adds metre-scale blocks, a 0.6 m overhanging lip
  at each ledge, columns and entablature. The displacement fades to 0 on the seam with the ground mesh (`dmask`), so there are no cracks.
  Talus boulders and shrubs are real instanced meshes. Proof: `out/cliffs/orbit.png`, `orbit_close.png`. **Caveat:** those two were rendered
  before the rock3d change and the sky fix. Re-render them (command below).
- **No rocks in the lake** (user request). `DRY_Z = 0.3`. Scatter is dropped where the final ground hb <= 0.3. Each boulder, riprap block or shrub
  needs dry ground at its base and at 4 footprint points (0.6 x size), and this is asserted in `inst()`. Shore shrubs are asserted too.
  `out/cliffs/tools/cl_drytest.py` passed on the real rect. Boulder base z can be below 0.3 only because boulders are embedded 18 % of their size into dry ground.
- **Scatter** (R2.2e, R2.3, R3.5, R5.1). `_scatter` is lattice-free: per block, a Poisson count at the block's maximum density with uniform
  positions, then thinning by the interpolated density. With a camera, scatter is kept only inside the photo frustum (30 px margin),
  within 2.5 km and on land. Far boulders are 0.7-2.5 m Pareto, graded toward the talus toe.
  v3 had 100,778 boulders. Now: 24 k boulders, 16.5 k sage, 0.9-1.1 k riprap.
- **Far-shore inventory** (R5.6, SPEC 4). Each item is ray-cast from photo pixels with `Cam.cast`:
  - road bench: a shading strip, 46 hits along photo row 368 (x 212-480), z about 11 m;
  - guard rail;
  - 2 utility poles at photo x 242 / 365 (world about (70,-644) and (2,-683)), 10 m tall, with crossarm, insulators and 3 sagging wires over 3 spans;
  - pale riprap blocks at the waterline under photo x 205-480 and 560-900;
  - 6 shore shrubs at photo x 640, 703, 718, 988, 1008, 1036.
- **sl_shore**. Every cliffs terrain mesh, rock3d included, has `obj["sl_shore"] = 1` (R1.10).
- **Colour** (R2.2d, R5.4). Basalt albedo is 0.042-0.066 and nearly neutral, weathered faces 0.14/0.13/0.115.
  Photo-season grass is the grey-tan 0.10/0.095/0.068. Ochre is gone.
- **Lichen**. Lobed, irregular crustose colonies plus speckle in world space. They no longer scale with the boulder instance (the old version showed polka dots).
- **Sky aim fix** (the lead's last item). `sky_kw_for(el, az)` sets `sun_elevation` / `sun_rotation` (azimuth clockwise from north, in radians).
  The lamp uses its own vector, `_sun_vec`. `grep -c sun_direction cliffs.py` returns 0, and `out/cliffs/tools/cl_orbit.py` is fixed too.
  Every preview rendered before about 23:20 used the wrongly aimed sky: all of out/cliffs except `near_colonnade.png` (23:36) and the
  `near_talus` render that was running at handoff. The rock colour has **not** been re-judged under the corrected sky yet.
- **Memory**. cliffs.build ends at 0.65-0.77 GB process peak and asserts < 3 GB. Cliffs-only render at the photo camera (2560 px band): 1.6 GB.
  The 9.5-11.6 GB peaks in preview.py (cl1, cl2, v4) are **not** from cliffs. Measured: cliffs' build is 0.77 GB in that process,
  and cliffs alone render at 1.6 GB, so look at veg / terrain LOD / the reeds.

## Half done or not verified
- **Re-render under the fixed sky.** Still to do: near_talus (it was finishing at handoff), near_lichen, montage, synthetic far (`mesa_vs_photo.png`),
  and band + orbit (`real_band_vs_photo.png`, `orbit*.png`). Then re-judge the rock colour against SPEC (shade 41,49,63; lit grey-tan 98-137).
- **preview.py before/after.** `out/cliffs/mesa_before_after.png` stacks three images: v3 (before, over-exposed by the old EV override), cl2 (after: dark cliff band,
  shaded talus, boulder bench) and the photo. cl2 predates rock3d, the dry assert, colk and the sky fix.
  cl2's eyepost/compare step did not run, because preview's `check_rss` asserted at 9.5 GB, which is not from cliffs.
- **rock3d in the full scene.** It has not been rendered inside build.py/preview.py yet. Adaptive subdivision takes the scene's dicing settings
  (cliffs sets `adaptive_pixel_size` 2.0 on the modifier). Check the render memory there.
- **Near detail crops.** These are the synthetic mesa with a raking SW sun (`NEAR_SUN = (215, 24)`), so the relief reads. The mesa tests use SUN_AZ/EL.
  Colonnade on a 50 deg synthetic face reads as a polygon pavement more than vertical prisms. The synthetic walls are not vertical, because
  benchify no longer creates cliffs (by design). Better: take the crops from the real left wall with the real DEM.
- **Ledge lip.** In near_colonnade the far rock3d lip throws a long black slot along each flow contact. It could be smaller (0.6 m now) or tied to `colk`/pinch.
- **Synthetic far test.** `mesa_vs_photo.png` is stale (21:42: old global flows, old sky). Re-run `cliffs.py far`.

## Tried and failed (why)
- **Global flow stack + full benchify terracing** (first version). It produced wedding-cake stripes and moved the rim by up to 10 m. It also missed the real walls entirely,
  because the stack started at the 99.5th percentile, 437 m in the far rect. Replaced by per-wall ledges and the 0.6 m clamp.
- **Near LOD at 0.5 m, 140 m region, adaptive 1.5 px.** The process reached 3.7 GB before the first sample, so it was killed.
  Now 1.0 m, about 90 m region, 2.5 px, `offscreen_dicing_scale` 16, `max_subdivisions` 7: about 1.2 GB.
- **Picking the spot for the near shots.** South-facing faces are in shade under the lead's sun, and the colonnade flow on the synthetic mesa is a 50 deg slope.
  Hence the raking sun and the selection by `colk` + local relief + lit.
- **Lichen as Voronoi discs in object space.** The spots grew with the instance scale and read as polka dots.

## Lead's open items
| item | status |
|---|---|
| R1.4 / R4.5 per-wall flows, clamp abs(hb-h) | done (0.6 m, rim kept) |
| R1.10 sl_shore tag | done |
| R1.12 2 m DEM inside 1.5 km | done (inside cliffs.build) |
| R2.2 (a-e) wedding cake, pinch-out, colour, lattice | done; colour to re-judge under the fixed sky |
| R2.3 / R5.4 boulders in lake, cap 2.5 m | done + asserted (DRY_Z 0.3) |
| R3.5 / R5.1 memory, frustum, assert < 3 GB | cliffs done (0.77 GB); the scene's 9-11 GB is elsewhere |
| R5.6 road bench, 2 poles, riprap, shore shrubs | done; not yet checked against C10 in compare |
| sun from camera.json, camera-facing walls shaded | real-camera tests use camera.json (az 118, el 40.8); synthetic uses az 290 / el 30 |
| sun_direction to sun_elevation / sun_rotation | done; 0 occurrences; renders after the fix pending (see above) |
| full 3D cliffs + orbit.png | rock3d mesh done; orbit.png exists but is pre-rock3d; re-render |
| before/after mesa crops via preview.py | mesa_before_after.png (v3 vs cl2); redo with the final code |

## Key numbers
- Real rect `[-2905, -3487, 1722, -131]` at 5 m (926 x 672) plus a 2 m patch (833 x 678). cliffs.build takes 10 s.
- |hb-h| max 0.600 m. Units: 15.
- Peak RSS: build 0.65-0.77 GB; cliffs-only render 1.6 GB (2.2 GB with cull=False orbit).
- Textures (Poly Haven CC0, data/cache/ph, logged in out/netlog.txt): dark_rock_02, lichen_rock, rocks_ground_02, aerial_grass_rock (2k).

## Commands (from scene/sunlakes; P=/tmp/claude-0/s/219103107253/scratchpad/layout_venv/bin/python; L=out/.render.lock)
    $P out/cliffs/tools/make_real5.py                                            # real 5 m grid -> scratchpad/real5.npy (no Blender)
    flock $L timeout 1500 $P out/cliffs/tools/cl_drytest.py                      # build on the real DEM, no-rocks-in-lake check
    flock $L timeout 1500 $P out/cliffs/tools/cl_orbit.py band orbit nocull      # real_band_vs_photo.png, orbit.png, orbit_close.png
    flock $L timeout 1500 $P cliffs.py far                                       # synthetic mesa: mesa_far / mesa_vs_photo / mesa_wide
    for s in near_colonnade near_talus near_lichen; do flock $L timeout 1500 $P cliffs.py near $s; done; $P cliffs.py montage
    flock $L timeout 1500 $P preview.py --season photo --tag clN                 # full scene (lead's build.py), then crop the mesa as in mesa_before_after.png
