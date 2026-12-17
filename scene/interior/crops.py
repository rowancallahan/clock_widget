"""Close-up crops of a built scene. usage: python crops.py scene.blend books|rug|books2|rug2 out.png [samples] [width]
Camera positions are in room-local coordinates (the Room object carries the room rotation)."""
import bpy, sys, math
from mathutils import Vector
blend, what, out = sys.argv[1:4]; spp = int(sys.argv[4]) if len(sys.argv) > 4 else 24; W = int(sys.argv[5]) if len(sys.argv) > 5 else 1200
bpy.ops.wm.open_mainfile(filepath=blend); sc = bpy.context.scene; room = bpy.data.objects["Room"]
_bk = [o for o in bpy.data.objects if o.name.startswith("BkUnder_back")]; assert _bk
_pts = [room.matrix_world.inverted() @ (o.matrix_world @ Vector(q)) for o in _bk for q in o.bound_box]; x0 = min(p.x for p in _pts); yc = (min(p.y for p in _pts) + max(p.y for p in _pts)) / 2
VIEWS = {  # (camera pos, target, lens)
    "books": ((x0 + 1.05, yc - 0.15, 0.62), (x0 + 0.27, yc - 0.15, 0.36), 50),
    "books2": ((x0 + 0.62, yc + 0.35, 0.42), (x0 + 0.27, yc + 0.28, 0.17), 50),
    "books3": ((x0 + 0.55, yc - 0.28, 0.80), (x0 + 0.27, yc - 0.30, 0.50), 50),
    "endtop": ((x0 + 0.55, yc + 0.40, 0.55), (x0 + 0.25, yc + 0.52, 0.47), 50),
    "endlow": ((x0 + 0.55, yc + 0.40, 0.30), (x0 + 0.25, yc + 0.52, 0.17), 50),
    "desk": ((-0.55, 1.30, 1.05), (-1.30, 1.30, 0.78), 50),
    "glass": ((-0.62, -0.05, 1.02), (-1.2, 0.52, 0.80), 50),
    "glass2": ((-0.80, 0.20, 0.92), (-1.18, 0.52, 0.79), 70),
    "glass3": ((-0.75, 0.62, 1.30), (-1.20, 0.52, 0.76), 50),
    "glass4": ((-1.20, 0.30, 1.35), (-1.2, 0.56, 0.75), 45),
    "dial": ((-0.80, -1.52, 1.74), (-1.40, -1.52, 1.70), 50),
    "bob": ((-0.90, -1.52, 0.62), (-1.55, -1.52, 0.78), 40),
    "lampv": ((-0.95, 0.10, 1.12), (-1.45, 0.57, 1.00), 50),
    "ink": ((-1.10, 1.02, 0.93), (-1.48, 1.30, 0.77), 70),
    "rug": ((1.35, -0.5, 1.05), (-0.4, -0.2, 0.0), 35),
    "rug2": ((0.55, -0.1, 0.45), (-0.4, -0.1, 0.0), 50),
    "rug3": ((-0.05, -1.45, 0.20), (-0.4, -1.55, 0.0), 50),
}
if what.startswith("obj:"):   # obj:NAME:distance:azimuth_deg:elevation_deg[:lens] -> look at the object's room-local bbox centre
    import math as _m
    _, nm, dist, az_, el_, *rest = what.split(":"); o_ = bpy.data.objects[nm]; Ri_ = room.matrix_world.inverted(); pts_ = [Ri_ @ (o_.matrix_world @ Vector(c)) for c in o_.bound_box]
    ctr = Vector([(min(p[i] for p in pts_) + max(p[i] for p in pts_)) / 2 for i in range(3)]); a_, e_ = _m.radians(float(az_)), _m.radians(float(el_))
    VIEWS[what] = (tuple(ctr + Vector((_m.cos(e_) * _m.cos(a_), _m.cos(e_) * _m.sin(a_), _m.sin(e_))) * float(dist)), tuple(ctr), float(rest[0]) if rest else 60)
p, t, lens = VIEWS[what]
cam = bpy.data.objects.new("CropCam", bpy.data.cameras.new("CropCam")); sc.collection.objects.link(cam); cam.data.lens = lens; cam.parent = room
d = Vector(t) - Vector(p); cam.location = p; cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
lt = bpy.data.objects.new("CropFill", bpy.data.lights.new("CropFill", "AREA")); sc.collection.objects.link(lt); lt.parent = room; lt.location = Vector(p) + Vector((0, 0, 0.25))
lt.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); lt.data.energy = float(__import__("os").environ.get("FILL", 25)); lt.data.size = 0.6; lt.data.color = (1.0, 0.82, 0.6)   # inspection fill light (evening shelf is nearly black)
if __import__("os").environ.get("SHAFT_ONLY"):   # diagnostics: only the GlassShaft spot lights the scene
    for l_ in bpy.data.lights:
        if l_.name not in ("GlassShaft", "CropFill"): l_.energy = 0.0
    for n_ in sc.world.node_tree.nodes:
        if n_.type == "BACKGROUND": n_.inputs[1].default_value = 0.0
sc.view_settings.exposure += float(__import__("os").environ.get("EV", 0))
if __import__("os").environ.get("NOLINK"): bpy.data.objects["GlassShaft"].light_linking.receiver_collection = None
if __import__("os").environ.get("NODENOISE"): sc.cycles.use_denoising = False
if __import__("os").environ.get("HIDEWIN"):
    for o_ in bpy.data.objects:
        if o_.name.startswith("Win") and "Glass" in o_.name: o_.hide_render = True
if __import__("os").environ.get("ISOLATE"):
    keep = ("Desk_Top", "GlassTumbler", "TumblerWater", "GlassCarafe", "CarafeWater", "GlassShaft", "CropCam", "Room")
    for o_ in bpy.data.objects:
        if o_.type in ("MESH", "CURVES") and o_.name not in keep: o_.hide_render = True
if __import__("os").environ.get("GRAZE"):   # raking light along the spines (GRAZE = +1/-1: from +y / -y), narrow and low, so debossed lettering throws shadows
    sg_ = float(__import__("os").environ["GRAZE"]); lt.location = Vector(t) + Vector((0.05, -0.55 * sg_, 0.01)); lt.rotation_euler = (Vector(t) - lt.location).to_track_quat("-Z", "Y").to_euler(); lt.data.energy = 400; lt.data.size = 0.04; lt.data.color = (1.0, 0.9, 0.75)
sc.camera = cam; sc.render.resolution_x = W; sc.render.resolution_y = int(W * 0.66); sc.cycles.samples = spp; sc.render.filepath = out
bpy.ops.render.render(write_still=True)
