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


def _path(name):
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
    """Image + analysis: sun position (u, elevation), sun colour, horizon colour near the sun. Rows: 0 = bottom (Blender)."""
    im = bpy.data.images.load(_path(name)); im.colorspace_settings.name = "Linear Rec.709"
    w, h = im.size
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h, w, 4)[..., :3]
    s = max(1, w // 2048); sm = a[::s, ::s]
    lum = sm @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum[: lum.shape[0] // 2] = 0                                        # sun is above the horizon
    y, x = np.unravel_index(lum.argmax(), lum.shape)
    su, se = (x + 0.5) / lum.shape[1], ((y + 0.5) / lum.shape[0] - 0.5) * 180
    assert lum.max() > 50 * np.median(lum[lum > 0]), f"{name}: no clear sun peak"
    sun = sm[y, x] / sm[y, x].max()
    r0 = int((0.5 + 2.0 / 180) * h); r1 = int((0.5 + 6.0 / 180) * h); c = int(su * w); d = int(w * 15 / 360)
    hor = np.take(a[r0:r1], np.arange(c - d, c + d) % w, axis=1).reshape(-1, 3).mean(0)
    INFO[name] = dict(im=im, a=a, sun_u=su, sun_el=se, sun_rgb=sun, hor_rgb=hor)
    print(f"backplate {name}: {w}x{h} ({w / 360:.0f} px/deg) sun u={su:.3f} el={se:.1f} sun_rgb={np.round(sun, 2)} hor={np.round(hor, 3)}", flush=True)
    return INFO[name]


def _band_images(name):
    """Crop rows BAND, key the sky: alpha 1 = photo terrain. Per column: terrain below the first row (from the top) whose
    luminance drops under 0.8 x the running max above it, held to the bottom. Also a 1-row 'ref' image: sky colour just above
    the skyline (box-blurred 3 deg), the divisor for the per-frame grade."""
    d = INFO[name]; a = d["a"]; h, w, _ = a.shape
    r0, r1 = (int((0.5 + e / 180) * h) for e in BAND)
    b = a[r0:r1][::-1]                                                  # top row first
    lum = np.log(np.maximum(b @ np.array([0.2126, 0.7152, 0.0722], np.float32), 1e-4))
    sw = max(1, int(w * 0.3 / 360)); ker = np.ones(sw) / sw                # 0.3 deg horizontal smoothing against noise
    lum = np.apply_along_axis(lambda c: np.convolve(np.concatenate([c[-sw:], c, c[:sw]]), ker, "same")[sw:-sw], 1, lum)
    g = lum[1:] - lum[:-1]                                              # top-first: a skyline is a big drop
    rr = (BAND[1] - np.arange(len(g)) / len(b) * (BAND[1] - BAND[0]))
    g[(rr > 6.0) | (rr < 0.3)] = 0
    sky_row = g.argmin(0) + 1
    mw = max(3, int(w * 0.15 / 360)) | 1                                 # median across columns kills single-column outliers
    pad = np.concatenate([sky_row[-mw:], sky_row, sky_row[:mw]])
    sky_row = np.median(np.lib.stride_tricks.sliding_window_view(pad, mw), -1)[mw - mw // 2: mw - mw // 2 + w].astype(int)
    cs = np.arange(w); dsun = (cs - d["sun_u"] * w + w / 2) % w - w / 2       # columns from the photo sun
    near = np.abs(dsun) < w * 2.0 / 360                                  # the sun disc fools the edge finder: bridge it
    sky_row[near] = np.interp(cs[near], cs[~near], sky_row[~near])
    terr = np.arange(len(b))[:, None] >= sky_row[None]
    k = max(2, int(h * 0.8 / 180))                                       # 0.8 deg of sky above the skyline
    rows = np.clip(sky_row[None] - 1 - np.arange(k)[:, None], 0, len(b) - 1)
    ref = b[rows, np.arange(w)[None]].mean(0)
    kk = int(w * 3 / 360); ker = np.ones(kk) / kk
    ref = np.stack([np.convolve(np.concatenate([ref[-kk:, i], ref[:, i], ref[:kk, i]]), ker, "same")[kk:-kk] for i in range(3)], -1)
    al = terr.astype(np.float32)
    al = 0.25 * np.roll(al, 1, 0) + 0.5 * al + 0.25 * np.roll(al, -1, 0)    # 1 px soft edge
    out = np.concatenate([b, al[..., None]], -1)[::-1]
    ib = bpy.data.images.new(f"BP_band_{name}", w, r1 - r0, alpha=True, float_buffer=True)
    ib.colorspace_settings.name = "Linear Rec.709"; ib.alpha_mode = "STRAIGHT"
    ib.pixels.foreach_set(out.astype(np.float32).ravel()); ib.pack()
    ir = bpy.data.images.new(f"BP_ref_{name}", w, 1, float_buffer=True); ir.colorspace_settings.name = "Linear Rec.709"
    ir.pixels.foreach_set(np.concatenate([ref, np.ones((w, 1))], -1).astype(np.float32).ravel()); ir.pack()
    print(f"backplate band: {r1 - r0} rows, terrain cover {al.mean():.2f}, skyline el {BAND[1] - sky_row.mean() / (r1 - r0) * (BAND[1] - BAND[0]):.1f} deg mean", flush=True)
    return ib, ir


def _uv(N, nt, az_off_deg, sun_u, el_lo=-90.0, el_hi=90.0):
    """World direction -> (u, v) in a photo crop spanning el_lo..el_hi: u = sun_u + (az - az_off) / 360 (right = clockwise)."""
    tc = N.node("ShaderNodeTexCoord").outputs["Object"]
    dn = N.vmath("NORMALIZE", tc).outputs[0]
    xyz = N.node("ShaderNodeSeparateXYZ"); nt.links.new(dn, xyz.inputs[0])
    az = N.math("ARCTAN2", xyz.outputs["X"], xyz.outputs["Y"])
    u = N.math("ADD", N.math("MULTIPLY", N.math("SUBTRACT", az, math.radians(az_off_deg)), 1 / (2 * math.pi)), sun_u)
    el = N.math("ARCSINE", N.math("MINIMUM", N.math("MAXIMUM", xyz.outputs["Z"], -1.0), 1.0))
    v = N.math("DIVIDE", N.math("SUBTRACT", el, math.radians(el_lo)), math.radians(el_hi - el_lo))
    c = N.node("ShaderNodeCombineXYZ"); nt.links.new(N.math("FRACT", u), c.inputs[0]); nt.links.new(v, c.inputs[1])
    return c.outputs[0], el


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
    uv, e = _uv(N, nt, BP_AZ, d["sun_u"], *BAND)
    tb = _tex(N, nt, ib, uv)
    uvr = N.node("ShaderNodeCombineXYZ"); nt.links.new(uv.node.inputs[0].links[0].from_socket, uvr.inputs[0]); uvr.inputs[1].default_value = 0.5
    tr = _tex(N, nt, ir, uvr.outputs[0])
    ratio = N.vmath("DIVIDE", tb.outputs["Color"], N.vmath("MAXIMUM", tr.outputs["Color"], (1e-4,) * 3).outputs[0]).outputs[0]
    lum = N.vmath("DOT_PRODUCT", ratio, (0.2126, 0.7152, 0.0722)).outputs["Value"]
    rl = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX"); rl.inputs[0].default_value = CHROMA
    nt.links.new(lum, rl.inputs[6]); nt.links.new(ratio, rl.inputs[7])
    ratio = N.vmath("POWER", N.vmath("MINIMUM", rl.outputs[2], (1.5, 1.5, 1.5)).outputs[0], (CONTRAST,) * 3).outputs[0]
    graded = N.vmath("MULTIPLY", ratio, tone).outputs[0]
    veil = N.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX"); veil.inputs[0].default_value = VEIL
    nt.links.new(graded, veil.inputs[6]); nt.links.new(tone, veil.inputs[7])
    inside = N.math("MULTIPLY", N.ramp(e, math.radians(BAND[0]), math.radians(BAND[0] + 0.5)), N.ramp(e, math.radians(BAND[1]), math.radians(BAND[1] - 1.0)))
    turns = N.math("SUBTRACT", N.math("FRACT", N.math("ADD", N.math("SUBTRACT", uv.node.inputs[0].links[0].from_node.inputs[0].links[0].from_socket, d["sun_u"]), 0.5)), 0.5)
    sect = N.math("MULTIPLY", N.ramp(turns, SECTOR[0] / 360, (SECTOR[0] + 8) / 360), N.ramp(turns, SECTOR[1] / 360, (SECTOR[1] - 8) / 360))
    a = N.math("MULTIPLY", N.math("MULTIPLY", tb.outputs["Alpha"], inside), sect)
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
        uv, _ = _uv(N, nt, az, d["sun_u"])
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
            k.pop("a", None)                                            # free the float copy
    B.build_sky = build_sky
