"""Real photo backplate for the far background (--ext sky,hills,backplate). Needs sky.py loaded first (asserted).

BACKPLATE=<Poly Haven HDRI id>[,<id>...] (CC0, downloaded once into scene/cache/hdri/; default fouriesburg_mountain_lookout).
BP_MODE:
  band  (default) the photo's distant mountain band only (elevation -3..+8 deg), keyed off its own sky and composited over the
        procedural sky.py sky. Mountains are fixed in the world (photo sun -> BP_AZ, default 300 = July sunset bearing, which
        also puts the photo's tall left peak near Monviso's 272 deg). Graded every frame: photo / photo-sky-above-skyline *
        procedural sky, so the band takes the current sky colour/brightness and the procedural sun moves freely.
  full  the whole photo is the camera-ray sky, rotated so its sun sits on our sun azimuth; sun disc and clouds frozen.
        SunExt colour and haze albedo are tinted to the photo (sun colour, horizon colour).
  xfade several photos (BACKPLATE=a,b,c, same site), full mode each, weights by sun elevation vs each photo's sun elevation.
REMOVES: "Alps_Hills*", "Alps_Range" (procedural emission backdrops). Room lighting (non-camera rays) is unchanged.
"""
import math, os
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
MODE = os.environ.get("BP_MODE", "band")
assert MODE in ("band", "full", "xfade"), MODE
NAMES = os.environ.get("BACKPLATE", "fouriesburg_mountain_lookout").split(",")
assert MODE == "xfade" or len(NAMES) == 1, NAMES
BP_AZ = float(os.environ.get("BP_AZ", 300.0))          # band: world azimuth the photo's sun bearing is mapped to
SECTOR = tuple(float(x) for x in os.environ.get("BP_SECTOR", "-90,18").split(","))   # band: usable photo azimuths rel. to its sun (fouriesburg: a wall at +22)
assert len(SECTOR) == 2 and SECTOR[0] < SECTOR[1] - 16, SECTOR
BAND = (-3.0, 8.0)                                     # deg, photo rows kept in band mode
VEIL = float(os.environ.get("BP_VEIL", 0.0))           # band: extra haze veil over the photo
CHROMA = float(os.environ.get("BP_CHROMA", 0.0))      # band: share of the photo's own terrain/sky hue ratio (0 = luminance only)
CONTRAST = float(os.environ.get("BP_CONTRAST", 1.6))   # band: ratio**CONTRAST, offsets the SkyHaze volume the camera ray still crosses
INFO = {}                                              # name -> dict(sun_u, sun_el, sun_rgb, hor_rgb, path)


def _local(name):
    return os.path.exists(name) or "/" in name or bool(os.path.splitext(name)[1])


def _path(name):
    if _local(name):
        assert os.path.exists(name), name
        return name
    sky = __import__("sky")
    res = os.environ.get("BP_RES", "24k" if sky.QUALITY == "final" else "8k")
    info = sky._ph(f"https://api.polyhaven.com/files/{name}")["hdri"]
    res = res if res in info else max(info, key=lambda r: int(r[:-1]))
    p = os.path.join(HERE, "..", "cache", "hdri", f"{name}_{res}.hdr")
    if not os.path.exists(p):
        import urllib.request
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(urllib.request.urlopen(urllib.request.Request(info[res]["hdr"]["url"], headers={"User-Agent": "scene-build"})).read())
    assert os.path.getsize(p) > 5e6, p
    return p


def _load(name):
    """Image + analysis (equirect only): sun position (u, elevation) or None, sun colour, horizon colour near the sun. Rows: 0 = bottom (Blender)."""
    im = bpy.data.images.load(_path(name)); flt = im.is_float
    im.colorspace_settings.name = "Linear Rec.709" if flt else "sRGB"
    w, h = im.size
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h, w, 4)[..., :3]
    if not flt:
        a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4).astype(np.float32)   # byte images come out sRGB-encoded
    proj = os.environ.get("BP_PROJ", "equirect" if abs(w / h - 2) < 0.05 else "cyl")
    assert proj in ("equirect", "cyl", "rect") and (proj == "equirect" or MODE == "band"), proj
    d = dict(im=im, a=a, proj=proj, sun_u=None, sun_el=None, sun_rgb=None, hor_rgb=None)
    if proj == "equirect":
        s = max(1, w // 2048); sm = a[::s, ::s]
        lum = sm @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        lum[: lum.shape[0] // 2] = 0                                        # sun is above the horizon
        y, x = np.unravel_index(lum.argmax(), lum.shape)
        if lum.max() > 50 * np.median(lum[lum > 0]):
            su, se = (x + 0.5) / lum.shape[1], ((y + 0.5) / lum.shape[0] - 0.5) * 180
            sun = sm[y, x] / sm[y, x].max()
            r0 = int((0.5 + 2.0 / 180) * h); r1 = int((0.5 + 6.0 / 180) * h); c = int(su * w); dd = int(w * 15 / 360)
            hor = np.take(a[r0:r1], np.arange(c - dd, c + dd) % w, axis=1).reshape(-1, 3).mean(0)
            d.update(sun_u=su, sun_el=se, sun_rgb=sun, hor_rgb=hor)
        assert MODE == "band" or d["sun_u"] is not None, f"{name}: no clear sun peak"
    INFO[name] = d
    print(f"backplate {name}: {w}x{h} {proj} sun u={d['sun_u']} el={d['sun_el']}", flush=True)
    return d


def _bilin(p, x, y):
    """Bilinear sample of p (rows top first) at pixel-edge coords x (W,) and y (R, W or 1), edge-clamped."""
    x = np.clip(x - 0.5, 0, p.shape[1] - 1.001); y = np.clip(y - 0.5, 0, p.shape[0] - 1.001)
    x0, y0 = x.astype(int), y.astype(int); fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return (p[y0, x0] * (1 - fx) + p[y0, x0 + 1] * fx) * (1 - fy) + (p[y0 + 1, x0] * (1 - fx) + p[y0 + 1, x0 + 1] * fx) * fy


def _src(d):
    """Band rows (top first), azimuth span (deg), u of the reference column, world azimuth it maps to. Non-equirect photos are
    resampled to an equirect-style band (linear in azimuth over the photo's hfov, native angular resolution)."""
    a = d["a"]; h, w, _ = a.shape
    rc = float(os.environ.get("BP_REF_COL", w * d["sun_u"] if d["sun_u"] is not None else w / 2)); ra = float(os.environ.get("BP_REF_AZ", BP_AZ))
    if d["proj"] == "equirect":
        r0, r1 = (int((0.5 + e / 180) * h) for e in BAND)
        return a[r0:r1][::-1], 360.0, rc / w, ra
    assert "BP_HFOV" in os.environ and "BP_HORIZON" in os.environ, "BP_HFOV and BP_HORIZON are required for cyl/rect"
    hf = math.radians(float(os.environ["BP_HFOV"])); yh = float(os.environ["BP_HORIZON"]); cx = w / 2; cyl = d["proj"] == "cyl"
    f = w / hf if cyl else cx / math.tan(hf / 2)
    ppd = f * math.pi / 180
    nw, nr = round(math.degrees(hf) * ppd), round((BAND[1] - BAND[0]) * ppd)
    az = ((np.arange(nw) + 0.5) / nw - 0.5) * hf
    el = np.radians(BAND[1] - (np.arange(nr) + 0.5) / nr * (BAND[1] - BAND[0]))[:, None]
    x = cx + f * (az if cyl else np.tan(az))
    y = yh - np.tan(el) * (f if cyl else np.hypot(f, x - cx)[None])
    rel = (rc - cx) / f if cyl else math.atan((rc - cx) / f)
    return _bilin(a[::-1], x, y), math.degrees(hf), rel / hf + 0.5, ra


def _blur(x, k, axis, wrap):
    k = int(k) | 1; x = np.moveaxis(x, axis, 0); x = np.pad(x, [(k // 2, k // 2)] + [(0, 0)] * (x.ndim - 1), mode="wrap" if wrap else "edge")
    c = np.concatenate([np.zeros_like(x[:1]), np.cumsum(x, 0, dtype=np.float64)])
    return np.moveaxis((c[k:] - c[:-k]) / k, 0, axis)


def _skyline(C, S=3, lam=0.05):
    """Viterbi: min-cost row per column, |row change| <= S per column at lam cost per row (steep but continuous slopes)."""
    R, W = C.shape; pen = lam * np.abs(np.arange(-S, S + 1))[:, None]
    idx = np.arange(R)[None] + np.arange(2 * S + 1)[:, None]; bp = np.zeros((W, R), np.int8); D = C[:, 0].copy()
    for c in range(1, W):
        P = np.pad(D, S, constant_values=np.inf)[idx] + pen
        bp[c] = P.argmin(0); D = C[:, c] + P.min(0)
    r = np.empty(W, int); r[-1] = D.argmin()
    for c in range(W - 1, 0, -1):
        r[c - 1] = r[c] + bp[c, r[c]] - S
    return r


def _band_images(name):
    """Key the sky: alpha 1 = photo terrain. Skyline = Viterbi path over the vertical edge cost (see below), terrain held to the
    bottom. Also a 1-row 'ref' image: sky colour just above the skyline (box-blurred 3 deg), the divisor for the per-frame grade."""
    d = INFO[name]; b, span, u0, az = _src(d); R, w, _ = b.shape; ppd = w / span
    d.update(span=span, u0=u0, az=az); wrap = span == 360
    lum = np.log(np.maximum(b @ np.array([0.2126, 0.7152, 0.0722], np.float32), 1e-4))
    blu = b[..., 2] / np.maximum(b.sum(-1), 1e-4)
    sw = max(1, int(ppd * 0.3))                                         # 0.3 deg horizontal smoothing against noise
    lum, blu = _blur(lum, sw, 1, wrap), _blur(blu, sw, 1, wrap)
    # |d log L| so snow brighter than the sky still counts as an edge, + sky-to-ground drop in blue chromaticity (snow/rock are less blue than sky)
    C = -(np.abs(lum[1:] - lum[:-1]) + 4 * np.maximum(blu[:-1] - blu[1:], 0))
    rr = BAND[1] - np.arange(R - 1) / R * (BAND[1] - BAND[0])
    C[(rr > 6.0) | (rr < 0.3)] = 0
    sky_row = _skyline(C) + 1
    if d["sun_u"] is not None and wrap and BAND[0] < d["sun_el"] < BAND[1]:   # the sun disc fools the edge finder: bridge it
        cs = np.arange(w); near = np.abs((cs - d["sun_u"] * w + w / 2) % w - w / 2) < w * 2.0 / 360
        sky_row[near] = np.interp(cs[near], cs[~near], sky_row[~near])
    terr = np.arange(R)[:, None] >= sky_row[None]
    k = max(2, int(ppd * 0.8))                                           # 0.8 deg of sky above the skyline
    rows = np.clip(sky_row[None] - 1 - np.arange(k)[:, None], 0, R - 1)
    ref = _blur(b[rows, np.arange(w)[None]].mean(0), int(ppd * 3), 0, wrap)
    al = terr.astype(np.float32)
    al = 0.25 * np.roll(al, 1, 0) + 0.5 * al + 0.25 * np.roll(al, -1, 0)    # 1 px soft edge
    out = np.concatenate([b, al[..., None]], -1)[::-1]
    d["key"] = (b, al)
    ib = bpy.data.images.new(f"BP_band_{name}", w, R, alpha=True, float_buffer=True)
    ib.colorspace_settings.name = "Linear Rec.709"; ib.alpha_mode = "STRAIGHT"
    ib.pixels.foreach_set(out.astype(np.float32).ravel()); ib.pack()
    ir = bpy.data.images.new(f"BP_ref_{name}", w, 1, float_buffer=True); ir.colorspace_settings.name = "Linear Rec.709"
    ir.pixels.foreach_set(np.concatenate([ref, np.ones((w, 1))], -1).astype(np.float32).ravel()); ir.pack()
    print(f"backplate band: {w}x{R} span {span:.1f} deg, terrain cover {al.mean():.2f}, skyline el {BAND[1] - sky_row.mean() / R * (BAND[1] - BAND[0]):.1f} deg mean", flush=True)
    return ib, ir


def _uv(N, nt, az_off_deg, u0, el_lo=-90.0, el_hi=90.0, span=360.0):
    """World direction -> (u, v) in a photo crop spanning el_lo..el_hi and `span` deg of azimuth: u = u0 + (az - az_off) / span (right = clockwise).
    Also returns el, t (wrapped az - az_off in turns) and the u socket."""
    tc = N.node("ShaderNodeTexCoord").outputs["Object"]
    dn = N.vmath("NORMALIZE", tc).outputs[0]
    xyz = N.node("ShaderNodeSeparateXYZ"); nt.links.new(dn, xyz.inputs[0])
    az = N.math("ARCTAN2", xyz.outputs["X"], xyz.outputs["Y"])
    t = N.math("SUBTRACT", N.math("FRACT", N.math("ADD", N.math("MULTIPLY", N.math("SUBTRACT", az, math.radians(az_off_deg)), 1 / (2 * math.pi)), 0.5)), 0.5)
    u = N.math("ADD", N.math("MULTIPLY", t, 360 / span), u0)
    el = N.math("ARCSINE", N.math("MINIMUM", N.math("MAXIMUM", xyz.outputs["Z"], -1.0), 1.0))
    v = N.math("DIVIDE", N.math("SUBTRACT", el, math.radians(el_lo)), math.radians(el_hi - el_lo))
    c = N.node("ShaderNodeCombineXYZ"); nt.links.new(u, c.inputs[0]); nt.links.new(v, c.inputs[1])
    return c.outputs[0], el, t, u


def _tex(N, nt, im, uv, ext="REPEAT"):
    t = N.node("ShaderNodeTexImage", image=im, interpolation="Cubic", extension=ext)
    nt.links.new(uv, t.inputs[0])
    return t


def _hook(nt):
    """sky.py world: fin = Mix(room sky, tone + sun) -> Background. Return (fin, toned sky without sun, sun term, direction node)."""
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    fin = bg.inputs[0].links[0].from_node
    add = fin.inputs[7].links[0].from_node
    assert fin.type == "MIX" and add.type == "VECT_MATH" and add.operation == "ADD", (fin.type, add.type)
    return fin, add.inputs[0].links[0].from_socket, add.inputs[1].links[0].from_socket


def _clamp_sky_dir(nt, N):
    """Below the horizon the camera sky repeats the horizon colour (the band's grade samples it under the 3D skyline)."""
    nd = next(n for n in nt.nodes if n.type == "VECT_MATH" and n.operation == "NORMALIZE" and n.inputs[0].links
              and n.inputs[0].links[0].from_node.type == "TEX_COORD")
    src = nd.inputs[0].links[0].from_socket
    xyz = N.node("ShaderNodeSeparateXYZ"); nt.links.new(src, xyz.inputs[0])
    c = N.node("ShaderNodeCombineXYZ"); nt.links.new(xyz.outputs["X"], c.inputs[0]); nt.links.new(xyz.outputs["Y"], c.inputs[1])
    nt.links.new(N.math("MAXIMUM", xyz.outputs["Z"], 0.004), c.inputs[2])
    lp = N.node("ShaderNodeLightPath")                                  # camera/window rays only: lighting keeps the real lower hemisphere
    mx = N.node("ShaderNodeMix", data_type="VECTOR")
    nt.links.new(N.math("MAXIMUM", lp.outputs["Is Camera Ray"], lp.outputs["Is Transmission Ray"]), mx.inputs[0])
    nt.links.new(src, mx.inputs[4]); nt.links.new(c.outputs[0], mx.inputs[5])
    nt.links.new(mx.outputs[1], nd.inputs[0])


def _band(B, nt, N, el, az):
    name = NAMES[0]; d = _load(name)
    ib, ir = _band_images(name)
    _clamp_sky_dir(nt, N)
    fin, tone, sun = _hook(nt)
    uv, e, t, u = _uv(N, nt, d["az"], d["u0"], *BAND, span=d["span"])
    ext = "REPEAT" if d["span"] == 360 else "CLIP"
    tb = _tex(N, nt, ib, uv, ext)
    uvr = N.node("ShaderNodeCombineXYZ"); nt.links.new(u, uvr.inputs[0]); uvr.inputs[1].default_value = 0.5
    tr = _tex(N, nt, ir, uvr.outputs[0], ext)
    ratio = N.vmath("DIVIDE", tb.outputs["Color"], N.vmath("MAXIMUM", tr.outputs["Color"], (1e-4,) * 3).outputs[0]).outputs[0]
    lum = N.vmath("DOT_PRODUCT", ratio, (0.2126, 0.7152, 0.0722)).outputs["Value"]
    rl = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX"); rl.inputs[0].default_value = CHROMA
    nt.links.new(lum, rl.inputs[6]); nt.links.new(ratio, rl.inputs[7])
    ratio = N.vmath("POWER", N.vmath("MINIMUM", rl.outputs[2], (1.5, 1.5, 1.5)).outputs[0], (CONTRAST,) * 3).outputs[0]
    graded = N.vmath("MULTIPLY", ratio, tone).outputs[0]
    veil = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX"); veil.inputs[0].default_value = VEIL
    nt.links.new(graded, veil.inputs[6]); nt.links.new(tone, veil.inputs[7])
    inside = N.math("MULTIPLY", N.ramp(e, math.radians(BAND[0]), math.radians(BAND[0] + 0.5)), N.ramp(e, math.radians(BAND[1]), math.radians(BAND[1] - 1.0)))
    a = N.math("MULTIPLY", tb.outputs["Alpha"], inside)
    if d["proj"] == "equirect" and (d["sun_u"] is not None or "BP_SECTOR" in os.environ):
        a = N.math("MULTIPLY", a, N.math("MULTIPLY", N.ramp(t, SECTOR[0] / 360, (SECTOR[0] + 8) / 360), N.ramp(t, SECTOR[1] / 360, (SECTOR[1] - 8) / 360)))
    sky_sun = N.vmath("ADD", tone, sun).outputs[0]
    m = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    nt.links.new(a, m.inputs[0]); nt.links.new(sky_sun, m.inputs[6]); nt.links.new(veil.outputs[2], m.inputs[7])
    nt.links.new(m.outputs[2], fin.inputs[7])


def _full(B, nt, N, el, az):
    fin, tone, sun = _hook(nt)
    gain = float(os.environ.get("BP_GAIN", 0.14))
    ds = [_load(n) for n in NAMES]
    cols = []
    for d in ds:
        uv = _uv(N, nt, az, d["sun_u"])[0]
        cols.append(_tex(N, nt, d["im"], uv).outputs["Color"])
    # weights: piecewise-linear in sun elevation between the photos' own sun elevations
    ses = np.array([d["sun_el"] for d in ds]); o = np.argsort(ses)
    wts = np.array([np.interp(el, ses[o], (o == i).astype(float)) for i in range(len(ds))])
    assert abs(wts.sum() - 1) < 1e-6, wts
    acc = None
    for c, wt in zip(cols, wts):
        s = N.vmath("SCALE", c); s.inputs["Scale"].default_value = gain * wt
        acc = s.outputs[0] if acc is None else N.vmath("ADD", acc, s.outputs[0]).outputs[0]
    nt.links.new(acc, fin.inputs[7])
    print(f"backplate full: weights {dict(zip(NAMES, np.round(wts, 2)))}", flush=True)
    # 3D sun and fog follow the photo
    sun_rgb = sum(w * d["sun_rgb"] for w, d in zip(wts, ds)); hor = sum(w * d["hor_rgb"] for w, d in zip(wts, ds))
    se = bpy.data.objects.get("SunExt")
    assert se is not None
    se.data.color = tuple(float(x) for x in sun_rgb / sun_rgb.max())
    hn = hor / (hor @ np.array([0.2126, 0.7152, 0.0722]))
    for m in bpy.data.materials:
        if m.name.startswith("SkyHaze"):
            vs = next(n for n in m.node_tree.nodes if n.type == "SCATTER" or n.bl_idname == "ShaderNodeVolumeScatter")
            c = np.array(vs.inputs["Color"].default_value[:3]); l = c @ np.array([0.2126, 0.7152, 0.0722])
            vs.inputs["Color"].default_value = (*(l * hn), 1)


def apply(B, room, el, az):
    sky = __import__("sky")
    assert B.build_sky.__module__ == "sky", "load sky before backplate: --ext sky,hills,backplate"
    for o in [o for o in bpy.data.objects if o.name.startswith(("Alps_Hills", "Alps_Range"))]:
        bpy.data.objects.remove(o, do_unlink=True)
    prev = B.build_sky

    def build_sky(el_, az_):
        prev(el_, az_)
        w = bpy.context.scene.world
        assert w.name == sky.SKY["world"], w.name
        (_band if MODE == "band" else _full)(B, w.node_tree, sky._N(w.node_tree), el_, az_)
        for k in INFO.values():
            k.pop("a", None); k.pop("key", None)                                         # free the float copy
    B.build_sky = build_sky
