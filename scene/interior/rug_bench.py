"""Rug fibre benchmark on a patch. usage: python rug_bench.py MODE out.png [spp] [patch_cells_x patch_cells_y]
MODE: mesh (displaced pile only) | fuzz (pile + sparse stray tips) | fibres (low underlay + strand pile + fuzz).
Standalone scene: low sun at the 20:30 elevation/azimuth of the study (el 5.7 deg), grazing view. Prints curve count, peak RSS, render time as one JSON line."""
import sys, os, time, json, math, resource, threading, gc
os.environ["INT_QUALITY"] = "final"
import bpy, numpy as np
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import rug
mode, out = sys.argv[1:3]; spp = int(sys.argv[3]) if len(sys.argv) > 3 else 96; cx_, cy_ = (int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (140, 100)
assert mode in ("mesh", "fuzz", "fibres")
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
img, ht, wear, warp, und = rug.pattern(); ci, hi = rug.make_maps(img, ht, wear, warp)
ix0, iy0 = 200, 270; reg = (ix0, ix0 + cx_, iy0, iy0 + cy_); rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
me = rug.pile_mesh(ht, und, reg, 2.0, 0.45 if mode == "fibres" else 1.0); me.materials.append(rug.rug_material(ci, hi))
o = bpy.data.objects.new("Rug", me); sc.collection.objects.link(o); ncurves = 0; P = uv = None
hm = rug.hair_mat(ci)
if mode in ("fuzz", "fibres"):
    P, uv = rug.strays(ht, und, wear, reg, float(os.environ.get('RUG_FUZZ', 300000))); rug.curves_obj("Fuzz", P, np.array([4e-5, 3e-5, 1e-5]), uv, hm); ncurves += len(P)
if mode == "fibres":
    P, uv = rug.fibres(ht, und, reg, 6); rug.curves_obj("Fibres", P, np.array([7e-5, 6e-5, 5e-5, 3e-5]), uv, hm); ncurves += len(P)
xm, ym = -rug.W_ / 2 + rug.KN * (ix0 + cx_ / 2), -rug.D_ / 2 + rug.KN * (iy0 + cy_ / 2)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); cam.data.lens = 85; sc.camera = cam
cam.location = (xm + 0.18, ym - 0.5, 0.10); cam.rotation_euler = (Vector((xm, ym, 0.0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
el, az = math.radians(5.7), math.radians(float(os.environ.get("SUN_AZ", 40)))           # sun low, behind the rug as seen from the camera: grazing / back-lit
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sc.collection.objects.link(sun); sun.data.energy = 6.0; sun.data.angle = math.radians(0.53); sun.data.color = (1.0, 0.72, 0.48)
sun.rotation_euler = Vector((-math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az), -math.sin(el))).to_track_quat("-Z", "Y").to_euler()
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.5, 0.45, 1); w.node_tree.nodes["Background"].inputs[1].default_value = 0.5
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 6; sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = 0.3
sc.render.resolution_x, sc.render.resolution_y = 1000, 600; sc.render.filepath = os.path.abspath(out)
rss = lambda: int(open("/proc/self/statm").read().split()[1]) * 4096 / 1e9
del P, uv; gc.collect(); base = rss(); peak = [base]; run = [True]
def poll():
    while run[0]: peak[0] = max(peak[0], rss()); time.sleep(0.1)
th = threading.Thread(target=poll, daemon=True); th.start()
t0 = time.time(); bpy.ops.render.render(write_still=True); dt = time.time() - t0; run[0] = False; th.join()
print("BENCH " + json.dumps(dict(mode=mode, cells=cx_ * cy_, verts=len(me.vertices), curves=ncurves, render_s=round(dt, 1), render_extra_gb=round(peak[0] - base, 3), base_gb=round(base, 3))))
