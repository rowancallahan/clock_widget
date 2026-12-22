> **Superseded by plants_report.md** (current state). Kept for the method notes and the failed attempts.

# Vegetation hand-off (veg agent)

Files I own (scene/sunlakes/): veg.py, veg_common.py, veg_tree.py, veg_reeds.py, veg_lawn.py, veg_preview.py, veg_trace.py,
data/tree_trace.json, out/veg/. Nothing is committed (the lead commits). All modules compile. The last bpy run (trees only) was clean.
The reed and lawn edits made after the last full render (items 1, 2 and 6 below) are untested in a render.

Python: /tmp/claude-0/s/219103107253/scratchpad/layout_venv/bin/python (abbreviated as PY below). Always render under
`flock out/.render.lock timeout 1500` from scene/sunlakes. The lock is heavily shared, so expect waits of 5-20 min.

## Done
- **Ground and camera** (veg_common): data/camera.json is used everywhere, including its roll (-0.458 deg). `cam_euler()` and
  `_axes()` give the same matrix Blender builds. Before the roll fix, column 0 was off by ~5 px vertically.
  - `ground_z` = lidar (terrain.sample) minus the DEM at the foot (2.08 m above the lake), plus a few cm of lawn unevenness.
  - `water_z()` = -foot.
  - `pix_to_ground` ray-marches the DEM. `pix_at_height` intersects a world height.
  - `front_line()` / `back_line()` come from the SPEC 3.1 rows (lawn edge; near-water rows over reed tops 1.95 m world).
  - The analytic bank and WATER_Z = -1.05 are gone, and with them the old dark bar at y 450-460.
- **Cottonwood traced from the photo** (lead's high-priority request).
  - `veg_trace.py` writes data/tree_trace.json: 715 branches, 6.8k points. Its docstring gives the method:
    - dark-on-bright mask against grey closing and the skyline;
    - Zhang-Suen thinning;
    - main limbs as medial minimal paths between anchors picked by eye;
    - twigs as a shortest-path tree from the trunk and main limbs;
    - trunk edge by eye, refined to the luminance gradient;
    - stub by eye.
  - It also writes out/veg/tree_trace.png.
  - `veg_tree.old_tree_skeleton`: every traced point lies on its pixel's camera ray. Depth along the ray comes from growth rules:
    `MAIN_PHI` for the main limbs; for twigs a random out-of-plane angle, biased outward from the trunk axis.
  - Procedural parts are pruned to what the photo camera cannot see (`hidden_part`, `sprays_visible`: off-frame, or on the photo's
    tree with matching width and both silhouette edges). These parts are the crown above the frame, the unseen limbs
    behind/left of the trunk, the side shoots toward/away from the camera, and the frame-top continuations.
  - **Memory:** the unique bark mesh is 119k verts (target < 200k). Fine twigs are 10 instanced spray prototypes
    (`VegOldCottonwoodSprays`, about 2.1k instances). Sprays are 1.7k verts bare and 17k verts leafy; july sprays carry real poplar leaves.
- **No cards anywhere.** Willow leaves are instanced leafy shoots of real folded leaf meshes (`cluster_acc`, `leaves`). The old card
  atlas code is deleted.
- **Reeds**
  - The band runs from the lawn edge to the open water, with density falling from 60 /m2 to 7 /m2.
  - Near LOD prototypes 0-12 are realized with per-vertex wind. Far LOD (13-18) stems stay **instances**, tilted rigidly by the same
    wind field (`far` attribute; memory).
  - After the wind node, unused attributes are dropped. Modifier input "Keep Attributes" = 1 keeps them, for bakecheck and
    rigid_closeup.
  - `export_stems` now also writes kind and far. `rigid_closeup` and `bake_to_exr` are as before.
  - `top_world()` sets heights to the photo's reed-top line.
- **Lawn**
  - 3 bare-soil spots and 2 dry patches at SPEC pixels via `pix_to_ground`.
  - World-noise mottling at 0.2-3 m.
  - Yellower blade and turf albedo.
  - Instance attributes read via `NT.attr_any` (geometry + instancer). Before this fix, lawn `rnd` was silently 0 on instances.
- **Preview** (veg_preview)
  - Sun ~80 deg left at 32 deg elevation; exposure 1.1.
  - Lidar marsh placeholder; peak-RSS print per view.
  - `--parts` selects which parts to build.
  - New views: `treeoverlay` (writes out/veg/tree_overlay.png + _full) and `orbit` (writes out/veg/tree_orbit.png).

## Key numbers (last run, trees only, 1280x853 silhouette)
- Tree trace RMS (px): hero 0.77, fork_up 0.92, fork_right 0.95, curl 0.89, stub 1.36, **main limbs all 0.84**; twigs to any rendered
  centreline 1.40.
- **Trunk right edge 26.9 px (FAILS the < 3 px target).** Mid rows (240-470) are 2-6 px. The outliers are rows < 130, where the photo's
  dense top-left twig mask lets procedural scaffold limbs show beside the trunk; this got worse after the limbs were moved to start
  lower on the above-frame trunk (`limbs`/`ext`). Rows 495+ (root flare) and the limb-junction rows are excluded from the metric.
- Peak RSS, trees only: 0.92 GB (overlay), 1.12 GB (orbit). Earlier, before instancing: trees 1.87 GB, reeds 1.97 GB (all realized),
  lawn 0.99 GB rendered alone, full scene 3.4-3.8 GB. Reeds and lawn have **not been re-measured** since far-stem instancing.
- Willow unique verts: L 10.7k, C 10.7k, R 66.7k, shrub 8.8k (before the latest WSP change).

## Open items
**Lead's v5 list**
1. Right half of the reed band too tall; reeds too tidy and orange. **Done in code, untested.** Fixes:
   - Far-stem tilt now composes with the instance rotation (RotateRotation, GLOBAL). Rotate Instances had pivoted about the world
     origin, which would lift far stems by metres.
   - Every stem top is clamped below the BACK_PX top line (stems that would be < 0.35 m are dropped).
   - Paler, greyer straw; more broken culms (+15%); more lean and fallen stems.
   - Check that the band no longer hides the lake at x > 470 (960 frame).
2. Vertical cut at x ≈ 810. **Done in code, untested.** The band now thins and shortens with photo column 1000 → 1180 (`taper`)
   instead of a hard cut at column 1075 and the willow circle.
3. Right willow too thin, green, left edge at 1130. **Partly done, untested.** Silvery albedo (0.44, 0.47, 0.30), W 1.3, fill 1.4
   down to 2% of height, 300k leaves (photo season: 80% of that) in 14-leaf shoots. The bbox fit uses leaf points; if the visible
   left edge still sits right of 1020, fit to the leaf-mass percentile rather than the bbox, or add a low left-leaning stem.
4. Centre and left willows too saturated and round. **Done in code, untested.** Desaturated albedos, fewer leaves (26k / 12k),
   fill 0.2 / 0, more stems.
5. Tree twigs form dark mats; crown is a ball on a pole from the side. **Partly done.** Traced twig radius is now
   0.5·max(w-1.3, 0.35)·z/f, spray twigs are finer and more varied, and the twig floor is 3 / 2.2 mm. 10 scaffold limbs now leave the
   above-frame trunk at several heights, more horizontal, 6-12.5 m long. Not yet reviewed in the orbit render
   (out/veg/tree_orbit.png is from the run just before the limb change) and has hurt the trunk metric (see above). A possible fix:
   start the limbs above the frame (rows < 0 for the whole limb near the trunk), or tighten `hidden_part` in the top-left.
6. Lawn blades coarse; soil spots and dry patches missing. **Done in code, untested.** Blades are 3-6 cm and LOD1 is scaled 1.2.
   Soil spots have no blades (d1 < 0.03). Dry patches keep 50% of blades and colour them straw (instance attribute `dry`).

**Other items**
- **Memory: total veg < 2.5 GB. Unverified.** Run a full main render and read the RSS line. If reeds are still big, lower `near`
  (7 m) or the front density (60).
- **Wind export:** export_stems has the lead's fields plus has_spike, kind and far. The idx→kind note is in the docstring
  (13-18 = far LOD: use `kind`). Baked B = dz·sway³ is in place. rigid_closeup was tested earlier on the quick band.
  - **Re-export needed:** out/veg/reed_stems.npz is stale; rerun the bakecheck view at full density.
  - bakecheck now only checks near (realized) stems.
  - The earlier 3.7 mm full-density bake error (fixed by clipping cattail sway) has not been re-verified.
- **Colours vs SPEC:** last full main render (before the tree/willow rewrite), render vs photo:

  | Region | Render | Photo |
  |---|---|---|
  | lawn_sun | 115, 124, 74 | 162, 158, 76 |
  | reeds | 129, 112, 94 | 181, 147, 115 |
  | willow_R | 149, 157, 129 | 167, 165, 126 |
  | trunk L* | 10.1 | 9.6 |

  Lawn and reeds are still dark and green in the preview lighting. The measurement script is
  /tmp/claude-0/s/219103107253/scratchpad/veg/meas.py <png>.
- **Not done:** sbs crops against the photo for the new state; the july season renders; the sway strip re-render.

## Tried and failed
- Skeleton-graph edge splitting (degree ≠ 2 nodes) gave 27k tiny edges and most twigs unattached. Replaced by the shortest-path-tree
  leaf walk.
- Dijkstra on the thinned skeleton for the hero limb jumped onto twigs, because the hero is not in the sky mask along the skyline.
  Replaced by a medial minimal path on the mask, plus a lum < 42 corridor around the anchors.
- Automatic trunk edge (threshold or polyfit) was fooled by the pale bark streak (rows 140-200), the limb junctions and the lawn
  shadow. Replaced by eye anchors + gradient refinement (`TRUNK_RIGHT`).
- Allowing procedural branches wherever the photo is dark (lum < 55) put limbs against the cliff. Now only the traced mask and the
  trunk count, with a width check.
- Rotate Instances (Local Space off) pivots about the world origin; see item 1.
- Shader `Attribute` nodes in Geometry mode do not see GN instance attributes; use INSTANCER (`NT.attr_any`).

## Commands (from scene/sunlakes; PY as above)
```
PY veg_trace.py                                                         # trace -> data/tree_trace.json, out/veg/tree_trace.png
flock out/.render.lock timeout 1500 PY veg_preview.py --season photo --parts trees --views treeoverlay,orbit,tree,willows --res 960 --spp 24
flock out/.render.lock timeout 1500 PY veg_preview.py --season photo --views main,reeds,lawn,reedclose,sway,feet,bakecheck --res 960 --spp 48
flock out/.render.lock timeout 1500 PY veg_preview.py --season photo --views sbs        # side-by-sides from main_photo.png
flock out/.render.lock timeout 1500 PY veg_preview.py --season july --views main,tree,willows,reeds,lawn,reedclose --res 960 --spp 48
PY /tmp/claude-0/s/219103107253/scratchpad/veg/meas.py out/veg/main_photo.png              # region means vs photo
PY /tmp/claude-0/s/219103107253/scratchpad/veg/t_tree.py photo                             # unique verts / sprays, no render
```
Every view prints `view X done at N s, peak RSS M MB`. treeoverlay prints `TREE OVERLAY RMS px: {...}`.
