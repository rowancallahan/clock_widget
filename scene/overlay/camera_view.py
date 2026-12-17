# Clock flush against its wall (1.5 cm gap, no clipping); camera moved only.
# usage: python cam4.py base.blend out.png camx camy camz yaw pitch_up hfov clock_s
import bpy, sys, math
from mathutils import Vector
b, out = sys.argv[1], sys.argv[2]; cx, cy, cz, yaw, pitch, fov, ks = map(float, sys.argv[3:10])
bpy.ops.wm.open_mainfile(filepath=b); S = bpy.context.scene
room = bpy.data.objects["Room"]; Ri = room.matrix_world.inverted()
k = bpy.data.objects["Clock"]; k.rotation_euler = (0, 0, math.radians(90)); k.scale = (ks, ks, ks)
bpy.context.view_layer.update()
kids = [o for o in S.objects if o.parent == k and o.type == "MESH" and not o.hide_render]
pts = [Ri @ (o.matrix_world @ Vector(c)) for o in kids for c in o.bound_box]
wall = -4.5 / 2 + 0.06                       # window-wall panelling surface (room local x)
back = min(p.x for p in pts)
k.location.x += wall + 0.015 - back           # 1.5 cm gap behind the clock
bpy.context.view_layer.update()
pts = [Ri @ (o.matrix_world @ Vector(c)) for o in kids for c in o.bound_box]
print("CLOCK x", round(min(p.x for p in pts), 3), "..", round(max(p.x for p in pts), 3), " y", round(min(p.y for p in pts), 3), "..", round(max(p.y for p in pts), 3), " top", round(max(p.z for p in pts), 3))
assert min(p.x for p in pts) > wall and max(p.y for p in pts) < 0.12, "clock clips the wall or the window frame"
import os
dz = float(os.environ.get("BOARD_DZ", "0"))
for o in S.objects:
    if o.parent == room and o.name.startswith(("Note_", "BoardFrame", "CorkBoard")):
        o.location.z += dz
bpy.context.view_layer.update()
bt = max((room.matrix_world.inverted() @ (o.matrix_world @ Vector(c_))).z for o in S.objects if o.name.startswith("BoardFrame") for c_ in o.bound_box)
print("BOARD top", round(bt, 3)); assert bt < 2.6, "board hits the cornice"
c = bpy.data.objects["Camera"]; c.location = (cx, cy, cz); c.rotation_euler = (math.radians(90 + pitch), 0, math.radians(90 - yaw))
c.data.sensor_fit = "HORIZONTAL"; c.data.sensor_width = 36; c.data.shift_x = c.data.shift_y = 0
c.data.lens = 18 / math.tan(math.radians(fov) / 2)
S.render.resolution_x, S.render.resolution_y = 1280, 800; S.cycles.samples = 8
S.render.filepath = out; bpy.ops.render.render(write_still=True)
