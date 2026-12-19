# frames.json for the live player: local clock time -> frame file, sun az/el, per-frame sun beam polygon and overlay masks (clock face, board),
# plus the in-between-minute crossfade table and the (identical) camera. Needs a built scene (bpy), no rendering.
# usage: python framesjson.py scene.blend OUTDIR     env W,H (2880x1864), SCHED=B|A
# Image coordinates: pixels, origin top-left, x right, y down, of the W x H frame.
#   beam.polygons   screen-space hull of the sunlight volume that enters each window (window glass corners -> where the rays hit the room), clipped to the frame
#   beam.patches    hull of the lit patches on floor/walls/furniture where the beam lands (fully visible part only)
#   overlay.<region>.lit / lit_polygon: share of the region (12x12 samples) the sun reaches (through the window, no room object in the way, above the
#       ridge line of the distant backdrops) and the hull of those samples. The masks themselves (static, anti-aliased) are masks/<region>.png.
# Not modelled: shadows of exterior trees/terrain on the room, light through the glass dirt; the plate shows the real occlusion of the sun disc.
import bpy, sys, os, json, math, hashlib
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bpy_extras.object_utils import world_to_camera_view
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import schedule as SC, sun, timeofday as TOD

blend, O = sys.argv[1:3]; E = os.environ
W, H = int(E.get("W", 2880)), int(E.get("H", 1864)); option = E.get("SCHED", "B")
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; cam = S.camera; room = S.objects["Room"]
Rm, Ri = room.matrix_world, room.matrix_world.inverted()
cam0 = cam.matrix_world.copy()


def px(p):
    v = world_to_camera_view(S, cam, Vector(p)); return (v.x * W, (1 - v.y) * H), v.z


def hull(pts):
    p = sorted(set(map(tuple, np.round(pts, 2)))); cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    if len(p) < 3: return []
    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0: lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0: up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]


def sh_clip(poly, clipper):
    """Sutherland-Hodgman: `poly` clipped to the convex polygon `clipper` (any orientation); [] if they do not overlap."""
    area = lambda p: sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2
    cl = clipper if area(clipper) > 0 else clipper[::-1]
    for a, b in zip(cl, cl[1:] + cl[:1]):
        side = lambda q: (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])     # >= 0: inside (counter-clockwise, y up convention is irrelevant: consistent)
        out = []
        for p, q in zip(poly, poly[1:] + poly[:1]):
            sp, sq = side(p), side(q)
            if sp >= 0: out.append(p)
            if (sp >= 0) != (sq >= 0): t = sp / (sp - sq); out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
        poly = out
        if not poly: return []
    return poly


def clip(poly):
    """to the frame rectangle, rounded for json."""
    return [[round(x, 1), round(y, 1)] for x, y in sh_clip([tuple(p) for p in poly], [(0, 0), (W, 0), (W, H), (0, H)])]


def area(p):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2


# ---- occluders of the room: every non-exterior mesh except glass, the room volume and the dust
dg = bpy.context.evaluated_depsgraph_get(); V, T, off = [], [], 0
for o in S.objects:
    if o.type != "MESH" or o.get("exterior") or o.hide_render or o.name.startswith(("Win_Glass", "Win2_Glass", "AtmosRoom", "Motes")): continue
    me = o.evaluated_get(dg).to_mesh(); me.calc_loop_triangles()
    if not len(me.loop_triangles): continue
    v = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", v); v = v.reshape(-1, 3)
    M = np.array(o.matrix_world); V.append(v @ M[:3, :3].T + M[:3, 3])
    t = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get("vertices", t); T.append(t.reshape(-1, 3) + off); off += len(v)
bvh = BVHTree.FromPolygons(np.concatenate(V).tolist(), np.concatenate(T).tolist())
print("occluders:", off, "verts", sum(len(t) for t in T), "tris", flush=True)

# ---- horizon of the distant backdrops seen from the window (sun hidden below it)
g = S.objects["Win_Glass"]; wc = g.matrix_world @ Vector(sum((Vector(c) for c in g.bound_box), Vector()) / 8)
OLD = ("Alps_Hills0", "Alps_Hills1", "Alps_Hills2", "Alps_Range")   # old backdrop cards (top row = ridge); the current exterior has real terrain meshes
NEW = ("Alps_Real", "Hills", "HillsNear")
names = OLD if all(n in S.objects for n in OLD) else NEW; assert all(n in S.objects for n in names), "no horizon objects (backdrops or terrain)"
hb = np.full(3600, -90.0)   # max elevation per 0.1 deg azimuth bin
for nm in names:
    o = S.objects[nm]; v = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", v); v = v.reshape(-1, 3)
    if names is OLD: v = v[:len(v) // 2]
    M = np.array(o.matrix_world); p = v @ M[:3, :3].T + M[:3, 3] - np.array(wc)
    b = np.round(np.degrees(np.arctan2(p[:, 0], p[:, 1])) % 360 * 10).astype(int) % 3600
    np.maximum.at(hb, b, np.degrees(np.arctan2(p[:, 2], np.hypot(p[:, 0], p[:, 1]))))
ha = np.nonzero(hb > -90)[0] / 10.0; he = hb[hb > -90]; print("horizon from", names, f"{len(ha)} azimuth bins, max {he.max():.2f} deg", flush=True)
horizon = lambda az: float(np.interp(az, ha, he)) if ha[0] <= az <= ha[-1] else 0.0   # outside the backdrop span: flat horizon

# ---- windows (interior face of the glass), regions
def face(o, axis, side):
    """4 world corners of the box face at the max/min side of room-local `axis`; order around the face."""
    pts = [Ri @ (o.matrix_world @ Vector(c)) for c in o.bound_box]; lo, hi = [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]
    a, b = [i for i in range(3) if i != axis]; x = hi[axis] if side > 0 else lo[axis]; out = []
    for u, w in ((lo[a], lo[b]), (hi[a], lo[b]), (hi[a], hi[b]), (lo[a], hi[b])):
        q = [0, 0, 0]; q[axis], q[a], q[b] = x, u, w; out.append(Rm @ Vector(q))
    return out


wins = {"main": (face(S.objects["Win_Glass"], 0, +1), Rm.to_3x3() @ Vector((-1, 0, 0))),     # (interior-face corners, outward normal)
        "south": (face(S.objects["Win2_Glass"], 1, +1), Rm.to_3x3() @ Vector((0, -1, 0)))}
body, hh = S.objects["Clock_Body"], S.objects["Clock_HourHand"]
M3 = body.matrix_world.to_3x3().normalized(); ax, az_, fwd = M3 @ Vector((1, 0, 0)), M3 @ Vector((0, 0, 1)), M3 @ Vector((0, -1, 0)); ctr = hh.matrix_world.translation.copy()
RC = 0.13
clock_pts = [ctr + fwd * 0.004 + (ax * math.sin(a) + az_ * math.cos(a)) * RC * r for r in (0, 0.25, 0.5, 0.75, 1.0) for a in np.linspace(0, 2 * math.pi, 24 * max(1, int(r * 4)), endpoint=False)]
clock_poly = [px(ctr + fwd * 0.004 + (ax * math.sin(a) + az_ * math.cos(a)) * RC)[0] for a in np.linspace(0, 2 * math.pi, 120, endpoint=False)]
cb = S.objects["CorkBoard"]; bq = face(cb, 0, +1); bn = Rm.to_3x3() @ Vector((1, 0, 0))
board_poly = [px(p)[0] for p in bq]
bu, bv = bq[1] - bq[0], bq[3] - bq[0]
board_pts = [bq[0] + bu * (i + 0.5) / 12 + bv * (j + 0.5) / 12 + bn * 0.003 for i in range(12) for j in range(12)]
regions = {"clock_face": (clock_pts, fwd, clock_poly), "board": (board_pts, bn, board_poly)}
notes = {o.name: [px(o.matrix_world @ v.co)[0] for v in o.data.vertices] for o in S.objects if o.name.startswith("Note_")}
os.makedirs(f"{O}/masks", exist_ok=True)
for nm, (_, _, poly) in regions.items():
    k = 4; im = Image.new("L", (W * k, H * k), 0); ImageDraw.Draw(im).polygon([(x * k, y * k) for x, y in poly], fill=255)
    im.resize((W, H), Image.BOX).save(f"{O}/masks/{nm}.png")


def lit(P, n, s):
    return n.dot(s) > 0.02 and bvh.ray_cast(P + n * 0.002, s)[0] is None


gp = [px(g.matrix_world @ Vector(c))[0] for g in (S.objects['Win_Glass'],) for c in g.bound_box]
wbox = [round(min(p[0] for p in gp)), round(min(p[1] for p in gp)), round(max(p[0] for p in gp)), round(max(p[1] for p in gp))]

# ---- per frame
fr = SC.frames(option); keys = SC.interior_keys(fr); bt = SC.blend_table(keys)
res = {}
for idx, m in enumerate(fr):
    p = sun.at(SC.hhmm(m)); st = TOD.apply(S, p); assert cam.matrix_world == cam0, "camera moved"
    s = Vector((math.cos(math.radians(p["el_true"])) * math.sin(math.radians(p["az"])), math.cos(math.radians(p["el_true"])) * math.cos(math.radians(p["az"])), math.sin(math.radians(p["el_true"]))))
    up = p["el_true"] > 0 and p["el_true"] > horizon(p["az"])
    beam, patch = [], []
    for nm, (corners, n_out) in wins.items():
        if not up or n_out.dot(s) <= 0.05: continue
        d = -s; hits = []
        corners = [c + (corners[(i + 1) % 4] - c).normalized() * 0.075 + (corners[i - 1] - c).normalized() * 0.075 for i, c in enumerate(corners)]   # clear opening: inside the 7 cm frame
        for c in corners:
            h = bvh.ray_cast(c + d * 0.02, d); hits.append(h[0] if h[0] is not None else c + d * 8.0)
        vol = [px(c + (h - c) * t)[0] for c, h in zip(corners, hits) for t in np.linspace(0, 1, 17) if px(c + (h - c) * t)[1] > 0.02]
        pat = [px(h)[0] for h in hits if px(h)[1] > 0.02]
        bp = clip(hull(np.array(vol))) if len(vol) >= 3 else []; pp = clip(hull(np.array(pat))) if len(pat) >= 3 else []
        if bp: beam.append({"window": nm, "polygon": bp})
        if pp: patch.append({"window": nm, "polygon": pp})
    ov = {}
    for nm, (pts, n, poly) in regions.items():
        l = [(P, up and lit(P, n, s)) for P in pts]; sel = [px(P)[0] for P, ok in l if ok]
        inb = sum(area(sh_clip([tuple(q) for q in poly], [tuple(q) for q in b["polygon"]])) if sh_clip([tuple(q) for q in poly], [tuple(q) for q in b["polygon"]]) else 0 for b in beam) / area(poly)
        ov[nm] = {"mask": f"masks/{nm}.png", "lit": round(sum(ok for _, ok in l) / len(l), 3), "lit_polygon": clip(hull(np.array(sel))) if len(sel) >= 3 else [],
                  "in_beam": round(min(inb, 1.0), 3)}   # in_beam: share of the region (screen space) behind the beam volume = where beam dust is drawn over it
    res[SC.hhmm(m)] = {"file": f"exr/frame_{SC.name(m)}.exr", "video_index": idx, "sun": {"az": st["sun_az"], "el": st["sun_el"], "el_true": st["sun_el_true"], "above_ridge": bool(up)},
                       "state": {k: st[k] for k in ("exposure", "lamp", "sky_fade", "sun_power")}, "beam": {"polygons": beam, "patches": patch}, "overlay": ov}
cm = [[round(v, 6) for v in r] for r in cam0]
camera = {"matrix_world": cm, "lens_mm": cam.data.lens, "sensor_width_mm": cam.data.sensor_width, "shift": [cam.data.shift_x, cam.data.shift_y], "resolution": [W, H],
          "sha1": hashlib.sha1(json.dumps([cm, cam.data.lens, cam.data.shift_x, cam.data.shift_y, W, H]).encode()).hexdigest()}
json.dump({"meta": {"date": "1974-07-19", "sun_date": "2026-07-19 (proxy year for the sun, gpurender/sun.py)", "site": {"lat": sun.LAT, "lon": sun.LON}, "timezone": "Europe/Rome (CEST, UTC+2)", "ephemeris": "NOAA/Meeus apparent position, refracted elevation (sun.py); agrees with SPA (pvlib) to 0.003 deg",
                      "schedule": option, "window_box": wbox, "player": {"grain": "add after decode: x(0.975 + 0.05*g), g = clip(N(0.5, 0.25)) static image (build.py grain, seed 1), not baked", "dither": "blue noise assets/bluenoise_128.png, add (tex - 0.5) code before 8-bit quantisation", "purkinje": "applied in the bake (post stage) on frames with sun < -4 deg only"}, "frames": len(fr), "interior_keys": [SC.hhmm(k) for k in keys], "pixel_origin": "top-left", "blend_note": "minute -> [a, b, w]: (1-w)*frame(a) + w*frame(b), linear light"},
           "camera": camera, "static": {"notes": {k: [[round(x, 1), round(y, 1)] for x, y in v] for k, v in notes.items()}, "clock_face": [[round(x, 1), round(y, 1)] for x, y in clock_poly],
                                         "board": [[round(x, 1), round(y, 1)] for x, y in board_poly]},
           "frames": res, "blend": {SC.hhmm(m): [SC.hhmm(a), SC.hhmm(b), w] for m, (a, b, w) in bt.items()}}, open(f"{O}/frames.json", "w"), indent=0, separators=(",", ":"))
print("frames.json:", len(res), "frames, camera", camera["sha1"][:12])
