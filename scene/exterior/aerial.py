"""Aerial perspective (valley haze layer): `--ext sky,hills,vineyard,settlements,meadow,alps,coherence,aerial` (LAST).

Haze: Beer-Lambert T = exp(-tau). Summer valley layer: extinction sigma(z) = SIG_F * exp(-(z_asl - Z_FLOOR) / H), anchored on the
plain (Z_FLOOR 250 m asl, V = 12 km there), H = 400 m, so the valleys sit in a milky band, the camera ridge (500 m) is lightly
hazed and the air above ~1200 m is nearly clear (<10 % of the floor density). Optical depth is integrated exactly along the ray:
tau = sigma(z_cam) * d * (1 - exp(-x)) / x, x = (z_hit - z_cam) / H; rays climbing out of the layer thin out, rays down into the
valleys stay in it. Room floor = Z_ASL0 (La Morra knoll, hills.py observer).
  * near field untouched: tau ramps in from 0 at NEAR0 (300 m) to full at NEAR1 (1 km), so T = 1 within 300 m (asserted).
  * AERIAL_RIDGE_BANDS=1 (off by default): matte-painting cheat, each band between hills.py's ladder crests (2.6/4.1/5.9/8.2 km)
    is hazed flat at its crest distance x (1 + 0.12 k): flat value inside a ridge, an exaggerated step at each crest.
  * breakup: tau x (1 +- BREAK) from a low-frequency world-space noise (~2.5 km features), so the valley band is not one flat stripe.
In-scatter: L = L_surface * T + L_horizon(azimuth) * (1 - T). L_horizon is the world's camera-ray colour just above the horizon,
baked from a 720 x 4 equirectangular render of the final world (whatever sky module built it), then desaturated away from the
sun's azimuth (saturation 0.35 at 90 deg and beyond, 0.6 towards the sun): warm only towards the sun, greyer elsewhere; its
brightness follows the same breakup noise (+-15 %), so the opaque valley band is not one flat sheet.
No exposure change: the earlier +1 stop exterior gain is gone (room/exterior balance is the scene's own).

Why a shader node group and not a compositor mix on Z:
  * the view is seen through the window glass (final); Z / depth / mist hold the glass (first hit), so a compositor has no
    exterior depth and would need a separate exterior render. Camera Data "View Distance" is evaluated at the exterior hit.
  * cost on GPU Cycles: one shared group (~50 scalar nodes, one noise, one 1-D image lookup) per exterior shader, no extra rays,
    passes or volume steps. Exterior materials get emission sampling NONE (the in-scatter must not make the terrain mesh lights).
Classification (by room-local bounding box, objects and instances): exterior = reaches > 1 m outside the window wall; interior =
reaches into the room; the wall zone in between (sill pots, rods: no visible haze) is left alone. A material on both sides fails.
REPLACES: every B.hazify mix in exterior materials (stripped), sky.py's "SkyHaze*" volumes and the --atmos "AtmosHaze" volume.
ALPS: with alps.py loaded (objects "Alps_Real*"), every "Alps_*" object / alps=True is skipped (alps.py owns its haze) and sky.py's
placeholder "Alps_Range" is deleted. Without alps.py the placeholder is hazed and gets snow above ~3300 m asl (warm at low sun).
WRAPS: B.build_sky (removes the haze volumes, bakes the horizon), B.build_atmos.
Not covered: cloud volumes get no haze.
Self-test (renders the transmittance group, checks the horizon bake orientation): python scene/exterior/aerial.py
"""
import math, os

import bpy
import numpy as np
from mathutils import Vector

Z_ASL0 = 500.0                                       # room floor, m asl (hills.py observer)
Z_FLOOR = 250.0                                      # valley floor / plain, m asl
H = float(os.environ.get("AERIAL_H", 400.0))         # haze scale height, m
V_DAY, V_EVE = float(os.environ.get('AERIAL_V_DAY', 90000.0)), float(os.environ.get('AERIAL_V_EVE', 90000.0))                     # visibility on the plain (m): 15:00 / 20:30 (the 2-60 km band must keep its detail)
AIRLIGHT_K = 0.9                                     # airlight source = 0.9 x the 2-5 deg sky (the sky also holds the upper air)
ALPS_TAU, ALPS_K = 1.6, 0.6                          # AerialExplicit (Alps): extra optical depth for the long free-air path, darker airlight
                                                     # (room-view targets: Alps keep 15-25 % contrast and stay darker than the sky above)
OFF = os.environ.get("AERIAL_OFF", "0") == "1"       # A/B: no haze at all (T = 1); groups still exist for alps.py
SIG_F = 3.912 / V_EVE                                # extinction at the valley floor (1/m); set per build by set_sun(el)
NEAR0, NEAR1 = 300.0, 1000.0                         # haze ramps in between these distances (m)
BREAK, BREAK_SCALE = 0.2, 1 / 2500.0                 # +-20 % density breakup, noise features ~2.5 km
SAT_AWAY, SAT_SUN = 0.35, 0.6                        # in-scatter saturation away from / towards the sun
GLOW_BREAK = 0.15                                    # +-15 % in-scatter brightness from the same noise (visible where T ~ 0)
RIDGE_BANDS = os.environ.get("AERIAL_RIDGE_BANDS", "1") == "1"   # matte-painting value steps at hills.py's ridge ladder (on by default)
RIDGES = (9000.0, 14000.0, 21000.0, 30000.0, 40000.0)   # hills.py RIDGES ladder crests (m); band k = (crest k-1, crest k], first from 2000 m
BAND_GAIN = tuple(float(v) for v in os.environ.get("AERIAL_BAND_GAIN", "1,1,1,1,1,1,1").split(","))   # per-band optical-depth gain (< 1: less airlight, darker band)
FLAT1 = float(os.environ.get("AERIAL_FLAT1", 0.4))
STEP, BAND_W = float(os.environ.get("AERIAL_STEP", 0.12)), 60.0                            # band k is hazed as if at crest_k * (1 + STEP * k); soft band edges +-BAND_W m
HZ_W = 720                                           # horizon bake: 0.5 deg per texel
HZ_EL, HZ_AZ = (2.0, 5.0), 20.0                      # airlight = sky at 2-5 deg elevation, averaged over the view azimuth +-20 deg


def visibility(el):
    k = min(1.0, max(0.0, el / 25.0)); k = k * k * (3 - 2 * k)
    return V_EVE + (V_DAY - V_EVE) * k


def set_sun(el):
    """Visibility for this sun elevation (call before building any group)."""
    global SIG_F
    SIG_F = 0.0 if OFF else 3.912 / visibility(el)


def sigma(z_asl):
    return SIG_F * math.exp(-(z_asl - Z_FLOOR) / H)


def ramp(d):
    t = min(1.0, max(0.0, (d - NEAR0) / (NEAR1 - NEAR0)))
    return t * t * (3 - 2 * t)


def trans(d, dz=0.0, zc=0.0, b=1.0):
    """Python mirror of the shader: transmittance over distance d (m), height change dz (m), camera at scene z zc, breakup b."""
    x = dz / H if abs(dz / H) > 1e-3 else 1e-3
    return math.exp(-sigma(zc + Z_ASL0) * d * (1 - math.exp(-x)) / x * ramp(d) * b)


ZC = 1.4                                             # camera eye height in the room


def table(el):
    set_sun(el)
    return dict(lvl16=trans(1600, 0, ZC), lvl5=trans(5000, 0, ZC), lvl10=trans(10000, 0, ZC),
                val5=trans(5000, Z_FLOOR - Z_ASL0 - ZC, ZC), val10=trans(10000, Z_FLOOR - Z_ASL0 - ZC, ZC),
                val15=trans(15000, Z_FLOOR - Z_ASL0 - ZC, ZC),
                monviso=trans(66800, 3841 - Z_ASL0 - ZC, ZC), alps_base=trans(60000, 1000 - Z_ASL0 - ZC, ZC))


for el_ in (30.0, 5.0):                              # 15:00 (V 30 km) and 20:30 (V 25 km)
    t_ = table(el_)
    assert OFF or (t_["val5"] >= 0.55 and t_["val15"] >= 0.3), t_   # down to the plain: the 2-15 km band keeps its detail
    assert t_["monviso"] >= 0.35 and t_["alps_base"] > 0.0, t_
    for d_ in range(0, 301, 10):                     # near field: T >= 0.97 and in-scatter share (1 - T) <= 2 %, any breakup / slope
        tn = trans(d_, -d_ * 0.3, ZC, 1 + BREAK)
        assert tn >= 0.97 and 1 - tn <= 0.02, (d_, tn)
    assert sigma(1200.0) <= 0.1 * SIG_F              # nearly clear above ~1200 m
_T = table(5.0)


def _math(nt, op, a=None, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        elif v is not None:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def _map(nt, x, a, b, c, d, smooth=False):
    n = nt.nodes.new("ShaderNodeMapRange"); n.clamp = True
    if smooth:
        n.interpolation_type = "SMOOTHSTEP"
    for i, v in zip((1, 2, 3, 4), (a, b, c, d)):
        n.inputs[i].default_value = v
    nt.links.new(x, n.inputs[0])
    return n.outputs[0]


def t_group(explicit=False):
    """Group "AerialT": T (transmittance along the view ray), Direct (camera rays / rays straight through the glass), Break.
    explicit=True: group "AerialTExplicit" with inputs Distance (real slant range, m) and Height (hit height, m asl), for
    geometry that is not at its real distance (alps.py's forced-perspective range); the camera height is still geometric."""
    name = "AerialTExplicit" if explicit else "AerialT"
    g = bpy.data.node_groups.get(name)
    if g:
        return g
    g = bpy.data.node_groups.new(name, "ShaderNodeTree")
    if explicit:
        g.interface.new_socket("Distance", in_out="INPUT", socket_type="NodeSocketFloat")
        g.interface.new_socket("Height", in_out="INPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("T", in_out="OUTPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("Direct", in_out="OUTPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("Break", in_out="OUTPUT", socket_type="NodeSocketFloat")
    M = lambda *a, **k: _math(g, *a, **k)
    go = g.nodes.new("NodeGroupOutput")
    vd = g.nodes.new("ShaderNodeCameraData").outputs["View Distance"]
    gm = g.nodes.new("ShaderNodeNewGeometry")
    inc, pos = g.nodes.new("ShaderNodeSeparateXYZ"), g.nodes.new("ShaderNodeSeparateXYZ")
    g.links.new(gm.outputs["Incoming"], inc.inputs[0]); g.links.new(gm.outputs["Position"], pos.inputs[0])
    dzg = M("MULTIPLY", M("MULTIPLY", inc.outputs["Z"], vd), -1.0)                    # camera = P + Incoming * d (geometric)
    zc = M("SUBTRACT", pos.outputs["Z"], dzg)                                          # camera z, scene
    if explicit:
        gi = g.nodes.new("NodeGroupInput")
        d = gi.outputs["Distance"]
        dz = M("SUBTRACT", gi.outputs["Height"], M("ADD", zc, Z_ASL0))
    else:
        d, dz = vd, dzg
    sig_c = M("MULTIPLY", M("EXPONENT", M("DIVIDE", M("ADD", zc, Z_ASL0 - Z_FLOOR), -H)), SIG_F)
    x = M("DIVIDE", dz, H)
    x = M("ADD", x, M("MULTIPLY", M("LESS_THAN", M("ABSOLUTE", x), 1e-3), 1e-3))     # avoid 0/0 on level rays
    f = M("DIVIDE", M("SUBTRACT", 1.0, M("EXPONENT", M("MULTIPLY", x, -1.0))), x)
    nz = g.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = BREAK_SCALE; nz.inputs["Detail"].default_value = 1.0
    g.links.new(gm.outputs["Position"], nz.inputs["Vector"])
    brk = _map(g, nz.outputs["Fac"], 0.35, 0.65, 1 - BREAK, 1 + BREAK)
    g.links.new(brk, go.inputs["Break"])
    dh = d
    if RIDGE_BANDS and not explicit:   # flat haze inside each ridge band, a step at each crest: d -> crest distance of its band (x 1 + STEP k)
        lo = (2000.0,) + RIDGES[:-1]   # first band starts behind the village (1.6 km)
        for k, (a, b) in enumerate(zip(lo, RIDGES), 1):
            box = M("SUBTRACT", _map(g, d, a - BAND_W, a + BAND_W, 0.0, 1.0, smooth=True), _map(g, d, b - BAND_W, b + BAND_W, 0.0, 1.0, smooth=True))
            if k == 1:
                box = M("MULTIPLY", box, FLAT1)   # partial flattening only for the near plain band (2-9 km): fields and slopes keep their own aerial perspective
            dh = M("ADD", dh, M("MULTIPLY", box, M("SUBTRACT", b * (1 + STEP * k) * BAND_GAIN[k - 1], d)))
    tau = M("MULTIPLY", M("MULTIPLY", M("MULTIPLY", M("MULTIPLY", dh, f), sig_c), _map(g, d, NEAR0, NEAR1, 0.0, 1.0, smooth=True)), brk)
    if explicit:
        tau = M("MULTIPLY", tau, ALPS_TAU)
    g.links.new(M("EXPONENT", M("MULTIPLY", tau, -1.0)), go.inputs["T"])
    lp = g.nodes.new("ShaderNodeLightPath").outputs
    through = M("MULTIPLY", lp["Is Transmission Ray"], M("LESS_THAN", M("ADD", lp["Diffuse Depth"], lp["Glossy Depth"]), 0.5))   # not translucent leaves
    g.links.new(M("MAXIMUM", lp["Is Camera Ray"], through), go.inputs["Direct"])
    return g


def horizon_image():
    """The shared in-scatter image (filled by the horizon bake in aerial's build_sky wrapper, so aerial must be in --ext)."""
    return bpy.data.images.get("AerialHorizon") or bpy.data.images.new("AerialHorizon", HZ_W, 2, alpha=True, float_buffer=True)


def a_group(horizon, sun_dir, explicit=False):
    """Group "Aerial": Surface -> hazed surface for direct views; unchanged for indirect rays.
    explicit=True: group "AerialExplicit", inputs Surface, Distance (real slant range, m), Height (hit height, m asl),
    Direct (< 0: camera / through-glass rays as in "Aerial"; else used as given); output Shader."""
    g = bpy.data.node_groups.new("AerialExplicit" if explicit else "Aerial", "ShaderNodeTree")
    g.interface.new_socket("Surface", in_out="INPUT", socket_type="NodeSocketShader")
    if explicit:
        g.interface.new_socket("Distance", in_out="INPUT", socket_type="NodeSocketFloat")
        g.interface.new_socket("Height", in_out="INPUT", socket_type="NodeSocketFloat")
        g.interface.new_socket("Direct", in_out="INPUT", socket_type="NodeSocketFloat").default_value = -1.0
    g.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    N, L, M = g.nodes.new, g.links.new, (lambda *a, **k: _math(g, *a, **k))
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    tg = N("ShaderNodeGroup"); tg.node_tree = t_group(explicit)
    direct = tg.outputs["Direct"]
    if explicit:
        L(gi.outputs["Distance"], tg.inputs["Distance"]); L(gi.outputs["Height"], tg.inputs["Height"])
        neg = M("LESS_THAN", gi.outputs["Direct"], 0.0)
        direct = M("ADD", M("MULTIPLY", neg, direct), M("MULTIPLY", M("SUBTRACT", 1.0, neg), gi.outputs["Direct"]))
    # in-scatter: baked horizon colour at the view azimuth, u = atan2(x, y) / 2pi + 0.5 (view dir = -Incoming)
    inc = N("ShaderNodeSeparateXYZ"); L(N("ShaderNodeNewGeometry").outputs["Incoming"], inc.inputs[0])
    vx, vy = M("MULTIPLY", inc.outputs["X"], -1.0), M("MULTIPLY", inc.outputs["Y"], -1.0)
    u = M("ADD", M("DIVIDE", M("ARCTAN2", vx, vy), 2 * math.pi), 0.5)
    uv = N("ShaderNodeCombineXYZ"); L(u, uv.inputs[0]); uv.inputs[1].default_value = 0.5
    im = N("ShaderNodeTexImage"); im.image = horizon; im.extension = "REPEAT"; L(uv.outputs[0], im.inputs["Vector"])
    # saturation: 1 towards the sun's azimuth, SAT_AWAY from 90 deg off it
    sh = Vector((sun_dir[0], sun_dir[1], 0)).normalized()
    cosaz = M("DIVIDE", M("ADD", M("MULTIPLY", vx, sh.x), M("MULTIPLY", vy, sh.y)),
              M("MAXIMUM", M("SQRT", M("ADD", M("MULTIPLY", vx, vx), M("MULTIPLY", vy, vy))), 1e-6))
    hs = N("ShaderNodeHueSaturation"); L(_map(g, cosaz, 0.0, 1.0, SAT_AWAY, SAT_SUN, smooth=True), hs.inputs["Saturation"])
    L(im.outputs["Color"], hs.inputs["Color"])
    em = N("ShaderNodeEmission"); L(hs.outputs["Color"], em.inputs["Color"])
    L(M("MULTIPLY", M("ADD", M("MULTIPLY", M("SUBTRACT", tg.outputs["Break"], 1.0), GLOW_BREAK / BREAK), 1.0), ALPS_K if explicit else AIRLIGHT_K), em.inputs["Strength"])
    # haze: fac = 1 - (1 - T) * Direct; Mix(fac, inscatter, surface)
    fac = M("SUBTRACT", 1.0, M("MULTIPLY", M("SUBTRACT", 1.0, tg.outputs["T"]), direct))
    hz = N("ShaderNodeMixShader"); L(fac, hz.inputs[0]); L(em.outputs[0], hz.inputs[1]); L(gi.outputs["Surface"], hz.inputs[2])
    L(hz.outputs[0], go.inputs["Shader"])
    return g


def retime(B, el, az):
    """Movie path: redo what apply() baked from the sun. Visibility (SIG_F), the transmittance table, the horizon in-scatter image (from the CURRENT world: call after
    sky._world) and the groups Aerial / AerialExplicit (+ AerialT*) built from them; every node using an old group is re-pointed. Returns the new groups."""
    set_sun(el); _T.update(table(el))
    horizon = horizon_image(); bake_horizon(bpy.context.scene.world, horizon)
    names = ("Aerial", "AerialExplicit", "AerialT", "AerialTExplicit")
    old = {n: bpy.data.node_groups.get(n) for n in names}
    for n, g in old.items():
        if g:
            g.name = n + "_old"
    sd = tuple(B.sun_vec(max(el, -3), az))
    new = {"Aerial": a_group(horizon, sd)}
    if old["AerialExplicit"]:
        new["AerialExplicit"] = a_group(horizon, sd, explicit=True)
    n_ = 0
    for tree in [m.node_tree for m in bpy.data.materials if m.node_tree] + list(bpy.data.node_groups):
        for nd in tree.nodes:
            if nd.bl_idname == "ShaderNodeGroup" and nd.node_tree in (old["Aerial"], old["AerialExplicit"]):
                nd.node_tree = new["Aerial" if nd.node_tree is old["Aerial"] else "AerialExplicit"]; n_ += 1
    for g in old.values():
        if g:
            bpy.data.node_groups.remove(g)
    assert n_ >= 4, n_
    return list(new.values())


def explicit_group(B, el, az):
    """For modules whose geometry is not at its real distance (alps.py): node group "AerialExplicit" (see a_group), built with
    the same transmittance and in-scatter as the main haze. Needs aerial in --ext (it bakes the in-scatter image)."""
    assert "aerial" in B.A["ext"].split(","), "AerialExplicit needs --ext ...,aerial (horizon bake)"
    set_sun(el)
    return bpy.data.node_groups.get("AerialExplicit") or a_group(horizon_image(), tuple(B.sun_vec(max(el, -3), az)), explicit=True)


def bake_horizon(world, im, samples=32):
    """Camera-ray colour of `world` at HZ_EL elevation, all azimuths (u = azimuth / 360 + 0.5), averaged over +-HZ_AZ (circular),
    into image `im`. Not the 0 deg horizon: that band is the warm, sun-side full-atmosphere path, too bright and too warm."""
    sc = bpy.data.scenes.new("AerialHorizon"); sc.world = world
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = samples; sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = HZ_W, 4, 100
    sc.view_settings.view_transform = "Standard"; sc.view_settings.exposure = 0.0
    cd = bpy.data.cameras.new("AerialHorizon"); cd.type = "PANO"; cd.panorama_type = "EQUIRECTANGULAR"
    cd.latitude_min, cd.latitude_max, cd.longitude_min, cd.longitude_max = math.radians(HZ_EL[0]), math.radians(HZ_EL[1]), -math.pi, math.pi
    co = bpy.data.objects.new("AerialHorizon", cd); sc.collection.objects.link(co); sc.camera = co
    co.rotation_euler = (math.pi / 2, 0, 0)        # centre column looks north (+Y), columns run clockwise (east to the right)
    sc.render.filepath = os.path.join(bpy.app.tempdir, "aerial_horizon.exr"); sc.render.image_settings.file_format = "OPEN_EXR"
    with bpy.context.temp_override(scene=sc):
        bpy.ops.render.render(write_still=True, scene=sc.name)
    r = bpy.data.images.load(sc.render.filepath)
    assert tuple(r.size) == (HZ_W, 4), tuple(r.size)
    px = np.array(r.pixels[:], np.float32).reshape(4, HZ_W, 4)
    lum_ = np.maximum(np.abs(px[..., :3]).max(-1, keepdims=True), 1e-9)
    cap = 3.0 * np.median(lum_)                                              # the sun disc (inside 2-5 deg at sunset) is not airlight
    px[..., :3] *= np.minimum(1.0, cap / lum_)
    px = px.mean(0)
    assert np.isfinite(px).all() and px[:, :3].max() > 0, "horizon bake is black"
    n = int(HZ_AZ / (360.0 / HZ_W)); raw_ = px.copy()
    px = sum(np.roll(raw_, k, 0) for k in range(-n, n + 1)) / (2 * n + 1)          # +-HZ_AZ moving average, wraps around
    hue = lambda c: np.degrees(np.arctan2(np.sqrt(3) * (c[..., 1] - c[..., 2]), 2 * c[..., 0] - c[..., 1] - c[..., 2]))
    dh = (hue(px[:, :3]) - hue(np.stack([raw_[(np.arange(HZ_W) + k) % HZ_W, :3] for k in range(-n, n + 1)]).mean(0)) + 180) % 360 - 180
    assert np.abs(dh).max() < 15.0, f"airlight hue off the +-{HZ_AZ} deg sky sample by {np.abs(dh).max():.1f} deg"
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


def _skip(ob, alps_loaded):
    o = ob.original
    return o.hide_render or o.name.startswith("SkyHaze") or bool(o.get("alps")) or (alps_loaded and o.name.startswith("Alps_"))


def exterior_materials(B, room, alps_loaded):
    """Materials on anything (objects and geometry-node / collection instances) reaching > 1 m outside the window wall."""
    inv = np.array(room.matrix_world.inverted())
    x_out = -(B.RX / 2 + B.WALL_T) - 1.0   # within 1 m outside the wall (sill pots, thermometer, rods): no visible haze, left alone
    ext, inn, cache = set(), set(), {}
    dg = bpy.context.evaluated_depsgraph_get()
    for ins in dg.object_instances:
        ob = ins.object
        if ob.type not in ("MESH", "CURVE") or _skip(ob, alps_loaded):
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
    both = {m.name for m in ext & inn} - {"Dots Stroke"}
    assert not both, f"materials shared by exterior and interior objects: {sorted(both)}"
    return [m for m in ext if m.use_nodes and m.node_tree.get_output_node("CYCLES") and m.node_tree.get_output_node("CYCLES").inputs["Surface"].links]


BASE_T, BASE_FADE = 0.30, 0.6                        # Alps shell: lower rows (perspective fill) keep T >= BASE_T, faded out by Base = 0.6


def alps_haze_d(ob):
    """alps.py shell: per-vertex effective haze distance "haze_d" (m). The real slant range, but the lower rows of each column
    (Base 0 .. BASE_FADE: perspective fill standing for low ground far away) are capped where T would fall below BASE_T, so
    they keep detail; the crests keep their real range. Rewires the AerialExplicit Distance input to the attribute."""
    me = ob.data; n = len(me.vertices)
    dist = np.empty(n, np.float32); me.attributes["Dist"].data.foreach_get("value", dist)
    base = np.empty(n, np.float32); me.attributes["Base"].data.foreach_get("value", base)
    geo = np.empty(n * 4, np.float32); me.color_attributes["Geo"].data.foreach_get("color", geo)
    d, dz = dist.astype(np.float64) * 1000.0, geo.reshape(-1, 4)[:, 0] * 1000.0 - Z_ASL0 - ZC
    x = np.where(np.abs(dz / H) > 1e-3, dz / H, 1e-3)
    k = sigma(ZC + Z_ASL0) * (1 - np.exp(-x)) / x * ALPS_TAU                   # tau per metre of range (ramp = 1 beyond 1 km)
    d_cap = -np.log(BASE_T) / np.maximum(k, 1e-12)
    w = np.clip(1 - base / BASE_FADE, 0, 1)
    hd = d - w * np.maximum(d - d_cap, 0)
    assert (np.exp(-k * hd)[base < 1e-3] >= BASE_T - 1e-3).all() and (hd <= d + 1e-6).all() and (hd[base > BASE_FADE] == d[base > BASE_FADE]).all()
    a = me.attributes.get("haze_d") or me.attributes.new("haze_d", "FLOAT", "POINT")
    a.data.foreach_set("value", hd.astype(np.float32))
    n_wired = 0
    for sl in ob.material_slots:
        nt = sl.material.node_tree
        for gn in [x_ for x_ in nt.nodes if x_.type == "GROUP" and x_.node_tree and x_.node_tree.name == "AerialExplicit"]:
            at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "haze_d"
            nt.links.new(at.outputs["Fac"], gn.inputs["Distance"]); n_wired += 1
    assert n_wired >= 1, f"{ob.name}: no AerialExplicit node to feed"
    return float((w * (d > d_cap)).mean()), float(np.exp(-k * hd).min())


def alps_snow(el):
    """Snow on sky.py's Alps_Range skyline above ~3300 m asl, lit warm by a low sun. Returns the peak's world (horizontal distance, z)."""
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
    alps_loaded = any(o.name.startswith("Alps_Real") for o in bpy.data.objects)
    if alps_loaded and "Alps_Range" in bpy.data.objects:   # sky.py placeholder: one mountain range only
        bpy.data.objects.remove(bpy.data.objects["Alps_Range"], do_unlink=True)
    assert not (alps_loaded and "Alps_Range" in bpy.data.objects)
    set_sun(el)
    _T.update(table(el))
    horizon = horizon_image()
    g = a_group(horizon, tuple(B.sun_vec(max(el, -3), az)))
    mats = exterior_materials(B, room, alps_loaded)
    assert not (alps_loaded and any(m.name.startswith("Alps_") for m in mats)), "alps.py materials must not be hazed twice"
    for o in [o for o in bpy.data.objects if o.name.startswith("Alps_Real") and o.type == "MESH"]:
        frac, tmin = alps_haze_d(o)
        print(f"aerial: {o.name} haze_d: {frac:.0%} of vertices capped, min T {tmin:.2f}", flush=True)
    nh = 0
    for m in mats:
        nh += strip_hazify(m)
        nt = m.node_tree; sock = nt.get_output_node("CYCLES").inputs["Surface"]
        while True:   # below alpha cut-outs: a hazed Transparent BSDF would compound over stacked cards
            n = sock.links[0].from_node
            tp = [i for i in (1, 2) if n.type == "MIX_SHADER" and n.inputs[i].links and n.inputs[i].links[0].from_node.type == "BSDF_TRANSPARENT"]
            if not tp:
                break
            sock = n.inputs[3 - tp[0]]
        m.cycles.emission_sampling = "NONE"   # the in-scatter emission is not a light: sampling it made every exterior triangle a mesh light (+6 GB)
        gn = nt.nodes.new("ShaderNodeGroup"); gn.node_tree = g; gn.name = "Aerial"
        nt.links.new(sock.links[0].from_socket, gn.inputs["Surface"]); nt.links.new(gn.outputs[0], sock)
    assert len(mats) > 3, len(mats)
    alps = "alps.py (skipped)"
    if "Alps_Range" in bpy.data.objects:
        d_a, z_a = alps_snow(el)
        t_a = trans(math.hypot(d_a, z_a), z_a - ZC, ZC)
        assert t_a >= 0.35, f"Alps peak line of sight T={t_a:.2f}"
        alps = f"Alps_Range peak {d_a / 1000:.0f} km, {z_a + Z_ASL0:.0f} m asl: T={t_a:.2f}"
    print(f"aerial: {len(mats)} exterior materials, {nh} hazify mixes stripped; H={H:.0f} m, V(floor)={visibility(el) / 1000:.0f} km; "
          + ", ".join(f"T_{k}={v:.2f}" for k, v in _T.items()) + f"; {alps}", flush=True)
    sky0, atm0 = B.build_sky, B.build_atmos

    def build_sky(el_, az_):
        sky0(el_, az_)
        for o in [o for o in bpy.data.objects if o.name.startswith("SkyHaze")]:   # sky.py's volume haze: this module is the haze
            bpy.data.objects.remove(o, do_unlink=True)
        hz = bake_horizon(bpy.context.scene.world, horizon)
        print(f"aerial: horizon baked, mean {np.round(hz.mean(0), 3).tolist()}, max {np.round(hz.max(0), 3).tolist()}", flush=True)

    def build_atmos(room_, el_):
        atm0(room_, el_)
        bpy.data.objects.remove(bpy.data.objects["AtmosHaze"], do_unlink=True)   # the group does the exterior haze

    B.build_sky, B.build_atmos = build_sky, build_atmos


def selftest():
    """Render AerialT.T on planes at 0.25 / 1.6 / 5 / 10 km (level) and 5 km (3 deg down); compare with trans() inside the breakup
    band; check the horizon bake mapping."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.samples = 4; sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = 160, 32; sc.view_settings.view_transform = "Standard"
    cd = bpy.data.cameras.new("C"); cd.angle = math.radians(90); cd.clip_end = 1e6
    co = bpy.data.objects.new("C", cd); sc.collection.objects.link(co); sc.camera = co
    co.rotation_euler = (math.pi / 2, 0, 0)                   # looks along +Y, camera at z = 0 (Z_ASL0 asl)
    m = bpy.data.materials.new("T"); nt = m.node_tree; [nt.nodes.remove(n) for n in list(nt.nodes) if n.type != "OUTPUT_MATERIAL"]
    tg = nt.nodes.new("ShaderNodeGroup"); tg.node_tree = t_group()
    em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(tg.outputs["T"], em.inputs["Strength"])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    cases = [(250, 16), (1600, 16), (5000, 16), (10000, 16), (5000, 12)]   # (plane distance, pixel row from the bottom; row 12 looks 3 deg down)
    for i, (d, _) in enumerate(cases):
        kx = (i + 0.5) / len(cases) * 2 - 1                  # column centre, tan(angle) for 90 deg hfov
        bpy.ops.mesh.primitive_plane_add(size=d * 0.2, location=(kx * d, d, 0), rotation=(math.pi / 2, 0, 0))
        bpy.context.active_object.data.materials.append(m)
    sc.render.filepath = os.path.join(bpy.app.tempdir, "aerial_selftest.exr"); sc.render.image_settings.file_format = "OPEN_EXR"
    bpy.ops.render.render(write_still=True)
    px = np.array(bpy.data.images.load(sc.render.filepath).pixels[:]).reshape(32, 160, 4)
    for i, (d, r) in enumerate(cases):
        kx, ky = (i + 0.5) / len(cases) * 2 - 1, ((r + 0.5) / 16 - 1) * 0.25
        dd = d * math.sqrt(1 + kx * kx + ky * ky)
        got = px[r, int((i + 0.5) * 160 / len(cases)), 0]
        lo, hi = trans(dd, ky * d, 0, 1 + BREAK), trans(dd, ky * d, 0, 1 - BREAK)
        print(f"d={d} dz={ky * d:.0f}: rendered T={got:.3f}, python T={trans(dd, ky * d):.3f} (breakup band {lo:.3f}..{hi:.3f})")
        assert lo - 0.01 <= got <= hi + 0.01, (d, r, got, lo, hi)
        assert d > NEAR0 or got >= 0.97, (d, got)
    # explicit group: a plane at 2 km fed Distance = 66.8 km, Height = 3841 m asl must give trans() of that (Monviso) line of sight
    me = bpy.data.materials.new("TE"); nt = me.node_tree; [nt.nodes.remove(n) for n in list(nt.nodes) if n.type != "OUTPUT_MATERIAL"]
    te = nt.nodes.new("ShaderNodeGroup"); te.node_tree = t_group(True)
    te.inputs["Distance"].default_value, te.inputs["Height"].default_value = 66800.0, 3841.0
    em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(te.outputs["T"], em.inputs["Strength"])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    for o in [o for o in bpy.data.objects if o.type == "MESH"]:
        bpy.data.objects.remove(o)
    bpy.ops.mesh.primitive_plane_add(size=4000, location=(0, 2000, 0), rotation=(math.pi / 2, 0, 0))
    bpy.context.active_object.data.materials.append(me)
    bpy.ops.render.render(write_still=True)
    got = np.array(bpy.data.images.load(sc.render.filepath, check_existing=False).pixels[:]).reshape(32, 160, 4)[16, 80, 0]
    lo, hi = trans(66800, 3841 - Z_ASL0, 0, (1 + BREAK) * ALPS_TAU), trans(66800, 3841 - Z_ASL0, 0, (1 - BREAK) * ALPS_TAU)
    print(f"explicit Monviso: rendered T={got:.3f} (band {lo:.3f}..{hi:.3f})")
    assert lo - 0.01 <= got <= hi + 0.01, (got, lo, hi)
    # bake mapping: a world coloured by direction must give (x, y) = (sin az, cos az) at u = az / 360 + 0.5
    w = bpy.data.worlds.new("Dir"); w.use_nodes = True; wt = w.node_tree
    wt.links.new(wt.nodes.new("ShaderNodeTexCoord").outputs["Object"], wt.nodes["Background"].inputs["Color"])
    hz = bake_horizon(w, bpy.data.images.new("H", HZ_W, 2, alpha=True, float_buffer=True), samples=1)
    az = np.radians((np.arange(HZ_W) + 0.5) / HZ_W * 360 - 180)
    err = (np.degrees(np.arctan2(hz[:, 0], hz[:, 1]) - az) + 180) % 360 - 180   # azimuth of the (averaged) baked direction
    assert np.abs(err).max() < 1.0, f"horizon bake orientation off by {np.abs(err).max():.2f} deg"
    print("T " + ", ".join(f"{k}={v:.2f}" for k, v in _T.items()))
    print("aerial selftest ok")


if __name__ == "__main__":
    selftest()
