# Compare the scene against scene/DIMENSIONS.md. usage: python check_dims.py scene.blend
# W = size along the wall the item stands on (or X), D = depth, H = height; reported as the sorted footprint + height.
import bpy, sys, os, fnmatch
from mathutils import Vector
SPEC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "DIMENSIONS.md")
bpy.ops.wm.open_mainfile(filepath=sys.argv[1]); S = bpy.context.scene
room = bpy.data.objects.get("Room"); Ri = room.matrix_world.inverted() if room else None
def num(t):
    t = t.strip().split()[0] if t.strip() else ""
    return float(t) if t.replace(".", "", 1).isdigit() else None
def bbox(pats):
    obs = [o for o in S.objects if o.type == "MESH" and not o.hide_render and any(fnmatch.fnmatch(o.name, p.strip()) for p in pats.split(","))]
    if not obs: return None
    dg = bpy.context.evaluated_depsgraph_get()   # evaluated: armature/geometry-nodes props (lookdev/props.py lamp) are posed by modifiers
    pts = [Ri @ (e.matrix_world @ Vector(c)) for e in (o.evaluated_get(dg) for o in obs) for c in e.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return hi - lo
bad = 0
print(f"{'item':32} {'spec W/D/H':22} {'scene footprint/H':22} result")
for line in open(SPEC):
    c = [x.strip() for x in line.split("|")[1:-1]]
    if len(c) < 6 or c[0] in ("Item",) or c[0].startswith("---") or not c[5]: continue
    import re
    tag = re.search(r"\[layout:([a-z0-9,]+)\]", c[4]); LAY = os.environ.get("LAYOUT", "") or "default"
    if tag and LAY not in tag.group(1).split(","): continue   # row belongs to another LAYOUT
    pt = re.search(r"\[props:(on|off)\]", c[4])
    if pt and (pt.group(1) == "on") != (bpy.data.objects.get("PropsRoot") is not None): continue   # row belongs to the other props mode
    w, d, h = num(c[1]), num(c[2]), num(c[3])
    sz = bbox(c[5])
    if sz is None and "[layout:" in c[4]: continue   # row belongs to the other LAYOUT
    if sz is None: print(f"{c[0]:32} missing objects {c[5]}"); bad += 1; continue
    foot = sorted([sz.x, sz.y], reverse=True); spec_f = sorted([v for v in (w, d) if v], reverse=True)
    ok = all(abs(a - b) <= 0.02 * b + 0.003 for a, b in zip(foot, spec_f)) and (h is None or abs(sz.z - h) <= 0.02 * h + 0.003)
    if c[0].startswith("Note") or c[0].startswith("Paper") or c[0].startswith("Cork"):   # flat on a wall/desk: compare the two largest sides
        dims = sorted([sz.x, sz.y, sz.z], reverse=True)[:2]; spec2 = sorted([v for v in (w, d, h) if v], reverse=True)[:2]
        ok = all(abs(a - b) <= 0.02 * b + 0.003 for a, b in zip(dims, spec2)); foot, sz_z = dims, None
    bad += not ok
    print(f"{c[0]:32} {str((w, d, h)):22} {str([round(v, 3) for v in foot] + [round(sz.z, 3)]):22} {'ok' if ok else 'WRONG'}")
print("mismatches:", bad)
