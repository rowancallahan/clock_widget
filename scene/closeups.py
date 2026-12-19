# Border close-ups of named object groups from the approved camera.
# usage: python closeups.py scene.blend outdir samples W H name=prefix1,prefix2 ...   -> outdir/<name>.png (cropped to the border)
import bpy, sys, os
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
blend, out, n, w, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; R = S.render
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from gpurender import splitlib; splitlib.tx_setup(S); splitlib.no_stamp(S)   # .tx cache (txcache.py)
R.resolution_x, R.resolution_y, R.resolution_percentage = w, h, 100; S.cycles.samples = n
R.use_border = R.use_crop_to_border = True; os.makedirs(out, exist_ok=True)
DROP = tuple(p for p in os.environ.get("DROP", "").split(",") if p)   # memory on 16 GB: delete far exterior objects by name prefix (changes the window bounce slightly)
if DROP:
    d = [o for o in S.objects if o.name.startswith(DROP)]; assert d, f"DROP {DROP} matched nothing"
    for o in d: bpy.data.objects.remove(o)
    print(f"DROP: removed {len(d)} objects", flush=True)
for g in sys.argv[6:]:
    name, pre = g.split("="); pre = tuple(pre.split(","))
    obs = [o for o in S.objects if o.type == "MESH" and o.name.startswith(pre) and o.visible_get()]
    assert obs, f"{name}: no objects match {pre}"
    P = [world_to_camera_view(S, S.camera, o.matrix_world @ Vector(c)) for o in obs for c in o.bound_box]
    P = [p for p in P if p.z > 0]; m = 0.03
    x0, x1 = max(0, min(p.x for p in P) - m), min(1, max(p.x for p in P) + m)
    y0, y1 = max(0, min(p.y for p in P) - m), min(1, max(p.y for p in P) + m)
    assert x1 - x0 > 0.02 and y1 - y0 > 0.02, f"{name}: off-screen box {x0, y0, x1, y1}"
    R.border_min_x, R.border_max_x, R.border_min_y, R.border_max_y = x0, x1, y0, y1
    print(f"{name}: {len(obs)} objects, border x {x0:.3f}-{x1:.3f} y {y0:.3f}-{y1:.3f}", flush=True)
    R.filepath = os.path.join(out, name + ".png"); bpy.ops.render.render(write_still=True)
