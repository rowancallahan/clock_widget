"""Window pull: architectural-photo exposure for the view through the window only (no grade, interior untouched).

    python scene/window_pull.py scene.blend out.png [--assert-blue]

Renders the built .blend once (Combined + object index, multilayer EXR, compositor off), then in numpy:
  mask = feathered window aperture (Win_* frame projected through the camera, Gaussian feather 10 px at 1440 w)
         x (window glass is the first hit: object index pass), so mullions and sill keep the interior exposure;
  out  = linear * (1 + mask * (2^EV - 1)), EV in [-3.5, 0] picked so the sky median (glass pixels > 6 deg above the horizon; display, through Blender's own view
         transform) is closest to TARGET. --assert-blue: sky mean B / R > 1.15 (15:00).
"""
import os, sys

import bpy
import numpy as np
import OpenEXR
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFilter

TARGET, EVS = 0.6, np.arange(-3.5, 0.01, 0.125)   # midday unified sky needs ~-3 EV; the default 20:30 sky needs none
blend, out = sys.argv[1], sys.argv[2]
blue = "--assert-blue" in sys.argv
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
W, H = sc.render.resolution_x * sc.render.resolution_percentage // 100, sc.render.resolution_y * sc.render.resolution_percentage // 100
GLASS = [o for o in bpy.data.objects if o.name in ("Win_Glass", "Win2_Glass")]
assert GLASS, "no window glass (Win_Glass / Win2_Glass)"
for o in GLASS:
    o.pass_index = 77
sc.view_layers[0].use_pass_object_index = True
sc.render.use_compositing = False
raw = os.path.join(bpy.app.tempdir, "window_pull_raw.exr")
I = sc.render.image_settings; I.media_type = "MULTI_LAYER_IMAGE"; I.file_format = "OPEN_EXR_MULTILAYER"
sc.render.filepath = raw
bpy.ops.render.render(write_still=True)

ch = {k: c for p in OpenEXR.File(raw).parts for k, c in p.channels.items()}   # Blender 5 writes one EXR part per pass
key = lambda suffix: next(k for k in ch if k.endswith(suffix))
lin = np.asarray(ch[key("Combined")].pixels, np.float32)[..., :3]
idx = np.asarray(ch[key("Object Index.X")].pixels, np.float32)
idx = idx[..., 0] if idx.ndim == 3 else idx
assert lin.shape[:2] == (H, W) and idx.shape == (H, W), (lin.shape, idx.shape, W, H)

# aperture: inner edges of the window frame (room-local), projected through the camera
room, cam = bpy.data.objects["Room"], sc.camera
inv = room.matrix_world.inverted()
bb = lambda n: np.array([tuple(inv @ (bpy.data.objects[n].matrix_world @ Vector(c))) for c in bpy.data.objects[n].bound_box])
xw = bb("Win_L")[:, 0].mean()
y0, y1 = bb("Win_L")[:, 1].max(), bb("Win_R")[:, 1].min()
z0, z1 = bb("Win_Sill")[:, 2].max(), bb("Win_Top")[:, 2].min()
assert y1 > y0 and z1 > z0, (y0, y1, z0, z1)
pts = [world_to_camera_view(sc, cam, room.matrix_world @ Vector((xw, y, zz))) for y, zz in ((y0, z0), (y1, z0), (y1, z1), (y0, z1))]
s = 4
ap = Image.new("L", (W * s, H * s), 0)
ImageDraw.Draw(ap).polygon([(p.x * W * s, (1 - p.y) * H * s) for p in pts], fill=255)
ap = ap.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(10 * W / 1440))
# glass is the first hit wherever the view goes outside (Z / mist would hold the glass): object index 77 = aperture minus mullions
gm = np.asarray(Image.fromarray(((np.abs(idx - 77) < 0.5) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0)), np.float32) / 255
mask = np.asarray(ap, np.float32) / 255 * gm
cw = cam.matrix_world; fwd = cw.to_3x3() @ Vector((0, 0, -1)); fwd.z = 0; fwd.normalize()
vel = lambda deg: world_to_camera_view(sc, cam, cw.translation + 1e5 * (fwd + Vector((0, 0, np.tan(np.radians(deg)))))).y
vrow = (1 - (np.arange(H) + 0.5) / H)[:, None]       # image v of each row (up = 1)
rows = vrow > vel(6.0)                               # sky for the exposure target: > 6 deg above the horizon
sky = (mask > 0.9) & rows
assert sky.sum() > 100, f"no sky pixels in the window ({sky.sum()})"

I.media_type = "IMAGE"; I.file_format = "PNG"; I.color_depth = "8"
im = bpy.data.images.new("WindowPull", W, H, alpha=True, float_buffer=True)
tmp = os.path.join(bpy.app.tempdir, "window_pull.png")


def display(ev):
    a = (lin * (1 + mask * (2.0 ** ev - 1))[..., None]).astype(np.float32)
    im.pixels.foreach_set(np.concatenate([a, np.ones((H, W, 1), np.float32)], -1)[::-1].flatten())
    im.save_render(tmp, scene=sc)                      # the scene's own view transform (AgX, exposure)
    return np.asarray(Image.open(tmp).convert("RGB"), np.float32) / 255


meds = [(abs(np.median(display(ev)[sky].mean(-1)) - TARGET), ev) for ev in EVS]
ev = min(meds)[1]
d = display(ev)
med = np.median(d[sky].mean(-1)); br = d[sky][:, 2].mean() / max(d[sky][:, 0].mean(), 1e-6)
Image.fromarray((d * 255 + 0.5).astype(np.uint8)).save(out)
if "--measure" in sys.argv:   # the plain band (village .. Alps base, -4 .. -0.3 deg) vs the sky above the Alps (7 .. 10 deg), glass pixels only
    band = (mask > 0.9) & (vrow > vel(-4.0)) & (vrow < vel(-0.3))
    ref = (mask > 0.9) & (vrow > vel(7.0)) & (vrow < vel(10.0))
    assert band.sum() > 100 and ref.sum() > 50, (band.sum(), ref.sum())
    def stats(img):
        l = img.mean(-1)
        p = np.pad(l, 1, mode="edge")
        win = np.stack([p[i:i + H, j:j + W] for i in range(3) for j in range(3)])
        return dict(contrast=float(win.std(0)[band].mean()), band_mean=float(l[band].mean()), sky_ref=float(l[ref].mean()))
    d0 = display(0.0)
    Image.fromarray((d0 * 255 + 0.5).astype(np.uint8)).save(os.path.splitext(out)[0] + "_nopull.png")
    m = dict(raw=stats(d0), pulled=stats(d), ev=float(ev))
    print("measure " + __import__("json").dumps(m))
    __import__("json").dump(m, open(os.path.splitext(out)[0] + "_measure.json", "w"))
print(f"window pull: EV {ev:+.2f}, sky median {med:.2f} (target {TARGET}), sky B/R {br:.2f}, sky px {int(sky.sum())} -> {out}")
assert not blue or br > 1.15, f"sky not blue: B/R {br:.2f}"
