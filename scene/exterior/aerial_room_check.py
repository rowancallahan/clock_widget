"""Room-view haze check, aerial ON vs AERIAL_OFF=1 (two built .blends, same camera):
    python scene/exterior/aerial_room_check.py on.blend off.blend out_prefix

Each blend is rendered with the window glass hidden (the Z pass would hold the glass), Z + object index (alps.py's range = 88:
its forced-perspective depth is not its distance). Pixels inside the projected window aperture beyond 2 m, not sky, are binned by
distance: 0-5, 5-15, 15-40 km and >40 km (= the Alps). Per bin: mean display luminance and local contrast (mean 3x3 std).
Asserts (ON vs OFF): contrast kept near (< 8 km) >= 0.60, middle (8-40 km) 0.30-0.45, Alps 0.15-0.25; ON mean luminance rises
with distance bin (each ridge band lighter than the one in front). Writes <out_prefix>_{on,off}.png and _measure.json.
"""
import json, os, sys

import bpy
import numpy as np
import OpenEXR
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from PIL import Image, ImageDraw

BINS = ((0, 5e3), (5e3, 15e3), (15e3, 40e3))          # m; the Alps are the 4th bin
GROUPS = dict(near=((0, 8e3), (0.60, 1.0)), middle=((8e3, 40e3), (0.30, 0.45)), alps=(None, (0.15, 0.25)))


def measure(blend, png):
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene; cam = sc.camera
    W, H = sc.render.resolution_x * sc.render.resolution_percentage // 100, sc.render.resolution_y * sc.render.resolution_percentage // 100
    for n in ("Win_Glass", "Win2_Glass"):
        if n in bpy.data.objects:
            bpy.data.objects[n].hide_render = True
    alps = [o for o in bpy.data.objects if o.name.startswith("Alps_")]
    assert alps, "no alps.py objects"
    for o in alps:
        o.pass_index = 88
    vl = sc.view_layers[0]; vl.use_pass_z = vl.use_pass_object_index = True
    sc.render.use_compositing = False
    I = sc.render.image_settings; I.media_type = "MULTI_LAYER_IMAGE"; I.file_format = "OPEN_EXR_MULTILAYER"
    raw = os.path.join(bpy.app.tempdir, "room_check.exr"); sc.render.filepath = raw
    bpy.ops.render.render(write_still=True)
    I.media_type = "IMAGE"; I.file_format = "PNG"; I.color_depth = "8"
    bpy.data.images["Render Result"].save_render(png, scene=sc)
    ch = {k: c for p in OpenEXR.File(raw).parts for k, c in p.channels.items()}
    key = lambda suffix: next(k for k in ch if k.endswith(suffix))
    z = np.asarray(ch[key("Depth.Z")].pixels, np.float32); idx = np.asarray(ch[key("Object Index.X")].pixels, np.float32)
    lum = np.asarray(Image.open(png).convert("RGB"), np.float32).mean(-1) / 255
    assert z.shape == idx.shape == lum.shape == (H, W), (z.shape, idx.shape, lum.shape)
    room = bpy.data.objects["Room"]; inv = room.matrix_world.inverted()
    bb = lambda n: np.array([tuple(inv @ (bpy.data.objects[n].matrix_world @ Vector(c))) for c in bpy.data.objects[n].bound_box])
    xw = bb("Win_L")[:, 0].mean(); y0, y1 = bb("Win_L")[:, 1].max(), bb("Win_R")[:, 1].min(); z0, z1 = bb("Win_Sill")[:, 2].max(), bb("Win_Top")[:, 2].min()
    pts = [world_to_camera_view(sc, cam, room.matrix_world @ Vector((xw, y, zz))) for y, zz in ((y0, z0), (y1, z0), (y1, z1), (y0, z1))]
    ap = Image.new("L", (W, H), 0); ImageDraw.Draw(ap).polygon([(p.x * W, (1 - p.y) * H) for p in pts], fill=255)
    inside = np.asarray(ap) > 0
    is_alps = np.abs(idx - 88) < 0.5
    ext = inside & (z > 2.0) & ((z < 1e5) | is_alps)
    p_ = np.pad(lum, 1, mode="edge")
    con = np.stack([p_[i:i + H, j:j + W] for i in range(3) for j in range(3)]).std(0)
    sel = lambda a, b: ext & ~is_alps & (z >= a) & (z < b)
    out = dict(bins=[], groups={})
    for a, b in BINS:
        m = sel(a, b); out["bins"].append(dict(km=(a / 1e3, b / 1e3), n=int(m.sum()), lum=float(lum[m].mean()) if m.sum() else None))
    m = ext & is_alps; out["bins"].append(dict(km=(40.0, None), n=int(m.sum()), lum=float(lum[m].mean()) if m.sum() else None))
    for g, (rng, _) in GROUPS.items():
        m = (ext & is_alps) if rng is None else sel(*rng)
        out["groups"][g] = dict(n=int(m.sum()), contrast=float(con[m].mean()) if m.sum() else None)
    return out


on_b, off_b, pre = sys.argv[1], sys.argv[2], sys.argv[3]
on, off = measure(on_b, pre + "_on.png"), measure(off_b, pre + "_off.png")
res = dict(on=on, off=off, kept={g: (on["groups"][g]["contrast"] / off["groups"][g]["contrast"]) if off["groups"][g]["contrast"] else None for g in GROUPS})
json.dump(res, open(pre + "_measure.json", "w"), indent=1)
print("bins (km, n, ON lum, OFF lum):", [(b["km"], b["n"], round(b["lum"], 3) if b["lum"] is not None else None, round(c["lum"], 3) if c["lum"] is not None else None) for b, c in zip(on["bins"], off["bins"])])
print("contrast kept ON/OFF:", {g: (round(v, 2) if v is not None else None) for g, v in res["kept"].items()})
fails = []
for g, (_, (lo, hi)) in GROUPS.items():
    v = res["kept"][g]
    if v is None or not lo <= v <= hi:
        fails.append(f"{g} contrast kept {v} not in [{lo}, {hi}]")
lums = [b["lum"] for b in on["bins"] if b["n"] > 50]
if any(b2 <= b1 for b1, b2 in zip(lums, lums[1:])):
    fails.append(f"ON mean luminance not rising with distance: {lums}")
assert not fails, "; ".join(fails)
print("room check ok")
