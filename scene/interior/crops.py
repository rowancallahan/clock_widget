"""Close-up crops of a built scene. usage: python crops.py scene.blend books|rug|books2|rug2 out.png [samples] [width]
Camera positions are in room-local coordinates (the Room object carries the room rotation)."""
import bpy, sys, math
from mathutils import Vector
blend, what, out = sys.argv[1:4]; spp = int(sys.argv[4]) if len(sys.argv) > 4 else 24; W = int(sys.argv[5]) if len(sys.argv) > 5 else 1200
bpy.ops.wm.open_mainfile(filepath=blend); sc = bpy.context.scene; room = bpy.data.objects["Room"]
back = bpy.data.objects["BkUnder_back"]; x0 = back.location.x - 0.005; yc = back.location.y
VIEWS = {  # (camera pos, target, lens)
    "books": ((x0 + 1.05, yc - 0.15, 0.62), (x0 + 0.27, yc - 0.15, 0.36), 50),
    "books2": ((x0 + 0.62, yc + 0.35, 0.42), (x0 + 0.27, yc + 0.28, 0.17), 50),
    "books3": ((x0 + 0.55, yc - 0.28, 0.80), (x0 + 0.27, yc - 0.30, 0.50), 50),
    "endtop": ((x0 + 0.55, yc + 0.40, 0.55), (x0 + 0.25, yc + 0.52, 0.47), 50),
    "endlow": ((x0 + 0.55, yc + 0.40, 0.30), (x0 + 0.25, yc + 0.52, 0.17), 50),
    "desk": ((-0.55, 1.30, 1.05), (-1.30, 1.30, 0.78), 50),
    "rug": ((1.35, -0.5, 1.05), (-0.4, -0.2, 0.0), 35),
    "rug2": ((0.55, -0.1, 0.45), (-0.4, -0.1, 0.0), 50),
    "rug3": ((-0.05, -1.45, 0.20), (-0.4, -1.55, 0.0), 50),
}
p, t, lens = VIEWS[what]
cam = bpy.data.objects.new("CropCam", bpy.data.cameras.new("CropCam")); sc.collection.objects.link(cam); cam.data.lens = lens; cam.parent = room
d = Vector(t) - Vector(p); cam.location = p; cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
lt = bpy.data.objects.new("CropFill", bpy.data.lights.new("CropFill", "AREA")); sc.collection.objects.link(lt); lt.parent = room; lt.location = Vector(p) + Vector((0, 0, 0.25))
lt.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); lt.data.energy = float(__import__("os").environ.get("FILL", 25)); lt.data.size = 0.6; lt.data.color = (1.0, 0.82, 0.6)   # inspection fill light (evening shelf is nearly black)
sc.camera = cam; sc.render.resolution_x = W; sc.render.resolution_y = int(W * 0.66); sc.cycles.samples = spp; sc.render.filepath = out
bpy.ops.render.render(write_still=True)
