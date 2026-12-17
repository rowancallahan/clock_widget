"""Aerial perspective and exterior exposure: `--ext hills,...,aerial` (must be the LAST module).

Haze: Beer-Lambert T = exp(-tau), visibility V = 18 km (Koschmieder sigma0 = 3.912 / V at camera height), haze density
falling off exponentially with height (scale height AERIAL_HS, default 1000 m), integrated exactly along the ray:
tau = sigma0 * d * (1 - exp(-x)) / x, x = dz / HS (dz = hit height - camera height). Level rays: T(1.6/5/10 km) = 0.71/0.34/0.11.
In-scatter = the world's Sky Texture (same sun el/az) at the horizon in the view direction, toned like the world's camera rays:
L = L_surface * T + L_horizon * (1 - T). The sky's aerosol term already brightens and warms it towards the sun; an extra
Mie aureole made far ridges brighter than the sky behind them, so there is none.

Exposure: everything outside is seen x AERIAL_GAIN (default 2 = +1 stop) by camera rays and rays through the window glass,
the world's camera-ray sky and the sun disc likewise; the room's lighting (indirect rays) is untouched. AgX keeps the highlight
rolloff (build.py already uses it); nothing else changes in the view transform.

Why a shader node group and not a compositor mix on Z:
  * the view is seen through the window glass (final); Z / depth / mist hold the glass (first hit), so a compositor has no
    exterior depth and would need a separate exterior render. Camera Data "View Distance" is evaluated at the exterior hit.
  * cost on GPU Cycles: one shared group of ~35 scalar nodes per exterior shader, no extra rays or passes; the gain branch
    (Add(S, S)) is skipped by SVM for indirect rays (mix weight 0). A compositor pass also runs on the CPU here.
REPLACES: every B.hazify mix in exterior materials (stripped) and the --atmos "AtmosHaze" volume (deleted after build_atmos).
WRAPS: B.build_sky (sky camera-ray gain, sun disc gain), B.build_atmos.
Not covered: cloud volumes (no surface shader) get neither haze nor gain.
Self-test (renders the transmittance group at 1.6/5/10 km): python scene/exterior/aerial.py
"""
import math, os

import bpy
import numpy as np
from mathutils import Vector

V_KM = 18.0
SIG0 = 3.912 / (V_KM * 1000.0)                       # 1/m at camera height
HS = float(os.environ.get("AERIAL_HS", 1000.0))      # haze scale height, m
GAIN = float(os.environ.get("AERIAL_GAIN", 2.0))     # exterior exposure over the interior (2 = +1 stop)
SKY_K = 0.18                                         # build_sky / hazify camera-ray sky toning
assert 1.0 <= GAIN <= 2.0, "gain is Mix(S, Add(S, S)), so 1..2"


def trans(d, dz=0.0):
    """Python mirror of the shader: transmittance at distance d (m), height difference dz (m)."""
    x = dz / HS if abs(dz / HS) > 1e-3 else 1e-3
    return math.exp(-SIG0 * d * (1 - math.exp(-x)) / x)


for d_, t_ in ((1600, 0.70), (5000, 0.33), (10000, 0.11)):
    assert abs(trans(d_) - t_) < 0.05, (d_, trans(d_))


def _math(nt, op, a=None, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        elif v is not None:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def t_group():
    """Group "AerialT": T (transmittance) and Direct (1 for camera rays and rays straight through the glass)."""
    g = bpy.data.node_groups.get("AerialT")
    if g:
        return g
    g = bpy.data.node_groups.new("AerialT", "ShaderNodeTree")
    g.interface.new_socket("T", in_out="OUTPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("Direct", in_out="OUTPUT", socket_type="NodeSocketFloat")
    M = lambda *a, **k: _math(g, *a, **k)
    go = g.nodes.new("NodeGroupOutput")
    d = g.nodes.new("ShaderNodeCameraData").outputs["View Distance"]
    inc = g.nodes.new("ShaderNodeSeparateXYZ"); g.links.new(g.nodes.new("ShaderNodeNewGeometry").outputs["Incoming"], inc.inputs[0])
    x = M("DIVIDE", M("MULTIPLY", M("MULTIPLY", inc.outputs["Z"], d), -1.0), HS)      # dz / HS, camera = P + Incoming * d
    x = M("ADD", x, M("MULTIPLY", M("LESS_THAN", M("ABSOLUTE", x), 1e-3), 1e-3))     # avoid 0/0 on level rays
    f = M("DIVIDE", M("SUBTRACT", 1.0, M("EXPONENT", M("MULTIPLY", x, -1.0))), x)
    g.links.new(M("EXPONENT", M("MULTIPLY", M("MULTIPLY", d, f), -SIG0)), go.inputs["T"])
    lp = g.nodes.new("ShaderNodeLightPath").outputs
    through = M("MULTIPLY", lp["Is Transmission Ray"], M("LESS_THAN", M("ADD", lp["Diffuse Depth"], lp["Glossy Depth"]), 0.5))   # not translucent leaves
    g.links.new(M("MAXIMUM", lp["Is Camera Ray"], through), go.inputs["Direct"])
    return g


def a_group(sun_dir, final):
    """Group "Aerial": Surface -> hazed (and gained) surface for direct views; unchanged for indirect rays."""
    g = bpy.data.node_groups.new("Aerial", "ShaderNodeTree")
    g.interface.new_socket("Surface", in_out="INPUT", socket_type="NodeSocketShader")
    g.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    N, L, M = g.nodes.new, g.links.new, (lambda *a, **k: _math(g, *a, **k))
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    tg = N("ShaderNodeGroup"); tg.node_tree = t_group()
    # in-scatter: horizon sky in the view direction (as B.hazify / the world)
    inc = N("ShaderNodeNewGeometry").outputs["Incoming"]
    vs = N("ShaderNodeVectorMath"); vs.operation = "MULTIPLY"; vs.inputs[1].default_value = (-1.0, -1.0, 0.0); L(inc, vs.inputs[0])
    vz = N("ShaderNodeVectorMath"); vz.operation = "ADD"; vz.inputs[1].default_value = (0.0, 0.0, 0.005); L(vs.outputs[0], vz.inputs[0])
    sk = N("ShaderNodeTexSky")
    sk.sky_type = "MULTIPLE_SCATTERING" if final else "SINGLE_SCATTERING"
    sk.sun_disc = False; sk.sun_direction = sun_dir
    sk.air_density, sk.aerosol_density, sk.ozone_density = 3.0, 0.3, 1.5
    L(vz.outputs[0], sk.inputs["Vector"])
    em = N("ShaderNodeEmission"); em.inputs["Strength"].default_value = SKY_K; L(sk.outputs["Color"], em.inputs["Color"])
    # haze: fac = 1 - (1 - T) * Direct; Mix(fac, inscatter, surface)
    fac = M("SUBTRACT", 1.0, M("MULTIPLY", M("SUBTRACT", 1.0, tg.outputs["T"]), tg.outputs["Direct"]))
    hz = N("ShaderNodeMixShader"); L(fac, hz.inputs[0]); L(em.outputs[0], hz.inputs[1]); L(gi.outputs["Surface"], hz.inputs[2])
    # exposure: Mix(Direct * (GAIN - 1), H, H + H)
    ad = N("ShaderNodeAddShader"); L(hz.outputs[0], ad.inputs[0]); L(hz.outputs[0], ad.inputs[1])
    gm = N("ShaderNodeMixShader"); L(M("MULTIPLY", tg.outputs["Direct"], GAIN - 1.0), gm.inputs[0])
    L(hz.outputs[0], gm.inputs[1]); L(ad.outputs[0], gm.inputs[2])
    L(gm.outputs[0], go.inputs["Shader"])
    return g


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
    x_out = -(B.RX / 2 + B.WALL_T) - 0.05
    ext, inn, cache = set(), set(), {}
    dg = bpy.context.evaluated_depsgraph_get()
    for ins in dg.object_instances:
        ob = ins.object
        if ob.type not in ("MESH", "CURVE") or ob.original.hide_render:
            continue
        if ob.name not in cache:
            mats = {s.material.original for s in ob.material_slots if s.material} | {m.original for m in getattr(ob.data, "materials", []) if m}
            cache[ob.name] = (np.array([(*c, 1.0) for c in ob.bound_box]), mats)
        bb, mats = cache[ob.name]
        xmin = (bb @ (inv @ np.array(ins.matrix_world)).T)[:, 0].min()
        (ext if xmin < x_out else inn).update(mats)
    both = {m.name for m in ext & inn} - {"Dots Stroke"}
    assert not both, f"materials shared by exterior and interior objects: {sorted(both)}"
    return [m for m in ext if m.use_nodes and m.node_tree.get_output_node("CYCLES") and m.node_tree.get_output_node("CYCLES").inputs["Surface"].links]


def apply(B, room, el, az):
    assert B.A["ext"].split(",")[-1] == "aerial", "aerial must be the last --ext module"
    g = a_group(tuple(B.sun_vec(max(el, -3), az)), B.A["quality"] == "final")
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
        gn = nt.nodes.new("ShaderNodeGroup"); gn.node_tree = g; gn.name = "Aerial"
        nt.links.new(sock.links[0].from_socket, gn.inputs["Surface"]); nt.links.new(gn.outputs[0], sock)
    assert len(mats) > 3, len(mats)
    print(f"aerial: {len(mats)} exterior materials, {nh} hazify mixes stripped, V={V_KM} km HS={HS:.0f} m gain={GAIN}; "
          f"T(1.6/5/10 km)={trans(1600):.2f}/{trans(5000):.2f}/{trans(10000):.2f}")
    sky0, atm0 = B.build_sky, B.build_atmos

    def build_sky(el_, az_):
        sky0(el_, az_)
        nt = bpy.context.scene.world.node_tree
        tone = [n for n in nt.nodes if n.type == "MIX" and n.data_type == "RGBA" and all(abs(v - SKY_K) < 1e-6 for v in n.inputs[7].default_value[:3])]
        assert len(tone) == 1, len(tone)
        tone[0].inputs[7].default_value = (SKY_K * GAIN, SKY_K * GAIN, SKY_K * GAIN, 1.0)
        if "SunDisc" in bpy.data.materials:
            bpy.data.materials["SunDisc"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value *= GAIN

    def build_atmos(room_, el_):
        atm0(room_, el_)
        bpy.data.objects.remove(bpy.data.objects["AtmosHaze"], do_unlink=True)   # the group does the exterior haze

    B.build_sky, B.build_atmos = build_sky, build_atmos


def selftest():
    """Render AerialT.T as emission on level planes at 1.6/5/10 km (plus one ray 120 m down at 5 km); compare with trans()."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.samples = 4; sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = 128, 32; sc.view_settings.view_transform = "Standard"
    cd = bpy.data.cameras.new("C"); cd.angle = math.radians(90); cd.clip_end = 1e6
    co = bpy.data.objects.new("C", cd); sc.collection.objects.link(co); sc.camera = co
    co.rotation_euler = (math.pi / 2, 0, 0)                   # looks along +Y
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
    for (d, t_) in ((1600, 0.70), (5000, 0.33), (10000, 0.11)):
        assert abs(trans(d) - t_) < 0.05
    print("aerial selftest ok")


if __name__ == "__main__":
    selftest()
