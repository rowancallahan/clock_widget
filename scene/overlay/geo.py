# Project note corners and the clock dial circle to pixels. usage: python geo.py scene.blend W H out.json
import bpy, sys, json, math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
blend, W, H, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene; cam = S.camera
def px(p):
    v = world_to_camera_view(S, cam, p); assert v.z > 0
    return [round(v.x * W, 2), round((1 - v.y) * H, 2)]
notes = {}
for o in S.objects:
    if o.name.startswith("Note_"):
        notes[o.name] = [px(o.matrix_world @ v.co) for v in o.data.vertices]
body = bpy.data.objects["Clock_Body"]; hh = bpy.data.objects["Clock_HourHand"]
c = hh.matrix_world.translation.copy()
# dial plane axes from the clock's world matrix: local X right, local Z up (dial faces local -Y)
M = body.matrix_world.to_3x3().normalized()
ax, az = M @ Vector((1, 0, 0)), M @ Vector((0, 0, 1))
fwd = M @ Vector((0, -1, 0))
dial = {r: [px(c + fwd * 0.004 + (ax * math.sin(math.radians(a)) + az * math.cos(math.radians(a))) * r) for a in range(0, 361, 3)]
        for r in (0.115, 0.13, 0.145)}
json.dump({"W": W, "H": H, "notes": notes, "dial_center": px(c), "dial": dial}, open(out, "w"), indent=1)
print("notes", len(notes), "dial", px(c))
