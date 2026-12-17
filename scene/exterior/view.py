"""Re-render a built .blend through the window from a room-local camera pose (dev tool for --ext trees).
python exterior/view.py in.blend out.png --pose x,y,z,yaw,pitch,hfov [--w 1440] [--spp 32] [--border x0,y0,x1,y1]"""
import argparse, math, sys
import bpy
import numpy as np
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument("blend"); ap.add_argument("out")
ap.add_argument("--pose", default="-1.0,-0.1,1.55,26,0,50")
ap.add_argument("--w", type=int, default=1440); ap.add_argument("--spp", type=int, default=32)
ap.add_argument("--border"); ap.add_argument("--ev", type=float); ap.add_argument("--hide", default="")
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
bpy.ops.wm.open_mainfile(filepath=a.blend)
sc = bpy.context.scene
for o in bpy.data.objects:
    if a.hide and o.name.startswith(tuple(a.hide.split(","))):
        o.hide_render = True
x, y, z, yaw, pit, hf = [float(t) for t in a.pose.split(",")]
cam = sc.camera
yw, p = math.radians(yaw), math.radians(pit)
f = np.array([-math.cos(yw) * math.cos(p), math.sin(yw) * math.cos(p), -math.sin(p)])
cam.location = (x, y, z)
cam.rotation_euler = Vector(f).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 18.0 / math.tan(math.radians(hf / 2))
sc.render.resolution_x = a.w; sc.render.resolution_y = round(a.w * 1864 / 2880); sc.render.resolution_percentage = 100
sc.cycles.samples = a.spp; sc.cycles.use_denoising = True
if a.ev is not None:
    sc.view_settings.exposure = a.ev
if a.border:
    b = [float(t) for t in a.border.split(",")]
    sc.render.use_border = True; sc.render.border_min_x, sc.render.border_min_y, sc.render.border_max_x, sc.render.border_max_y = b
    sc.render.use_crop_to_border = True
sc.render.filepath = a.out
bpy.ops.render.render(write_still=True)
