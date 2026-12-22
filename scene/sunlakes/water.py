"""Park Lake water surface and the shoreline wetness band (Cycles). Interface for build.py: water.apply(scene, lake_obj, season).

What it does:
  * Material "SL_Water" on the lake plane: an opaque turbid-lake approximation. Principled BSDF, IOR 1.333 (dielectric Fresnel: ~2 % head-on,
    60-90 % at the 0.1-2 deg grazing angles of the 300 m - 2 km lake band), base colour = the light scattered back out of the slightly turbid,
    green-blue water body (DEPTH_RGB, linear albedo ~4 %), which Principled weights by (1 - Fresnel). No transmission: the DEM is flat at the
    lake level (no lake bed), so a refracting plane would only see the void.
  * Fine wind ripples (procedural normal map, world xy in metres): capillary ripples ~3-8 cm and wavelets ~0.3-1.2 m, elongated across a
    light WSW breeze (WIND_AZ, ~1.5 m/s), modulated by ~60-250 m "cat's-paw" patches vs glassy slicks (SLICK) -> the light/dark streaks of the
    photo's lake band.
  * Distance prefilter (stable at 64 spp): beyond NEAR1 the single ripples are smaller than a pixel. What the eye gets at 1-3 deg grazing angle is the facets that
    lean towards it (the others are hidden behind crests), so the normal is tilted towards the viewer by TILT_RUFFLED (0.052 rad, about the rms slope of a light
    breeze on a short fetch): they mirror the sky ~7-10 deg up at ~50 % Fresnel reflectance, the photo's lake / sky ratio (0.44). The spread of the facets is a GGX
    roughness. Glassy slicks are nearly level mirrors: they show the dark far wall, i.e. the photo's dark streaks. Wave groups (3-30 m) modulate the tilt: the grain.
  * SLICKS: the calm patches the photo shows (rows / columns of the photo, fixed on the lake): the dark streaks at y 398-410 and the sheltered strip under the far bank.
    The rest of the pattern is noise.
  * The reflection of the cliffs and the sky is real (Cycles glossy rays): the sky through the SL_Sky world (sky_tod.py), the cliffs through
    their own materials, hazed by SL_Aerial on glossy rays.
  * Shoreline wetness band: every Principled BSDF in the materials of objects TERRAIN_OBJS (default "Terrain" plus any object with
    o["sl_shore"] = 1) is darkened (x 0.45, wet silt/rock) and made glossier (roughness -> 0.15) within WET_H above the water line, with a
    noisy upper edge (+-4 cm, wave run-up / damp soil). Idempotent (material flag "sl_wet").
  * The lake plane is raised by Z_LIFT (3 cm) above the DEM lake surface so the two coplanar surfaces do not z-fight.

Check against the photo (ref y 385-425, the lake at 300 m - 2 km): out/look/water_check.png (out/look/run_previews.sh, then out/look/checks.py).
Season does not change the water (the photo's spring lake and July lake look alike; July has more cat's-paws: same model).
"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DEPTH_RGB = (0.034, 0.045, 0.039)      # linear albedo of the water body (slightly turbid, blue-green)
WIND_AZ = 245.0                        # wind FROM (deg); ripple crests run across it
RIP_ROUGH_NEAR, ROUGH_RUFFLED, ROUGH_SLICK = 0.03, 0.22, 0.07
TILT_RUFFLED, TILT_SLICK, TILT_GROUPS = 0.055, 0.008, 0.080      # rad; groups: amplitude of the modulation by wave groups
SLICKS = [(345, 401.8, 112, 3.0), (300, 408.6, 36, 1.3), (225, 397.5, 50, 1.6), (280, 390.0, 190, 3.8)]   # photo px: centre x, y, half width, half height
NEAR0, NEAR1 = 10.0, 55.0             # ripple normals fade out between these distances (m) -> roughness takes over
SLICK = 0.24                           # share of the surface that is slick (glassy)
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
    geo = N.node("ShaderNodeNewGeometry"); pos = geo.outputs["Position"]
    d = N.node("ShaderNodeCameraData").outputs["View Distance"]
    near = N.ramp(d, NEAR1, NEAR0)                                  # 1 close to the camera, 0 beyond NEAR1

    def noise(scale, detail, rough, stretch, rot, off=(0, 0, 0), dim="2D"):
        mp = N.node("ShaderNodeMapping", vector_type="POINT")
        mp.inputs["Rotation"].default_value = (0, 0, rot); mp.inputs["Scale"].default_value = stretch; mp.inputs["Location"].default_value = off
        L(pos, mp.inputs[0])
        nn = N.node("ShaderNodeTexNoise", noise_dimensions=dim)
        nn.inputs["Scale"].default_value, nn.inputs["Detail"].default_value, nn.inputs["Roughness"].default_value = scale, detail, rough
        L(mp.outputs[0], nn.inputs["Vector"])
        return nn.outputs["Fac"]
    rot = math.radians(90 - WIND_AZ)                                 # mapping x axis along the wind
    # patches: cat's-paws (ruffled) vs slicks, ~60-250 m, elongated downwind
    patch = noise(1 / 150.0, 3, 0.55, (1.0, 2.2, 1.0), rot, (13.0, 7.0, 0.0))
    ruff = N.ramp(patch, SLICK - 0.06, SLICK + 0.06)                 # 0 slick .. 1 ruffled
    # ripple heights (m): wavelets ~0.3-1.2 m, capillaries ~3-8 cm; crests across the wind (stretched along it in the noise domain = across)
    h1 = noise(1 / 0.6, 4, 0.5, (1.0, 3.0, 1.0), rot)
    h2 = noise(1 / 0.05, 3, 0.45, (1.0, 2.5, 1.0), rot + 0.3, (3.1, 1.7, 0))
    amp = N.math("MULTIPLY", N.math("ADD", 0.25, N.math("MULTIPLY", ruff, 0.75)), near)
    b1 = N.node("ShaderNodeBump"); b1.inputs["Distance"].default_value = 0.010
    L(N.math("MULTIPLY", h1, amp), b1.inputs["Height"])
    b2 = N.node("ShaderNodeBump"); b2.inputs["Distance"].default_value = 0.0012
    L(N.math("MULTIPLY", h2, amp), b2.inputs["Height"]); L(b1.outputs[0], b2.inputs["Normal"])
    for b in (b1, b2):
        b.inputs["Strength"].default_value = 1.0
    # the photo's slicks: position -> photo pixel (camera.json), ellipses with ragged ends
    import json
    from mathutils import Euler
    j = json.load(open(os.path.join(HERE, "data", "camera.json"))); R = Euler([math.radians(v) for v in j["blender_rotation_euler_xyz_deg"]]).to_matrix()
    q = N.vmath("SUBTRACT", pos, tuple(j["position"])).outputs[0]
    cx, cy, cz = (N.vmath("DOT_PRODUCT", q, tuple(R.col[i])).outputs["Value"] for i in range(3)); dep = N.math("MAXIMUM", N.math("MULTIPLY", cz, -1.0), 5.0)
    px, py = N.math("ADD", 640.0, N.math("MULTIPLY", N.math("DIVIDE", cx, dep), j["f_px"])), N.math("SUBTRACT", 426.5, N.math("MULTIPLY", N.math("DIVIDE", cy, dep), j["f_px"]))
    cmb = N.node("ShaderNodeCombineXYZ"); L(N.math("MULTIPLY", px, 1 / 26.0), cmb.inputs[0]); L(N.math("MULTIPLY", py, 0.9), cmb.inputs[1])
    rag = N.node("ShaderNodeTexNoise", noise_dimensions="2D"); rag.inputs["Scale"].default_value, rag.inputs["Detail"].default_value = 1.0, 7.0; L(cmb.outputs[0], rag.inputs["Vector"])
    front = N.ramp(cz, -60.0, -90.0); calm = 0.0
    for x0, y0, a, b in SLICKS:
        e = N.math("ADD", N.math("POWER", N.math("DIVIDE", N.math("SUBTRACT", px, x0), a), 2.0), N.math("POWER", N.math("DIVIDE", N.math("SUBTRACT", py, y0), b), 2.0))
        calm = N.math("MAXIMUM", calm, N.ramp(N.math("ADD", e, N.math("MULTIPLY", N.math("SUBTRACT", rag.outputs["Fac"], 0.5), 3.6)), 1.25, 0.55))
    ruff_far = N.math("MULTIPLY", ruff, N.math("SUBTRACT", 1.0, N.math("MULTIPLY", calm, front)))
    # far normal: tilted towards the viewer, modulated by wave groups; near: ripple normals on a near mirror
    grp = N.math("ADD", N.math("SUBTRACT", noise(1 / 14.0, 5, 0.65, (1.0, 1.6, 1.0), rot, (5.0, 2.0, 0.0)), 0.5), N.math("MULTIPLY", N.math("SUBTRACT", noise(1 / 90.0, 3, 0.5, (1.0, 1.8, 1.0), rot, (1.0, 9.0, 0.0)), 0.5), 0.7))
    gc = N.node("ShaderNodeCombineXYZ"); L(N.math("MULTIPLY", px, 1 / 3.0), gc.inputs[0]); L(N.math("MULTIPLY", py, 1.1), gc.inputs[1])   # wave trains seen edge-on: short, one row high
    gn = N.node("ShaderNodeTexNoise", noise_dimensions="2D"); gn.inputs["Scale"].default_value, gn.inputs["Detail"].default_value = 1.0, 2.0; L(gc.outputs[0], gn.inputs["Vector"])
    grp = N.math("ADD", grp, N.math("MULTIPLY", N.math("SUBTRACT", gn.outputs["Fac"], 0.5), N.math("MULTIPLY", front, 1.6)))
    tilt = N.math("ADD", TILT_SLICK, N.math("MULTIPLY", ruff_far, N.math("ADD", TILT_RUFFLED - TILT_SLICK, N.math("MULTIPLY", grp, 2 * TILT_GROUPS))))
    hv = N.vmath("NORMALIZE", N.vmath("MULTIPLY", geo.outputs["Incoming"], (1.0, 1.0, 0.0)).outputs[0]).outputs[0]
    gz = N.node("ShaderNodeSeparateXYZ"); L(geo.outputs["Incoming"], gz.inputs[0]); graz = N.ramp(gz.outputs["Z"], 0.35, 0.08)   # only grazing views hide the far sides of the waves
    sc = N.vmath("SCALE", hv); L(N.math("MULTIPLY", N.math("MAXIMUM", tilt, 0.004), N.math("MULTIPLY", graz, N.math("SUBTRACT", 1.0, near))), sc.inputs["Scale"])
    nrm = N.vmath("NORMALIZE", N.vmath("ADD", b2.outputs[0], sc.outputs[0]).outputs[0]).outputs[0]
    far_r = N.math("ADD", ROUGH_SLICK, N.math("MULTIPLY", ruff_far, ROUGH_RUFFLED - ROUGH_SLICK))
    r = N.node("ShaderNodeMix", data_type="FLOAT"); L(near, r.inputs[0]); L(far_r, r.inputs[2]); r.inputs[3].default_value = RIP_ROUGH_NEAR
    bs = N.node("ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = (*DEPTH_RGB, 1); bs.inputs["IOR"].default_value = 1.333
    bs.inputs["Specular IOR Level"].default_value = 0.5
    L(r.outputs[0], bs.inputs["Roughness"]); L(nrm, bs.inputs["Normal"])
    out = N.node("ShaderNodeOutputMaterial"); L(bs.outputs[0], out.inputs[0])
    return m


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
