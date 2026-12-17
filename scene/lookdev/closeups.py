"""Fixed close-up crops of a built .blend (room-local poses).  usage: python closeups.py scene.blend out_prefix [spp]"""
import bpy, sys
from mathutils import Vector
blend, pre = sys.argv[1], sys.argv[2]; spp = int(sys.argv[3]) if len(sys.argv) > 3 else 24
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene; R = bpy.data.objects["Room"].matrix_world
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = 720, 480, 100
S.cycles.samples = spp
cam = S.camera; cam.parent = None; cam.data.lens = 35; cam.data.sensor_width = 36
POSES = {   # tag: (camera room-local, target room-local)
    "door_floor": ((0.55, 0.75, 0.95), (-0.45, 1.85, 0.45)),
    "desk_props": ((-0.35, 0.95, 1.25), (-1.10, 1.22, 0.76)),
    "sill_jamb": ((0.35, -1.05, 1.15), (-0.30, -1.88, 0.85)),
    "switch_socket": ((-0.30, -1.15, 0.95), (-0.88, -1.90, 0.75)),
}
for tag, (p, t) in POSES.items():
    cam.location = R @ Vector(p)
    cam.rotation_euler = ((R @ Vector(t)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    S.render.filepath = f"{pre}_{tag}.png"; bpy.ops.render.render(write_still=True)
