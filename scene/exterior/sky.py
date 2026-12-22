"""Sky, sun and atmosphere (--ext sky). Units: metres, world axes (+Y north, +X east, Z up).

SUPERSEDES (removed/replaced, nothing else is touched):
  * build_sky's World node tree and the "SunDisc" sphere  -> Nishita sky (aerosol-heavy Po-valley haze, warm horizon band),
    plus a world-shader sun disc (limb darkening, bloom) that the hills occlude naturally.
  * build_clouds (cumulus cards, "Cirrus" plane) -> sky-dome clouds in the world shader (cirrus + altocumulus lit from below,
    clear gap around the sun). B.build_clouds is replaced by a no-op.
  * "Alps_Hills*" and "Alps_Range" backdrops -> rebuilt with extra ridges at 5/12/30 km and a lower, paler Alps (Monviso ~3 deg).
  * hazify's per-material surface fog (terrain, vines, trees, ...) is disconnected, because a real volume now does the aerial
    perspective. This also applies to materials made by other ext modules.
The Sun lamp, window portals and the room are untouched. The haze is stacked homogeneous boxes (analytic in Cycles, cheap) that
are invisible to diffuse/glossy/shadow rays, so room lighting does not change, and camera/transmission rays see the fog.
B.build_sky and B.build_clouds are wrapped here, since main() calls them after the --ext modules run.

Reference look (from memory; no photo could be fetched or committed): Langhe July sunsets show a milky peach-orange glow around
a low sun, violet-blue zenith, ridges as stacked backlit silhouettes that lighten and cool with distance, a pale lilac Alpine
line, and thin cirrus/altocumulus underlit pink-orange away from the sun."""
import math, os, sys, urllib.request
import numpy as np
import bpy
from mathutils import Vector

QUALITY = os.environ.get("EXT_QUALITY", "preview")   # "final": 16-24k HDRI, 8 haze layers, fine volume steps
assert QUALITY in ("preview", "final"), QUALITY
SKY_MODE = os.environ.get("SKY_MODE", "proc")        # "proc" (Nishita + procedural gradient, default) or "hdri" (Poly Haven CC0 photo sky, optional)
assert SKY_MODE in ("hdri", "proc"), SKY_MODE
HDRI = {"sunset": ("kloppenheim_06", 0, 0), "day": ("cloud_layers", 20, 8192)}   # name, final-res label (k), width; preview uses 8k
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import skyaim   # scene/
UNIFIED = os.environ.get("SKY_UNIFIED", "0") == "1"  # 1: camera rays see the lighting sky itself (no sunward/saturation grades, no 0.03-0.10 camera scale; AgX takes the ratio)
CLOUDS = os.environ.get("SKY_CLOUDS", "0") == "1"   # procedural world-shader clouds: off, the cloud agents own the clouds (blotchy noise otherwise)
SKY = {}     # interface for other ext modules (clouds, alps), filled by build_sky: sun_dir, sun_color, horizon_rgb, sky_world, mode
AFTERGLOW = float(os.environ.get("SKY_AFTERGLOW", 5.0))   # radiance of the twilight arch at the horizon, in the sky's own units
WARM = float(os.environ.get("SKY_WARM", 0.0))   # hand-made sunset grade (sunward warm multiply, extra saturation at low sun), 0 = off: it faked a sunset on a sky that was stuck at 15 deg; the real one needs none, and Night Shift warms the screen in the evening anyway
SUN_R = math.radians(0.2665)      # solar angular radius
SIGMA0 = 1.25e-4                  # extinction at the valley floor (1/m): milky plain, V ~ 15-20 km at the floor
Z_FLOOR = -202.0                  # room-local z of the Po/Cuneo plain (house ground is -2.5 m, ~450 m asl; plain ~250 m asl)
H_SCALE = 420.0                   # scale height of the humid boundary layer (m); almost clear above ~1.2 km
NEAR_CLEAR = 2500.0               # haze starts this far out: the 0-2.5 km foreground is clear                   # extinction at the surface (1/m), summed over the nested layers
LAYER_H = (150.0, 350.0, 600.0, 900.0, 1300.0, 2000.0)      # tops above the floor (m) of nested boxes, ~exp(-h/H)
LAYER_H_FINAL = (75.0, 150.0, 250.0, 350.0, 475.0, 600.0, 750.0, 900.0, 1100.0, 1300.0, 1650.0, 2000.0)


def _layers(hs):
    """[(top z, fraction of the floor density)] whose nested sum approximates exp(-h/H): density d at slab mid-heights."""
    mids = [(0.0 if i == 0 else hs[i - 1]) for i in range(len(hs))]
    mids = [(m + h) / 2 for m, h in zip(mids, hs)]
    d = [math.exp(-m / H_SCALE) for m in mids] + [0.0]
    return [(Z_FLOOR + h, (d[i] - d[i + 1]) / d[0]) for i, h in enumerate(hs)]


def _lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _ss(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class _N:
    """Tiny node-builder: n.node(type, **props), n.link(out, in)."""
    def __init__(self, nt):
        self.nt = nt

    def node(self, typ, **kw):
        nd = self.nt.nodes.new(typ)
        for k, v in kw.items():
            setattr(nd, k, v)
        return nd

    def math(self, op, a=None, b=None, c=None, clamp=False):
        nd = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                self.nt.links.new(v, nd.inputs[i])
        return nd.outputs[0]

    def vmath(self, op, a, b=None):
        nd = self.node("ShaderNodeVectorMath", operation=op)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (tuple, list)):
                nd.inputs[i].default_value = v
            else:
                self.nt.links.new(v, nd.inputs[i])
        return nd

    def ramp(self, x, a, b, ya=0.0, yb=1.0):
        nd = self.node("ShaderNodeMapRange", clamp=True, interpolation_type="SMOOTHSTEP")
        nd.inputs["From Min"].default_value, nd.inputs["From Max"].default_value = a, b
        nd.inputs["To Min"].default_value, nd.inputs["To Max"].default_value = ya, yb
        self.nt.links.new(x, nd.inputs[0])
        return nd.outputs[0]


def _ph(url):
    return __import__("json").load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "scene-build"})))


import nightsky
from nightsky import night_fade, room_fade   # one night model for the build (here), the movie path (gpurender/timeofday.py) and the stars


def _register_night_emitters(f, nts=None):
    """Alps_* materials and the shared aerial in-scatter carry hand-set radiances. Each emission strength gets a node "NightFade" (Math multiply, value f) or, when it is a
    plain number / Principled emission, a base value in the node property "nf_base"; f = night_fade(el) (1.0 at and above -3 deg, so day frames are unchanged).
    gpurender/timeofday.py re-sets f per frame."""
    nts = nts or [g for g in bpy.data.node_groups if g.name.startswith("Aerial")] + [m.node_tree for m in bpy.data.materials if m.name.startswith("Alps_") and m.node_tree]
    n_ = 0
    for nt in nts:
        for nd in list(nt.nodes):
            if nd.bl_idname == "ShaderNodeEmission":
                s = nd.inputs["Strength"]
                if s.is_linked:
                    src = s.links[0].from_socket; mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.name = "NightFade"; mm.inputs[1].default_value = f
                    nt.links.new(src, mm.inputs[0]); nt.links.new(mm.outputs[0], s)
                else:
                    nd["nf_base"] = s.default_value; s.default_value *= f
                n_ += 1
            elif nd.bl_idname == "ShaderNodeBsdfPrincipled" and nd.inputs["Emission Strength"].default_value > 0:
                nd["nf_base"] = nd.inputs["Emission Strength"].default_value; nd.inputs["Emission Strength"].default_value *= f; n_ += 1
    return n_


def _expo_sky(el):
    """_expo for the sky itself: only cancels the exposure rise below 3 deg. The real sky dims by itself after sunset; _expo's extra -1.5 stops were for a sky that did not."""
    return 2.0 ** -(nightsky.exposure(el) - 0.8 if el <= 3 else 0.0)


def _expo(el, az=None):
    """Brightness factor for sky + sun lights that makes the *net* exposure fall smoothly after 20:30 (0 / -0.7 / -1.5 stops at
    el 5.7 / 1.2 / -1.2) and cancels build.py's +1 stop step at el = 3 (exposure 0.8 -> 1.8)."""
    morning = az is not None and az < 180.0   # sunrise: only a mild dimming, the sky is pale and the Earth shadow does the darkening
    D = float(np.interp(el, [-1.2, 1.2, 5.7], [-0.6, -0.2, 0.0] if morning else [-1.5, -0.7, 0.0]))
    stops = (nightsky.exposure(el) - 0.8 if el <= 3 else 0.0) - D   # the exposure rise below 3 deg (build.py / timeofday use the same continuous curve) is cancelled in the lights
    return 2.0 ** (-stops)


def _hdri_path(kind):
    """Download (once) the Poly Haven CC0 HDRI into scene/cache/hdri and return its path."""
    name = HDRI[kind][0]
    res = "8k"
    if QUALITY == "final":
        info = _ph(f"https://api.polyhaven.com/files/{name}")["hdri"]
        res = max(info, key=lambda r: int(r[:-1]))
    p = os.path.join(HERE, "..", "cache", "hdri", f"{name}_{res}.hdr")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        info = _ph(f"https://api.polyhaven.com/files/{name}")["hdri"]
        open(p, "wb").write(urllib.request.urlopen(urllib.request.Request(info[res]["hdr"]["url"], headers={"User-Agent": "scene-build"})).read())
    assert os.path.getsize(p) > 1e7, p
    return p


def _hdri_node(nt, kind, sv, dn):
    """Environment node, rotated/tilted so the HDRI's brightest blob (its sun) lands on the Sun lamp direction sv.
    Returns (colour socket, sun-removed colour socket)."""
    p = _hdri_path(kind)
    im = bpy.data.images.load(p)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a)
    lum = a.reshape(h, w, 4)[..., :3] @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    # sun = peak of a 3 deg box-blurred luminance (the clipped core alone can sit off-centre)
    k = max(3, int(w * 3 / 360)); ker = np.ones(k, np.float32) / k
    sm = np.apply_along_axis(lambda r: np.convolve(r, ker, "same"), 1, lum[::4, ::4 if False else 1])
    y, x = np.unravel_index(sm.argmax(), sm.shape); y *= 4
    phi, th = ((x + 0.5) / w - 0.5) * 2 * math.pi, ((y + 0.5) / h - 0.5) * math.pi
    hs = Vector((-math.cos(phi) * math.cos(th), math.sin(phi) * math.cos(th), math.sin(th)))
    tgt = Vector(sv)
    print(f"sky: HDRI {os.path.basename(p)} {w}x{h} sun at el {math.degrees(th):.1f} -> target el {math.degrees(math.asin(tgt.z)):.1f}", flush=True)
    M = tgt.rotation_difference(hs).to_matrix()           # world direction -> HDRI direction
    mp = nt.nodes.new("ShaderNodeMapping"); mp.vector_type = "POINT"
    mp.inputs["Rotation"].default_value = M.to_euler("XYZ")
    nt.links.new(dn, mp.inputs[0])
    env = nt.nodes.new("ShaderNodeTexEnvironment"); env.image = im; env.interpolation = "Cubic"
    nt.links.new(mp.outputs[0], env.inputs[0])
    return env.outputs["Color"], float(lum.max())


def _world(B, el, az):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("SkyWorld"); w.use_nodes = True
    sc.world = w
    nt = w.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_WORLD":
            nt.nodes.remove(n)
    N = _N(nt)
    k = _ss(el / 25.0)                      # 0 at sunset .. 1 high sun
    low = 1.0 - _ss((el + 2) / 22.0)        # "sunset-ness"
    sv = tuple(B.sun_vec(max(el, -3), az))

    # --- physical sky: Nishita, lots of aerosol (July Po valley), a little extra dust for the warm band
    sk = skyaim.aim(N.node("ShaderNodeTexSky", sky_type="MULTIPLE_SCATTERING", sun_disc=False), sv)
    sk.air_density, sk.aerosol_density, sk.ozone_density = 1.0, 1.0 + 0.6 * low, 1.0
    d = N.node("ShaderNodeTexCoord").outputs["Object"]
    dn = N.vmath("NORMALIZE", d).outputs[0]
    zc = N.node("ShaderNodeSeparateXYZ"); nt.links.new(dn, zc.inputs[0]); z = zc.outputs["Z"]
    nt.links.new(dn, sk.inputs["Vector"])
    # fair-weather deepening of the zenith, kept pale near the horizon (as before: multiply by a blue, weight by height)
    deep = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    deep.inputs[7].default_value = (0.16, 0.42, 1.0, 1.0)
    nt.links.new(N.ramp(z, 0.03, 0.55, 0.0, 0.9), deep.inputs[0]); nt.links.new(sk.outputs[0], deep.inputs[6])
    # warm band hugging the horizon, strongest towards the sun's side (cosine of the azimuth difference)
    dsun = N.vmath("DOT_PRODUCT", N.vmath("MULTIPLY", dn, (1, 1, 0)).outputs[0], (sv[0] / max(1e-6, math.hypot(sv[0], sv[1])), sv[1] / max(1e-6, math.hypot(sv[0], sv[1])), 0)).outputs["Value"]
    hl = N.math("MAXIMUM", N.vmath("LENGTH", N.vmath("MULTIPLY", dn, (1, 1, 0)).outputs[0]).outputs["Value"], 0.05)
    dsun = N.math("DIVIDE", dsun, hl)                                      # cos of the azimuth difference (horizontal part normalised)
    daz = N.math("ARCCOSINE", N.math("MINIMUM", N.math("MAXIMUM", dsun, -1.0), 1.0))
    side = N.math("ADD", 0.10, N.math("MULTIPLY", N.math("EXPONENT", N.math("MULTIPLY", N.math("POWER", N.math("DIVIDE", daz, math.radians(40.0)), 2.0), -1.0)), 0.90))   # warmth within ~+-40 deg of the sun
    band = N.math("MULTIPLY", N.ramp(z, 0.30, 0.0), side)           # 1 at the horizon, 0 by ~17 deg
    band = N.math("MULTIPLY", band, 0.55 * low * _ss((el + 1.0) / 6.0) + 0.25 * (1 - low))   # the painted warm band fades out as the sun sets: the real afterglow takes over
    warm_sun = _lerp((0.95, 0.62, 0.40), (0.78, 0.80, 0.86), 1 - low)   # sunset peach / daytime milky haze
    warm_away = _lerp((0.86, 0.62, 0.72), (0.78, 0.80, 0.86), 1 - low)  # away from the sun: cooler and pinker
    wmix = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    wmix.inputs[6].default_value = (*warm_away, 1); wmix.inputs[7].default_value = (*warm_sun, 1)
    nt.links.new(side, wmix.inputs[0]); warm = wmix.outputs[2]
    bm = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    nt.links.new(band, bm.inputs[0]); nt.links.new(deep.outputs[2], bm.inputs[6])
    sky_rgb = N.vmath("MULTIPLY", deep.outputs[2], warm).outputs[0]   # warm tint of the sky colour itself keeps its luminance structure
    nt.links.new(sky_rgb, bm.inputs[7])
    cosa = N.vmath("DOT_PRODUCT", dn, sv).outputs["Value"]
    aa = N.math("ARCCOSINE", N.math("MINIMUM", cosa, 1.0))
    wsun = N.math("MULTIPLY", N.math("EXPONENT", N.math("MULTIPLY", N.math("DIVIDE", aa, math.radians(26.0)), -1.0)), low)
    wm = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    wm.inputs[7].default_value = (*_lerp((1.0, 1.0, 1.0), (2.7, 0.95, 0.28), WARM), 1.0)
    nt.links.new(wsun, wm.inputs[0]); nt.links.new(bm.outputs[2], wm.inputs[6])
    hs = N.node("ShaderNodeHueSaturation")               # Nishita in thick haze is milky: push chroma, pull value
    hs.inputs["Saturation"].default_value = 1.15 + 0.85 * low * WARM; hs.inputs["Value"].default_value = 0.62 + 0.3 * k
    nt.links.new(wm.outputs[2], hs.inputs["Color"])
    # clear soft-blue upper sky (the Nishita sunset zenith goes violet): blend towards a blue above ~6 deg, less so right round the sun
    ub = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    ub.inputs[7].default_value = (*(c * BLUE_GAIN for c in _lerp((1.0, 3.8, 9.0), (0.9, 3.0, 13.0), k)), 1)
    anti = N.ramp(N.math("MULTIPLY", dsun, -1.0), 0.0, 0.8)                         # 1 looking straight away from the sun
    nt.links.new(N.math("MULTIPLY", N.math("MULTIPLY", N.ramp(z, 0.08 - 0.04 * k, 0.32), N.math("SUBTRACT", 1.0, N.math("MULTIPLY", wsun, 0.3))), N.math("SUBTRACT", 1.0, N.math("MULTIPLY", anti, 0.6 * low))), ub.inputs[0])
    nt.links.new(hs.outputs[0], ub.inputs[6])
    # sunrise/sunset, anti-solar side: pink belt of Venus (~6 deg) over a grey-blue Earth shadow hugging the horizon
    belt = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX"); belt.inputs[7].default_value = (7.0, 4.3, 4.6, 1)
    bw = N.math("MULTIPLY", N.math("MULTIPLY", anti, low), N.math("MULTIPLY", N.math("EXPONENT", N.math("MULTIPLY", N.math("POWER", N.math("DIVIDE", N.math("SUBTRACT", z, 0.10), 0.06), 2.0), -1.0)), 0.7))
    nt.links.new(bw, belt.inputs[0]); nt.links.new(ub.outputs[2], belt.inputs[6])
    shadow = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX"); shadow.inputs[7].default_value = (2.4, 3.0, 5.2, 1)
    sw = N.math("MULTIPLY", N.math("MULTIPLY", anti, low), N.ramp(z, 0.075, 0.0, 0.0, 0.8))
    nt.links.new(sw, shadow.inputs[0]); nt.links.new(belt.outputs[2], shadow.inputs[6])
    sky = shadow.outputs[2]
    ag = AFTERGLOW * _ss((2.0 - el) / 3.5)   # 0 above 2 deg, full below -1.5; night_fade dims it from -3 deg on
    if ag > 0:   # twilight arch: Blender's sky model goes dark at the horizon once the sun is down, the real one is brightest there: orange low, pale yellow above, on the sun's side
        z0 = N.math("MAXIMUM", z, 0.0)
        az_w = N.math("ADD", 0.25, N.math("MULTIPLY", N.math("EXPONENT", N.math("MULTIPLY", N.math("POWER", N.math("DIVIDE", daz, math.radians(60.0)), 2.0), -1.0)), 0.75))
        for col, h_, g_ in (((1.0, 0.36, 0.09), 0.07, 1.0), ((1.0, 0.66, 0.36), 0.17, 0.55)):
            t_ = N.vmath("SCALE", col); nt.links.new(N.math("MULTIPLY", N.math("MULTIPLY", N.math("EXPONENT", N.math("DIVIDE", z0, -h_)), az_w), ag * g_), t_.inputs["Scale"])
            sky = N.vmath("ADD", sky, t_.outputs[0]).outputs[0]
    hdri = SKY_MODE == "hdri" and el < 12   # the day HDRI (cloud_layers) was grey and dull here; 15:00 uses the Nishita sky
    if hdri:   # photographic sky for camera rays: clamp its own (clipped, pale) sun, our disc replaces it
        col, _ = _hdri_node(nt, "sunset" if el < 12 else "day", sv, dn)
        sky = N.vmath("MINIMUM", col, (6.0, 6.0, 6.0)).outputs[0]
        hw = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")   # same warm sunward grade as the procedural sky
        hw.inputs[7].default_value = (2.2, 1.0, 0.42, 1.0)
        nt.links.new(wsun, hw.inputs[0]); nt.links.new(sky, hw.inputs[6])
        hh = N.node("ShaderNodeHueSaturation"); hh.inputs["Saturation"].default_value = 1.0 + 0.5 * low
        nt.links.new(hw.outputs[2], hh.inputs["Color"]); sky = hh.outputs[0]

    # --- sun disc with limb darkening + bloom, drawn into camera rays only (hills/Alps occlude it as geometry)
    cosang = N.vmath("DOT_PRODUCT", dn, sv).outputs["Value"]
    ang = N.math("ARCCOSINE", N.math("MINIMUM", cosang, 1.0))
    r = N.math("DIVIDE", ang, SUN_R)
    mu = N.math("SQRT", N.math("MAXIMUM", N.math("SUBTRACT", 1.0, N.math("MULTIPLY", r, r)), 0.0))
    edge = N.ramp(r, 1.12, 0.92)                                    # soft anti-aliased limb
    sun_c = _lerp((1.0, 0.78, 0.50), (1.0, 0.95, 0.85), k)           # deep orange-gold low, pale gold high
    S = 60.0
    limb = []
    for u in (0.50, 0.72, 0.95):                                    # R,G,B limb darkening (blue falls off fastest)
        limb.append(N.math("SUBTRACT", 1.0, N.math("MULTIPLY", N.math("SUBTRACT", 1.0, mu), u)))
    comb = N.node("ShaderNodeCombineXYZ")
    for i in range(3):
        nt.links.new(limb[i], comb.inputs[i])
    disc = N.vmath("SCALE", N.vmath("MULTIPLY", comb.outputs[0], tuple(c * S for c in sun_c)).outputs[0])
    nt.links.new(edge, disc.inputs["Scale"])
    disc = disc.outputs[0]
    # bloom: aerosol forward-scatter halo (tight) + broad warm glow
    ad = N.math("DIVIDE", ang, math.radians(2.2))
    halo = N.math("DIVIDE", 1.2 * (0.12 + 0.88 * low), N.math("POWER", N.math("ADD", 1.0, N.math("MULTIPLY", ad, ad)), 1.5))
    glow = N.math("MULTIPLY", N.math("EXPONENT", N.math("MULTIPLY", N.math("DIVIDE", ang, math.radians(8.0)), -1.0)), 0.30 * (0.12 + 0.88 * low))
    bloom_c = _lerp((1.0, 0.38, 0.09), (1.0, 0.85, 0.65), k)
    bloom = N.vmath("SCALE", bloom_c); nt.links.new(N.math("ADD", halo, glow), bloom.inputs["Scale"])
    sun_add = N.vmath("ADD", disc, bloom.outputs[0]).outputs[0]
    above = N.ramp(N.math("ADD", z, 0.02), 0.0, 0.01)              # nothing below the horizon

    # --- clouds on the sky dome: planar projection at unit altitude so they compress towards the horizon
    zs = N.math("MAXIMUM", z, 0.045)
    sx = N.node("ShaderNodeSeparateXYZ")
    nt.links.new(dn, sx.inputs[0])
    px = N.math("DIVIDE", sx.outputs["X"], zs); py = N.math("DIVIDE", sx.outputs["Y"], zs)
    pv = N.node("ShaderNodeCombineXYZ"); nt.links.new(px, pv.inputs[0]); nt.links.new(py, pv.inputs[1])

    def noise(vec, scale, detail, rough=0.55, rot=0.0, stretch=(1, 1, 1), w=0.0, off=(0, 0, 0)):
        mp = N.node("ShaderNodeMapping", vector_type="POINT")
        mp.inputs["Rotation"].default_value = (0, 0, rot); mp.inputs["Scale"].default_value = stretch; mp.inputs["Location"].default_value = off
        nt.links.new(vec, mp.inputs[0])
        nn = N.node("ShaderNodeTexNoise", noise_dimensions="3D")
        nn.inputs["Scale"].default_value, nn.inputs["Detail"].default_value, nn.inputs["Roughness"].default_value = scale, detail, rough
        nt.links.new(mp.outputs[0], nn.inputs["Vector"])
        return nn.outputs["Fac"]

    wind = math.radians(18.0)
    # cirrus (~8 km): thin fibrous streaks, domain-warped and stretched along the wind
    wp = noise(pv.outputs[0], 0.7, 2, off=(3, 1, 0))
    warp = N.node("ShaderNodeCombineXYZ"); nt.links.new(N.math("MULTIPLY", wp, 1.2), warp.inputs[0]); nt.links.new(N.math("MULTIPLY", wp, 0.4), warp.inputs[1])
    cv = N.vmath("ADD", pv.outputs[0], warp.outputs[0]).outputs[0]
    cir = noise(cv, 1.1, 7, 0.65, rot=wind, stretch=(1.0, 3.5, 1.0))
    cov = noise(pv.outputs[0], 0.30, 2, off=(9, 4, 0))
    cir_a = N.math("MULTIPLY", N.ramp(cir, 0.46, 0.68), N.ramp(cov, 0.36, 0.55, 0.2, 1.0))
    cir_a = N.math("MULTIPLY", cir_a, 0.9 if el < 25 else 0.55)
    # altocumulus (~4.5 km): patchy sheet of cloudlets in loose rows
    am = noise(cv, 2.4, 6, 0.62, rot=wind + 0.4, stretch=(1.0, 2.2, 1.0), off=(5, 5, 2))
    pat = noise(pv.outputs[0], 0.22, 3, off=(5, 2, 0))
    acu = N.math("MULTIPLY", N.ramp(am, 0.50, 0.66), N.ramp(pat, 0.38, 0.52))
    acu_a = N.math("MULTIPLY", acu, 0.95)
    cl_a = N.math("MAXIMUM", cir_a, acu_a)
    # no cloud over the sun, thin out towards the horizon and fade the low rows into the haze
    clear = N.ramp(ang, math.radians(8.0), math.radians(22.0))
    cl_a = N.math("MULTIPLY", N.math("MULTIPLY", cl_a, clear), N.ramp(z, 0.035, 0.20, 0.0, 1.0))
    cl_a = N.math("MULTIPLY", cl_a, above)
    if hdri or not CLOUDS:
        cl_a = N.math("MULTIPLY", cl_a, 0.0)                 # the photo already has clouds; the procedural ones are off
    # lit from below: warm where it faces the sun, thick cores shade towards grey-violet, thin edges glow
    lit_c = _lerp((1.0, 0.42, 0.24), (1.0, 0.97, 0.92), 1 - low)
    shade_c = _lerp((0.50, 0.26, 0.40), (0.62, 0.68, 0.80), 1 - low)
    thick = N.math("MULTIPLY", N.math("MULTIPLY", acu, 1.0), 1.0)
    near = N.ramp(N.math("ADD", N.math("MULTIPLY", dsun, 0.5), 0.5), 0.15, 1.0, 0.35, 1.0)     # sun side of the sky is brighter
    cmix = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    nt.links.new(N.math("MULTIPLY", thick, 0.5), cmix.inputs[0])
    cmix.inputs[6].default_value = (*lit_c, 1); cmix.inputs[7].default_value = (*shade_c, 1)
    cstr = 3.4 * (0.45 + 0.55 * low) + 1.1 * (1 - low) * (1 + 2 * k)
    cl_rgb = N.vmath("SCALE", cmix.outputs[2]); nt.links.new(N.math("MULTIPLY", near, cstr), cl_rgb.inputs["Scale"])

    # --- compose: sky, clouds over it (alpha), sun/bloom behind thin cloud
    base = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    nt.links.new(cl_a, base.inputs[0]); nt.links.new(sky, base.inputs[6]); nt.links.new(cl_rgb.outputs[0], base.inputs[7])
    sun_vis = N.vmath("SCALE", sun_add); svk = N.math("MULTIPLY", N.math("MULTIPLY", above, N.math("SUBTRACT", 1.0, cl_a)), _expo(el, az) * night_fade(el)); svk.node.name = "SunVisK"; nt.links.new(svk, sun_vis.inputs["Scale"])   # night_fade = 1 at and above -3 deg
    cam_rgb = base.outputs[2]

    # --- camera / window-transmission rays only: tone the sky down (the interior is far darker), as build_sky did
    lp = N.node("ShaderNodeLightPath")
    cm = N.math("MAXIMUM", lp.outputs["Is Camera Ray"], lp.outputs["Is Transmission Ray"])
    tone = N.vmath("SCALE", cam_rgb); tone.inputs["Scale"].default_value = float(os.environ.get("HDRI_GAIN", 0.14)) if hdri else (0.03 + 0.07 * k) * _expo_sky(el) * night_fade(el)   # below -3 deg the dusk-shaped sky (sun clamped at -3) is dimmed along the twilight curve; x 1.0 above
    tone.name = "CamTone"
    tone = N.vmath("ADD", tone.outputs[0], sun_vis.outputs[0])   # the sun is not toned down: it must stay far above the sky
    lightsky = N.vmath("SCALE", _room_sky(B, N, nt, dn, sv, (sun_c, low) if UNIFIED else None)); lightsky.inputs["Scale"].default_value = (1.0 - (1.0 - FILL_LOW) * low * _ss((el + 1.0) / 4.0)) * _expo_sky(el) * room_fade(el); lightsky = lightsky.outputs[0]   # full sky fill again once the sun is down: twilight must not be black
    fin = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    cam = N.vmath("ADD", lightsky, sun_vis.outputs[0]).outputs[0] if UNIFIED else tone.outputs[0]   # unified: only the sun disc is camera-only
    nt.links.new(cm, fin.inputs[0]); nt.links.new(lightsky, fin.inputs[6]); nt.links.new(cam, fin.inputs[7])
    bg = N.node("ShaderNodeBackground")
    nt.links.new(fin.outputs[2], bg.inputs[0])
    nt.links.new(bg.outputs[0], nt.nodes["World Output"].inputs[0])
    SKY.update(sun_dir=sv, sun_color=tuple(sun_c), mode=SKY_MODE, world=w.name,
               horizon_rgb=tuple(0.5 * (np.array(warm_sun) + np.array(sun_c) * low)))   # rough horizon tint for other modules
    return w


AUR_G, AUR_K = 0.8, float(os.environ.get("SKY_AUREOLE", 0.5))   # unified sky: Henyey-Greenstein aerosol aureole (g, strength)


def _room_sky(B, N, nt, dn, sv, aur=None):
    """Non-camera rays: exactly the sky build_sky used, so the approved room lighting is unchanged.
    aur=(sun_colour, low) (SKY_UNIFIED only): real air density, a little more aerosol (turbidity) and a Henyey-Greenstein forward-scatter aureole
    around the sun, sun-coloured, stronger at low sun; it lights the room and colours the haze too (one sky)."""
    sk = skyaim.aim(N.node("ShaderNodeTexSky", sky_type="MULTIPLE_SCATTERING" if B.A["quality"] == "final" else "SINGLE_SCATTERING", sun_disc=False), sv)
    sk.air_density, sk.aerosol_density, sk.ozone_density = (1.0, 0.5, 1.0) if aur else (3.0, 0.3, 1.5)   # unified: real air (3x air reddens the day sky), a bit more aerosol
    nt.links.new(dn, sk.inputs["Vector"])
    z = N.node("ShaderNodeSeparateXYZ"); nt.links.new(dn, z.inputs[0])
    mx = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mx.inputs[7].default_value = (0.06, 0.28, 1.0, 1.0)
    nt.links.new(N.ramp(z.outputs["Z"], 0.02, 0.45, 0.0, 0.85), mx.inputs[0]); nt.links.new(sk.outputs[0], mx.inputs[6])
    if not aur:
        return mx.outputs[2]
    sun_c, low = aur
    c = N.vmath("DOT_PRODUCT", dn, sv).outputs["Value"]
    den = N.math("POWER", N.math("SUBTRACT", 1 + AUR_G * AUR_G, N.math("MULTIPLY", c, 2 * AUR_G)), 1.5)
    hg = N.math("DIVIDE", (1 - AUR_G * AUR_G) / (4 * math.pi) * AUR_K * (0.4 + 0.6 * low), den)
    au = N.vmath("SCALE", tuple(sun_c)); nt.links.new(hg, au.inputs["Scale"])
    return N.vmath("ADD", mx.outputs[2], au.outputs[0]).outputs[0]


def _strip_hazify(mats):
    n = 0
    for m in mats:
        if not m.use_nodes or m.node_tree is None:
            continue
        t = m.node_tree
        out = next((x for x in t.nodes if x.type == "OUTPUT_MATERIAL"), None)
        if out is None or not out.inputs["Surface"].links:
            continue
        mx = out.inputs["Surface"].links[0].from_node
        if mx.type != "MIX_SHADER" or not mx.inputs[2].links:
            continue
        em = mx.inputs[2].links[0].from_node
        if em.type != "EMISSION" or not em.inputs["Color"].links or em.inputs["Color"].links[0].from_node.type != "TEX_SKY":
            continue
        assert mx.inputs[1].links, m.name
        t.links.new(mx.inputs[1].links[0].from_socket, out.inputs["Surface"])
        n += 1
    return n




HAZE = os.environ.get("SKY_HAZE", "0") == "1"
HAZE_GAIN = float(os.environ.get("HAZE_GAIN", 1.0))


def _horizon_colour(B, N, nt, el, az):
    """Sky colour at the horizon in the viewing direction, toned like the camera-ray sky (same grade as _world)."""
    low = 1.0 - _ss((el + 2) / 22.0); k = _ss(el / 25.0)
    sv = tuple(B.sun_vec(max(el, -3), az))
    inc = N.node("ShaderNodeNewGeometry").outputs["Incoming"]
    d = N.vmath("MULTIPLY", inc, (-1.0, -1.0, 0.0)).outputs[0]                    # view direction, flattened onto the horizon
    d = N.vmath("NORMALIZE", N.vmath("ADD", d, (0.0, 0.0, 0.03)).outputs[0]).outputs[0]
    sk = skyaim.aim(N.node("ShaderNodeTexSky", sky_type="MULTIPLE_SCATTERING", sun_disc=False), sv)
    sk.air_density, sk.aerosol_density, sk.ozone_density = 1.0, 1.0 + 0.6 * low, 1.0
    nt.links.new(d, sk.inputs["Vector"])
    ang = N.math("ARCCOSINE", N.math("MINIMUM", N.vmath("DOT_PRODUCT", d, sv).outputs["Value"], 1.0))
    wsun = N.math("MULTIPLY", N.math("EXPONENT", N.math("MULTIPLY", N.math("DIVIDE", ang, math.radians(26.0)), -1.0)), low)
    wm = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); wm.inputs[7].default_value = (*_lerp((1.0, 1.0, 1.0), (2.7, 0.95, 0.28), WARM), 1.0)
    nt.links.new(wsun, wm.inputs[0]); nt.links.new(sk.outputs[0], wm.inputs[6])
    hs = N.node("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 1.15 + 0.85 * low * WARM; hs.inputs["Value"].default_value = 0.62 + 0.3 * k
    nt.links.new(wm.outputs[2], hs.inputs["Color"])
    tone = N.vmath("SCALE", hs.outputs[0]); tone.inputs["Scale"].default_value = 0.03 + 0.07 * k
    return tone.outputs[0]


def _volume_layers(B, room, el, az):
    """Nested homogeneous boxes beyond the window wall (room-local -X is out). Camera/transmission-visible only."""
    k = _ss(el / 25.0); low = 1.0 - _ss((el + 2) / 22.0)
    x0 = -B.RX / 2 - B.WALL_T - NEAR_CLEAR
    L = 140000.0
    sig = SIGMA0 * (1.0 + 0.0 * k)
    names = []
    for i, (top, frac) in enumerate(_layers(LAYER_H_FINAL if QUALITY == "final" else LAYER_H)):
        zb = Z_FLOOR - 400.0
        m = bpy.data.materials.new(f"SkyHaze{i}"); m.use_nodes = True
        nt = m.node_tree
        for n_ in list(nt.nodes):
            if n_.type != "OUTPUT_MATERIAL":
                nt.nodes.remove(n_)
        N = _N(nt)
        # pure extinction (albedo 0) + emission = in-scatter. Emission is deterministic: no world-light sampling in the volume (which
        # showed up as vertical sectors via the window portals) and no noise. Colour = the sky at the horizon in the view direction,
        # so distant things fade to the sky colour behind them (aerial perspective).
        sc_ = N.node("ShaderNodeVolumeScatter")
        sc_.inputs["Color"].default_value = (0, 0, 0, 1)
        sc_.inputs["Density"].default_value = sig * frac
        em = N.node("ShaderNodeEmission")
        nt.links.new(_horizon_colour(B, N, nt, el, az), em.inputs["Color"])
        em.inputs["Strength"].default_value = sig * frac * HAZE_GAIN
        ab = N.node("ShaderNodeVolumeAbsorption")                 # blue-eating: reddens the path to the sun, cools nothing else
        ab.inputs["Color"].default_value = (1.0, 0.93 - 0.08 * low, 0.80 - 0.18 * low, 1)
        ab.inputs["Density"].default_value = sig * frac * (0.10 + 0.25 * low)
        a1, a2 = N.node("ShaderNodeAddShader"), N.node("ShaderNodeAddShader")
        nt.links.new(sc_.outputs[0], a1.inputs[0]); nt.links.new(ab.outputs[0], a1.inputs[1])
        nt.links.new(a1.outputs[0], a2.inputs[0]); nt.links.new(em.outputs[0], a2.inputs[1])
        nt.links.new(a2.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
        o = B.cube_obj(f"SkyHaze{i}", room, (x0 - L * (1 + 0.013 * i) / 2, 0.0, (top + zb) / 2), (L * (1 + 0.013 * i), 2 * L * (1 + 0.017 * i), top - zb), m)   # unequal footprints: coincident faces of overlapping volumes made sectors
        o.visible_diffuse = o.visible_glossy = o.visible_shadow = False
        names.append(o.name)
    cy = bpy.context.scene.cycles
    cy.volume_bounces = 0
    cy.volume_step_rate = 0.5 if QUALITY == "final" else 1.0
    cy.volume_max_steps = 1024 if QUALITY == "final" else 256
    return names


def _backdrops(B, room, el):
    for o in [o for o in bpy.data.objects if o.name.startswith(("Alps_Hills", "Alps_Range"))]:
        bpy.data.objects.remove(o, do_unlink=True)
    kk = min(1.0, max(0.0, el / 25.0))
    notch = lambda t: np.exp(-(((t - (300.0 - B.WALL_AZ)) / 9.0) ** 2))
    # (R, base elevation deg, amplitude, phase, colour): the volume does the fading, so colours are the unhazed ones
    for i, (R, be, amp, ph, col) in enumerate([(2600, 2.4, 0.7, 2.4, (0.16, 0.22, 0.10)), (3600, 2.8, 0.8, 0.2, (0.17, 0.22, 0.12)),
                                               (5000, 3.1, 0.9, 1.3, (0.17, 0.21, 0.14)), (12000, 3.0, 0.8, 3.1, (0.17, 0.20, 0.17)),
                                               (30000, 2.4, 0.7, 0.7, (0.18, 0.20, 0.22))]):
        f = lambda t, be=be, amp=amp, ph=ph: np.maximum(0.15, be + amp * np.sin(t / 5.5 + ph) * np.sin(t / 2.3 + 2 * ph)
                                                       + 0.5 * np.sin(t / 11 + ph) - 1.0 * notch(t) * (be - 0.4) / be)
        B._backdrop(f"Alps_Hills{i}", R, -50, 100, f, col, 0.0, el, strength=0.35 + 0.35 * kk)

    def alp(t):   # Monviso (bearing -13 from the window axis) ~3 deg from 45 km as seen from La Morra (2.7-2.9 deg)
        e = 2.5 + 0.25 * np.sin(t / 3.1) * np.sin(t / 1.3 + 1) + 0.12 * np.abs(np.sin(t * 1.7 + 1)) + 0.07 * np.abs(np.sin(t * 4.3)) + 0.03 * np.abs(np.sin(t * 11.3 + 2))
        for (c, h, w) in ((-13, 1.5, 1.6), (-24, 1.1, 5.0), (6, 0.7, 4.0), (21, 1.4, 3.0), (31, 2.0, 3.4), (40, 2.6, 4.0), (49, 2.2, 3.4), (57, 1.5, 4.0), (70, 1.0, 5.0)):
            e = e + h * np.exp(-(((t - c) / w) ** 2)) ** 0.8
        return np.maximum(e - 0.9 * notch(t) * np.clip(e, 0, 1.6), 0.2)
    B._backdrop("Alps_Range", 45000.0, -50, 100, alp, (0.20, 0.26, 0.36), 0.0, el, base=-500.0, strength=0.40 + 0.25 * kk, nth=1400, snow_from=None)


EXT_PREFIX = ("terrain", "vine", "tree", "alps", "ground", "cedar", "cloud", "meadow", "hill", "village", "settle", "grass", "skyhaze", "house", "pot")


def _exterior(B, room):
    """Objects that belong to the outside world: by name, or whose bounding-box centre lies beyond the window wall."""
    out = []
    xw = -B.RX / 2 - 0.05
    for o in bpy.data.objects:
        if o.type not in ("MESH", "CURVE", "EMPTY", "POINTCLOUD", "CURVES") or o.name in ("Room",):
            continue
        if o.name.startswith("SkyHaze"):
            continue      # the haze stays on the weak interior sun: it was tuned with it, and the strong one casts hard hill shadows into it
        if o.name.lower().startswith(EXT_PREFIX):
            out.append(o); continue
        if o.type == "MESH" and o.bound_box:
            c = sum((Vector(v) for v in o.bound_box), Vector()) / 8
            if (room.matrix_world.inverted() @ o.matrix_world @ c).x < xw:
                out.append(o)
    return out


def _darken_ground(factor):
    """Lit grass wants ~0.12-0.18 linear: scale the Terrain base colour (less green bounce into the shadows)."""
    for m in bpy.data.materials:
        if not m.name.startswith("Terrain") or not m.use_nodes:
            continue
        b = m.node_tree.nodes.get("Principled BSDF")
        assert b is not None, m.name
        inp = b.inputs["Base Color"]
        mx = m.node_tree.nodes.new("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
        mx.inputs[0].default_value = 1.0; mx.inputs[7].default_value = (factor, factor, factor, 1)
        if inp.links:
            src = inp.links[0].from_socket; m.node_tree.links.new(src, mx.inputs[6])
        else:
            mx.inputs[6].default_value = inp.default_value
        m.node_tree.links.new(mx.outputs[2], inp)


def _replace_sun_vectors(old, new):
    """Every constant 3-vector equal to +-old (the build-time sun direction baked into grass rim light, the hills OSL, the Alps material ...) becomes +-new."""
    n_ = 0
    trees = [m.node_tree for m in bpy.data.materials if m.node_tree] + list(bpy.data.node_groups)
    for nt in trees:
        for nd in nt.nodes:
            for s in nd.inputs:
                if s.is_linked or not hasattr(s, "default_value") or not hasattr(s.default_value, "__len__") or isinstance(s.default_value, str) or len(s.default_value) != 3:
                    continue
                v = Vector(s.default_value)
                if (v - old).length < 2e-4:
                    s.default_value = tuple(new); n_ += 1
                elif (v + old).length < 2e-4:
                    s.default_value = tuple(-new); n_ += 1
    return n_


def retime_all(B, S, el, az, sun_energy):
    """Movie path: make a scene built at another time identical to a direct build at (el, az). Every sun-dependent quantity is redone by the SAME function the build uses:
    the world shader (_world), the aerial groups + horizon bake, the Alps material, constant sun vectors in materials, the exterior lights, the lit windows, the glass shaft."""
    import aerial, alps, settlements
    for k_ in ("quality", "ext"):   # a fresh process (gpurender/split.py) imports build without running main(): restore what the builders read
        B.A.setdefault(k_, S["A_" + k_])
    old_sd = Vector(S["sun_dir"]); new_sd = B.sun_vec(max(el, -3), az)
    nv = _replace_sun_vectors(old_sd, new_sd); S["sun_dir"] = tuple(new_sd); B.A["sun_dir"] = new_sd
    old_w = S.world; _world(B, el, az); bpy.data.worlds.remove(old_w)
    groups = aerial.retime(B, el, az)
    mat = alps.retime(B, el, az)
    _register_night_emitters(night_fade(el), groups + [mat.node_tree])
    retime(S, el, az, sun_energy)
    settlements.retime(el)
    if "GlassShaft" in S.objects:
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "interior")); import glass; glass.retime(S, el)
    return nv


def horizon_rgb(B, sun_el, sun_az, view_az=None):
    """Airlight colour at the horizon for a given Sun (what the aerial haze in-scatters): the camera-ray colour of the world sky, averaged over HZ_EL, per view azimuth.
    Returns the linear RGB array (HZ_W x 3, u = view azimuth / 360 + 0.5) or, with view_az (deg, clockwise from north), the colour in that direction.
    Builds the world for (sun_el, sun_az) in a temporary datablock and bakes it with aerial.bake_horizon; the scene's own world, SKY dict and AerialHorizon image are untouched.
    After a build or a movie retime the same numbers are in the image "AerialHorizon" (aerial.apply / aerial.retime bake it)."""
    import aerial
    S = bpy.context.scene; keep_w, keep_sky = S.world, dict(SKY)
    _world(B, sun_el, sun_az); w = S.world
    im = bpy.data.images.new("HorizonTmp", aerial.HZ_W, 2, alpha=True, float_buffer=True)
    px = aerial.bake_horizon(w, im)
    S.world = keep_w; SKY.clear(); SKY.update(keep_sky); bpy.data.worlds.remove(w); bpy.data.images.remove(im)
    if view_az is None:
        return px
    u = ((view_az / 360.0 + 0.5) % 1.0) * len(px); i0 = int(u) % len(px)
    return px[i0] * (1 - (u - int(u))) + px[(i0 + 1) % len(px)] * (u - int(u))


def _light_params(el, az):
    """Energies / colour of the exterior lights at sun elevation el (one source for the build and gpurender/timeofday.apply)."""
    low = 1.0 - _ss((el + 2) / 22.0); hi = _ss(el / 35.0); wl = 1.0 - _ss(el / 45.0)
    return dict(
        sunext_e=((5.4 * (1 - low) * (1 + 2.2 * hi) + 20.0 * low * float(os.environ.get("SUN_EXT", 4.8))) if el > 0 else 0.0) * _expo(el, az),
        sunext_c=_lerp(_lerp((1.0, 0.95, 0.88), (1.0, 0.70, 0.46), 0.85 * wl), (1.0, 0.44, 0.11), low),
        fill_e=(2.2 * (0.5 + 0.5 * low) if el > 0 else 2.2 * 0.5 * _ss((el + 7.0) / 7.0)) * _expo(el, az),
        cedar_leaf=0.5 * _expo(el, az), cedar_trunk=0.25 * _expo(el, az), expo=_expo(el, az))


def retime(S, el, az, sun_energy):
    """Movie path: re-set the exterior lights, the interior Sun x _expo and the cedar emission for a scene built at another time (SunExt / SkyFillExt / SunFog / Sun)."""
    p = _light_params(el, az)
    ext = S.objects["SunExt"].data; ext.energy = p["sunext_e"]; ext.color = p["sunext_c"]
    S.objects["SunExt"].rotation_euler = S.objects["Sun"].rotation_euler
    S.objects["SkyFillExt"].data.energy = p["fill_e"]
    S.objects["Sun"].data.energy = sun_energy * p["expo"]
    fg = S.objects["SunFog"]; fg.data.energy = sun_energy * p["expo"]; fg.data.color = S.objects["Sun"].data.color; fg.rotation_euler = S.objects["Sun"].rotation_euler
    for m in bpy.data.materials:
        if m.name.startswith("CedarFoliage") and m.use_nodes:
            m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = p["cedar_leaf"]
        elif m.name.startswith("CedarTrunk") and m.use_nodes:
            m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = p["cedar_trunk"]


def _golden_sun(B, room, el, az):
    """Keep the approved interior lamp, but light the outside with a second, much stronger warm sun (transmittance at the
    low elevation: airmass ~9 -> T = 0.16/0.06/0.012 in R/G/B), linked so each sun only lights its own side."""
    old = bpy.data.objects["Sun"]
    ext = _exterior(B, room)
    ce, ci, ch = (bpy.data.collections.new(n) for n in ("ExtLit", "IntLit", "HazeLit"))
    ext_set = set(ext)
    for o in bpy.data.objects:
        if o.type == "LIGHT":
            continue
        (ce if o in ext_set else (ch if o.name.startswith("SkyHaze") else ci)).objects.link(o)
    low = 1.0 - _ss((el + 2) / 22.0)
    ld = bpy.data.lights.new("SunExt", "SUN"); ld.angle = math.radians(0.53)
    hi = _ss(el / 35.0)
    lp_ = _light_params(el, az)
    ld.energy = lp_["sunext_e"]   # day: harsher than the room sun (lit:shadow 5-8:1)
    ld.color = lp_["sunext_c"]    # ~2500 K at sunset
    so = bpy.data.objects.new("SunExt", ld); bpy.context.scene.collection.objects.link(so)
    so.rotation_euler = old.rotation_euler
    so.light_linking.receiver_collection = ce
    # blue-violet shade: a soft sky-blue fill that lights only the exterior
    fl = bpy.data.lights.new("SkyFillExt", "SUN"); fl.angle = math.radians(70); fl.energy = lp_["fill_e"]   # dusk: fades out by -7 deg
    fl.color = (0.30, 0.45, 1.0)
    fo = bpy.data.objects.new("SkyFillExt", fl); bpy.context.scene.collection.objects.link(fo)
    fo.rotation_euler = (math.radians(15), 0, 0)
    fo.light_linking.receiver_collection = ce
    # fog gets its own copy of the old sun whose shadows are not blocked by anything: no hill/tree streaks in the haze
    fg = bpy.data.lights.new("SunFog", "SUN"); fg.angle = old.data.angle; fg.energy = old.data.energy * _expo(el, az); fg.color = old.data.color
    go = bpy.data.objects.new("SunFog", fg); bpy.context.scene.collection.objects.link(go)
    go.rotation_euler = old.rotation_euler
    go.light_linking.receiver_collection = ch
    go.light_linking.blocker_collection = bpy.data.collections.new("NoBlockers")
    if "nosunfog" in DEBUG:
        fg.energy = 0.0
    old.light_linking.receiver_collection = ci
    SKY["ext_sun"] = so.name
    _darken_ground((1.0 - 0.65 * hi) * (1.0 - (1.0 - GROUND_GAIN) * low))   # high sun: stronger sun, darker ground = same lit value, darker shadows
    old.data.energy *= _expo(el, az)
    for m in bpy.data.materials:   # the cedar was crushed black: a little sky fill / translucency as emission
        if m.name.startswith("CedarFoliage") and m.use_nodes:
            b = m.node_tree.nodes["Principled BSDF"]
            b.inputs["Emission Color"].default_value = (0.10, 0.18, 0.06, 1); b.inputs["Emission Strength"].default_value = 0.5 * _expo(el, az)
        elif m.name.startswith("CedarTrunk") and m.use_nodes:
            b = m.node_tree.nodes["Principled BSDF"]
            b.inputs["Emission Color"].default_value = (0.10, 0.06, 0.03, 1); b.inputs["Emission Strength"].default_value = 0.25 * _expo(el, az)
    if "noportal" in DEBUG:
        for pn in ("WindowPortal", "WindowPortal2"):
            bpy.data.objects[pn].hide_render = True
    if "noglass" in DEBUG:
        for o in bpy.data.objects:
            if o.type == "MESH" and any(m and m.name.startswith("Glass") for m in o.data.materials):
                o.hide_render = True
    return len(ext)


FILL_LOW = float(os.environ.get("SKY_FILL", 0.0))   # world fill at sunset: lower fill = deeper shadows outside (the room gets 45% of its old sky light)
FILL = 1.0
BLUE_GAIN = float(os.environ.get("BLUE_GAIN", 1.0))
GROUND_GAIN = float(os.environ.get("GROUND_GAIN", 0.5))
DEBUG = os.environ.get("SKY_DEBUG", "")   # bisect switches: nofog, nosunfog, noalps, nofill


def apply(B, room, el, az):
    bpy.context.scene["A_quality"], bpy.context.scene["A_ext"] = B.A["quality"], B.A["ext"]
    bpy.context.scene["sun_dir"] = tuple(B.A["sun_dir"])   # kept in the .blend: retime_all replaces the constant copies of it
    _backdrops(B, room, el)
    if "noalps" in DEBUG:
        for o in [o for o in bpy.data.objects if o.name.startswith("Alps_")]:
            o.hide_render = True
    orig_sky, orig_cl, orig_hz = B.build_sky, B.build_clouds, B.hazify
    B.hazify = lambda mat, L, gain=1.0, cap=0.9: None          # later ext modules: no per-material fog, the volume handles it
    B.build_clouds = lambda preset: []                          # clouds live in the sky-dome world shader

    def build_sky(el_, az_):
        orig_sky(el_, az_)                                      # Sun lamp, window portals, the lamp aim assert
        d = bpy.data.objects.get("SunDisc")                     # build_sky only makes it for el > -1
        assert d is not None or el_ <= -1, "SunDisc missing above the horizon"
        if d is not None:
            bpy.data.objects.remove(d, do_unlink=True)         # the disc is drawn in the world shader instead
        _world(B, el_, az_)
        print(f"sky: {_register_night_emitters(night_fade(el_))} night-fade emitters registered, night_fade({el_:.1f}) = {night_fade(el_):.2e}", flush=True)
        n = _strip_hazify(bpy.data.materials)
        names = _volume_layers(B, room, el_, az_) if HAZE else []   # haze now belongs to aerial.py; SKY_HAZE=1 brings the volume back
        if "nofog" in DEBUG:
            for n_ in names:
                bpy.data.objects[n_].hide_render = True
        nl = _golden_sun(B, room, el_, az_)
        print(f"sky: {nl} exterior objects lit by SunExt; world rebuilt, {n} hazify mixes removed, haze {names}", flush=True)
    B.build_sky = build_sky
