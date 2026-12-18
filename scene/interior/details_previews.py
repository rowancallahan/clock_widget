"""Close-up renders of every details.py item from a built .blend + a contact sheet.
    python scene/interior/details_previews.py scene/out/det.blend scene/previews [samples]"""
import math, os, sys
import bpy
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

SHOTS = {  # name: (target room-local, camera offset from target, lens mm)
    "wiring_route": ((-1.66, 0.55, 2.2), (2.6, -0.3, -0.6), 24), "wiring": ((-1.65, -0.30, 2.78), (0.75, 0.25, -0.30), 45), "switch_grease": ((-1.64, 1.795, 1.42), (0.5, -0.3, 0.05), 45),
    "calendar": ((-1.10, 1.85, 1.78), (0.35, -1.0, -0.1), 40), "holes": ((-1.66, -1.50, 2.40), (0.7, 0.15, -0.2), 55),
    "cracks": ((-1.66, 0.78, 2.62), (1.0, -0.25, -0.35), 40), "cobweb_n": ((-1.56, 1.76, 2.84), (0.55, -0.45, -0.3), 50),
    "cobweb_s": ((-1.56, -1.76, 2.84), (0.55, 0.45, -0.3), 50), "beam_strand": ((-1.13, 0.2, 2.82), (0.8, -0.3, -0.45), 45),
    "santino": ((-1.645, 1.63, 1.98), (0.42, -0.15, -0.06), 60), "postcard": ((-1.645, 1.50, 1.30), (0.42, -0.1, 0.1), 60),
    "espagnolette": ((-1.66, -0.09, 1.40), (0.5, 0.2, 0.1), 45), "floorwear": ((-1.55, -1.13, 0.0), (0.8, 0.35, 0.6), 35),
"dippen": ((-1.22, 1.0, 0.76), (0.35, 0.1, 0.25), 60),
    "matchbox": ((-1.12, 1.72, 0.77), (0.25, 0.05, 0.18), 70), "glasses": ((-1.15, 0.73, 0.77), (0.3, -0.1, 0.22), 60),
    "ring": ((-1.12, 0.53, 0.75), (0.3, -0.05, 0.3), 50), "crankkey": ((-1.48, -0.86, 0.70), (0.35, 0.15, 0.25), 55),
    "thermometer": ((-1.66, -1.13, 1.50), (0.5, 0.15, 0.0), 50),
    "window_strand": ((-1.69, -0.84, 2.15), (0.6, 0.25, -0.2), 50), "dust_bookcase": ((-1.48, -0.80, 0.70), (0.45, 0.2, 0.35), 45),
    "fruit": ((-1.465, -0.20, 0.73), (0.42, 0.12, 0.24), 50), "fruit_cut": ((-1.455, -0.08, 0.71), (0.25, 0.10, 0.14), 55),
    "soot": ((-1.66, 0.50, 1.80), (1.4, -0.4, -0.2), 28), "dents": ((-0.80, 1.86, 1.00), (0.15, -0.6, 0.15), 40),
}
blend, out = sys.argv[sys.argv.index("--") + 1:][:2] if "--" in sys.argv else sys.argv[1:3]
spp = int((sys.argv[3:] or ["48"])[0])
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
S = bpy.context.scene; room = bpy.data.objects["Room"]; Mw = room.matrix_world
assert any(o.name.startswith("Det_") for o in bpy.data.objects), "build with --int details first"
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = int(os.environ.get("DET_W", 960)), int(int(os.environ.get("DET_W", 960)) * 620 / 960), 100
S.cycles.samples = spp; S.render.image_settings.file_format = "PNG"
cd = bpy.data.cameras.new("DetCam"); cam = bpy.data.objects.new("DetCam", cd); S.collection.objects.link(cam); S.camera = cam
cd.sensor_width, cd.clip_start = 36, 0.01
paths = []
for nm, (t, off, lens) in [(k, v) for k, v in SHOTS.items() if not os.environ.get("SHOTS") or k in os.environ["SHOTS"].split(",")]:
    T = Mw @ Vector(t); P = Mw @ (Vector(t) + Vector(off))
    cam.location = P; cam.rotation_euler = (T - P).to_track_quat("-Z", "Y").to_euler(); cd.lens = lens
    S.render.filepath = os.path.abspath(os.path.join(out, f"details_{nm}.png"))
    bpy.ops.render.render(write_still=True); paths.append((nm, S.render.filepath)); print("shot", nm, flush=True)
cols, w, h = 4, 480, 310
rows = (len(paths) + 1 + cols - 1) // cols
sheet = Image.new("RGB", (cols * w, rows * (h + 24)), (20, 20, 20)); d = ImageDraw.Draw(sheet)
items = [(k, os.path.join(out, f"details_{k}.png")) for k in SHOTS if os.path.isfile(os.path.join(out, f"details_{k}.png"))] + ([("room", os.path.join(out, "details_room.png"))] if os.path.isfile(os.path.join(out, "details_room.png")) else [])
for i, (nm, p) in enumerate(items):
    im = Image.open(p).convert("RGB"); im.thumbnail((w, h))
    x, y = (i % cols) * w, (i // cols) * (h + 24)
    sheet.paste(im, (x, y + 24)); d.text((x + 6, y + 4), nm, fill=(235, 235, 235))
sheet.save(os.path.join(out, "details_contact_sheet.png"))
