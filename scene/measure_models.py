"""Measure bbox (m), triangles and max texture size of every cached model -> cache/measured.json. Needs bpy."""
import bpy, sys, glob, json, os, mathutils
cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
out = {}
for p in sorted(glob.glob(cache + "/models/*/*_1k.blend")):
    mid = os.path.basename(os.path.dirname(p))
    bpy.ops.wm.open_mainfile(filepath=p)
    dg = bpy.context.evaluated_depsgraph_get()
    lo = mathutils.Vector((1e9,)*3); hi = -lo; polys = 0
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or o.hide_get() or o.display_type in ("BOUNDS", "WIRE") or "stash" in o.name or o.hide_viewport: continue
        e = o.evaluated_get(dg); m = e.to_mesh(); polys += sum(len(f.vertices) - 2 for f in m.polygons)
        for v in m.vertices:
            w = o.matrix_world @ v.co
            lo = mathutils.Vector(map(min, lo, w)); hi = mathutils.Vector(map(max, hi, w))
        e.to_mesh_clear()
    assert polys, mid
    res = max((max(i.size) for i in bpy.data.images), default=0)
    out[mid] = dict(dims=[round(x, 3) for x in (hi - lo)], tris=polys, tex=res, objs=len([o for o in bpy.data.objects if o.type == "MESH"]))
    print(mid, out[mid])
json.dump(out, open(cache + "/measured.json", "w"), indent=1)
