# Review notes (lead reviewer). Newest round at the bottom. Spec: ../../SPEC.md

## Round 0 (20:58) - from the photo analysis, before reading any code

1. SUN IS ON THE LEFT (west, evening), NOT "behind-right". SPEC 3.5. Relative to the view axis: 75 deg left
   (+/- 20), elevation 27 deg (+/- 8). For a north-looking camera that is azimuth ~255-265 true, late April
   ~17:00-17:45 PDT. Evidence: every camera-facing cliff face is in shade, left-facing slopes are lit, the mesa's
   cliff shadow falls toward the camera, the tree shadow runs from the trunk base to the RIGHT across the whole
   lawn, rim light on the left of stems, pit shadow on its left wall.
   -> build.py line ~178 stand-in `el, az = 18.0, 150.0` is wrong (lights the cliffs, shadows go left).
2. The hard-edged shadow in the lower left is a BUILDING shadow (corner at (485,669), two straight edges),
   not the tree's. Needs an off-camera caster. The tree's shadow is the dappled band y 480-625.
3. Three bare-soil spots, not two: (544-636, 722-760) in sun, (160-262, 824-853) in the cabin shadow, small one at
   (1215-1250, 575-590). Plus 2 straw-coloured dry patches.
4. Far shore has a road bench with 2 utility poles (x 242, 365; y 360-376) and a pale riprap strip (y 381-387).
5. Reeds are pinkish straw (176,141,112; a* +9), not yellow. Shaded basalt is blue-grey (41,49,63), not black.
6. Focal-length cue from the cabin-shadow edges: f ~ 1700 px (1400-2200), hfov ~41 deg. Check camera.json against it.
7. compare.py: please import REGIONS and ref_stats from out/review/measure.py (polygons, 33 regions) instead of
   the 8 boxes; the "tree" box (5,300)-(60,495) is fine, "lawn-shadow" box is fine, "cliffs-left" (90,225)-(330,370)
   includes the branch and the left willow (x < 205): move its left edge to x 215.

## Round 1 (21:14) - CAMERA IS ON THE WRONG SHORE. Highest priority, blocks everything.

CORRECTION to round 0 item 1: the sun is on the left, yes, but it is a MORNING sun in the ESE, because the
camera looks SOUTH, not north.

R1.1 camera.py / data/camera.json (heading 33.3, position (-690,-480), rms 15 px) is a wrong local family.
  - camera.py `solve()` only tries lawn spots on the "south/east side" and `AZ = np.arange(-60, 140)`, heading grid
    -40..100. The true view is outside that range.
  - Reviewer check `out/review/camcheck.py` (uses camera.Dem/horizon read-only, all shore cells within +-1.5 km,
    heading 0-358, skyline only): best = xy (-150, +500), heading 192, f ~1100, skyline RMS 4.0 px on a 50 m / 2 deg
    grid. Top 11 are all north shore, heading 186-198. The best north-looking family is 7.4-8.3 px.
    Full list: out/review/camcheck.json.
  - Physical cross-check: shadows run to the right, so the sun is ~75 deg left of the view axis. Heading 33 would need
    a sun at azimuth ~318 and 27 deg up, which never happens at 47.6 N. Heading 192 gives azimuth ~117: a normal
    April morning, ~09:30 PDT. The other reference photo (Park_Lake_in_the_morning.jpg) shows the same layered wall
    on the lake's SE side.
  FIX: in camera.py use AZ = np.arange(0, 360, 0.04) (or centre AZ on the candidate heading), heading grid 0-360,
  candidates = every shore cell (drop the south/east filter), then refine around (-150, 500, heading 192).
  terrain.py docstring "camera's lawn spot on the south shore" and ORIGIN are then stale: either move ORIGIN to the
  solved spot or say clearly that ORIGIN is not the camera. Everyone who hard-coded "north-looking" must re-check.
R1.2 build.py ~line 178: stand-in sun `el, az = 18.0, 150.0` ("behind-right of a north-looking camera"). Wrong on
  both counts. For the photo match: az ~110 true, el ~33 (SPEC 3.5). sky_tod must take these from one place
  (suggest camera.json: sun_az_deg / sun_el_deg, or a PHOTO_MINUTE constant ~ 9:30 PDT on Apr 27).
R1.3 veg_common.py: veg lives in its own "camera ground frame" (origin under the camera, +Y = heading, z = 0 at the
  lawn) with WATER_Z = -1.05, and a provisional camera f = 1108, horizon row 380, eye 1.6 m. The terrain frame has
  z = 0 at the LAKE and the camera eye at z = ground + 1.6. So (a) the lawn must sit at about +1.05 m above the lake
  in the world or the veg bank and the DEM shore disagree: check it against dem z at the solved spot (the lidar is
  1 m, use it for ground_z instead of the analytic "1 % fall"), (b) veg.place_root takes heading "CCW from world +X"
  while camera.json gives heading clockwise from north: the adapter must convert (ccw_from_east = 90 - heading) or
  every plant lands mirrored/rotated, (c) all plant positions were derived with f = 1108: after the camera is
  re-solved, re-derive them from camera.json (f, pitch, horizon row) rather than veg_common.CAM. One camera only.
R1.4 cliffs.py `benchify()` terraces the DEM. The lidar is 1 m and already contains the real benches, and the camera is
  solved against the un-benchified skyline. Benchify must not move the rim: assert max |hb - h| on the skyline cells
  < 1 m, or apply it only as shading/displacement detail below the rim. Otherwise A1/A2 fail after cliffs are applied.
R1.5 compare.py still has 8 boxes. "cliffs-left" (90,225)-(330,370) contains the branch and the left willow.
  Import REGIONS from out/review/measure.py.
R1.6 Memory/CPU: at 21:06 three heavy jobs ran at once (camera solve, sky_tod calibrate, veg_preview) plus my check;
  fine for RAM (1 GB used) but the flock only serialises Blender. No problem yet.

## Round 1b (21:17) - sky_tod.py has the sun on the wrong side and far too low

R1.7 sky_tod.py docstring + `PHOTO_MINUTE = 19 * 60 + 40`: "sun on the camera's right and a little behind it: az 285-295,
  el 6-12, evening". Agreed on the camera (north shore, looking SSW, az ~193: same as my check). NOT agreed on the sun.
  It is on the LEFT (east), el ~32: a morning photo. SPEC 3.5 points 5 and 6 give the proof; the short version:
  - the hard shadow at lower left is dark on the LEFT of its diagonal edge and lit on the right. An eave shadow is the
    far end of the shadow from its caster, so the caster and the sun are on the left;
  - that shadow's edge is only 8 px (4.5 cm on the ground) wide: the eave is ~5-7 m from its shadow along the ray,
    i.e. el 25-37 for a ~3 m eave. At el 8 the edge would be ~20 cm = 36 px wide and the shadow 21 m long;
  - the far walls face NW: an az 290 sun lights them square-on. In the photo they are all shade-blue (41,49,63);
  - no warm cast anywhere (sunlit lawn 156,152,69; sky horizon 237,243,253).
  The v1 preview (out/build/v1_photo.png) shows the consequence: dusk-dark lawn, sunlit cliffs, no lawn shadows.
  FIX: photo season sun = az ~107-112 true, el ~31-36. `DAY` is fixed to 19 July 1974; on that date az 107 comes
  with el 44, so give `apply()` a season-dependent date (photo: e.g. 27 April, 09:10 PDT -> az 107, el 31) or pick
  PHOTO_MINUTE ~ 09:15 on 19 July (az 100, el 37) and accept slightly short shadows. HEADING = 193 in sky_tod.py and
  heading in camera.json must come from one place (camera.json) once the camera is re-solved.
R1.8 v1 preview vs photo (the camera is wrong, so only non-camera items):
  - exposure: the whole frame is ~3 stops under (lawn L* ~15 against 61). Follows from the sunset sun; re-check
    `exposure(el)` at el 32: the sunlit lawn must land at Y ~0.33 after the view transform.
  - right willow: a thin dark poplar column 110 px wide with 3 bare poles. Photo: a pale, bushy, leaning multi-stem
    clump filling x 1020-1280 (20 % of the width), y 120-480, foliage down to the ground.
  - left willow: a dark conifer-like spindle. Photo: rounded, 145 px wide, bright yellow-green (113,106,68 mean,
    p95 196,183,133), back-lit.
  - reeds: a picket fence, all stems vertical, one height, grey; band ends abruptly at x ~830/960 with open water to
    the right. Photo: pinkish straw (176,141,112), lodged patches, ragged top, continuous to x 1040 where the right
    shrub and willow take over.
  - tree: branch is too straight and too thick at the tip; no sag-then-rise; twig crown has ~40 twigs where the photo
    has hundreds (dark fraction 0.063 in box 300,60-560,200).
  - lake: dark rocks/boulders scattered in the water along the far shore: not in the photo. Check the cliffs boulder
    scatter mask against z <= 0 (water) and the far-lod "boulders >= 1.2 m" on flat lake bed (LAKE_BED = -0.4).
  - lawn: no dandelions, no dirt patches, no dry patches, no shadows visible at this exposure.
R1.9 Interface: preview.py renders a PNG through Blender's AgX view transform and compare.py scores that. The
  deliverable goes through eyepost.py (local adaptation, shoulder, P3). So compare is scoring an image nobody ships.
  FIX: preview should render EXR -> eyepost.eye(...) -> sRGB PNG, and compare that. Keep the AgX PNG only as a debug view.
R1.10 Interface: water.py wets only objects named in TERRAIN_OBJS = ("Terrain",) or tagged o["sl_shore"] = 1. The whole
  far shore lies inside build.cliff_rect (250-3500 m), where the Terrain faces are cut out and replaced by the cliffs
  mesh ("Cliffs_far"). So no wet band on the visible far shore unless cliffs.build tags its mesh with sl_shore = 1.
  Same for the veg lawn bank (VegLawnGround).
R1.11 Interface: veg's bank ends at WATER_Z = -1.05 m below the lawn at the camera's feet; the lake plane is at world
  z = 0 (+0.03). These agree only if the DEM ground under the camera is 1.05 m above the lake. Add
  `assert abs(cam.foot - 1.05) < 0.2` in build.veg, or pass cam.foot into veg.build so the bank meets the water.
  At the edge of VEG_BOX the analytic veg ground (1 % fall) meets the lidar terrain: expect a step; blend to the
  DEM over the outer 2 m or sample the DEM for ground_z.
R1.12 build.py `cliffs(... dx=5.0)`: 5 m cells for a wall 500-900 m away are 6-11 px each at f = 1145. The rim, the
  notch and the detached block (SPEC 3.2) cannot survive that; A1 (5 px RMS) will fail on resolution alone. Use the
  2 m level inside ~1.5 km (about 1500 x 1000 cells = 1.5 M verts, fine for RAM) and 5 m beyond.

## Round 2 (21:27)

Good: sky_tod now reads the photo sun from camera.json / SPEC; compare.py imports the SPEC regions; camera.py is
re-searching all azimuths (best so far (-340, 500) heading 182, still running). Remaining problems:

R2.1 sky_tod / eyepost exposure (out/look/sky_0944_eye_srgb_8.png): sky is ~(75,110,160) at the top and ~(120,150,185)
  at the horizon, L* ~45-60. Photo: 198,223,254 -> 237,243,253 (L* 88 -> 96). Lake is navy; photo 138,160,182. The eye
  exposure is ~1.5-2 stops low for a clear morning, and the horizon does not whiten. Calibrate EV so that the sunlit
  lawn (albedo ~0.12 x sun) lands at Y 0.33 and sky_mid at Y 0.82; check B5 (L* horizon - zenith = 7.7, b* +12).
  If the Nishita horizon stays this blue at aerosol 0.35, raise the aerosol (the photo's horizon is almost white).
R2.2 cliffs (out/cliffs/mesa_vs_photo.png): still a wedding cake: 5 full-width, ruler-level, evenly spaced terraces
  around a cylindrical plug with a dead-flat top. The photo's mesa has ONE continuous cliff band under a domed cap, a
  second short band at the left, a smooth talus and a hummocky boulder bench. This is SPEC section 5 "strata as
  ruler-straight, evenly spaced, full-width stripes". Fixes, in order of value:
   (a) stop testing on synth_mesa; build from the real 1-2 m lidar, which already has the rim and benches;
   (b) make benchify amplitude-limited: it may sharpen an existing break of slope, never create a level terrace
       where the lidar slope is uniform; no change where steep_weight < threshold; rim cells unchanged (R1.4);
   (c) flows must pinch out: multiply each flow's riser by a low-frequency along-strike mask so that at most
       1-2 bands are continuous across a unit;
   (d) colour: sunlit rock+grass in the photo is neutral grey-tan 98-137 (a* ~+1, b* 0..+3), not ochre; shaded
       faces are 41-51,49-64,63-83. The render's lit talus is ~(150,130,80): b* far too high;
   (e) the shrub/boulder scatter shows a visible regular dot lattice on the flat foreground: jitter is too small or
       the density field is sampled on the grid (cliffs._scatter): add full-cell jitter and Poisson thinning.
R2.3 cliffs.build far-LOD boulder density has `0.004 * fl * below * (h_rel < 60)`: "flat and below the lowest flow"
  includes the lake bed (build.zf pushes water to LAKE_BED = -0.4, perfectly flat). That is where the boulders in
  the water of v1_photo.png come from. Multiply dens by (hb > 0.3).
R2.4 veg (out/veg/main_photo.png, willows_photo.png):
   - left willow is a dense dark box hedge (flat top, vertical sides). Photo: airy fan, stems visible, sky and cliff
     show through, brightest upper left;
   - right willow: columnar, starts at x ~1120/1280, saturated mid-green. Photo: starts at x 1020, 260 px wide,
     leaning left, pale (161,158,116 mean, highlights clipped white), 5-7 pale stems visible;
   - willow colour generally: too green and too dark. Targets: left 113,106,68; centre 170,160,129; right 161,158,116
     (a* -1..-5, b* +17..+22). They are back-lit: needs leaf translucency, not a darker base colour;
   - reeds: better (leaning, ragged). Still grey-beige; target 176,141,112 with p95 242,205,174, and the dark gaps
     (p05 87,62,44). The band should run to x ~1040 and merge into the right shrub (missing: SPEC "shrub_right");
   - tree: the long branch now ends at x ~260 (1280 scale). It must reach x 565 with the sag at x 335-400 (SPEC
     section 1 polyline), and the twig fan must cover x 150-585, y 40-335;
   - lawn: reads as green fur: one blade size, one colour, strong uniform noise. No dandelions, dirt or dry patches
     visible at 640 px. Needs 0.2-3 m scale colour variation and the SPEC lawn inventory;
   - the tree shadow now falls to the right: correct. No cabin shadow yet (who owns the off-camera box? propose
     build.py: a 6 x 8 x 3 m box left of the camera, fitted to the corner (485,669) and the two edge lines, SPEC 3.4).
R2.5 preview.py cost: v1 took 757 s, of which 493 s were the 5 crop re-renders. With 6 agents on one lock that
  starves everybody. Default to --no-crops, or crop from one 1920x1280 render.
R2.6 v1 scores for the record (wrong camera and sun, so only as a baseline): B pass 27/60; sky dL* -26, lake -44,
  reeds -52, lawn -55.

## Round 3 (21:45)

Camera: RE-SOLVED and plausible. (-124.6, 471.2, 3.57), heading 193.7, f 1078.9 px (hfov 61.4), pitch -2.45,
rms 3.46 px, median |skyline error| 0.98 px. Passes A7 on RMS. Two remarks:
R3.1 camera.json roll = -0.78 deg. SPEC 3.1 argues for |roll| <= 0.5: the far waterline climbs 1.2 deg to the right
  but the hard shadow's top edge falls 1.3 deg to the right, so the waterline slope is perspective, not roll. With
  the shoreline weighted x2 the solver can buy shoreline fit with roll. Check: fix roll = 0, re-fit, and compare the
  skyline-only RMS; keep the roll only if the skyline (not the shoreline) asks for it. Also f = 1079 against the
  shadow-edge cue f ~1700: at f 1079 the two roof-shadow edges are 97 deg apart, i.e. the cabin is simply not
  square to the view. Fine, no action.
R3.2 out/terrain/overlay_*.png and side_by_side.png are still from the 15 px solve (21:04). Regenerate.
R3.3 terrain.py docstring still says ORIGIN is "the camera's lawn spot on the south shore"; the camera is 487 m away
  on the north shore. Fix the text (do not move ORIGIN now, everything is solved against it).

BLOCKER
R3.4 out/build/v2_photo*.png is a black frame with one thin white line. Measured in v2_photo.exr (scene-linear,
  before exposure): "sky" 0.05/0.08/0.13, the white line 3.8/7.0/11.7, lawn 0.015/0.05/0.019. The line is the real
  sky; everything else, sky included, is at 1.2 % of it in all three channels, and the whole ground is in shade.
  So an occluder covers the sky and the sun, and the camera sees the real sky only through a slit. v1 (before the
  camera moved and before shadow_caster / photo sun) did not have it. Suspects, in order: (1) the cliffs rectangle:
  cliff_rect() is the bounding box of a 250-3500 m wedge, now [-3039,-3024,1571,333]; cliffs.build benchifies it and
  may add walls/skirts or flows above the rim (grid z max 436.9 m, while the photo rim is ~130 m above the lake);
  (2) the Terrain ring mesh faces that straddle the cut rectangle; (3) CabinShadowCaster (27 x 10 m slab, should
  be too small). I am ray-casting the saved .blend (out/review/raycheck.py -> raycheck.log) and will name the object.
  Whatever it is: add to build.py an assert that a camera ray through pixel (900,100) hits nothing and that a ray
  from the lawn at CGF (0, 8) toward the sun hits only CabinShadowCaster or a Veg object.
R3.5 MEMORY: preview.py v2 peaked at 7.9 GB RSS (ps, 21:35), 2.6x the 3 GB limit, with camera.py refine (0.6 GB) and
  others alongside: 7.2 GB of 15 GB used. Causes: 1.86 M-vert Terrain LOD + 922x672 cliffs grid + 99,668 boulder
  instances (v1 had 24,454: the new rectangle has 4x the talus) + 21.5 k sage + realized reeds + eyepost on top in
  the same process. Fixes: --lod 512 for previews; boulders only inside the view frustum and < 2 km; run eyepost
  in a second process after Blender exits; print resource.getrusage peak at the end of build and assert < 3 GB.
R3.6 `sky_tod.py test water 960x640 64 ...` was running at 21:41 WITHOUT the flock while cliffs.py and veg_preview
  were queued on it. That is a Cycles render: wrap it.
R3.7 build.shadow_caster is built from photo_sun() = heading - 75 = az 118.7, el 31.5, but the scene is lit by
  sky_tod at the "closest 19 July minute" 09:49 = az 107.1, el 42.8. The slab's shadow will land 12 deg rotated and
  30 % short: A11 fails by construction. Light the photo season with the photo sun itself (a spring date, SPEC 3.5),
  or build the caster from the sun that is actually used. And use heading - 80 (SPEC now says 80 +/- 15).
R3.8 exposure: sky_tod reports exposure -5.09 EV at el 42.8 and eyepost reports G = -9.1 (log2 of the frame's
  adaptation level): after R3.4 is fixed re-check that sunlit lawn lands at Y ~0.33.

veg (out/veg/main_photo.png 21:39): much better: daylight, straw reeds, tree shadow to the right, stub limb, twig crown.
R3.9 remaining veg mismatches (1280-scale pixels):
  - centre willow is ~60 x 30 px; photo 135 x 97 px (505-640, 358-455): 2-3x too small, and its top must overlap
    the far shore and the cliff foot;
  - right willow is a round lollipop on two bare trunks, x 1110-1280. Photo: foliage from the ground (y 480) to y 120,
    left edge at x 1020-1060, leaning left, open crown, pale;
  - left willow ~90 px wide; photo 145 px, top at y 270;
  - long branch reaches x ~500; needs x 565 and a clear sag (lowest at x 335-400, y 272) before rising;
  - lawn blades read as fur ~10 cm long. A mown lawn is 4-6 cm: at 3 m distance a blade is ~15 px tall at 1280,
    at 10 m ~5 px. Add tuft/colour variation at 0.2-3 m and the SPEC inventory (dandelions, 3 soil spots, 2 dry
    patches); none visible yet;
  - reeds: colour now close; band still ends in open water at the right instead of running into shrub_right and
    the big willow; add the dark un-mown grass fringe at the reed foot (4-8 px).

## Round 4 (22:02)

R4.1 ROOT CAUSE of the black v2 frame (R3.4): a frame race, not a mesh bug. terrain.py moved ORIGIN to the new camera
  spot and rewrote data/dem.npz at 21:31:36, while data/camera.json (written 21:27) still held the position in the OLD
  frame, (-124.6, 471.2, 3.57). build.py (21:31-21:34) put the camera there in the NEW frame: 487 m north of the lawn,
  where the ground is 46.4 m above the lake, i.e. 43 m underground. Ray-cast of v2_photo.blend
  (out/review/raycheck.log): the "sky" pixels (900,100) and (640,60) hit object Terrain at 106-133 m, z 33-35 m; the
  sun ray from the lawn is blocked by Terrain. camera.json was rewritten at 21:41 ((-13.5, 10.0, 3.68) in the new
  frame), so v3 should be fine. To make this impossible again:
   - terrain.py: write `origin_latlon` (it does) and camera.py: copy it into camera.json;
   - build.py camera(): `assert camera.json origin_latlon == dem meta origin_latlon`, and
     `assert abs(zf(cam.x, cam.y) + eye_h - cam.z) < 0.3` (the camera must stand on its own ground);
   - nobody moves ORIGIN again. Modules with world coordinates typed in by hand must be re-checked against the new
     origin: sky_tod.test_scene, cliffs previews, water --check, build.py stand-in boxes (SI_cliff_left etc.).
R4.2 Camera now: (-13.5, 10.0, 3.68), heading 193.0, f 1076.9, roll -0.46, rms 3.6, median skyline error 0.9 px; the
  regenerated out/terrain/overlay_edges.png lies on the photo's skyline along its whole length. PASS on A7. The
  overlay also draws the model's near water edge at y ~440-465: it runs THROUGH the photo's reed band (reeds span
  y 405-508). So the real water line is inside the reeds: veg's bank/water line must follow the DEM shore, not an
  analytic line 4-6 m beyond the reed front (veg.py docstring).
R4.3 camera.json sun: az 118.0, el 40.8 ("10:01 PDT 27 Apr, heading - 75"). Elevation 40.8 is outside the image
  evidence (SPEC 3.5: mesa shadow 17-32, penumbra 25-37; A13 allows 26-38). Use heading - 82 = az ~111 at
  09:25-09:30 PDT (el ~33-34) as the start, then fit the hard-shadow corner (485,669): the shadow length on the
  lawn is the only direct measure of elevation, the corner's bearing the only direct measure of azimuth.
R4.4 compare.py implements only the B checks (colour). None of the A geometry gates exists yet (A1 skyline RMS
  against out/review/skyline.npy, A4-A6 lines, A11 shadow IoU, A12 dapple fraction). Those are what catch a buried
  camera or a mirrored tree; add at least A1, A4, A11, A12 before the next round of tuning.
R4.5 cliffs.default_flows(): flows are stacked downward from `top` = 99.5th percentile of the steep cells of the
  WHOLE rectangle (z max 437 m), spanning <= 62 % of the relief below it. The photo's wall rim is ~130 m above the
  lake and the mesa ~95 m: both are probably below the lowest flow (F < 0), so they get no strata, and they do get
  the "pediment" boulder scatter (99,668 boulders in v2). Flows must be defined per unit from the lidar itself
  (find the real ledges: peaks of the slope histogram vs elevation within each wall), not from one global stack.
  And `hb = h + w * (hk - h)` moves steep cells by up to ~T/2 = 10 m = 15 px at 700 m: A1 will fail. Clamp |hb - h|.
R4.6 Default season differs by module: cliffs.build(season="photo"), build.build(season="photo") but the CLI
  default, veg.build, water.apply and sky_tod.apply default to "july". Make "july" the default everywhere or
  remove the defaults so that a missing argument fails.
R4.7 The render lock is the bottleneck: at 21:51 seven jobs were queued on it (dbg, raycheck, camera preview,
  cliffs near, sky test, veg july, v3). My 1-minute ray-cast waited 16 min. Keep jobs under the lock short:
  no crops by default (R2.5), 480x320 for module tests, and do numpy-only work (camera refine) outside it.
R4.8 veg (out/veg/sbs_full_photo.png): positions now line up with the photo (trunk, branch, band, shadow). Left:
   - lawn colour: render ~ (60,140,40), photo sunlit 156,152,69 (a* -9, b* +43, R >= G). The render is far too
     green and too dark; fails B1/B2. Blade albedo needs much more red/yellow (dry tips, thatch showing through);
   - willows are solid balls / a column: all three need open, wispy crowns with stems visible (SPEC 5);
   - right willow still a lollipop on bare trunks at x > 1110; shrub_right missing; reeds stop at x ~1150 with
     water beyond: in the photo the reeds end at x ~1040 against shrub + willow, no open water right of x 905;
   - cabin shadow present in the overlay: good. Its top edge must be at y 658-669, corner (485,669).

## Round 5 (22:10) - v3 (out/build/v3_photo*.png, v3.log)

Composition is now right in broad strokes: wall, saddle, mesa, far benches, lake band, reed band, trunk, branch,
three willows and both lawn shadows are all in roughly the right place. Camera/frame problem solved. What is wrong:

R5.1 MEMORY, worse: preview.py v3 at 11.1 GB RSS (ps, 22:06) on a 15 GB box, limit 3 GB. 8.8 GB of RAM in use in
  total. One more 3 GB job at the same time and the box swaps or OOM-kills. v3.log: Terrain 1.86 M verts, cliffs
  grid 926x672, boulders 100,778, sage 9,179, .blend 109 MB. Do, in this order: (1) boulders: far LOD only within the
  camera frustum and < 2.5 km, and none on z <= 0.3 (R2.3): expect ~10x fewer; (2) --lod 512 for previews
  (0.47 M verts); (3) run eyepost + compare in a fresh process after Blender has exited; (4) free the scene
  (bpy.ops.wm.read_factory_settings) before the crop renders or drop them; (5) print peak RSS and assert < 3 GB.
R5.2 EXPOSURE: "EV OVERRIDE: view exposure -5.13 (sky_tod) -> +0.50". The --ev value replaced the exposure instead
  of offsetting it: the frame is 5.6 stops over, 71 % of pixels clipped (B8 limit 1 %), B pass 17/60. In v1 and
  the sky tests the un-overridden chain was 1.5-2 stops under. Neither is calibrated. Fix: `--ev` must be an offset
  (exposure = sky_tod.exposure(el) + ev); then calibrate one constant so that in the photo season sunlit lawn
  = Y 0.33 and sky_mid = Y 0.82 after eyepost. Until then no colour number in compare means anything.
R5.3 SUN: lit at "10:10 on 19 July" = az 112.1, el 46.1, while CabinShadowCaster is built for az 118.0, el 40.8,
  and the image evidence is el 26-38. Result in v3: the hard shadow's corner is at (353, 647) (1280-scale) instead
  of (485, 669): 130 px short. A11 fails by construction. One sun for the photo season, from camera.json, on a
  spring date: az ~110-111, el ~33 (27 April ~09:25 PDT); then fit the corner.
R5.4 CLIFFS in the real scene (v3 crops/mesa.png): smooth pale dunes. No strata, no dark cliff band, no colonnade:
  the rock reads as sand. Shaded faces are light grey-blue where the photo has 41,49,63 / 51,64,83. Causes: R4.5
  (global flow stack misses the real walls), 5 m grid, and a base colour dominated by the dry-grass tint.
  Dark basalt albedo is ~0.04-0.07; only treads and talus tops carry grass.
  Also: boulders up to several metres sit IN THE LAKE, one about 25 px wide at (780, 385) (1280-scale) in the
  middle of the water. Mask scatter to hb > 0.3 and cap far boulders at ~2.5 m.
R5.5 VEG in the real scene:
  - right willow: round lollipop on bare trunks, x 1050-1280, crown bottom at y ~400. Photo: foliage to the
    ground, left edge x 1020, top y 120. Under it the render shows lawn, then a dark horizontal bar at
    (1080-1280, 450-460): something below the lawn edge is exposed there (lake plane or a hole in the cut-out
    terrain: not verified which). Photo has shrub_right + willow mass there;
  - tree shadow: only thin limb shadows, ending at x ~1150. Photo: a broad band, 74 % of `lawn_dapple` darker than
    L* 50, right across to x 1280. The crown above the frame needs far more twig mass (and the off-frame
    trees to the right of the big willow contribute); A12 will fail otherwise;
  - trunk bark is pale grey and reads as lit; photo trunk is L* 9 (albedo ~0.08, camera side in shade);
  - lawn: pale mint green, uniform. Target 156,152,69. Dandelions and dirt patch 1 are now present and in the
    right place ((587,737) against (592,742)): good. Dirt patch 2, the dry patches and tufts are still missing.
R5.6 Still nobody owns: the road bench + 2 utility poles + riprap strip on the far shore (SPEC section 4, C10), and
  the far-shore shrubs at the waterline. Suggest cliffs.py (it owns the far terrain and its scatter).
