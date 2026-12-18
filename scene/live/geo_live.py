# Screen geometry for the live layers (no rendering): per moving part its pivot and the homography of its rotation plane, the dial
# (sector) plane homography and crop box, the Note_* meshes (pixels + UV) and the Caveat layout of the baked to-dos.
# usage: python geo_live.py sprites.blend spritedir    -> spritedir/live_geo.json
# Plane coords (u, v): u along the clock's local X (right on the dial), v along local Z (up), clock-local units, origin at the pivot.
# A clock angle theta (deg, clockwise from 12) is the direction (sin theta, cos theta). The pendulum at swing a points to theta = 180 + a.
# Asserts: each hand mesh, posed at test angles the way sprites.py poses it, points at that angle within 0.3 deg (checks REST).
import bpy, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view as w2c
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import build as B
blend, d = sys.argv[1], sys.argv[2]
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; O = bpy.data.objects
W, H = S.render.resolution_x, S.render.resolution_y
REST = {"Clock_HourHand": 226.8, "Clock_MinuteHand": 0.0, "Clock_SecondHand": 0.0, "Clock_Pendulum": 0.0}   # == sprites.py
def setang(nm, deg): O[nm].rotation_euler = (0, math.radians(deg - REST[nm]), 0); bpy.context.view_layer.update()
def px(p): v = w2c(S, S.camera, Vector(p)); assert v.z > 0; return np.array([v.x * W, (1 - v.y) * H])
K = O["Clock"]; KM = K.matrix_world.to_3x3()
ex, ez = KM @ Vector((1, 0, 0)), KM @ Vector((0, 0, 1))   # clock-local unit axes in world (include the clock's scale)
assert abs(ex.length - ez.length) < 1e-6 * ex.length, "clock X/Z scale differ: plane angles would be skewed"


def homography(o):
    """3x3 H: (u, v, 1) plane coords at world point o -> pixels; DLT on a grid, exact for a pinhole camera (asserted)."""
    uv = [(u, v) for u in (-0.2, -0.05, 0.1, 0.2) for v in (-0.2, 0.0, 0.15, 0.2)]
    P = [px(o + ex * u + ez * v) for u, v in uv]; A = []
    for (u, v), (x, y) in zip(uv, P):
        A += [[u, v, 1, 0, 0, 0, -x * u, -x * v, -x], [0, 0, 0, u, v, 1, -y * u, -y * v, -y]]
    h = np.linalg.svd(np.array(A))[2][-1].reshape(3, 3); h /= h[2, 2]
    for (u, v), p in zip(uv, P):
        q = h @ [u, v, 1]; assert np.abs(q[:2] / q[2] - p).max() < 1e-3, "plane -> pixel map is not a homography"
    return h


def axis_angle(pts, piv):
    """clock angle (deg) of the principal axis through the pivot of plane points (n, 2), oriented to the tip (the farthest point)."""
    q = pts - piv; sxx, syy, sxy = (q[:, 0] ** 2).sum(), (q[:, 1] ** 2).sum(), (q[:, 0] * q[:, 1]).sum()
    t = 0.5 * math.atan2(2 * sxy, sxx - syy); dx, dy = math.cos(t), math.sin(t)
    if q[np.argmax((q ** 2).sum(1))] @ [dx, dy] < 0: dx, dy = -dx, -dy
    return math.degrees(math.atan2(dx, dy)) % 360


def mesh_plane(nm, o):
    me = O[nm].evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); M = O[nm].matrix_world
    w = [M @ v.co - o for v in me.vertices]; return np.array([[p.dot(ex) / ex.length_squared, p.dot(ez) / ez.length_squared] for p in w])


G = {"W": W, "H": H, "layers": {}}
for k, nm in (("hour", "Clock_HourHand"), ("minute", "Clock_MinuteHand"), ("second", "Clock_SecondHand"), ("pendulum", "Clock_Pendulum")):
    setang(nm, 0.0); o = O[nm].matrix_world.translation.copy()
    ax = (O[nm].matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized(); n = ex.cross(ez).normalized()
    assert abs(abs(ax.dot(n)) - 1) < 1e-4, f"{nm}: rotation axis is not normal to the dial plane"
    h = homography(o); G["layers"][k] = {"pivot": [round(float(c), 3) for c in h[:2, 2]], "H": h.round(8).tolist()}
    errs = []
    for a in ((0, 37.5, 90, 180, 263, 300) if k != "pendulum" else (-4, 0, 3)):
        setang(nm, a); m = axis_angle(mesh_plane(nm, o), np.zeros(2)); want = (180 + a) % 360 if k == "pendulum" else a % 360
        errs.append(abs((m - want + 180) % 360 - 180))
    setang(nm, 0.0)
    print(f"{k}: pivot px {G['layers'][k]['pivot']}, mesh axis vs posed angle max {max(errs):.3f} deg")
    assert max(errs) < 0.3, f"{k}: posed angle and mesh direction differ by {max(errs):.2f} deg (REST wrong?)"
# dial sectors: the plane of build.add_dial_events (clock-local y = DIAL_DY), centred on the dial; radii in clock-local units
dc = K.matrix_world @ Vector((0, B.DIAL_DY, B.DIAL_CZ)); hd = homography(dc)
ring = np.array([px(dc + (ex * math.sin(a) + ez * math.cos(a)) * B.DIAL_R1 * 1.06) for a in np.radians(np.arange(0, 360, 2))])
FE = 6 + 3   # the app's feather into the base (dial_post.FEATHER) + margin: the dial disc itself is drawn fully from the relight layers
box = [int(max(0, ring[:, 0].min() - FE)), int(max(0, ring[:, 1].min() - FE)), int(min(W, ring[:, 0].max() + FE + 1)), int(min(H, ring[:, 1].max() + FE + 1))]
hp = O["Clock_HourHand"].matrix_world.translation; assert np.abs(px(hp) - hd[:2, 2]).max() < 0.02 * W, "dial centre is not at the hand pivot"
G["dial"] = {"H": hd.round(8).tolist(), "r0": B.DIAL_R0, "r1": B.DIAL_R1, "alpha": B.DIAL_ALPHA, "box": box}
# notes: every vertex in pixels with its UV, faces (quads); the baked to-do layout (build.add_note_text) for the app's Caveat text
from PIL import ImageFont
f = ImageFont.truetype(os.path.join(os.path.dirname(HERE), "overlay", "Caveat.ttf"), 156)
G["notes"] = {"tex": [432, 558], "size": 156, "ascent": f.getmetrics()[0], "line": 135, "lift": 30, "ink": [18, 18, 40], "todo": B.NOTE_TODO, "quads": {}}
for o in S.objects:
    if not o.name.startswith("Note_"): continue
    me = o.data; uv = me.uv_layers["UV"]; U = {}
    for lp in me.loops: U[lp.vertex_index] = [round(uv.data[lp.index].uv[0], 5), round(uv.data[lp.index].uv[1], 5)]
    G["notes"]["quads"][o.name] = {"px": [[round(float(c), 2) for c in px(o.matrix_world @ v.co)] for v in me.vertices],
                                   "uv": [U[i] for i in range(len(me.vertices))], "faces": [list(p.vertices) for p in me.polygons]}
assert len(G["notes"]["quads"]) == len(B.NOTE_TODO), list(G["notes"]["quads"])
json.dump(G, open(f"{d}/live_geo.json", "w"))
print("live geo:", d + "/live_geo.json", "dial box", box, "notes", list(G["notes"]["quads"]))
