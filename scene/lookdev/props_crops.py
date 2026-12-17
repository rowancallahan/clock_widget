"""Close-up desk and shelf renders of a built .blend. usage: python props_crops.py scene.blend out_prefix [samples]  (960 px wide)"""
import bpy, sys, time
from mathutils import Vector
blend, pre = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 16
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = 960, 600, 100
S.cycles.samples = n
R = bpy.data.objects["Room"]
cam = S.camera
cam.parent = None
cam.data.lens = 30
def shot(tag, target, pos):   # room-local target / camera position
    tw, pw = R.matrix_world @ Vector(target), R.matrix_world @ Vector(pos)
    cam.location = pw
    cam.rotation_euler = (tw - pw).to_track_quat("-Z", "Y").to_euler()
    S.render.filepath = f"{pre}_{tag}.png"
    t = time.time(); bpy.ops.render.render(write_still=True); print(f"CROP {tag} {time.time() - t:.1f}s", flush=True)
shot("desk", (-1.40, 0.98, 0.90), (-0.30, 0.98, 1.55))
shot("shelf", (-1.50, -0.37, 0.35), (-0.55, -0.37, 0.95))
