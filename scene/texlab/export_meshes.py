"""Export real scene objects (world-space verts, tris, UVs) for make.py:  blender -b scene.blend -P export_meshes.py -- ObjName=target ...
(or `python export_meshes.py` after build.py populated bpy.data in the same process). Writes out/meshes/<target>.npz.
Objects without a UV layer are refused: unwrap first (UVs must be 0..1 non-overlapping, uniform texel density)."""
import os, sys
import numpy as np
import bpy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common, bake

pairs = [a.split("=") for a in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])]
assert pairs, "usage: -- ObjectName=target_name ..."
os.makedirs(os.path.join(common.OUT, "meshes"), exist_ok=True)
for obj_name, target in pairs:
    ob = bpy.data.objects[obj_name]
    dg = bpy.context.evaluated_depsgraph_get(); me = ob.evaluated_get(dg).to_mesh()
    me.calc_loop_triangles()
    assert me.uv_layers.active is not None, f"{obj_name}: no UV layer"
    uvl = me.uv_layers.active.data
    mw = np.array(ob.matrix_world)
    v, f, uv = [], [], []
    for tri in me.loop_triangles:                       # split verts per loop so UV seams are exact
        for li, vi in zip(tri.loops, tri.vertices):
            v.append((mw @ np.append(np.array(me.vertices[vi].co), 1))[:3]); uv.append(tuple(uvl[li].uv))
        f.append((len(v) - 3, len(v) - 2, len(v) - 1))
    bake.Mesh(v, f, uv).save(os.path.join(common.OUT, "meshes", target + ".npz"))
    print("exported", obj_name, "->", target, len(f), "tris")
