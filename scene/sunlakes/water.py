"""Park Lake water surface and the shoreline wetness band (Cycles). Interface for build.py: water.apply(scene, lake_obj, season).

What it does:
  * Material "SL_Water" on the lake plane: an opaque turbid-lake approximation. Principled BSDF, IOR 1.333 (dielectric Fresnel: ~2 % head-on,
    60-90 % at the 0.1-2 deg grazing angles of the 300 m - 2 km lake band), base colour = the light scattered back out of the slightly turbid,
    green-blue water body (DEPTH_RGB, linear albedo ~4 %), which Principled weights by (1 - Fresnel). No transmission: the DEM is flat at the
    lake level (no lake bed), so a refracting plane would only see the void.
  * Waves: three independent noise fields in world metres (waves ~2 m, ripples ~0.4 m) are the slopes of the surface in units of the rms slope sigma. They live on the
    lake, not on the screen, so they shrink with distance by themselves. At a grazing view only facets that lean to the eye are visible, in proportion to
    that lean, which turns a Gaussian slope into a Rayleigh one = the length of two Gaussians: that is why the lake mirrors the sky 5-10 deg up and not the horizon.
    Ripples under ~0.1 m are GGX roughness.
  * Wind: sigma goes from SIG_SLICK (calm, mirrors the cliffs, dark) to SIG_RUFFLED (mirrors the sky, light). The calm areas are the ones the user likes (SLICKS, the photo's
    places), with wide frayed edges; ~24 m gusts and ~7 m wave groups modulate the rest (the short dashes).
  * Time: set_phase(p) or animate(), a loop of LOOP_S = 64 s. Waves, wave groups and gusts drift at natural speed and repeat every 16 s like the reeds: two copies half a loop
    apart, cross-faded (each jumps back at weight 0). The calm areas drift, stretch, open and close over the 64 s. Phase 1 is exactly phase 0. No OSL, no script nodes.
  * Sun glitter comes from the Sun lamp on these facets. From the photo camera it cannot appear in July: at 13:00 the sun is 64 deg up and a facet would have to lean ~57 deg.
  * The reflection of the cliffs and the sky is real (Cycles glossy rays): the sky through the SL_Sky world (sky_tod.py), the cliffs through
    their own materials, hazed by SL_Aerial on glossy rays.
  * Shoreline wetness band: every Principled BSDF in the materials of objects TERRAIN_OBJS (default "Terrain" plus any object with
    o["sl_shore"] = 1) is darkened (x 0.45, wet silt/rock) and made glossier (roughness -> 0.15) within WET_H above the water line, with a
    noisy upper edge (+-4 cm, wave run-up / damp soil). Idempotent (material flag "sl_wet").
  * The lake plane is raised by Z_LIFT (3 cm) above the DEM lake surface so the two coplanar surfaces do not z-fight.

Season does not change the water.
"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DEPTH_RGB = (0.034, 0.045, 0.039)      # linear albedo of the water body (slightly turbid, blue-green)
WIND_AZ = 245.0                        # wind FROM (deg); ripple crests run across it
WAVE_S, LOOP_S = 16.0, 64.0            # s: waves and gusts repeat with the reeds' 16 s loop, the calm patches over four of them; the whole lake loops in LOOP_S
SIG_RUFFLED, SIG_SLICK, GROUPS = 0.065, 0.009, (0.25, 0.50)      # rms wave slope under a light breeze / in a slick; relative swing of the slope with the gusts
ROUGH_RUFFLED, ROUGH_SLICK = 0.14, 0.06
SLICKS = [(345, 401.8, 112, 3.0), (300, 408.6, 36, 1.3), (225, 397.5, 50, 1.6), (280, 390.0, 190, 3.8)]   # calm areas at phase 0, photo px: centre x, y, half width, half height
EDGE, FRAY, DRIFT, GUST_V = (2.1, 0.0), 0.85, 9.0, 2.2   # calm ramp over the ellipse (1 = its outline), how ragged; m, how far the calm areas wander (up to ~1 m/s); m/s
NOISE_GAIN = 7.0                       # Blender's noise (mean 0.5) -> std ~1
WET_H, WET_DARK, WET_ROUGH = 0.30, 0.45, 0.15
Z_LIFT = 0.03
TERRAIN_OBJS = ("Terrain",)


def _N(nt):
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "exterior"))
    import sky
    return sky._N(nt)


def water_material():
    import bpy
    m = bpy.data.materials.get("SL_Water")
    if m:
        return m
    m = bpy.data.materials.new("SL_Water"); nt = m.node_tree; nt.nodes.clear(); N = _N(nt); L = nt.links.new
    mul, add, sub = (lambda a, b, o=o: N.math(o, a, b) for o in ("MULTIPLY", "ADD", "SUBTRACT"))
    geo = N.node("ShaderNodeNewGeometry"); pos = geo.outputs["Position"]; view = geo.outputs["Incoming"]
    ph = N.node("ShaderNodeValue"); ph.name = ph.label = "SL_Phase"; ph.outputs[0].default_value = 0.0; phase = N.math("FRACT", ph.outputs[0]); wn = N.node("ShaderNodeValue"); wn.name = wn.label = "SL_Waves"; wn.outputs[0].default_value = 0.0; fast = N.math("FRACT", add(add(mul(phase, LOOP_S / WAVE_S), wn.outputs[0]), 8.0))
    taus = (fast, N.math("FRACT", add(fast, 0.5))); wts = [N.math("SINE", mul(t, math.pi)) for t in taus]     # two copies half a loop apart; each jumps back while its weight is 0; w0^2 + w1^2 = 1
    a = math.radians(90 - WIND_AZ + 180); wind = (math.cos(a), math.sin(a))

    def noise(p, wl, detail, rough, stretch, off):
        """Three independent noises (colour, mean 0, std ~1) of wavelength wl along the wind and wl * stretch across it."""
        mp = N.node("ShaderNodeMapping", vector_type="TEXTURE"); mp.inputs["Rotation"].default_value = (0, 0, a); mp.inputs["Scale"].default_value = (wl, wl * stretch, 1.0); L(p, mp.inputs[0])
        n = N.node("ShaderNodeTexNoise", noise_dimensions="2D"); n.inputs["Scale"].default_value = 1.0; n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = detail, rough
        L(N.vmath("ADD", mp.outputs[0], (off, 1.7 * off, 0)).outputs[0], n.inputs["Vector"])
        v = N.vmath("SCALE", N.vmath("SUBTRACT", n.outputs["Color"], (0.5, 0.5, 0.5)).outputs[0]); v.inputs["Scale"].default_value = NOISE_GAIN; return v.outputs[0]

    def moving(speed, off, **k):
        """The same field drifting downwind at `speed` (m/s), closed over WAVE_S by cross-fading the two copies."""
        out = None
        for i, (t, w) in enumerate(zip(taus, wts)):
            s = N.vmath("SCALE", (wind[0] * speed * WAVE_S, wind[1] * speed * WAVE_S, 0.0)); L(sub(t, 0.5), s.inputs["Scale"])
            v = N.vmath("SCALE", noise(N.vmath("SUBTRACT", pos, s.outputs[0]).outputs[0], off=off + 31.0 * i, **k)); L(w, v.inputs["Scale"])
            out = v.outputs[0] if out is None else N.vmath("ADD", out, v.outputs[0]).outputs[0]
        return out
    xyz = lambda v: (lambda n: (L(v, n.inputs[0]), n.outputs)[1])(N.node("ShaderNodeSeparateXYZ"))
    # calm areas: ellipses given in photo pixels, i.e. fixed places on the lake (position -> pixel through camera.json), looked up at a position that drifts and
    # stretches slowly; every slow term is 0 at phase 0. Edges: a wide ramp, frayed by lake-fixed noise and by the gusts
    import json
    from mathutils import Euler
    slow = mul(phase, 2 * math.pi); sn, cs = N.math("SINE", slow), mul(sub(1.0, N.math("COSINE", slow)), 0.5)
    n1, n2 = xyz(noise(pos, wl=60.0, detail=2.0, rough=0.5, stretch=0.7, off=2.0)), xyz(noise(pos, wl=14.0, detail=6.0, rough=0.65, stretch=0.5, off=9.0))
    along, across = mul(mul(sn, DRIFT), add(1.0, mul(n1[0], 0.5))), mul(mul(cs, DRIFT), mul(n1[1], 0.8))
    dv = N.node("ShaderNodeCombineXYZ"); L(sub(mul(along, wind[0]), mul(across, wind[1])), dv.inputs[0]); L(add(mul(along, wind[1]), mul(across, wind[0])), dv.inputs[1])
    j = json.load(open(os.path.join(HERE, "data", "camera.json"))); R = Euler([math.radians(v) for v in j["blender_rotation_euler_xyz_deg"]]).to_matrix()
    q = N.vmath("SUBTRACT", N.vmath("SUBTRACT", pos, dv.outputs[0]).outputs[0], tuple(j["position"])).outputs[0]
    cx, cy, cz = (N.vmath("DOT_PRODUCT", q, tuple(R.col[i])).outputs["Value"] for i in range(3)); dep = N.math("MAXIMUM", mul(cz, -1.0), 5.0)
    px, py = add(640.0, mul(N.math("DIVIDE", cx, dep), j["f_px"])), sub(426.5, mul(N.math("DIVIDE", cy, dep), j["f_px"]))
    gust = xyz(moving(GUST_V, 11.0, wl=24.0, detail=5.0, rough=0.65, stretch=0.6)); calm = 0.0
    fray = add(add(mul(n2[0], FRAY), mul(gust[0], 0.25)), mul(mul(n1[2], sn), 0.6))                              # last term: patches open and close
    for x0, y0, a_, b_ in SLICKS:
        e = add(N.math("POWER", N.math("DIVIDE", sub(px, x0), a_), 2.0), N.math("POWER", N.math("DIVIDE", sub(py, y0), b_), 2.0))
        calm = N.math("MAXIMUM", calm, N.ramp(add(e, fray), *EDGE))
    passing = mul(N.ramp(add(n1[0], mul(gust[0], 0.4)), 1.0, 2.2), mul(cs, 0.7))                                  # small lulls that come and go; none at phase 0
    ruff = sub(1.0, N.math("MAXIMUM", mul(calm, N.ramp(cz, -60.0, -90.0)), passing))
    grp = xyz(moving(1.1, 21.0, wl=7.0, detail=3.0, rough=0.6, stretch=0.6))                                  # wave groups: the short dashes, smaller with distance
    sig = add(SIG_SLICK, mul(mul(ruff, SIG_RUFFLED - SIG_SLICK), N.math("MAXIMUM", add(1.0, add(mul(gust[1], GROUPS[0]), mul(grp[0], GROUPS[1]))), 0.1)))
    # wave slopes in units of sigma: three independent fields, waves of ~2 m and ripples of ~0.4 m
    wv, rp = moving(1.6, 3.0, wl=1.8, detail=2.0, rough=0.55, stretch=2.2), moving(0.6, 5.0, wl=0.4, detail=2.0, rough=0.5, stretch=2.5)
    s1, s2 = N.vmath("SCALE", wv), N.vmath("SCALE", rp); s1.inputs["Scale"].default_value, s2.inputs["Scale"].default_value = 0.8, 0.6
    g = xyz(N.vmath("ADD", s1.outputs[0], s2.outputs[0]).outputs[0]); vz = xyz(view)[2]; graz = N.ramp(vz, 0.35, 0.08)
    # at a grazing view only facets that lean to the eye are seen, in proportion to that lean: a Gaussian slope seen this way is Rayleigh distributed = the length of two Gaussians
    lean = N.math("SQRT", add(mul(g[0], g[0]), mul(mul(g[1], g[1]), graz))); steep = mul(g[0], sub(1.0, graz)); toward = mul(sig, add(mul(lean, graz), steep)); side = mul(sig, g[2])
    hv = N.vmath("NORMALIZE", N.vmath("MULTIPLY", view, (1.0, 1.0, 0.0)).outputs[0]).outputs[0]; sv = N.vmath("CROSS_PRODUCT", hv, (0.0, 0.0, 1.0)).outputs[0]
    t1, t2 = N.vmath("SCALE", hv), N.vmath("SCALE", sv); L(toward, t1.inputs["Scale"]); L(side, t2.inputs["Scale"])
    nrm = N.vmath("NORMALIZE", N.vmath("ADD", N.vmath("ADD", t1.outputs[0], t2.outputs[0]).outputs[0], (0.0, 0.0, 1.0)).outputs[0]).outputs[0]
    bs = N.node("ShaderNodeBsdfPrincipled"); bs.inputs["Base Color"].default_value = (*DEPTH_RGB, 1); bs.inputs["IOR"].default_value = 1.333; bs.inputs["Specular IOR Level"].default_value = 0.5
    L(add(ROUGH_SLICK, mul(ruff, ROUGH_RUFFLED - ROUGH_SLICK)), bs.inputs["Roughness"]); L(nrm, bs.inputs["Normal"])   # ripples under ~0.1 m
    L(bs.outputs[0], N.node("ShaderNodeOutputMaterial").inputs[0])
    return m


def set_phase(phase, waves=None):
    """Water state at phase 0..1 of the LOOP_S loop (phase 1 = phase 0). waves=0..1 sets the ripples on their own (0 = the same ripples in every still, for crossfaded stills);
    None: they follow the phase, LOOP_S / WAVE_S times as fast."""
    import bpy
    w = bpy.data.materials["SL_Water"].node_tree.nodes["SL_Waves"].outputs[0]; w.default_value = 0.0 if waves is None else float(waves) - (float(phase) % 1.0) * LOOP_S / WAVE_S
    bpy.data.materials["SL_Water"].node_tree.nodes["SL_Phase"].outputs[0].default_value = float(phase)


def animate(frames=1920):
    """Drive the phase by the scene frame: a loop of `frames` frames (1920 = 64 s at 30 fps, four loops of the reeds)."""
    import bpy
    d = bpy.data.materials["SL_Water"].node_tree.nodes["SL_Phase"].outputs[0].driver_add("default_value").driver; d.expression = f"frame / {float(frames)}"; assert d.is_simple_expression


def wet_band(mats, level):
    """Darken and gloss every Principled BSDF of mats within WET_H above the water line `level` (z, m)."""
    import bpy
    n = 0
    for m in mats:
        if m is None or not m.use_nodes or m.get("sl_wet"):
            continue
        nt = m.node_tree; N = _N(nt); L = nt.links.new
        bsdfs = [b for b in nt.nodes if b.bl_idname == "ShaderNodeBsdfPrincipled"]
        if not bsdfs:
            continue
        pos = N.node("ShaderNodeNewGeometry").outputs["Position"]
        z = N.node("ShaderNodeSeparateXYZ"); L(pos, z.inputs[0])
        nn = N.node("ShaderNodeTexNoise", noise_dimensions="2D"); nn.inputs["Scale"].default_value = 1.5; L(pos, nn.inputs["Vector"])
        zz = N.math("SUBTRACT", N.math("SUBTRACT", z.outputs["Z"], level), N.math("MULTIPLY", N.math("SUBTRACT", nn.outputs["Fac"], 0.5), 0.08))
        w = N.ramp(zz, WET_H, 0.0)                                   # 1 at the water line .. 0 at WET_H above
        for b in bsdfs:
            for name, wet in (("Base Color", WET_DARK), ("Roughness", WET_ROUGH)):
                s = b.inputs[name]
                if name == "Base Color":
                    mx = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); L(w, mx.inputs[0])
                    mx.inputs[7].default_value = (wet, wet, wet * 1.02, 1)
                    if s.is_linked:
                        L(s.links[0].from_socket, mx.inputs[6])
                    else:
                        mx.inputs[6].default_value = s.default_value
                    L(mx.outputs[2], s)
                else:
                    mx = N.node("ShaderNodeMix", data_type="FLOAT"); L(w, mx.inputs[0]); mx.inputs[3].default_value = wet
                    if s.is_linked:
                        L(s.links[0].from_socket, mx.inputs[2])
                    else:
                        mx.inputs[2].default_value = s.default_value
                    L(mx.outputs[0], s)
        m["sl_wet"] = 1; n += 1
    return n


def apply(S, lk, season="july"):
    """Lake plane lk: SL_Water material, lifted Z_LIFT; wetness band on the shore materials. Returns a small state dict."""
    import bpy
    assert season in ("photo", "july"), season
    assert lk.type == "MESH", lk
    if not lk.get("sl_lifted"):
        lk.location.z += Z_LIFT; lk["sl_lifted"] = 1
    lk.data.materials.clear(); lk.data.materials.append(water_material())
    level = lk.matrix_world.translation.z
    shore = [o for o in S.objects if o.type == "MESH" and (o.name in TERRAIN_OBJS or o.get("sl_shore"))]
    nw = wet_band({m for o in shore for m in o.data.materials}, level)
    return {"lake_z": round(level, 3), "wet_materials": nw, "shore_objects": [o.name for o in shore]}
