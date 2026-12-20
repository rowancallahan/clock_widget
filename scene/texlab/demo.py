"""Before/after demo: brass plate, glass, varnished board under grazing light (Cycles CPU, needs bpy).
    python scene/texlab/demo.py   -> scene/previews/texlab_{brass,glass,board}.png (left = plain material, right = texlab maps)
Maps are generated here at demo scale (2048^2 over 12 cm) with fixed seeds, then wired the way grime v2 should wire them (see README)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from PIL import Image
import common, scratches, fingerprints, stains, crazing, dust, bake, touch

PREV = os.path.join(common.HERE, "..", "previews")
RES, SIZE = 2048, 0.12


def maps_brass(seed=3):
    ms = common.MapSet(RES, RES, (SIZE, SIZE))
    scratches.scratch_field(ms, seed, wrap=False, density_per_cm2=9, width_um=(5, 40), dominant=0.0, spread=0.3, rough_gain=0.5)
    scratches.swirl_field(ms, seed, wrap=False, centers_per_cm2=0.6, radius_mm=(5, 20), arcs_per_center=100)
    m = bake.box_mesh((SIZE, SIZE, 0.004)); ms2 = common.MapSet(RES, RES, (m.uv_m, m.uv_m))
    # touch heat on the plate's own planar UV (top face): hand centred right of middle
    yy, xx = np.mgrid[0:RES, 0:RES]; d = np.hypot((xx - 0.68 * RES) / RES, (yy - 0.5 * RES) / RES) * SIZE
    core, halo = np.exp(-(d / 0.016) ** 2), np.exp(-(d / 0.04) ** 2)
    polish = 1 - np.exp(-3 * core); grime = np.clip(halo - 0.35 * core, 0, 1) * (1 - polish ** 2)
    rp, rg, sp, sg, cp, cg, kp, kg = touch.PRESETS["brass"]
    ms.add(rough=rp * polish + rg * grime, spec=sp * polish + sg * grime, color=polish[..., None] * np.array(cp, np.float32) + grime[..., None] * np.array(cg, np.float32), coat=kg * grime)
    fingerprints.fingerprint_field(ms, seed, wrap=False, count=3, mode="brass", weight=halo.astype(np.float32) + 1e-3, min_gap_mm=14)
    return ms


def maps_glass(seed=4):
    ms = common.MapSet(RES, RES, (SIZE, SIZE))
    scratches.scratch_field(ms, seed, wrap=False, density_per_cm2=3, width_um=(5, 25), spread=1.6, rough_gain=0.5, color=(0.03,) * 3, aniso_gain=1.0)
    fingerprints.fingerprint_field(ms, seed, wrap=False, count=4, mode="glass", min_gap_mm=22, opacity=(0.5, 1.0))
    stains.water_ring(ms, seed, (45, 62), 28.0, tone="white", strength=1.0)
    m = bake.box_mesh((SIZE, SIZE, 0.006)); u, v = m.uv_m, m.uv_m
    yy, xx = np.mgrid[0:RES, 0:RES]; ms.m["dust"] += 0.0
    r = common.rng(seed, "d"); dd = np.clip(0.18 + 0.1 * common.fbm((RES, RES), r, 6, 4, wrap=False), 0, 1).astype(np.float32)
    dd *= common.smoothstep(0, 0.012, np.minimum.reduce([xx, yy, RES - xx, RES - yy]) * SIZE / RES)      # brushed away at the edges
    ms.add(dust=dd, rough=0.55 * dd, spec=-0.5 * dd, color=0.05 * dd[..., None] * np.array([1, .95, .85], np.float32))
    return ms


def maps_board(seed=5):
    ms = common.MapSet(RES, RES, (SIZE, SIZE))
    r = common.rng(seed, "age"); age = np.clip(0.5 + 0.5 * np.tanh(1.5 * common.fbm((RES, RES), r, 3, 3, wrap=False)), 0, 1)
    crazing.craquelure(ms, seed, "varnish", wrap=False, mask=age, cell_mm=3.5)
    scratches.scratch_field(ms, seed, wrap=False, density_per_cm2=4, width_um=(8, 50), spread=1.3, rough_gain=0.4, color=(0.06,) * 3, aniso_gain=2.0)
    stains.water_ring(ms, seed, (70, 48), 31.0, tone="white", strength=1.0)
    return ms


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 96; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 900, 600
    sc.view_settings.view_transform = "Standard"
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.02, 0.022, 0.026, 1); bg.inputs[1].default_value = 1.0
    return sc


def img(nt, path, name, nc=True):
    n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(os.path.abspath(path)); n.image.colorspace_settings.name = "Non-Color" if nc else "sRGB"
    n.extension = "EXTEND"; n.interpolation = "Cubic"
    return n.outputs[0]


def wire(mat, base, folder, name, kind, with_maps):
    """Wiring recipe (identical to README): rough = clamp(base + dR), spec = clamp(.5 + dS), colour += dC, normal map, coat from mask, aniso from vector."""
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    N = nt.nodes.new; L = nt.links.new
    out = N("ShaderNodeOutputMaterial"); b = N("ShaderNodeBsdfPrincipled"); L(b.outputs[0], out.inputs[0])
    for k, v in base.items():
        b.inputs[k].default_value = v
    if not with_maps:
        return
    P = lambda k: os.path.join(folder, f"{name}_{k}.png")
    # roughness
    dr = img(nt, P("rough"), "r"); m1 = N("ShaderNodeMath"); m1.operation = "SUBTRACT"; m1.inputs[1].default_value = 0.5; L(dr, m1.inputs[0])
    m2 = N("ShaderNodeMath"); m2.operation = "MULTIPLY"; m2.inputs[1].default_value = 2 * common.RANGE["rough"]; L(m1.outputs[0], m2.inputs[0])
    m3 = N("ShaderNodeMath"); m3.operation = "ADD"; m3.use_clamp = True; m3.inputs[1].default_value = base["Roughness"]; L(m2.outputs[0], m3.inputs[0])
    L(m3.outputs[0], b.inputs["Roughness"])
    # specular
    ds = img(nt, P("spec"), "s"); s1 = N("ShaderNodeMath"); s1.operation = "SUBTRACT"; s1.inputs[1].default_value = 0.5; L(ds, s1.inputs[0])
    s2 = N("ShaderNodeMath"); s2.operation = "MULTIPLY"; s2.inputs[1].default_value = 2 * common.RANGE["spec"]; L(s1.outputs[0], s2.inputs[0])
    s3 = N("ShaderNodeMath"); s3.operation = "ADD"; s3.use_clamp = True; s3.inputs[1].default_value = 0.5; L(s2.outputs[0], s3.inputs[0])
    L(s3.outputs[0], b.inputs["Specular IOR Level"])
    # colour
    dc = img(nt, P("color"), "c"); c1 = N("ShaderNodeVectorMath"); c1.operation = "SUBTRACT"; c1.inputs[1].default_value = (0.5,) * 3; L(dc, c1.inputs[0])
    c2 = N("ShaderNodeVectorMath"); c2.operation = "SCALE"; c2.inputs["Scale"].default_value = 2 * common.RANGE["color"]; L(c1.outputs[0], c2.inputs[0])
    c3 = N("ShaderNodeVectorMath"); c3.operation = "ADD"; c3.inputs[1].default_value = tuple(base["Base Color"][:3]); L(c2.outputs[0], c3.inputs[0])
    c4 = N("ShaderNodeVectorMath"); c4.operation = "MAXIMUM"; c4.inputs[1].default_value = (0, 0, 0); L(c3.outputs[0], c4.inputs[0])
    L(c4.outputs[0], b.inputs["Base Color"])
    # normal
    nm = N("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 1.0; L(img(nt, P("normal"), "n"), nm.inputs["Color"]); L(nm.outputs[0], b.inputs["Normal"])
    # coat (oil / lacquer film)
    if kind != "glass":
        L(img(nt, P("coat"), "k"), b.inputs["Coat Weight"]); b.inputs["Coat Roughness"].default_value = 0.03
    else:
        cm = N("ShaderNodeMath"); cm.operation = "MULTIPLY"; cm.inputs[1].default_value = 0.6; L(img(nt, P("coat"), "k"), cm.inputs[0]); L(cm.outputs[0], b.inputs["Coat Weight"]); b.inputs["Coat Roughness"].default_value = 0.0
    # anisotropy: B = strength; rotation from doubled-angle vector R,G
    if kind == "brass":
        ai = img(nt, P("aniso"), "a"); sp = N("ShaderNodeSeparateColor"); L(ai, sp.inputs[0])
        L(sp.outputs["Blue"], b.inputs["Anisotropic"]); L(img(nt, P("aniso_rot"), "ar"), b.inputs["Anisotropic Rotation"])
        tg = N("ShaderNodeTangent"); tg.direction_type = "UV_MAP"; tg.uv_map = "UVMap"; L(tg.outputs[0], b.inputs["Tangent"])


def scene(kind, with_maps, folder, name):
    sc = reset()
    ob_kind = {"brass": ("Brass", dict(Metallic=1.0, Roughness=0.30, **{"Base Color": (0.80, 0.58, 0.24, 1)})),
               "glass": ("Glass", dict(Metallic=0.0, Roughness=0.0, **{"Base Color": (1, 1, 1, 1)}, **{"Transmission Weight": 1.0, "IOR": 1.5})),
               "board": ("Board", dict(Metallic=0.0, Roughness=0.12, **{"Base Color": (0.12, 0.045, 0.02, 1)}))}[kind]
    th = {"brass": 0.004, "glass": 0.006, "board": 0.012}[kind]
    bpy.ops.mesh.primitive_cube_add(size=1); ob = bpy.context.object
    ob.scale = (SIZE, SIZE, th); ob.location = (0, 0, th / 2); bpy.ops.object.transform_apply(scale=True)
    me = ob.data
    uv = me.uv_layers.new(name="UVMap")                                   # planar top-face UV: x,y in 0..1 over the plate
    for pl in me.polygons:
        for li in pl.loop_indices:
            vv = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = ((vv.x / SIZE) + 0.5, (vv.y / SIZE) + 0.5)
    mat = bpy.data.materials.new(kind); me.materials.append(mat)
    wire(mat, ob_kind[1], folder, name, kind, with_maps)
    if kind == "glass":                                                  # backdrop lit card seen through the glass
        bpy.ops.mesh.primitive_plane_add(size=0.6, location=(0, 0, -0.02)); bg = bpy.context.object
        bm = bpy.data.materials.new("bg"); bm.use_nodes = True; bm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1); bg.data.materials.append(bm)
    else:
        bpy.ops.mesh.primitive_plane_add(size=0.6, location=(0, 0, 0)); fl = bpy.context.object
        bm = bpy.data.materials.new("bg"); bm.use_nodes = True; bm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.03, 0.03, 0.03, 1); fl.data.materials.append(bm)
    bpy.ops.object.light_add(type="AREA", location=(-0.35, -0.04, 0.045)); li = bpy.context.object      # grazing: ~7 deg above the plane
    li.data.energy = {"brass": 9, "glass": 4, "board": 9}[kind]; li.data.size = 0.25
    bpy.ops.object.camera_add(location=(0.05, -0.2, 0.17)); cam = bpy.context.object
    cam.data.lens = 85; cam.data.sensor_width = 36
    d = bpy.data.objects.new("t", None); bpy.context.scene.collection.objects.link(d); d.location = (0.0, 0.0, 0.0)
    c = cam.constraints.new("TRACK_TO"); c.target = d; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    sc.camera = cam
    li.constraints.new("TRACK_TO").target = d; li.constraints[0].track_axis = "TRACK_NEGATIVE_Z"; li.constraints[0].up_axis = "UP_Y"
    out = os.path.join(common.OUT, "demo", f"{kind}_{'after' if with_maps else 'before'}.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sc.render.filepath = out; bpy.ops.render.render(write_still=True)
    return out


def main():
    os.makedirs(PREV, exist_ok=True)
    only = sys.argv[1:]
    for kind, fn in tuple(x for x in (("brass", maps_brass), ("glass", maps_glass), ("board", maps_board)) if not only or x[0] in only):
        ms = fn(); folder = os.path.join(common.OUT, "demo", kind); ms.save(folder, kind, wrap=False)
        a, b = scene(kind, False, folder, kind), scene(kind, True, folder, kind)
        A, B = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
        sheet = Image.new("RGB", (A.width * 2 + 6, A.height), (255, 255, 255)); sheet.paste(A, (0, 0)); sheet.paste(B, (A.width + 6, 0))
        sheet.save(os.path.join(PREV, f"texlab_{kind}.png")); print(kind, "done")


if __name__ == "__main__":
    main()
