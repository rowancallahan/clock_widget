"""Render desk / sill / clock-hood crops of a built .blend. usage: python grime_crops.py scene.blend out_prefix [samples]"""
import bpy, sys, time
from mathutils import Vector
blend, pre = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 12
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = 640, 400, 100
S.cycles.samples = n
def bb(name):
    o = bpy.data.objects[name]
    c = [o.matrix_world @ Vector(v) for v in o.bound_box]
    return Vector((min(v.x for v in c), min(v.y for v in c), min(v.z for v in c))), Vector((max(v.x for v in c), max(v.y for v in c), max(v.z for v in c)))
cam = S.camera
cam.data.lens = 40
def shot(tag, target, pos):
    cam.location = Vector(pos)
    cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    cam.parent = None
    S.render.filepath = f"{pre}_{tag}.png"
    t = time.time(); bpy.ops.render.render(write_still=True); print(f"CROP {tag} {time.time()-t:.1f}s", flush=True)
d0, d1 = bb("Desk_Top"); s0, s1 = bb("Win_Sill"); k0, k1 = bb("Clock_Body")
print("BB desk", d0, d1, "sill", s0, s1, "clock", k0, k1)
shot("desk", (-1.7, 0.35, 0.78), (-0.5, 0.9, 1.5))
sc = (s0 + s1) / 2
shot("sill", (sc.x, sc.y, s1.z + 0.15), (sc.x + 0.5, sc.y + 1.3, s1.z + 0.8))
kc = (k0 + k1) / 2
shot("hood", (kc.x, kc.y, k1.z - 0.2), (kc.x - 0.2, kc.y + 1.3, k1.z + 0.35))
