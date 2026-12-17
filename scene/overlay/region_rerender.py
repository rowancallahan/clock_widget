# Re-render only small regions with new note textures and moved clock hands, inside the real lighting.
# usage: python crop.py base.blend out_prefix samples HH:MM
import bpy, sys, math, os
blend, out, n, hm = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y = 1280, 800; S.cycles.samples = n
S.cycles.use_adaptive_sampling = False
D = os.getcwd()  # note{i}.png made by note_textures.py
def full(name):
    S.render.use_border = False; S.render.filepath = name; bpy.ops.render.render(write_still=True)
full(f"{out}_base.png")
# notes: UV + image texture as base colour
for i, nm in enumerate(["Note_0", "Note_2", "Note_5", "Note_10"]):
    o = bpy.data.objects[nm]; me = o.data
    uv = me.uv_layers.new(name="UV") if not me.uv_layers else me.uv_layers[0]
    for li, l in enumerate(me.loops):
        uv.data[li].uv = [(0, 0), (1, 0), (1, 1), (0, 1)][l.vertex_index]
    m = o.material_slots[0].material.copy(); o.material_slots[0].material = m
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(f"{D}/note{i}.png")
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
# clock hands to the new time
h, mi = int(hm[:2]) % 12, int(hm[3:]); s = h * 3600 + mi * 60
for nm, ang in (("Clock_HourHand", s / 43200 * 2 * math.pi), ("Clock_MinuteHand", (s % 3600) / 3600 * 2 * math.pi)):
    bpy.data.objects[nm].rotation_euler = (0, ang, 0)
# region renders (Blender border: y from the bottom)
S.render.use_border = True; S.render.use_crop_to_border = False
for tag, (x0, x1, y0, y1) in {"board": (0.81, 1.0, 0.3, 0.8), "dial": (0.06, 0.26, 0.48, 0.78)}.items():
    S.render.border_min_x, S.render.border_max_x, S.render.border_min_y, S.render.border_max_y = x0, x1, y0, y1
    S.render.filepath = f"{out}_{tag}.png"; bpy.ops.render.render(write_still=True)
    print("CROP", tag, flush=True)
