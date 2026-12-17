"""Contact sheet of the chosen models (true size, no scaling) beside a 1 m scale bar. Run: python render_models_sheet.py (needs bpy)."""
import bpy, os, math, time, mathutils
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "models")
CHOSEN = ["desk_lamp_arm_01", "stationery_supplies", "book_encyclopedia_set_01", "binder_notebook", "potted_plant_02",
          "ceramic_vase_01", "painted_wooden_chair_01", "tea_set_01", "planter_pot_clay"]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
x = -1.0
for mid in CHOSEN:
    d = os.path.join(CACHE, mid)
    with bpy.data.libraries.load(os.path.join(d, f"{mid}_1k.blend")) as (src, dst):
        dst.objects = src.objects
    objs = [o for o in dst.objects if o is not None and o.type == "MESH" and not o.hide_render and o.display_type not in ("BOUNDS", "WIRE") and "stash" not in o.name and not o.hide_viewport]
    assert objs, mid
    for o in dst.objects:
        if o is not None and o.type in ("MESH", "ARMATURE") and "stash" not in o.name and o.display_type not in ("BOUNDS", "WIRE"): sc.collection.objects.link(o)
    for im in bpy.data.images:
        if im.filepath.startswith("//"): im.filepath = os.path.join(d, im.filepath[2:])
    pts = [o.matrix_world @ mathutils.Vector(c) for o in objs for c in o.bound_box]
    lo = mathutils.Vector([min(p[i] for p in pts) for i in range(3)]); hi = mathutils.Vector([max(p[i] for p in pts) for i in range(3)])
    w = hi.x - lo.x
    for o in dst.objects:
        if o is not None and o.parent is None: o.location += mathutils.Vector((x - lo.x, -(lo.y + hi.y) / 2, -lo.z))
    x += w + 0.15
    print(mid, "w", round(w, 3))
span = x
bpy.ops.mesh.primitive_plane_add(size=1, location=(span / 2 - 1, 0, 0)); fl = bpy.context.object; fl.scale = (span + 4, 3, 1)
m = bpy.data.materials.new("g"); m.diffuse_color = (.4, .4, .4, 1); m.use_nodes = True; m.node_tree.nodes["Principled BSDF"].inputs[0].default_value = (.4, .4, .4, 1); fl.data.materials.append(m)
bpy.ops.mesh.primitive_cube_add(size=1, location=(-0.5, -0.45, 0.01)); b = bpy.context.object; b.scale = (1, 0.04, 0.02)
mb = bpy.data.materials.new("r"); mb.use_nodes = True; mb.node_tree.nodes["Principled BSDF"].inputs[0].default_value = (.8, .05, .05, 1); b.data.materials.append(mb)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(30))); bpy.context.object.data.energy = 4
w = bpy.data.worlds.new("w"); w.use_nodes = True; w.node_tree.nodes["Background"].inputs[1].default_value = 1.0; sc.world = w
bpy.ops.object.camera_add(location=(span / 2 - 1, -8 * math.sin(math.radians(75)), 0.55 + 8 * math.cos(math.radians(75))), rotation=(math.radians(75), 0, 0)); cam = bpy.context.object; cam.data.type = "ORTHO"; cam.data.ortho_scale = span + 0.8; sc.camera = cam
sc.render.engine = "CYCLES"; sc.cycles.samples = 24; sc.cycles.use_denoising = True; sc.cycles.device = "CPU"
sc.render.resolution_x, sc.render.resolution_y = 1800, 520
sc.render.filepath = os.path.join(HERE, "previews", "models_sheet.png")
t = time.time(); bpy.ops.render.render(write_still=True); dt = time.time() - t; print("render s", round(dt, 1)); assert dt < 90
