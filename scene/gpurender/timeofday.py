# Move a scene built ONCE (build.py --time 15:00) to any time of day by changing only the sun and the sky (persistent data: no rebuild).
# Everything build.py derives from the sun elevation/azimuth is re-derived here with the same formulas:
#   sky node sun direction (world + aerial-perspective haze nodes), Sun lamp (direction, power, colour), sun disc, distant ridges (tint, glow),
#   desk lamp (on below 8 deg, like build.py), view exposure. The camera, geometry, materials and seeds are never touched.
# Beyond build.py (which only knew daylight): below -3 deg the sky model is clamped like build.py does, so the sky radiance (world, haze nodes,
# ridges) is faded by sky_fade(el) so that night is dark, and the exposure is a smooth function of elevation (no step at 3 / 20 deg).
import bpy, sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # scene/
import build as B
from gpurender import sun
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exterior"))   # scene/exterior: nightsky (the one night model), stars
import nightsky

_orig = {}   # pointer -> original values captured on the first apply of this session


def sky_fade(el):
    """World-light (room fill, ground) fade: nightsky.room_fade. The camera-ray sky and the Alps / aerial emitters follow nightsky.night_fade (see apply)."""
    return nightsky.room_fade(el)


def lamp_on(el):
    return el < 8      # build.py: lamp_light() and the bulb emission


def exposure(el):
    """build.py's steps (1.8 night, 0.8 day, 1.0 high sun) as a continuous curve (EV)."""
    return float(np.interp(el, [-3, 0, 3, 20, 24], [1.8, 1.8, 0.8, 0.8, 1.0]))


def sun_power(el):
    return 6.0 * max(0.0, math.sin(math.radians(el))) ** 0.6 if el > 0 else 0.0


def blend_weight(el_t, el_a, el_b, min_t, a_min, b_min):
    """Weight of frame b in the in-between minute: linear in time while both frames are in daylight, linear in sky radiance when the sky fades
    (a time-linear crossfade of a sky that darkens by decades would stay far too bright)."""
    fa, fb, ft = sky_fade(el_a), sky_fade(el_b), sky_fade(el_t)
    w = (min_t - a_min) / (b_min - a_min) if abs(fa - fb) < 0.05 else (ft - fa) / (fb - fa)
    assert -1e-9 <= w <= 1 + 1e-9, (w, el_t, el_a, el_b)
    return min(max(w, 0.0), 1.0)


def apply(S, p, interior_only=False):
    """p: sun.position() dict (or 'HH:MM'). Returns the state written to frames.json.
    interior_only: the scene may have no B.hazify haze (exterior/aerial.py strips it and bakes its own airlight for the build time);
    only for renders of the room (live/dial.py relight layers), never for plates."""
    p = sun.at(p) if isinstance(p, str) else p
    az, el = p["az"], p["el"]
    f = sky_fade(el)
    sv_sky, sv = B.sun_vec(max(el, -3), az), B.sun_vec(el, az)
    nts = [S.world.node_tree] + [m.node_tree for m in bpy.data.materials if m.node_tree]
    nsky = nhaze = 0
    for nt in nts:
        for n in nt.nodes:
            if n.bl_idname == "ShaderNodeTexSky":
                n.sun_direction = sv_sky; nsky += 1
            elif n.bl_idname == "ShaderNodeEmission" and n.inputs["Color"].links and n.inputs["Color"].links[0].from_node.bl_idname == "ShaderNodeTexSky":
                k = n.as_pointer(); b = _orig.setdefault(k, n.inputs["Strength"].default_value)   # hazify() distance haze
                n.inputs["Strength"].default_value = b * f; nhaze += 1
    assert nsky >= 2 and (nhaze >= 1 or interior_only), (nsky, nhaze)
    bg = S.world.node_tree.nodes["Background"]; b = _orig.setdefault(bg.as_pointer(), bg.inputs["Strength"].default_value); bg.inputs["Strength"].default_value = b * f
    # one night model: Background x f scales the world light (room fill, ground); the camera-ray sky and the sun aureole get nf / f on top, so camera sky = base x nf
    nf = nightsky.night_fade(el); wn = S.world.node_tree.nodes
    for nm_, sock in (("CamTone", "Scale"), ("SunVisK", 1)):
        sk = wn[nm_].inputs[sock]; b0 = _orig.setdefault(sk.as_pointer(), sk.default_value); sk.default_value = b0 * nf / f
        assert abs(bg.inputs["Strength"].default_value * sk.default_value - b * b0 * nf) <= 1e-9 * max(1.0, b * b0), (nm_, el)
    n_em = 0
    for nt in [g for g in bpy.data.node_groups if g.name.startswith("Aerial")] + [m.node_tree for m in bpy.data.materials if m.name.startswith("Alps_") and m.node_tree]:
        for n in nt.nodes:
            if n.name.startswith("NightFade") and n.bl_idname == "ShaderNodeMath":
                n.inputs[1].default_value = nf; n_em += 1
            elif "nf_base" in n.keys():
                (n.inputs["Strength"] if n.bl_idname == "ShaderNodeEmission" else n.inputs["Emission Strength"]).default_value = n["nf_base"] * nf; n_em += 1
    assert n_em >= 4, n_em
    L = S.objects["Sun"]; ld = L.data
    ld.energy = sun_power(el); kk = min(1, max(0, el / 25.0)); kk = kk * kk * (3 - 2 * kk)
    ld.color = (1.0, 0.55 + 0.42 * kk, 0.30 + 0.58 * kk)
    L.rotation_euler = sv.to_track_quat("Z", "Y").to_euler()
    d = S.objects.get("SunDisc")   # exterior/sky.py removes it (the disc is drawn in the world shader from the 15:00 sun direction: not re-aimed here)
    if d is not None:
        d.location = tuple(sv * 5000); d.hide_render = not el > -1
    on = lamp_on(el)
    S.objects["DeskLampLight"].data.energy = 60.0 if on else 0.0
    bp = next(m for m in bpy.data.materials if m.name.startswith("LampBulb")).node_tree.nodes["Principled BSDF"]   # "LampBulb.001" once --int furniture has run
    bp.inputs["Emission Color"].default_value = (1.0, 0.85, 0.6, 1); bp.inputs["Emission Strength"].default_value = 3.0 if on else 0.0
    hz = np.array(B.haze_color(el)); nr = 0
    for o in S.objects:
        if "haze_frac" in o.keys():
            me = o.data; ca = me.color_attributes["Col"]; k = o.as_pointer()
            if ("col", k) not in _orig:
                g = np.empty(len(ca.data) * 4, np.float32); ca.data.foreach_get("color", g); _orig[("col", k)] = g.reshape(-1, 4)
            cv0 = _orig[("col", k)]
            cv = cv0.copy(); cv[:, :3] += o["haze_frac"] * (hz - np.array(B.haze_color(o["haze_el0"])))[None]
            ca.data.foreach_set("color", cv.ravel()); me.update()
            a_, b_ = o["str_ab"]; o.active_material.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = (a_ + b_ * min(1.0, max(0.0, el / 25.0))) * f; nr += 1
    assert nr in (0, 4), nr   # 0 with --ext sky: its Alps_* backdrops carry no haze_frac; their emission follows the NightFade nodes above
    S.view_settings.exposure = exposure(el)
    if "SunExt" in S.objects:   # --ext sky: its exterior lights and the interior Sun x _expo (exterior/sky.py, one formula for build and movie)
        import sky; sky.retime(S, el, az, sun_power(el))
    ns = None
    if "Stars" in S.objects:   # star dome, planets and Moon at this clock time (exterior/stars.py)
        import stars; stars.update(S, p["hhmm"]); ns = int(S.objects["Stars"]["stars_drawn"])
    bpy.context.view_layer.update()
    return {"sun_az": round(az, 4), "sun_el": round(el, 4), "sun_el_true": round(p["el_true"], 4), "sun_power": round(sun_power(el), 4),
            "lamp": bool(on), "sky_fade": round(f, 6), "night_fade": float(f"{nf:.4g}"), "stars_drawn": ns, "exposure": round(exposure(el), 4)}


def purkinje(rgb, el):
    """Night only (sun below -4 deg, full at -12): dark pixels shift towards scotopic vision (less saturated, bluer). Applied in the post stage, never to the
    linear EXRs, and returns the input unchanged at el >= -4 (e.g. 20:30). Photopic (lamp-lit, Y > 0.2) areas stay. Scotopic weights and tint are approximations."""
    w = float(np.clip((-4.0 - el) / 8.0, 0, 1)); w = w * w * (3 - 2 * w)
    if w == 0.0:
        return rgb
    Y = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32); S = rgb @ np.array([0.02, 0.62, 0.36], np.float32)
    tint = np.array([0.75, 0.95, 1.35], np.float32); tint /= tint @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    d = np.clip((Y - 0.02) / 0.18, 0, 1); k = w * (1 - d * d * (3 - 2 * d))[..., None]
    return rgb * (1 - k) + S[..., None] * tint * k
