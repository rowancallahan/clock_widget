"""Swatch sheet of all node groups at two zoom levels -> scene/previews/texlab_nodes.png   (python scene/texlab/nodes_demo.py)"""
import os, sys
import bpy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nodes
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "out", "nodes"); os.makedirs(OUT, exist_ok=True)
BASE = {"TL_MicroScratches": ((0.8, 0.58, 0.24), 1.0, 0.25, dict(Scale=600.0)), "TL_DustCrevice": ((0.12, 0.05, 0.03), 0.0, 0.25, {}),
        "TL_Fingerprint": ((0.8, 0.58, 0.24), 1.0, 0.3, dict(Sparsity=0.0, Scale=40.0)), "TL_WoodPores": ((0.30, 0.15, 0.07), 0.0, 0.35, {}),
        "TL_LeatherGrain": ((0.10, 0.04, 0.02), 0.0, 0.4, {}), "TL_PlasterTrowel": ((0.6, 0.58, 0.54), 0.0, 0.8, {}),
        "TL_PaperFibre": ((0.8, 0.78, 0.7), 0.0, 0.7, {}), "TL_StonePitting": ((0.45, 0.43, 0.4), 0.0, 0.6, {})}


def render(name, zoom, path):
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 24; sc.cycles.use_denoising = False
    sc.render.resolution_x = sc.render.resolution_y = 320; sc.view_settings.view_transform = "Standard"
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True; sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.3
    bpy.ops.mesh.primitive_plane_add(size=1.0 / zoom); ob = bpy.context.object
    col, met, rough, params = BASE[name]
    mat = bpy.data.materials.new("m"); mat.use_nodes = True; nt = mat.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Metallic"].default_value = met; b.inputs["Roughness"].default_value = rough
    tc = nt.nodes.new("ShaderNodeNewGeometry"); g = nodes.instance(nt, name, tc.outputs["Position"], **params)
    nodes.hook(nt, b, g, rough=1.0, bump=1.0)
    if name == "TL_MicroScratches":
        nt.links.new(g.outputs["Anisotropy"], b.inputs["Anisotropic"]); nt.links.new(g.outputs["Tangent"], b.inputs["Tangent"])
    if "Color" in g.outputs:
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1.0
        mx.inputs[6].default_value = (*col, 1); nt.links.new(g.outputs["Color"], mx.inputs[7]); nt.links.new(mx.outputs[2], b.inputs["Base Color"])
    ob.data.materials.append(mat)
    bpy.ops.object.light_add(type="AREA", location=(0.3 / zoom, -0.4 / zoom, 0.5 / zoom)); l = bpy.context.object; l.data.energy = 2.5 / zoom ** 2; l.data.size = 0.2 / zoom
    l.rotation_euler = (0.9, 0.3, 0.2)
    bpy.ops.object.camera_add(location=(0, 0, 1.0 / zoom * 1.1)); sc.camera = bpy.context.object; bpy.context.object.data.lens = 50; bpy.context.object.data.sensor_width = 36
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)


imgs = []
for name in nodes.BUILDERS:
    row = []
    for zoom in ((8.0, 25.0) if name == 'TL_Fingerprint' else (1.0, 6.0)):
        p = os.path.join(OUT, f"{name}_{zoom:g}.png"); render(name, zoom, p); row.append(Image.open(p).convert("RGB"))
    imgs.append(row)
sheet = Image.new("RGB", (4 * 320, 4 * 320))
for i, (a, b) in enumerate(imgs):
    x, y = (i % 2) * 640, (i // 2) * 320 if False else (i // 2) * 320
    sheet.paste(a, (x, y)); sheet.paste(b, (x + 320, y))
sheet = sheet.crop((0, 0, 1280, 1280))
sheet.save(os.path.join(HERE, "..", "previews", "texlab_nodes.png")); print("done")
