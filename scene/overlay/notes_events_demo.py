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
# ---- demo: 4 big notes with real textures, others hidden
import bmesh
cb = bpy.data.objects["CorkBoard"].location
notes = sorted([o for o in S.objects if o.name.startswith("Note_")], key=lambda o: o.name)
for o in notes[4:]: o.hide_render = True
for i, o in enumerate(notes[:4]):
    o.location = (cb.x + (-0.28 if i % 2 == 0 else 0.28), notes[0].location.y, cb.z + (0.19 if i < 2 else -0.19))
    o.scale = (2.0, 1, 2.0); o.rotation_euler = (0, 0, 0)
    me = o.data; uv = me.uv_layers.new(name="UV") if not me.uv_layers else me.uv_layers[0]
    xs = [v.co.x for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    for li, l in enumerate(me.loops):
        v = me.vertices[l.vertex_index].co
        uv.data[li].uv = ((v.x - min(xs)) / (max(xs) - min(xs)), (v.z - min(zs)) / (max(zs) - min(zs)))
    m = o.material_slots[0].material.copy(); o.material_slots[0].material = m
    t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(f"{os.getcwd()}/big{i}.png")
    m.node_tree.links.new(t.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
# ---- demo: event slices on the dial (a thin glaze disc just in front of the dial face, under the hands)
EV = [(9.0, 10.5, (0.85, 0.30, 0.22)), (13.0, 14.0, (0.15, 0.55, 0.65)), (16.0, 17.5, (0.40, 0.62, 0.25))]
DY = float(os.environ.get("DIAL_Y", "-0.1215"))
bm = bmesh.new()
for h0, h1, col in EV:
    a0, a1 = (h0 % 12) * 30, (h1 % 12) * 30
    n = max(2, int((a1 - a0) / 3))
    ring = []
    for j in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * j / n)
        for r in (0.07, 0.128):
            ring.append(bm.verts.new((r * math.sin(a), DY, 1.732 + r * math.cos(a))))
    for j in range(n):
        f = bm.faces.new((ring[2*j], ring[2*j+1], ring[2*j+3], ring[2*j+2])); f.material_index = EV.index((h0, h1, col))
me = bpy.data.meshes.new("Events"); bm.to_mesh(me)
ev = bpy.data.objects.new("Events", me); S.collection.objects.link(ev); ev.parent = k
for h0, h1, col in EV:
    m = bpy.data.materials.new("Ev"); m.use_nodes = True; nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (*col, 1); bs.inputs["Roughness"].default_value = 0.6; bs.inputs["Alpha"].default_value = 0.75
    me.materials.append(m)
c = bpy.data.objects["Camera"]; c.location = (cx, cy, cz); c.rotation_euler = (math.radians(90 + pitch), 0, math.radians(90 - yaw))
c.data.sensor_fit = "HORIZONTAL"; c.data.sensor_width = 36; c.data.shift_x = c.data.shift_y = 0
c.data.lens = 18 / math.tan(math.radians(fov) / 2)
S.render.resolution_x, S.render.resolution_y = 1280, 800; S.cycles.samples = 8
S.render.filepath = out; bpy.ops.render.render(write_still=True)
