# Sun az/el and the screen polygon of the sunbeam for one built scene: the window opening plus where its light lands in the room.
# usage: python frame_meta.py scene.blend out.json      beam = convex hull in screen fractions (x, y in 0..1); [] when the sun is down or lights nothing
import bpy, sys, json, math, numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view as w2c
blend, out = sys.argv[1:3]
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; O = bpy.data.objects
sv = -(O["Sun"].matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()   # towards the sun, world
el, az = math.degrees(math.asin(sv.z)), math.degrees(math.atan2(sv.x, sv.y)) % 360
R = O["Room"].matrix_world; Ri = R.inverted()
def bb(n): return [Ri @ O[n].matrix_world @ Vector(c) for c in O[n].bound_box]   # room-local bound box corners of a frame part
y0 = max(p.y for p in bb("Win_L")); y1 = min(p.y for p in bb("Win_R")); z0 = max(p.z for p in bb("Win_Sill")); z1 = min(p.z for p in bb("Win_Top")); wx = np.mean([p.x for p in bb("Win_L")])
assert y1 - y0 > 1 and z1 - z0 > 1, (y0, y1, z0, z1)
fl = O["Floor"]; fb = [(Ri @ fl.matrix_world @ Vector(c)) for c in fl.bound_box]; RX = max(p.x for p in fb); RY = max(p.y for p in fb)
d = Ri.to_3x3() @ (-sv)   # light travel direction, room local
pts = []
if el > 0.5:
    corners = [Vector((wx, y, z)) for y in (y0, y1) for z in (z0, z1)]
    for c in corners:
        ts = [(-c.z) / d.z if d.z < 0 else 1e9] + [(s_ * RX - c.x) / d.x for s_ in (1, -1) if d.x] + [(s_ * RY - c.y) / d.y for s_ in (1, -1) if d.y]
        t = min(2.2, *(t_ for t_ in ts if t_ > 0.1))   # dust is only drawn up to 2.2 m into the room; first wall, floor or ceiling plane ahead (the window's own wall is behind the corner)
        pts += [c, c + d * t]
    assert all(-RX - 0.1 <= p.x <= RX + 1e-3 and -RY - 1e-3 <= p.y <= RY + 1e-3 and -1e-3 <= p.z for p in pts), "beam point outside the room"
cam_inv = S.camera.matrix_world.inverted(); NEAR = 0.3; sc = []
def depth(p): return -(cam_inv @ R @ p).z
for a_, b_ in zip(pts[::2], pts[1::2]):   # window corner -> where its light lands; a segment ending behind the camera is cut at the near plane
    if depth(b_) < NEAR: b_ = a_ + (b_ - a_) * ((depth(a_) - NEAR) / (depth(a_) - depth(b_)))
    for p in (a_, b_):
        v = w2c(S, S.camera, R @ p); sc.append([v.x, 1 - v.y])
def hull(P):
    P = sorted(map(tuple, P))
    def half(Q):
        h = []
        for p in Q:
            while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0: h.pop()
            h.append(p)
        return h[:-1]
    return half(P) + half(P[::-1])
b = [[round(x, 4), round(y, 4)] for x, y in hull(sc)] if len(sc) >= 3 else []
json.dump({"sun": {"az": round(az, 2), "el": round(el, 2)}, "beam": b}, open(out, "w")); print(f"sun el={el:.1f} az={az:.1f} beam points {len(b)}")
