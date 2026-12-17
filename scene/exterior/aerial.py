"""Aerial perspective (valley haze layer) and exterior exposure: `--ext sky,vineyard,hills,settlements,meadow,aerial` (LAST).

Haze: Beer-Lambert T = exp(-tau). Summer valley layer: extinction sigma(z) = SIG_F * exp(-(z_asl - Z_FLOOR) / H), anchored on the
plain (Z_FLOOR 250 m asl, V = 12 km there), H = 400 m, so the valleys sit in a milky band, the camera ridge (500 m) is lightly
hazed and the air above ~1200 m is nearly clear (<10 % of the floor density). Optical depth is integrated exactly along the ray:
tau = sigma(z_cam) * d * (1 - exp(-x)) / x, x = (z_hit - z_cam) / H. Rays climbing to the Alps leave the layer; rays down into
the valleys stay in it. Room floor = Z_ASL0 (La Morra knoll, hills.py observer).
In-scatter: L = L_surface * T + L_horizon(azimuth) * (1 - T). L_horizon is the world's camera-ray colour just above the horizon,
baked from a 720 x 4 equirectangular render of the final world (whatever sky module built it), so the haze is exactly the
horizon sky behind it, including the sun's glow.

Exposure: exterior surfaces and the world, for camera rays and rays straight through the glass, x AERIAL_GAIN (2 = +1 stop over the
interior); the room's lighting (indirect rays) is untouched. AgX keeps the highlight rolloff (build.py already uses it).

Why a shader node group and not a compositor mix on Z:
  * the view is seen through the window glass (final); Z / depth / mist hold the glass (first hit), so a compositor has no
    exterior depth and would need a separate exterior render. Camera Data "View Distance" is evaluated at the exterior hit.
  * cost on GPU Cycles: one shared group (~40 scalar nodes + one 1-D image lookup) per exterior shader, no extra rays, passes or
    volume steps; the gain branch (Add(S, S)) is skipped by SVM for indirect rays (mix weight 0). Exterior materials get
    emission sampling NONE (the in-scatter must not turn the terrain into mesh lights).
REPLACES: every B.hazify mix in exterior materials (stripped), sky.py's "SkyHaze*" volumes and the --atmos "AtmosHaze" volume.
EDITS: "Alps_Range" (sky.py) vertex colours: snow above ~3300 m asl, warm-lit at low sun.
WRAPS: B.build_sky (removes the haze volumes, bakes the horizon, world gain, sun disc gain), B.build_atmos.
Not covered: cloud volumes get neither haze nor gain.
Self-test (renders the transmittance group, checks the horizon bake orientation): python scene/exterior/aerial.py
"""
import math, os

import bpy
import numpy as np
from mathutils import Vector

Z_ASL0 = 500.0                                       # room floor, m asl (hills.py observer)
Z_FLOOR = 250.0                                      # valley floor / plain, m asl
H = float(os.environ.get("AERIAL_H", 400.0))         # haze scale height, m
SIG_F = 3.912 / 12000.0                              # extinction at the valley floor (V = 12 km), 1/m
GAIN = float(os.environ.get("AERIAL_GAIN", 2.0))     # exterior exposure over the interior (2 = +1 stop)
HZ_W = 720                                           # horizon bake: 0.5 deg per texel
assert 1.0 <= GAIN <= 2.0, "gain is Mix(S, Add(S, S)), so 1..2"


def sigma(z_asl):
    return SIG_F * math.exp(-(z_asl - Z_FLOOR) / H)


def trans(d, dz=0.0, zc=0.0):
    """Python mirror of the shader: transmittance over distance d (m), height change dz (m), camera at scene z zc."""
    x = dz / H if abs(dz / H) > 1e-3 else 1e-3
    return math.exp(-sigma(zc + Z_ASL0) * d * (1 - math.exp(-x)) / x)


ZC = 1.4                                             # camera eye height in the room
MONVISO = (45000.0, 3841.0)                          # sky.py Alps_Range distance; summit m asl
_T = dict(lvl16=trans(1600, 0, ZC), lvl5=trans(5000, 0, ZC), lvl10=trans(10000, 0, ZC),
          val5=trans(5000, Z_FLOOR - Z_ASL0 - ZC, ZC), val10=trans(10000, Z_FLOOR - Z_ASL0 - ZC, ZC),
          monviso=trans(math.hypot(*MONVISO), MONVISO[1] - Z_ASL0 - ZC, ZC))
for k_, t_ in dict(lvl16=0.76, lvl5=0.42, lvl10=0.18, val5=0.30, val10=0.09).items():   # level rays at camera height / down to the plain
    assert abs(_T[k_] - t_) < 0.05, (k_, _T[k_], t_)
assert _T["monviso"] >= 0.35, _T["monviso"]
assert sigma(1200.0) < 0.1 * SIG_F                   # nearly clear above ~1200 m


def _math(nt, op, a=None, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        elif v is not None:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def _direct(nt, M):
    """1 for camera rays and rays straight through the glass (not translucent leaves, not bounces)."""
    lp = nt.nodes.new("ShaderNodeLightPath").outputs
    through = M("MULTIPLY", lp["Is Transmission Ray"], M("LESS_THAN", M("ADD", lp["Diffuse Depth"], lp["Glossy Depth"]), 0.5))
    return M("MAXIMUM", lp["Is Camera Ray"], through)


def t_group():
    """Group "AerialT": T (transmittance along the view ray) and Direct."""
    g = bpy.data.node_groups.get("AerialT")
    if g:
        return g
    g = bpy.data.node_groups.new("AerialT", "ShaderNodeTree")
    g.interface.new_socket("T", in_out="OUTPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("Direct", in_out="OUTPUT", socket_type="NodeSocketFloat")
    M = lambda *a, **k: _math(g, *a, **k)
    go = g.nodes.new("NodeGroupOutput")
    d = g.nodes.new("ShaderNodeCameraData").outputs["View Distance"]
    gm = g.nodes.new("ShaderNodeNewGeometry")
    inc, pos = g.nodes.new("ShaderNodeSeparateXYZ"), g.nodes.new("ShaderNodeSeparateXYZ")
    g.links.new(gm.outputs["Incoming"], inc.inputs[0]); g.links.new(gm.outputs["Position"], pos.inputs[0])
    dz = M("MULTIPLY", M("MULTIPLY", inc.outputs["Z"], d), -1.0)                       # camera = P + Incoming * d
    zc = M("SUBTRACT", pos.outputs["Z"], dz)
    sig_c = M("MULTIPLY", M("EXPONENT", M("DIVIDE", M("ADD", zc, Z_ASL0 - Z_FLOOR), -H)), SIG_F)
    x = M("DIVIDE", dz, H)
    x = M("ADD", x, M("MULTIPLY", M("LESS_THAN", M("ABSOLUTE", x), 1e-3), 1e-3))     # avoid 0/0 on level rays
    f = M("DIVIDE", M("SUBTRACT", 1.0, M("EXPONENT", M("MULTIPLY", x, -1.0))), x)
    g.links.new(M("EXPONENT", M("MULTIPLY", M("MULTIPLY", M("MULTIPLY", d, f), sig_c), -1.0)), go.inputs["T"])
    g.links.new(_direct(g, M), go.inputs["Direct"])
    return g


def a_group(horizon):
    """Group "Aerial": Surface -> hazed (and gained) surface for direct views; unchanged for indirect rays."""
    g = bpy.data.node_groups.new("Aerial", "ShaderNodeTree")
    g.interface.new_socket("Surface", in_out="INPUT", socket_type="NodeSocketShader")
    g.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    N, L, M = g.nodes.new, g.links.new, (lambda *a, **k: _math(g, *a, **k))
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    tg = N("ShaderNodeGroup"); tg.node_tree = t_group()
    # in-scatter: baked horizon colour at the view azimuth, u = atan2(x, y) / 2pi + 0.5 (view dir = -Incoming)
    inc = N("ShaderNodeSeparateXYZ"); L(N("ShaderNodeNewGeometry").outputs["Incoming"], inc.inputs[0])
    u = M("ADD", M("DIVIDE", M("ARCTAN2", M("MULTIPLY", inc.outputs["X"], -1.0), M("MULTIPLY", inc.outputs["Y"], -1.0)), 2 * math.pi), 0.5)
    uv = N("ShaderNodeCombineXYZ"); L(u, uv.inputs[0]); uv.inputs[1].default_value = 0.5
    im = N("ShaderNodeTexImage"); im.image = horizon; im.extension = "REPEAT"; L(uv.outputs[0], im.inputs["Vector"])
    em = N("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0; L(im.outputs["Color"], em.inputs["Color"])
    # haze: fac = 1 - (1 - T) * Direct; Mix(fac, inscatter, surface)
    fac = M("SUBTRACT", 1.0, M("MULTIPLY", M("SUBTRACT", 1.0, tg.outputs["T"]), tg.outputs["Direct"]))
    hz = N("ShaderNodeMixShader"); L(fac, hz.inputs[0]); L(em.outputs[0], hz.inputs[1]); L(gi.outputs["Surface"], hz.inputs[2])
    # exposure: Mix(Direct * (GAIN - 1), H, H + H)
    ad = N("ShaderNodeAddShader"); L(hz.outputs[0], ad.inputs[0]); L(hz.outputs[0], ad.inputs[1])
    gm = N("ShaderNodeMixShader"); L(M("MULTIPLY", tg.outputs["Direct"], GAIN - 1.0), gm.inputs[0])
    L(hz.outputs[0], gm.inputs[1]); L(ad.outputs[0], gm.inputs[2])
    L(gm.outputs[0], go.inputs["Shader"])
    return g


def bake_horizon(world, im, samples=32):
    """Camera-ray colour of `world` from 0 to 0.6 deg elevation, all azimuths (u = azimuth / 360 + 0.5), into image `im`."""
    sc = bpy.data.scenes.new("AerialHorizon"); sc.world = world
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = samples; sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = HZ_W, 4, 100
    sc.view_settings.view_transform = "Standard"; sc.view_settings.exposure = 0.0
    cd = bpy.data.cameras.new("AerialHorizon"); cd.type = "PANO"; cd.panorama_type = "EQUIRECTANGULAR"
    cd.latitude_min, cd.latitude_max, cd.longitude_min, cd.longitude_max = 0.0, math.radians(0.6), -math.pi, math.pi
    co = bpy.data.objects.new("AerialHorizon", cd); sc.collection.objects.link(co); sc.camera = co
    co.rotation_euler = (math.pi / 2, 0, 0)        # centre column looks north (+Y), columns run clockwise (east to the right)
    sc.render.filepath = os.path.join(bpy.app.tempdir, "aerial_horizon.exr"); sc.render.image_settings.file_format = "OPEN_EXR"
    with bpy.context.temp_override(scene=sc):
        bpy.ops.render.render(write_still=True, scene=sc.name)
    r = bpy.data.images.load(sc.render.filepath)
    assert tuple(r.size) == (HZ_W, 4), tuple(r.size)
    px = np.array(r.pixels[:], np.float32).reshape(4, HZ_W, 4).mean(0)
    assert np.isfinite(px).all() and px[:, :3].max() > 0, "horizon bake is black"
    im.pixels.foreach_set(np.tile(px, (2, 1)).flatten()); im.pack()
    bpy.data.images.remove(r); bpy.data.objects.remove(co); bpy.data.cameras.remove(cd); bpy.data.scenes.remove(sc)
    return px[:, :3]


def strip_hazify(m):
    """Remove B.hazify mixes (MixShader whose 2nd input is an Emission fed by a Sky Texture) feeding the output."""
    nt = m.node_tree; out = nt.get_output_node("CYCLES"); n = 0
    while True:
        mx = out.inputs["Surface"].links[0].from_node
        em = mx.inputs[2].links[0].from_node if mx.type == "MIX_SHADER" and mx.inputs[2].links else None
        if not (em and em.type == "EMISSION" and em.inputs["Color"].links and em.inputs["Color"].links[0].from_node.type == "TEX_SKY"):
            return n
        nt.links.new(mx.inputs[1].links[0].from_socket, out.inputs["Surface"]); nt.nodes.remove(mx); n += 1


def exterior_materials(B, room):
    """Materials on anything (objects and geometry-node / collection instances) reaching outside the window wall."""
    inv = np.array(room.matrix_world.inverted())
    x_out = -(B.RX / 2 + B.WALL_T) - 1.0   # objects within 1 m outside the wall (sill pots, thermometer, rods) get no visible haze: count them as interior
    ext, inn, cache = set(), set(), {}
    dg = bpy.context.evaluated_depsgraph_get()
    for ins in dg.object_instances:
        ob = ins.object
        if ob.type not in ("MESH", "CURVE") or ob.original.hide_render or ob.name.startswith("SkyHaze") or ob.name.startswith("Alps_"):   # alps.py owns its haze
            continue
        if ob.name not in cache:
            mats = {s.material.original for s in ob.material_slots if s.material} | {m.original for m in getattr(ob.data, "materials", []) if m}
            cache[ob.name] = (np.array([(*c, 1.0) for c in ob.bound_box]), mats)
        bb, mats = cache[ob.name]
        xs = (bb @ (inv @ np.array(ins.matrix_world)).T)[:, 0]
        if xs.min() < x_out:
            ext.update(mats)
        elif xs.max() > -B.RX / 2:   # reaches into the room
            inn.update(mats)
        # else: wall zone / within 1 m outside: no visible haze, no wrap
    both = {m.name for m in ext & inn} - {"Dots Stroke"}
    assert not both, f"materials shared by exterior and interior objects: {sorted(both)}"
    return [m for m in ext if m.use_nodes and m.node_tree.get_output_node("CYCLES") and m.node_tree.get_output_node("CYCLES").inputs["Surface"].links]


def alps_snow(el):
    """Snow on the Alps_Range skyline above ~3300 m asl, lit warm by a low sun. Returns the peak's world (horizontal distance, z)."""
    o = bpy.data.objects["Alps_Range"]
    me = o.data; nv = len(me.vertices)
    co = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    col = np.empty(nv * 4, np.float32); me.color_attributes["Col"].data.foreach_get("color", col); col = col.reshape(-1, 4)
    k = min(1.0, max(0.0, el / 25.0)); k = k * k * (3 - 2 * k)
    snow = np.array([1.0, 0.66 + 0.3 * k, 0.48 + 0.47 * k]) * 1.1   # warm alpenglow low, white high; emission backdrop
    sn = np.clip((co[:, 2] + Z_ASL0 - 3300.0) / 500.0, 0, 1)[:, None]   # the curtain base (-500 m) never gets snow
    col[:, :3] = col[:, :3] * (1 - sn) + snow[None] * sn
    me.color_attributes["Col"].data.foreach_set("color", col.flatten())
    w = o.matrix_world @ Vector(co[int(np.argmax(co[:, 2]))].tolist())
    return math.hypot(w.x, w.y), w.z


def apply(B, room, el, az):
    assert B.A["ext"].split(",")[-1] == "aerial", "aerial must be the last --ext module"
    horizon = bpy.data.images.new("AerialHorizon", HZ_W, 2, alpha=True, float_buffer=True)
    g = a_group(horizon)
    mats = exterior_materials(B, room)
    nh = 0
    for m in mats:
        nh += strip_hazify(m)
        nt = m.node_tree; sock = nt.get_output_node("CYCLES").inputs["Surface"]
        while True:   # below alpha cut-outs: a gained / hazed Transparent BSDF would compound over stacked cards
            n = sock.links[0].from_node
            tp = [i for i in (1, 2) if n.type == "MIX_SHADER" and n.inputs[i].links and n.inputs[i].links[0].from_node.type == "BSDF_TRANSPARENT"]
            if not tp:
                break
            sock = n.inputs[3 - tp[0]]
        m.cycles.emission_sampling = "NONE"   # the in-scatter emission is not a light: sampling it made every exterior triangle a mesh light (+6 GB)
        gn = nt.nodes.new("ShaderNodeGroup"); gn.node_tree = g; gn.name = "Aerial"
        nt.links.new(sock.links[0].from_socket, gn.inputs["Surface"]); nt.links.new(gn.outputs[0], sock)
    assert len(mats) > 3, len(mats)
    if "Alps_Range" in bpy.data.objects:   # sky.py placeholder range (no alps module)
        d_a, z_a = alps_snow(el)
        t_a = trans(math.hypot(d_a, z_a), z_a - ZC, ZC)
        assert t_a >= 0.35, f"Alps peak line of sight T={t_a:.2f}"
    else:
        assert any(o.name.startswith("Alps_") for o in bpy.data.objects), "no Alps at all"
        d_a, z_a, t_a = MONVISO[0], MONVISO[1] - Z_ASL0, float("nan")
    print(f"aerial: {len(mats)} exterior materials, {nh} hazify mixes stripped; H={H:.0f} m, V(floor)=12 km, gain={GAIN}; "
          + ", ".join(f"T_{k}={v:.2f}" for k, v in _T.items()) + f"; Alps peak {d_a / 1000:.0f} km, {z_a + Z_ASL0:.0f} m asl: T={t_a:.2f}", flush=True)
    sky0, atm0 = B.build_sky, B.build_atmos

    def build_sky(el_, az_):
        sky0(el_, az_)
        for o in [o for o in bpy.data.objects if o.name.startswith("SkyHaze")]:   # sky.py's volume haze: this module is the haze
            bpy.data.objects.remove(o, do_unlink=True)
        w = bpy.context.scene.world
        hz = bake_horizon(w, horizon)
        nt = w.node_tree
        bg = nt.get_output_node("CYCLES").inputs["Surface"].links[0].from_node
        assert bg.type == "BACKGROUND" and bg.inputs["Color"].links, bg.type
        M = lambda *a, **k: _math(nt, *a, **k)
        sc_ = nt.nodes.new("ShaderNodeVectorMath"); sc_.operation = "SCALE"
        nt.links.new(bg.inputs["Color"].links[0].from_socket, sc_.inputs[0])
        nt.links.new(M("ADD", M("MULTIPLY", _direct(nt, M), GAIN - 1.0), 1.0), sc_.inputs["Scale"])
        nt.links.new(sc_.outputs[0], bg.inputs["Color"])
        if "SunDisc" in bpy.data.materials:                       # build.py's disc (sky.py draws its own in the world)
            bpy.data.materials["SunDisc"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value *= GAIN
        print(f"aerial: horizon baked, mean {np.round(hz.mean(0), 3).tolist()}, max {np.round(hz.max(0), 3).tolist()}", flush=True)

    def build_atmos(room_, el_):
        atm0(room_, el_)
        bpy.data.objects.remove(bpy.data.objects["AtmosHaze"], do_unlink=True)   # the group does the exterior haze

    B.build_sky, B.build_atmos = build_sky, build_atmos


def selftest():
    """Render AerialT.T on planes at 1.6/5/10 km (level) and 5 km (3 deg down), compare with trans(); check the bake mapping."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.samples = 4; sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = 128, 32; sc.view_settings.view_transform = "Standard"
    cd = bpy.data.cameras.new("C"); cd.angle = math.radians(90); cd.clip_end = 1e6
    co = bpy.data.objects.new("C", cd); sc.collection.objects.link(co); sc.camera = co
    co.rotation_euler = (math.pi / 2, 0, 0)                   # looks along +Y, camera at z = 0 (Z_ASL0 asl)
    m = bpy.data.materials.new("T"); nt = m.node_tree; [nt.nodes.remove(n) for n in list(nt.nodes) if n.type != "OUTPUT_MATERIAL"]
    tg = nt.nodes.new("ShaderNodeGroup"); tg.node_tree = t_group()
    em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(tg.outputs["T"], em.inputs["Strength"])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    cases = [(1600, 16), (5000, 16), (10000, 16), (5000, 12)]   # (plane distance, pixel row from the bottom; row 12 looks 3 deg down)
    for i, (d, _) in enumerate(cases):
        kx = (i + 0.5) / len(cases) * 2 - 1                  # column centre, tan(angle) for 90 deg hfov
        bpy.ops.mesh.primitive_plane_add(size=d * 0.2, location=(kx * d, d, 0), rotation=(math.pi / 2, 0, 0))
        bpy.context.active_object.data.materials.append(m)
    sc.render.filepath = os.path.join(bpy.app.tempdir, "aerial_selftest.exr"); sc.render.image_settings.file_format = "OPEN_EXR"
    bpy.ops.render.render(write_still=True)
    px = np.array(bpy.data.images.load(sc.render.filepath).pixels[:]).reshape(32, 128, 4)
    for i, (d, r) in enumerate(cases):
        kx, ky = (i + 0.5) / len(cases) * 2 - 1, ((r + 0.5) / 16 - 1) * 0.25
        got, want = px[r, int((i + 0.5) * 128 / len(cases)), 0], trans(d * math.sqrt(1 + kx * kx + ky * ky), ky * d)
        print(f"d={d} dz={ky * d:.0f}: rendered T={got:.3f} python T={want:.3f}")
        assert abs(got - want) < 0.01, (d, r, got, want)
    # bake mapping: a world coloured by direction must give (x, y) = (sin az, cos az) at u = az / 360 + 0.5
    w = bpy.data.worlds.new("Dir"); w.use_nodes = True; wt = w.node_tree
    wt.links.new(wt.nodes.new("ShaderNodeTexCoord").outputs["Object"], wt.nodes["Background"].inputs["Color"])
    hz = bake_horizon(w, bpy.data.images.new("H", HZ_W, 2, alpha=True, float_buffer=True), samples=1)
    az = np.radians((np.arange(HZ_W) + 0.5) / HZ_W * 360 - 180)
    assert np.abs(hz[:, 0] - np.sin(az)).max() < 0.02 and np.abs(hz[:, 1] - np.cos(az)).max() < 0.02, "horizon bake orientation"
    print("T " + ", ".join(f"{k}={v:.2f}" for k, v in _T.items()))
    print("aerial selftest ok")


if __name__ == "__main__":
    selftest()
