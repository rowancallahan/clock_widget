"""Real Cottian Alps by forced perspective (`--ext alps`).

REMOVES the built-in alps() objects (Alps_Hills0-2 and Alps_Range) and everything of theirs (meshes, materials).

The single fixed camera has no parallax, so the real mountains (Copernicus GLO-30 DEM, 40-150 km away) are replaced by a
1/SCALE-size copy 0.25-3.8 km away, scaled uniformly about the camera: every vertex lies on the same ray (azimuth, apparent
elevation incl. earth curvature and refraction k = 0.13) as the real point, so every angle is exact. The mesh is the *visible shell*:
one vertex row per ray between the foreground skyline (terrain nearer than D_NEAR = 20 km, owned by the Langhe agent) and the true
skyline, so detail goes only where it can be seen (~0.01 deg vertex pitch = 1/3 px at 2880 px / 82 deg).
Surface: Sentinel-2 L2A reflectance (July, 10-40 m) as vertex albedo; DEM normals as custom normals; procedural strata, scree and
snow fields from height / slope / aspect / curvature; clouded S2 pixels fall back to the procedural albedo.
Aerial perspective uses the REAL slant range of each vertex (attribute "Dist", km): exp(-sigma * AIR["scale"] * dist) towards the
sky-coloured horizon haze. AIR["scale"] (or env ALPS_AIR_SCALE, or the Value node "alps_air_scale" in the material) is the knob for
the effective distance of air: 1.0 = Monviso (67 km) keeps 18 % of its own light, 100 km 7 %, 2.0 doubles every distance.
"""
import math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import alps_data as D  # noqa: E402
import alps_geo as G  # noqa: E402

ZOOM = float(os.environ.get("ALPS_ZOOM", 2.5))   # telephoto: angular magnification of the range about Monviso's azimuth, base kept on the foreground skyline
PIVOT_AZ = 272.75
SCALE = 1.0 / 40.0                      # micro-Alps size; farthest vertex (150 km) 3.75 km away, inside the sun disc / cloud radius (5 km)
AIR = dict(sigma_per_km=0.026, scale=float(os.environ.get("ALPS_AIR_SCALE", 1.0)), cap=0.90, gain=1.0, shade=float(os.environ.get("ALPS_SHADE", 2.5)))
SNOW_LINE_M = 3300.0                    # mid-July snow line on neutral aspect; -300 m on north faces, -250 m in gullies (July: patches and couloirs only)


def window_span(B, obs, margin=4.0):
    """azimuth range (deg) seen through the main window from the camera, widened by margin and by Monviso +-4 deg; whole degrees"""
    th = [math.degrees(math.atan2(y - obs[1], obs[0] + B.RX / 2)) for y in (B.WIN_Y0, B.WIN_Y1)]
    lo, hi = B.WALL_AZ + min(th) - margin, B.WALL_AZ + max(th) + margin
    lo, hi = min(lo, 268.0), max(hi, 278.0)
    return max(D.AZ_ALL[0] + 1, math.floor(lo)), min(D.AZ_ALL[1] - 1, math.ceil(hi))


def _nodes(nt):
    N = nt.nodes.new
    L = nt.links.new

    def math_(op, a=None, b=None, c=None, clamp=False):
        n = N("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    def rng(v, a, b, c=0.0, d=1.0):
        n = N("ShaderNodeMapRange"); n.clamp = True; n.interpolation_type = "SMOOTHSTEP"
        for i, x in zip((1, 2, 3, 4), (a, b, c, d)):
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = x
            else:
                L(x, n.inputs[i])
        L(v, n.inputs[0])
        return n.outputs[0]

    def mulc(a, b):
        n = N("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = "MULTIPLY"; n.inputs[0].default_value = 1.0
        L(a, n.inputs[6]); L(b, n.inputs[7])
        return n.outputs[2]

    def mix(fac, a, b):
        n = N("ShaderNodeMix"); n.data_type = "RGBA"
        for i, v in ((0, fac), (6, a), (7, b)):
            if isinstance(v, (tuple, list)):
                n.inputs[i].default_value = v
            elif isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[2]

    def mixf(fac, a, b):   # scalar mix a*(1-fac) + b*fac
        n = N("ShaderNodeMix"); n.data_type = "FLOAT"
        for i, v in ((0, fac), (2, a), (3, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    def noise(vec, scale, detail=6, rough=0.55, kind="ShaderNodeTexNoise"):
        n = N(kind)
        n.inputs["Scale"].default_value = scale
        if kind == "ShaderNodeTexNoise":
            n.inputs["Detail"].default_value = detail; n.inputs["Roughness"].default_value = rough
        L(vec, n.inputs["Vector"])
        return n.outputs["Fac"] if kind == "ShaderNodeTexNoise" else n.outputs["Distance"]

    return N, L, math_, rng, mix, mixf, noise, mulc


def make_material(B, el):
    import bpy
    m = bpy.data.materials.new("Alps_Real"); m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    N, L, math_, rng, mix, mixf, noise, mulc = _nodes(nt)
    out = nt.nodes["Material Output"]

    def attr(name):
        a = N("ShaderNodeAttribute"); a.attribute_name = name
        return a
    alb, geo, dst = attr("Albedo"), attr("Geo"), attr("Dist")
    sep = N("ShaderNodeSeparateColor"); L(geo.outputs["Color"], sep.inputs[0])
    hkm, nup, north, curv = sep.outputs[0], sep.outputs[1], sep.outputs[2], geo.outputs["Alpha"]
    hm = math_("MULTIPLY", hkm, 1000.0)
    # real-scale coordinates (m): object coords x 1/SCALE, so noise sizes below are real-world sizes
    tc = N("ShaderNodeTexCoord")
    sc = N("ShaderNodeVectorMath"); sc.operation = "SCALE"; sc.inputs["Scale"].default_value = 1.0 / SCALE
    L(tc.outputs["Object"], sc.inputs[0])
    P = sc.outputs[0]
    n_big = noise(P, 1 / 400.0, 5)      # 400 m blobs
    n_mid = noise(P, 1 / 60.0, 6)       # 60 m
    n_fine = noise(P, 1 / 150.0, 3)     # soft: nothing below ~150 m (a few px at 67 km)
    slope = math_("ARCCOSINE", math_("MINIMUM", nup, 1.0))   # rad
    steep = rng(slope, math_("ADD", 0.70, math_("MULTIPLY", math_("SUBTRACT", n_mid, 0.5), 0.25)), 0.98)     # rock walls beyond ~40 deg
    scree_b = math_("MULTIPLY", rng(slope, 0.45, 0.58), math_("SUBTRACT", 1.0, rng(slope, 0.62, 0.74)))      # 26-42 deg band
    scree = math_("MULTIPLY", math_("MULTIPLY", scree_b, rng(hm, 1700.0, 2300.0)), rng(n_mid, 0.35, 0.6))
    # snow: mid-July line, lower on north faces and in gullies; steep walls shed it; patchy at the edge
    line = math_("SUBTRACT", SNOW_LINE_M, math_("ADD", math_("MULTIPLY", north, 300.0), math_("MULTIPLY", rng(curv, 0.0, 6.0), 250.0)))
    edge = math_("ADD", math_("SUBTRACT", hm, line), math_("MULTIPLY", math_("SUBTRACT", n_big, 0.5), 260.0))
    snow = math_("MULTIPLY", rng(edge, -60.0, 220.0), math_("SUBTRACT", 1.0, math_("MULTIPLY", steep, 0.85)))
    snow = math_("MULTIPLY", snow, rng(math_("ADD", n_fine, math_("MULTIPLY", n_mid, 0.5)), 0.28, 0.5))
    # rock strata: bands in real height (~25 m), warped by noise, only on rock
    ph = math_("ADD", math_("DIVIDE", hm, 24.0), math_("MULTIPLY", n_mid, 3.2))
    strata = math_("MULTIPLY", math_("ADD", math_("SINE", math_("MULTIPLY", ph, 6.2832)), 1.0), 0.5)
    rockm = math_("MAXIMUM", steep, math_("MULTIPLY", rng(hm, 2300.0, 2900.0), rng(slope, 0.35, 0.6)))
    # procedural albedo (used where Sentinel-2 is clouded; also colours the detail): forest -> meadow -> rock by height
    low, mead, rockc, scr = (0.045, 0.065, 0.030, 1), (0.11, 0.115, 0.06, 1), (0.17, 0.16, 0.15, 1), (0.27, 0.25, 0.22, 1)
    c = mix(rng(hm, 1500.0, 2000.0), low, mead)
    c = mix(rng(hm, 2200.0, 2700.0), c, rockc)
    c = mix(math_("MAXIMUM", steep, scree), c, mix(scree, rockc, scr))
    proc = c
    base = mix(alb.outputs["Alpha"], proc, alb.outputs["Color"])        # S2 where valid
    # strata modulate rock colour; scree lightens; S2 gets only a little extra snow, procedural gets all of it
    base = mix(math_("MULTIPLY", rockm, math_("MULTIPLY", rng(hm, 1800.0, 2200.0), 0.6)), base, mulc(base, mix(strata, (0.92, 0.92, 0.92, 1), (1.06, 1.06, 1.06, 1))))
    sn_amt = math_("MULTIPLY", snow, mixf(alb.outputs["Alpha"], 0.7, 0.12))
    base = mix(sn_amt, base, (1.10, 1.12, 1.18, 1))
    rough = mixf(rng(hm, 2000.0, 3000.0), 0.97, 0.82)
    rough = mixf(sn_amt, mixf(math_("MULTIPLY", n_fine, 1.0), rough, math_("SUBTRACT", rough, 0.12)), 0.42)
    bsdf = N("ShaderNodeBsdfPrincipled")
    base = mulc(base, mix(0.0, (0.80, 0.86, 1.12, 1), (0.80, 0.86, 1.12, 1)))     # blue-violet shadow side
    L(base, bsdf.inputs["Base Color"]); L(rough, bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.2
    # warm side light (the sun is behind the range, so the Sun lamp cannot reach what the camera sees; wrap-lit by hand)
    sd = B.A["sun_dir"]
    ng = N("ShaderNodeNewGeometry")
    nd = N("ShaderNodeVectorMath"); nd.operation = "DOT_PRODUCT"; nd.inputs[1].default_value = (sd.x, sd.y, sd.z)
    L(ng.outputs["Normal"], nd.inputs[0])
    k = min(1.0, max(0.0, el / 25.0))
    # low sun (behind the range): only a thin rim on ridge-lines facing it; high sun: side light
    lit = rng(nd.outputs["Value"], -0.15 + 0.6 * (1 - k), 0.7 + 0.15 * (1 - k))
    warm = (1.0, 0.45 + 0.4 * k, 0.22 + 0.5 * k, 1)                   # pink-orange at sunset, near white by day
    wem = N("ShaderNodeEmission"); wem.inputs["Strength"].default_value = 0.0
    wc = mulc(base, mix(0.0, warm, warm))
    L(wc, wem.inputs["Color"]); L(math_("MULTIPLY", lit, 0.12 + 0.75 * k), wem.inputs["Strength"])
    # shadow-side radiance of the back-lit range, set by hand (the sky's ambient light is orange at sunset and would tint it warm):
    # albedo x a fixed blue-violet shade, in the same units as the airlight (camera rays see the sky x 0.18)
    sh = N("ShaderNodeEmission")
    L(math_("MULTIPLY", mixf(lit, 1.0 - 0.45 * k, 1.0 + 0.25 * k), 0.18 * AIR["gain"] * AIR["shade"]), sh.inputs["Strength"])   # by day: lit faces brighter, shadow faces darker (faceting)
    L(mulc(base, mix(0.0, (0.42 + 0.30 * k, 0.48 + 0.34 * k, 0.85 + 0.15 * k, 1), (0.42 + 0.30 * k, 0.48 + 0.34 * k, 0.85 + 0.15 * k, 1))), sh.inputs["Color"])
    ad = N("ShaderNodeAddShader"); L(sh.outputs[0], ad.inputs[0]); L(wem.outputs[0], ad.inputs[1])
    # aerial perspective on the real slant range
    av = N("ShaderNodeValue"); av.label = av.name = "alps_air_scale"; av.outputs[0].default_value = AIR["scale"] * (1.0 - 0.30 * min(1.0, max(0.0, el / 25.0)))   # lighter haze by day
    tau = math_("MULTIPLY", math_("MULTIPLY", dst.outputs["Fac"], AIR["sigma_per_km"]), av.outputs[0])
    f = math_("MULTIPLY", math_("SUBTRACT", 1.0, math_("EXPONENT", math_("MULTIPLY", tau, -1.0))), AIR["cap"])
    lp = N("ShaderNodeLightPath")
    cam = math_("MAXIMUM", lp.outputs["Is Camera Ray"], lp.outputs["Is Transmission Ray"])
    base_t = attr("Base").outputs["Fac"]
    f = math_("MAXIMUM", f, math_("MULTIPLY", math_("SUBTRACT", 1.0, rng(base_t, 0.0, 0.2)), AIR["cap"]))   # base of the range dissolves into a haze band
    f = math_("MULTIPLY", f, cam)
    sk = N("ShaderNodeTexSky")
    sk.sky_type = "MULTIPLE_SCATTERING" if B.A["quality"] == "final" else "SINGLE_SCATTERING"
    sk.sun_disc = False; sk.sun_direction = B.A["sun_dir"]
    sk.air_density, sk.aerosol_density, sk.ozone_density = 3.0, 0.3, 1.5
    gm = N("ShaderNodeNewGeometry")
    vs = N("ShaderNodeVectorMath"); vs.operation = "MULTIPLY"; vs.inputs[1].default_value = (-1.0, -1.0, 0.0)   # incoming view dir flattened to the horizon
    L(gm.outputs["Incoming"], vs.inputs[0])
    vz = N("ShaderNodeVectorMath"); vz.operation = "ADD"; vz.inputs[1].default_value = (0.0, 0.0, 0.03)
    L(vs.outputs[0], vz.inputs[0]); L(vz.outputs[0], sk.inputs["Vector"])
    em = N("ShaderNodeEmission"); em.inputs["Strength"].default_value = 0.18 * AIR["gain"]   # camera rays see the sky x 0.18 (build_sky)
    hz = tuple(B.haze_color(el)) + (1.0,)   # scene haze colour (pale blue by day, warm at sunset): half of the airlight
    sky_c = mix(0.5, sk.outputs["Color"], hz)
    kk = min(1.0, max(0.0, el / 25.0))
    bw = N("ShaderNodeRGBToBW"); L(sky_c, bw.inputs[0])
    tint = (0.60 + 0.06 * kk, 0.64 + 0.16 * kk, 0.95 + 0.05 * kk, 1)                 # blue-violet at sunset, neutral by day
    vio = mix(0.0, tint, tint)
    gray = N("ShaderNodeCombineColor"); [L(math_("MULTIPLY", bw.outputs[0], 0.40 + 0.42 * kk), gray.inputs[i]) for i in range(3)]
    cool = mix(0.30 * (1 - kk), mulc(gray.outputs[0], vio), sky_c)       # luminance of the airlight in a cool hue, a little warm glow left
    band = mix(0.9 * kk, sky_c, hz)         # base band: the horizon sky near sunset, neutral pale blue-white by day (the sky texture is orange at midday)
    L(mix(math_("SUBTRACT", 1.0, rng(attr("Base").outputs["Fac"], 0.0, 0.2)), cool, band), em.inputs["Color"])
    ms = N("ShaderNodeMixShader")
    L(f, ms.inputs[0]); L(ad.outputs[0], ms.inputs[1]); L(em.outputs[0], ms.inputs[2])
    L(ms.outputs[0], out.inputs["Surface"])
    return m


def build_mesh(B, room, obs, data, col):
    import bpy
    A_, R_ = data["eps"].shape
    az = data["az"].astype(np.float64)
    eps = data["eps"].astype(np.float64)
    eps0 = eps[:, :1]
    az_z = PIVOT_AZ + ZOOM * (az - PIVOT_AZ)                       # telephoto: magnify width about Monviso's bearing ...
    lo_z = np.interp(az_z, az, eps0[:, 0])[:, None]                # ... and height above the foreground skyline (the base stays on the hills' skyline at its new bearing)
    eps = lo_z + ZOOM * (eps - eps0)
    th = np.radians(az_z - B.WALL_AZ)[:, None]
    rho = data["rho"].astype(np.float64) * SCALE
    ce = np.cos(eps)
    dirv = np.stack([-ce * np.cos(th), ce * np.sin(th), np.sin(eps)], -1)          # room-local unit rays (-X is out of the window)
    co = np.asarray(obs, float) + rho[..., None] * dirv
    me = bpy.data.meshes.new("Alps_Real")
    nv = A_ * R_
    me.vertices.add(nv)
    me.vertices.foreach_set("co", co.reshape(-1).astype(np.float32))
    ia, ir = np.meshgrid(np.arange(A_ - 1), np.arange(R_ - 1), indexing="ij")
    v00 = (ia * R_ + ir).ravel()
    quads = np.stack([v00, v00 + R_, v00 + R_ + 1, v00 + 1], -1)
    nf = len(quads)
    me.loops.add(4 * nf); me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", np.arange(nf, dtype=np.int32) * 4)
    me.loops.foreach_set("vertex_index", quads.reshape(-1).astype(np.int32))
    me.update(calc_edges=True)
    assert len(me.vertices) == nv and len(me.polygons) == nf
    me.polygons.foreach_set("use_smooth", np.ones(nf, bool))
    # custom normals (observer frame fwd/right/up -> room-local)
    n = data["normal"].astype(np.float64)
    uf = np.stack([-np.cos(th), np.sin(th), np.zeros_like(th)], -1)
    ur = np.stack([np.sin(th), np.cos(th), np.zeros_like(th)], -1)
    nl = n[..., 0:1] * uf + n[..., 1:2] * ur + n[..., 2:3] * np.array([0, 0, 1.0])
    me.normals_split_custom_set_from_vertices(nl.reshape(-1, 3).astype(np.float32).tolist())
    # attributes
    nenu = data["nenu"].astype(np.float64)
    geo = np.concatenate([(data["h"] / 1000.0)[..., None], nenu[..., 2:3], nenu[..., 1:2], np.maximum(data["curv"][..., None], 0.0)], -1)
    ca = me.color_attributes.new("Geo", "FLOAT_COLOR", "POINT")
    ca.data.foreach_set("color", geo.reshape(-1, 4).astype(np.float32).reshape(-1))
    rgb = col["rgb"].astype(np.float32)
    alb = np.concatenate([rgb, col["ok"][..., None].astype(np.float32)], -1)
    ca = me.color_attributes.new("Albedo", "FLOAT_COLOR", "POINT")
    ca.data.foreach_set("color", alb.reshape(-1))
    ba = me.attributes.new("Base", "FLOAT", "POINT")
    ba.data.foreach_set("value", np.tile(np.linspace(0, 1, R_, dtype=np.float32), A_))
    da = me.attributes.new("Dist", "FLOAT", "POINT")
    da.data.foreach_set("value", (data["rho"] / 1000.0).reshape(-1).astype(np.float32))
    return me


def verify(B, obj, obs, data, tol_deg=0.003):
    """Read the vertices back from Blender and compare, per azimuth column, the top-row apparent elevation and azimuth with the true
    skyline from the DEM (earth curvature + refraction). Returns max errors in deg."""
    A_, R_ = data["eps"].shape
    co = np.empty(A_ * R_ * 3, np.float32)
    obj.data.vertices.foreach_get("co", co)
    v = co.reshape(A_, R_, 3).astype(np.float64) - np.asarray(obs)
    th = np.degrees(np.arctan2(v[..., 1], -v[..., 0]))
    az_m = B.WALL_AZ + th
    el_m = np.degrees(np.arctan2(v[..., 2], np.hypot(v[..., 0], v[..., 1])))
    az_z = PIVOT_AZ + ZOOM * (data["az"] - PIVOT_AZ)
    e0 = data["eps"][:, :1].astype(np.float64)
    eps_z = np.interp(az_z, data["az"], e0[:, 0])[:, None] + ZOOM * (data["eps"] - e0)
    d_az = np.abs(az_m - az_z[:, None]).max()
    d_el_top = np.abs(el_m[:, -1] - np.degrees(eps_z[:, -1])).max()
    # independent check of the skyline itself, from the DEM along each azimuth (coarser step) vs the mesh top row
    m = G.corrected_dem()
    sel = np.arange(0, A_, 7)
    el_true, _, _ = G.skyline(m, float(data["h0"]), data["az"][sel], dd=40.0)
    d_sky = np.abs(el_true - np.degrees(data["eps"][sel, -1])).max()   # true skyline vs the unzoomed shell top row (ZOOM only remaps it)
    rng_ratio = np.linalg.norm(v, axis=-1) / (data["rho"] * SCALE)
    print(f"alps verify: max azimuth error {d_az:.5f} deg, top-row elevation vs shell {d_el_top:.5f} deg, vs independent skyline {d_sky:.4f} deg, range ratio {rng_ratio.min():.6f}..{rng_ratio.max():.6f}")
    assert d_az < tol_deg and d_el_top < tol_deg and d_sky < 0.02 and abs(rng_ratio - 1).max() < 1e-4
    return dict(az=d_az, el_top=d_el_top, skyline=d_sky)


_GAIN_DONE = False


def apply(B, room, el, az):
    import bpy
    for o in [o for o in bpy.data.objects if o.name.startswith("Alps_Hills") or o.name == "Alps_Range"]:   # built-in alps()
        me, mats = o.data, list(o.data.materials)
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
        for mt in mats:
            bpy.data.materials.remove(mt)
    global _GAIN_DONE
    assert not _GAIN_DONE, "alps.apply ran twice: the exterior gain would be applied twice"
    _GAIN_DONE = True
    if "aerial" in B.A["ext"].split(","):   # aerial.py (which skips Alps_*) shows the sky and everything else x AERIAL_GAIN: keep the range's radiance in step
        AIR["gain"] = float(os.environ.get("AERIAL_GAIN", 2.0))
    v_, _ = B.solve_camera()
    obs = (v_[0], v_[1], v_[2] if len(v_) == 6 else B.EYE_Z)       # the camera position in room coordinates
    fine = window_span(B, obs)
    print(f"alps: fine azimuth range {fine}, observer {tuple(round(x, 3) for x in obs)} room-local, scale 1/{1 / SCALE:.0f}")
    data = D.shell_data(fine)
    col = D.colour_data(fine)
    assert data["eps"].shape[:2] == col["rgb"].shape[:2]
    me = build_mesh(B, room, obs, data, col)
    o = B.new_obj("Alps_Real", me, room)
    o.data.materials.append(make_material(B, el))
    o.visible_shadow = o.visible_diffuse = o.visible_glossy = False     # a backdrop: it must not shade or light the room or the near scene
    o["alps"] = True      # aerial.py skips objects with this property (and names starting Alps_): its haze and gain must not stack on ours
    o["air_scale"] = AIR["scale"]
    o["scale"] = SCALE
    assert not any(n.bl_idname == "ShaderNodeGroup" for n in o.data.materials[0].node_tree.nodes), "an aerial node group is already in the Alps material"
    if os.environ.get("ALPS_VERIFY", "1") == "1":
        verify(B, o, obs, data)
    return o
