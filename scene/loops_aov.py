"""--aov-loops: one extra cheap render of the masks web/loops.js needs, written next to the beauty.

    <out>_loops.png, 16-bit RGB, linear ("Raw" view):
      R = sway weight 0..1: stiffness(material) * (height above terrain / href)^1.5
      G = class / 8 (CLASSES below; 0 = static or interior; 5 = window sill board, dapple receiver; 7/8 = sky)
      B = log2(1 + camera distance m) / 11 (1 = sky)

Every material's surface shaders are swapped for one emission node group; Mix and Transparent
nodes stay, so alpha-cut leaf cards keep their silhouettes. Destructive: run after the beauty render.
Height above ground comes from terrain_h baked into a float image, so instanced grass, vines and
trees all work without per-object data.
<out>_loops.json: camera hfov (deg) and size, so web/loops.js can put depth back on the ground plane.
"""
import json, math, re

import bpy
import numpy as np

# (name regex, stiffness k, class, href m): first match wins. Interior plants are explicitly static.
CLASSES = [
    (r"^potted_plant", 0.0, 0, 1.0),
    (r"^(Grass|Seed|grass_medium|weed_plant)", 1.0, 1, 0.8),
    (r"^(Fchicory|Fumbel|FlowerStem|Poppy|SpentFlower)", 0.8, 2, 0.6),
    (r"^Geranium", 0.5, 2, 0.6),
    (r"^Vine(Leaf|Grape|RoseLeaf|RoseFlower|Hedge)", 0.6, 3, 1.8),
    (r"(_leaves|_twig|_branches|^CedarFoliage)", 0.35, 4, 12.0),
    (r"^Cirrus|^Cloud", 0.0, 6, 1.0),
    (r"^(LoopSill|SillStone)", 0.0, 5, 1.0),   # dapple receivers: inner sill board, outer stone sill (meadow)
]
SKY = (0.0, 7 / 8, 1.0)
UMAX, VH, NH = 768.0, 512.0, 1024   # terrain height grid: u 0..UMAX, v -VH..VH, NH^2 texels (0.75-1 m)


def classify(name):
    for rx, k, c, h in CLASSES:
        if re.search(rx, name):
            return k, c, h
    return 0.0, 0, 1.0


def height_image(B):
    u = np.linspace(0, UMAX, NH); v = np.linspace(-VH, VH, NH)
    Z = B.terrain_h(*np.meshgrid(u, v, indexing="xy")).astype(np.float32)   # rows = v, cols = u
    assert Z.shape == (NH, NH) and np.isfinite(Z).all()
    im = bpy.data.images.new("LoopTerrainH", NH, NH, alpha=False, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.repeat(Z[..., None], 4, -1).ravel())
    im.pack()
    return im


def mask_group(B):
    g = bpy.data.node_groups.new("LoopMask", "ShaderNodeTree")
    for nm in ("k", "cls", "href"):
        g.interface.new_socket(nm, in_out="INPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    N, L = g.nodes.new, g.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")

    def m(op, a, b=None, clamp=False):
        n = N("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for i, x in enumerate((a, b)):
            if x is None: continue
            L(x, n.inputs[i]) if not isinstance(x, (int, float)) else setattr(n.inputs[i], "default_value", x)
        return n.outputs[0]
    P = N("ShaderNodeSeparateXYZ"); L(N("ShaderNodeNewGeometry").outputs["Position"], P.inputs[0])
    r = math.radians(B.ROOM_ROT); c, s = math.cos(r), math.sin(r)
    lx = m("ADD", m("MULTIPLY", P.outputs[0], c), m("MULTIPLY", P.outputs[1], s))     # world -> room local
    ly = m("SUBTRACT", m("MULTIPLY", P.outputs[1], c), m("MULTIPLY", P.outputs[0], s))
    u = m("SUBTRACT", -B.RX / 2 - B.WALL_T, lx)
    uv = N("ShaderNodeCombineXYZ")
    L(m("DIVIDE", u, UMAX), uv.inputs[0]); L(m("DIVIDE", m("ADD", ly, VH), 2 * VH), uv.inputs[1])
    tx = N("ShaderNodeTexImage"); tx.image = height_image(B); tx.extension = "EXTEND"; tx.interpolation = "Linear"
    L(uv.outputs[0], tx.inputs[0])
    hag = m("DIVIDE", m("SUBTRACT", P.outputs[2], tx.outputs["Color"]), gi.outputs["href"])
    sway = m("MULTIPLY", m("POWER", m("MAXIMUM", m("MINIMUM", hag, 1.0), 0.0), 1.5), gi.outputs["k"])
    cam = N("ShaderNodeCameraData")
    depth = m("DIVIDE", m("LOGARITHM", m("ADD", cam.outputs["View Distance"], 1.0), 2.0), 11.0, clamp=True)
    cc = N("ShaderNodeCombineColor")
    L(sway, cc.inputs[0]); L(m("DIVIDE", gi.outputs["cls"], 8.0), cc.inputs[1]); L(depth, cc.inputs[2])
    em = N("ShaderNodeEmission"); L(cc.outputs[0], em.inputs["Color"])
    L(em.outputs[0], go.inputs["Shader"])
    return g


def swap(mat, g):
    nt = mat.node_tree
    out = nt.get_output_node("CYCLES")
    if out is None:
        return 0
    N, L = nt.nodes.new, nt.links.new
    k, c, h = classify(mat.name)
    em = N("ShaderNodeGroup"); em.node_tree = g
    em.inputs["k"].default_value, em.inputs["cls"].default_value, em.inputs["href"].default_value = k, c, h
    for lk in list(out.inputs["Volume"].links):
        nt.links.remove(lk)
    n_ = [0]

    def visit(sock):   # sock: an input socket fed by a shader
        if not sock.links:
            return
        src = sock.links[0].from_node
        if src.type == "MIX_SHADER":
            visit(src.inputs[1]); visit(src.inputs[2])
        elif src.type == "ADD_SHADER":   # mask + mask would double: make it a 50/50 mix
            mx = N("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.5
            for i in (0, 1):
                if src.inputs[i].links: L(src.inputs[i].links[0].from_socket, mx.inputs[i + 1])
            L(mx.outputs[0], sock); visit(mx.inputs[1]); visit(mx.inputs[2])
        elif src.type == "BSDF_TRANSPARENT":
            pass
        elif src.type == "BSDF_PRINCIPLED" and (src.inputs["Alpha"].links or src.inputs["Alpha"].default_value < 1):
            mx = N("ShaderNodeMixShader"); mx.inputs[0].default_value = src.inputs["Alpha"].default_value
            if src.inputs["Alpha"].links: L(src.inputs["Alpha"].links[0].from_socket, mx.inputs[0])
            L(N("ShaderNodeBsdfTransparent").outputs[0], mx.inputs[1]); L(em.outputs[0], mx.inputs[2]); L(mx.outputs[0], sock)
            n_[0] += 1
        else:
            L(em.outputs[0], sock); n_[0] += 1
    visit(out.inputs["Surface"])
    return n_[0]


def render(B, out_png):
    sc = bpy.context.scene
    g = mask_group(B)
    sill = bpy.data.objects["Win_Sill"]   # shares the frame material: give it its own class
    sill.data.materials[0] = sill.data.materials[0].copy(); sill.data.materials[0].name = "LoopSill"
    mats = [m for m in bpy.data.materials if m.users and m.node_tree]
    n = sum(swap(m, g) for m in mats)
    swaying = [m.name for m in mats if classify(m.name)[0] > 0]
    assert n > 0 and swaying, "no materials swapped / nothing sways"
    print(f"aov-loops: {n} shader leaves in {len(mats)} materials; swaying: {len(swaying)}")
    for o in bpy.data.objects:   # see through glass: masks must describe what is behind it
        if o.type == "MESH" and any(ms and "glass" in ms.name.lower() for ms in o.data.materials):
            o.visible_camera = False
    w = bpy.data.worlds.new("LoopSky"); w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (*SKY, 1)
    sc.world = w
    sc.view_settings.view_transform = "Raw"; sc.view_settings.look = "None"; sc.view_settings.exposure = 0.0
    sc.render.use_compositing = False
    cy = sc.cycles
    cy.samples, cy.use_denoising, cy.use_adaptive_sampling = 16, False, False
    cy.max_bounces, cy.transparent_max_bounces = 0, 32
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_depth = "8"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    cd = sc.camera.data
    hfov = math.degrees(2 * math.atan(cd.sensor_width / 2 / cd.lens))
    assert cd.sensor_fit in ("AUTO", "HORIZONTAL") and sc.render.resolution_x >= sc.render.resolution_y
    json.dump({"hfov": hfov, "w": sc.render.resolution_x, "h": sc.render.resolution_y}, open(out_png[:-4] + ".json", "w"))
    print(f"aov-loops -> {out_png} (hfov {hfov:.1f})")
