"""--aov-loops: two cheap extra renders for web/loops.js, written next to the beauty.

    <out>_sun.png, 8-bit grey, half size, linear: sun visibility x cos(incidence) on white diffuse (per lighting key).

    <out>_loops.png, 8-bit RGB, linear ("Raw" view, per layout):
      R = sway weight 0..1: stiffness(material) * (height above terrain / href)^1.5
      G = class / 8 (CLASSES below; 0 = static or interior; 5 = sill, dapple receiver; 7/8 = sky)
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
from mathutils import Vector

# (name regex, stiffness k, class, href m): first match wins. Interior plants are explicitly static.
CLASSES = [
    (r"^potted_plant", 0.0, 0, 1.0),
    (r"^(Grass|Seed|grass_medium|weed_plant)", 1.0, 1, 0.8),
    (r"^(Fchicory|Fumbel|FlowerStem|Poppy|SpentFlower)", 0.8, 2, 0.6),
    (r"^Geranium", 0.5, 2, 0.6),
    (r"^Vine(Leaf|Grape|RoseLeaf|RoseFlower|Hedge)", 0.6, 3, 1.8),
    (r"(_leaves|_twig|_branches|^CedarFoliage)", 0.35, 4, 12.0),
    (r"^(Cirrus|Cloud|CuDraft)", 0.0, 6, 1.0),
    (r"^(LoopSill|SillStone)", 0.0, 5, 1.0),   # dapple receivers: inner sill board, outer stone sill (meadow)
]
# Exterior materials that are meant to stay still (base names, ".001" suffix dropped). Any other exterior material
# that matches no CLASSES regex fails the bake: add it to CLASSES (it moves) or here (it does not).
STATIC = {
    "Terrain", "GroundNE", "Alps_Range", "Alps_Hills0", "Alps_Hills1", "Alps_Hills2", "SunDisc",
    "Plaster", "PlinthStone", "WallBelow",                                   # the house's outer wall
    "MeadowGround", "MeadowGravel", "MeadowTrack", "DriedLeaf", "Terracotta", "Rust", "WeatheredWood",   # meadow: ground, litter, pot, fence
    "Vine", "VineGround", "VineTrunk", "VineWire", "VineWood",                # vineyard: ground, stocks, posts, wires
    "CedarTrunk", "jacaranda_tree_trunk", "pine_tree_01_bark", "pine_tree_01_trunk_a", "pine_tree_01_trunk_b", "tree_small_02_trunk",
}
SKY = (0.0, 7 / 8, 1.0)
UMAX, VH, NH = 768.0, 512.0, 1024   # terrain height grid: u 0..UMAX, v -VH..VH, NH^2 texels (0.75-1 m)


def exterior_materials(B):
    """Materials on everything rendered outside the room box (instances included), by base name (".001" suffix dropped)."""
    dg = bpy.context.evaluated_depsgraph_get()
    inv = bpy.data.objects["Room"].matrix_world.inverted()
    hx, hy, m_ = B.RX / 2 + 0.05, B.RY / 2 + 0.05, 0.05
    out = set()
    for inst in dg.object_instances:
        o = inst.object
        if o.type not in ("MESH", "CURVES") or (not inst.is_instance and o.original.hide_render):
            continue
        c = np.array([tuple(inv @ inst.matrix_world @ Vector(v)) for v in o.bound_box])   # room-local bbox corners
        lo, hi, mid = c.min(0), c.max(0), c.mean(0)
        inside = -hx < mid[0] < hx and -hy < mid[1] < hy and -m_ < mid[2] < B.H + m_
        far = max(-hx - lo[0], hi[0] - hx, -hy - lo[1], hi[1] - hy, -lo[2], hi[2] - B.H) > 1.0   # terrain, vine rows: origin in the room
        if inside and not far:
            continue
        for ms in o.material_slots:
            if ms.material:
                out.add(re.sub(r"\.\d+$", "", ms.material.original.name))
    return out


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


def swap(mat, leaf):
    """Replace every surface shader leaf of mat with leaf(nt) (an output socket); keep Mix/Transparent and alpha."""
    nt = mat.node_tree
    out = nt.get_output_node("CYCLES")
    if out is None:
        return 0
    N, L = nt.nodes.new, nt.links.new
    em = leaf(nt)
    for lk in list(out.inputs["Volume"].links):
        nt.links.remove(lk)
    n_ = [0]

    def visit(sock):   # sock: an input socket fed by a shader
        if not sock.links:
            return
        src = sock.links[0].from_node
        if src.type == "MIX_SHADER":
            visit(src.inputs[1]); visit(src.inputs[2])
        elif src.type == "ADD_SHADER":   # leaf + leaf would double: make it a 50/50 mix
            mx = N("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.5
            for i in (0, 1):
                if src.inputs[i].links: L(src.inputs[i].links[0].from_socket, mx.inputs[i + 1])
            L(mx.outputs[0], sock); visit(mx.inputs[1]); visit(mx.inputs[2])
        elif src.type == "BSDF_TRANSPARENT":
            pass
        elif src.type == "BSDF_PRINCIPLED" and (src.inputs["Alpha"].links or src.inputs["Alpha"].default_value < 1):
            mx = N("ShaderNodeMixShader"); mx.inputs[0].default_value = src.inputs["Alpha"].default_value
            if src.inputs["Alpha"].links: L(src.inputs["Alpha"].links[0].from_socket, mx.inputs[0])
            L(N("ShaderNodeBsdfTransparent").outputs[0], mx.inputs[1]); L(em, mx.inputs[2]); L(mx.outputs[0], sock)
            n_[0] += 1
        else:
            L(em, sock); n_[0] += 1
    visit(out.inputs["Surface"])
    return n_[0]


def _render(sc, path, mode):
    sc.render.image_settings.color_mode = mode
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def render(B, out_png):
    """Two passes after the beauty: <out>_sun.png (per lighting key) then <out>_loops.png (per layout)."""
    sc = bpy.context.scene
    fl = bpy.data.objects["Floor"].dimensions   # the build module's layout constants must be this .blend's (LAYOUT env)
    assert abs(fl.x - B.RX) < 0.02 and abs(fl.y - B.RY) < 0.02, f"room {fl.x:.2f} x {fl.y:.2f} != layout {B.RX} x {B.RY}: set LAYOUT"
    unmatched = sorted(m for m in exterior_materials(B) if m not in STATIC and not any(re.search(rx, m) for rx, *_ in CLASSES))
    assert not unmatched, f"exterior materials in no CLASSES row and not in STATIC: {unmatched}"
    mats = [m for m in bpy.data.materials if m.users and m.node_tree]
    sill = bpy.data.objects["Win_Sill"]   # shares the frame material: give it its own class
    sill.data.materials[0] = sill.data.materials[0].copy(); sill.data.materials[0].name = "LoopSill"
    mats.append(sill.data.materials[0])
    for o in bpy.data.objects:   # see through glass: masks and sun describe what is behind it
        if o.type == "MESH" and any(ms and "glass" in ms.name.lower() for ms in o.data.materials):
            o.visible_camera = False; o.visible_shadow = False
    w = bpy.data.worlds.new("LoopSky"); w.use_nodes = True
    sc.world = w
    sc.view_settings.view_transform = "Raw"; sc.view_settings.look = "None"; sc.view_settings.exposure = 0.0
    sc.render.use_compositing = False
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_depth = "8"
    cy = sc.cycles
    cy.use_denoising, cy.use_adaptive_sampling, cy.max_bounces, cy.transparent_max_bounces = False, False, 0, 32

    # sun pass: white diffuse everywhere, sun lamp only at strength pi -> value = visibility * cos(incidence).
    # Equivalent to the sun light group's direct diffuse divided by albedo and sun colour; alpha-cut leaves cast true shadows.
    suns = [o for o in bpy.data.objects if o.type == "LIGHT" and o.data.type == "SUN"]
    assert len(suns) == 1, f"expected one sun lamp, got {len(suns)}"
    for o in bpy.data.objects:
        if o.type == "LIGHT" and o not in suns:
            o.hide_render = True
    suns[0].data.energy = math.pi if suns[0].data.energy > 0 else 0.0   # night/below horizon stays black
    suns[0].data.color = (1, 1, 1)
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0, 0, 0, 1)
    def white(nt):
        d = nt.nodes.new("ShaderNodeBsdfDiffuse"); d.inputs["Color"].default_value = (1, 1, 1, 1)
        return d.outputs[0]
    n = sum(swap(m, white) for m in mats)
    assert n > 0
    cy.samples = 32
    sc.render.resolution_percentage = 50   # soft mask, sampled by uv: half size is plenty and 4x cheaper
    sun_png = out_png[:-len("_loops.png")] + "_sun.png"
    assert out_png.endswith("_loops.png")
    _render(sc, sun_png, "BW")
    sc.render.resolution_percentage = 100
    print(f"aov-loops -> {sun_png}")

    # mask pass (sun-independent)
    g = mask_group(B)
    def mask(nt):
        em = nt.nodes.new("ShaderNodeGroup"); em.node_tree = g
        return em.outputs[0]
    for m in mats:
        k, c, h = classify(m.name)
        swap(m, mask)
        grp = [x for x in m.node_tree.nodes if x.type == "GROUP" and x.node_tree == g]
        for x in grp:
            x.inputs["k"].default_value, x.inputs["cls"].default_value, x.inputs["href"].default_value = k, c, h
    swaying = [m.name for m in mats if classify(m.name)[0] > 0]
    assert swaying, "nothing sways"
    print(f"aov-loops: {len(mats)} materials; swaying: {len(swaying)}")
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (*SKY, 1)
    cy.samples = 16
    _render(sc, out_png, "RGB")
    cd = sc.camera.data
    hfov = math.degrees(2 * math.atan(cd.sensor_width / 2 / cd.lens))
    assert cd.sensor_fit in ("AUTO", "HORIZONTAL") and sc.render.resolution_x >= sc.render.resolution_y
    json.dump({"hfov": hfov, "w": sc.render.resolution_x, "h": sc.render.resolution_y}, open(out_png[:-4] + ".json", "w"))
    print(f"aov-loops -> {out_png} (hfov {hfov:.1f})")
