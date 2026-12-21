"""Sun Lakes foreground / midground vegetation: the lawn, the big old tree at far left, the willows, the reed band.

Usage (from build.py):
    import veg
    v = veg.build(season)                 # season in veg_common.SEASONS = ("photo", "july"); builds into collection "Veg"
    veg.place_root(v["root"], cam_foot_world, heading_deg)     # put the camera ground frame (CGF) into the terrain.py world frame
Returns {"root": Empty VegRoot, "coll": collection Veg, "trees": {...}, "reeds": VegReeds, "lawn": {...}}.

Frame: everything is modelled in the camera ground frame (veg_common docstring): origin = ground under the photo camera, +Y = camera heading,
+X = right, z = 0 the lawn at the camera's feet; VegRoot carries the CGF -> world transform. Ground: veg_common.ground_z = the lidar
(terrain.sample) minus the DEM height at the camera foot; the lake is at veg_common.water_z() (world z = 0). The lawn mesh
VegLawnGround covers x -22..24, y -4..34 m; beyond it the reeds stand on the terrain (build.py's ground).

Elements (all positions derived from photo pixels through data/camera.json, incl. its roll; real 3D geometry, no cards):
  VegOldCottonwood   traced from the photo (veg_trace.py -> data/tree_trace.json), each traced branch on its pixel's camera ray with
                     depth from growth rules; unique limbs + VegOldCottonwoodSprays (instanced twig sprays, leafy in july); crown
                     above the frame so its shadow falls on the lawn.   (veg_tree.py; out/veg/tree_overlay.png, tree_orbit.png)
  VegWillowLeft, VegWillowCentre, VegWillowRight, VegShrubRight: multi-stem clumps fitted to the SPEC boxes, leaves = instanced leafy
                     shoots of real willow leaves (Veg<name>Leaves, children of the bark mesh).   (veg_tree.py)
  VegReeds           wind-rigged stems from the lawn edge to the open water (veg_reeds.py: wind interface there)
  VegLawnGround, VegLawnBlades0/1, VegLawnFlora   (veg_lawn.py)
Seasons: photo = spring of the photo (bare tree, young yellow-green willows, dry golden reeds, dandelions in bloom);
july = tree in leaf, deeper green willows, green reeds with gold / brown tops and cattail heads, irrigated lawn, clover flowering.
"""
import math, os, sys
import bpy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import veg_common as C          # noqa: E402
import veg_tree, veg_reeds, veg_lawn   # noqa: E402


def build(season="july", parts=("trees", "reeds", "lawn"), reed_density=60.0, lawn_dens=(700.0, 140.0)):
    C.season_ok(season)
    root_coll = C.coll("Veg")
    root = bpy.data.objects.new("VegRoot", None); root_coll.objects.link(root)
    out = {"root": root, "coll": root_coll, "season": season}
    if "trees" in parts:
        c = C.coll("VegTrees", root_coll); out["trees"] = veg_tree.build(season, c, root); out["c_trees"] = c
    if "reeds" in parts:
        c = C.coll("VegReedBand", root_coll); out["reeds"] = veg_reeds.build(season, c, root, reed_density); out["c_reeds"] = c
    if "lawn" in parts:
        c = C.coll("VegLawn", root_coll); out["lawn"] = veg_lawn.build(season, c, root, *lawn_dens); out["c_lawn"] = c
    return out


def place_root(root, cam_foot_world, heading_deg):
    """cam_foot_world: world (x, y, z) of the ground under the camera; heading_deg: camera heading, CCW from world +X (east)."""
    root.location = tuple(cam_foot_world)
    root.rotation_euler = (0.0, 0.0, math.radians(heading_deg - 90.0))
