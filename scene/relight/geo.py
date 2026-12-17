"""Export what relight.py needs from a built scene: dial plane + homography, dial UV affine, note meshes in pixels.
usage: python geo.py scene.blend W H out.json      (fails on any inconsistency)"""
import bpy, sys, json, numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
blend, W, H, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene; cam = S.camera; O = bpy.data.objects
def px(p):
    v = world_to_camera_view(S, cam, p); assert v.z > 0
    return [v.x * W, (1 - v.y) * H, v.z]
# ---- dial: plane through the faces facing the viewer within 14 cm of the hour-hand axis
body = O["Clock_Body"]; me = body.data; c = O["Clock_HourHand"].matrix_world.translation.copy()
M = body.matrix_world.to_3x3(); fwd = (M @ Vector((0, -1, 0))).normalized()
ax = (M @ Vector((1, 0, 0))).normalized(); az = (M @ Vector((0, 0, 1))).normalized()
def sx(v): return px(v)[0]
assert sx(c + ax * 0.1) > sx(c), "dial +a axis must point screen-right"
assert px(c + az * 0.1)[1] < px(c)[1], "dial +b axis must point screen-up"
faces = []
for p in me.polygons:
    w = body.matrix_world @ p.center; d = w - c; dp = d - fwd * d.dot(fwd)
    if p.material_index == 0 and (M @ p.normal).normalized().dot(fwd) > 0.98 and dp.length < 0.14 and -0.0085 < d.dot(fwd) < -0.006:
        faces.append(p)
assert len(faces) > 20, len(faces)
rad = max(((body.matrix_world @ me.vertices[vi].co - c) - fwd * (body.matrix_world @ me.vertices[vi].co - c).dot(fwd)).length for p in faces for vi in p.vertices)
off = float(np.average([(body.matrix_world @ p.center - c).dot(fwd) for p in faces], weights=[p.area for p in faces]))
org = c + fwd * off
def ab(w): d = w - org; return [d.dot(ax), d.dot(az)]
uvl = me.uv_layers[0].data
A, B = [], []
for p in faces:
    for l, vi in zip(p.loop_indices, p.vertices):
        A.append(ab(body.matrix_world @ me.vertices[vi].co) + [1.0]); B.append(list(uvl[l].uv))
A, B = np.array(A), np.array(B); X, *_ = np.linalg.lstsq(A, B, rcond=None)   # (a,b,1) -> (u,v)
res = np.abs(A @ X - B).max(); assert res < 2e-3, f"dial UV is not planar-affine, residual {res}"
mat = body.data.materials[0]; img = [n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image.name.endswith("_diff.png")]
assert len(img) == 1 or all(i == img[0] for i in img); img = img[0]
pts = [(a, b) for a in (-0.1, 0, 0.1) for b in (-0.1, 0, 0.1)]
corr = [[a, b] + px(org + ax * a + az * b)[:2] for a, b in pts]
tris = []   # (u, v, a, b) per vertex of every dial triangle, any UV island: exact UV <-> plane map for painting textures
dfaces = [p for p in me.polygons if p.material_index == 0 and (M @ p.normal).normalized().dot(fwd) > 0.98
          and ((body.matrix_world @ p.center - c) - fwd * (body.matrix_world @ p.center - c).dot(fwd)).length < 0.14
          and -0.0085 < (body.matrix_world @ p.center - c).dot(fwd) < -0.0035]
me.calc_loop_triangles()
fi = {p.index for p in dfaces}
for lt in me.loop_triangles:
    if lt.polygon_index in fi:
        tris.append([list(uvl[l].uv) + ab(body.matrix_world @ me.vertices[v].co) for l, v in zip(lt.loops, lt.vertices)])
dial = {"tris": tris, "corr": corr, "origin_off": off, "uv_affine": X.tolist(), "image": bpy.path.abspath(img.filepath), "image_size": list(img.size),
        "uv_fit_residual": float(res), "face_radius": rad, "n_faces": len(faces)}
# ---- notes: projected vertices (px, camera depth) + uv + triangles
notes = {}
for o in O:
    if o.name.startswith("Note_") and o.type == "MESH":
        m = o.data; uv = m.uv_layers["UV"].data
        loops = {}
        for p in m.polygons:
            for l, vi in zip(p.loop_indices, p.vertices): loops[(p.index, vi)] = list(uv[l].uv)
        verts, tris, uvs = [], [], []
        for p in m.polygons:
            ids = []
            for vi in p.vertices:
                verts.append(px(o.matrix_world @ m.vertices[vi].co)); uvs.append(loops[(p.index, vi)]); ids.append(len(verts) - 1)
            assert len(ids) == 4; tris += [[ids[0], ids[1], ids[2]], [ids[0], ids[2], ids[3]]]
        bsdf = o.material_slots[0].material.node_tree.nodes["Principled BSDF"]
        notes[o.name] = {"verts": verts, "uvs": uvs, "tris": tris, "paper": list(bsdf.inputs["Base Color"].default_value)[:3],
                         "size_m": [0.216, 0.279]}
json.dump({"W": W, "H": H, "dial": dial, "notes": notes}, open(out, "w"))
print("geo ok: dial faces", len(faces), "offset", round(off, 4), "uv residual", res, "notes", sorted(notes))
