"""Viewing post for a 15" MacBook Air at ~50 cm: veiling glare (linear, before AgX) -> AgX to Display P3 -> soft bezel vignette ->
16-bit Display-P3 PNG (ICC tagged) + 8-bit sRGB fallback (triangular dither). Numpy for glare/vignette/encode; Blender only for AgX.

    python viewpost.py scene.blend linear.exr out_p3_16.png out_srgb_8.png [ev]     (ev default: the blend's view exposure)
    from gpurender import viewpost; viewpost.run(lin, ev, look, png16, png8)          (lin: scene-linear Rec.709 RGBA, top row first)

Glare: drive = the part of each pixel above display white (L > 1 after exposure); 5 % of that energy is removed and re-spread by
3 Gaussians (sigma 20/160/600 px at 2880 wide, scaled with width; weights 0.6/0.28/0.12; 4 % of that energy). No streaks, ghosts, DOF or CA.
Vignette: cos^4 falloff in display-linear light, corner/centre = 0.92. Asserts (each run): pixels at or below white elsewhere change
< 0.5 % on average; a frame with nothing above white is unchanged by the glare; vignette corner/centre 0.92 +- 0.01; the PNG16
carries the Display P3 ICC and bit depth 16; the 8-bit file carries the sRGB ICC.
"""
import math, os, struct, sys, zlib
import numpy as np
from scipy.ndimage import gaussian_filter, zoom

SIGMAS, WEIGHTS, GLARE_E = (20.0, 160.0, 600.0), (0.6, 0.28, 0.12), 0.04   # ~5 % (4 %) of the above-white energy, mostly kept near the source
VIG_CORNER = 0.92
LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)   # Rec.709 linear
P3_TO_709 = np.array([[1.2249, -0.2247, 0.0], [-0.0420, 1.0419, 0.0], [-0.0197, -0.0786, 1.0979]], np.float32)   # linear Display P3 -> linear sRGB (D65)


def _icc(name):
    import bpy
    p = os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "colormanagement", "icc", name)   # Blender's own display profiles
    assert os.path.isfile(p), p
    return open(p, "rb").read()


def _blur(x, s):
    """Gaussian blur of an (h, w, 3) image with sigma s px; wide sigmas on a downsampled copy (block mean), then bilinear upsample."""
    k = max(1, int(s // 20))
    if k == 1:
        return gaussian_filter(x, (s, s, 0), mode="nearest", truncate=3.0)
    h, w = x.shape[:2]; H, W = -(-h // k) * k, -(-w // k) * k
    xp = np.pad(x, ((0, H - h), (0, W - w), (0, 0)), mode="edge").reshape(H // k, k, W // k, k, 3).mean((1, 3))
    b = gaussian_filter(xp, (s / k, s / k, 0), mode="nearest", truncate=3.0)
    return zoom(b, (k, k, 1), order=1)[:h, :w]


def glare(x):
    """x: exposed scene-linear RGB (h, w, 3). Returns x with 5 % of the above-white energy re-spread (energy conserving)."""
    L = x @ LUM
    drive = x * np.clip(1.0 - 1.0 / np.maximum(L, 1e-6), 0.0, 1.0)[..., None]   # the part of each pixel above display white
    if not drive.any():
        return x.copy()
    s = x.shape[1] / 2880.0
    spread = sum(w * _blur(drive, sg * s) for sg, w in zip(SIGMAS, WEIGHTS))
    return x + GLARE_E * (spread - drive)


def vignette_mask(h, w):
    """cos^4 of the off-axis angle for a pinhole whose corner angle gives VIG_CORNER: 1 at the centre, 0.92 in the corners."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot(xx - (w - 1) / 2, yy - (h - 1) / 2)
    f = r.max() / math.tan(math.acos(VIG_CORNER ** 0.25))
    return (np.cos(np.arctan(r / f)) ** 4).astype(np.float32)


def _dec(v):   # sRGB/Display-P3 transfer -> linear
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def _enc(v):
    v = np.clip(v, 0.0, 1.0); return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)


def _png(path, rgb_int, depth, icc, icc_name):
    """minimal PNG writer: RGB, 8 or 16 bit, filter 0, iCCP chunk with the given profile."""
    h, w, _ = rgb_int.shape
    raw = (rgb_int.astype(">u2") if depth == 16 else rgb_int.astype(np.uint8)).reshape(h, -1)
    data = b"".join(b"\x00" + row.tobytes() for row in raw)
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, 2, 0, 0, 0))
    out += chunk(b"iCCP", icc_name.encode() + b"\x00\x00" + zlib.compress(icc, 9)) + chunk(b"IDAT", zlib.compress(data, 6)) + chunk(b"IEND", b"")
    open(path + ".part", "wb").write(out); os.replace(path + ".part", path)


def png_info(path):
    """(bit depth, embedded ICC bytes) of a PNG written here (or any PNG with an iCCP chunk)."""
    b = open(path, "rb").read(); assert b[:8] == b"\x89PNG\r\n\x1a\n"; i, depth, icc = 8, None, None
    while i < len(b):
        n, t = struct.unpack(">I", b[i:i + 4])[0], b[i + 4:i + 8]; d = b[i + 8:i + 8 + n]
        if t == b"IHDR": depth = d[8]
        if t == b"iCCP": icc = zlib.decompress(d[d.index(b"\x00") + 2:])
        i += 12 + n
    return depth, icc


def agx_p3(x, look):
    """exposed scene-linear Rec.709 RGB (h, w, 3) -> AgX, Display P3 encoded values in 0..1 (float), via Blender's OCIO config."""
    import bpy
    h, w = x.shape[:2]
    bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene
    S.display_settings.display_device = "Display P3"; S.view_settings.view_transform = "AgX"; S.view_settings.exposure = 0.0
    if look: S.view_settings.look = look
    im = bpy.data.images.new("vp_in", w, h, alpha=True, float_buffer=True); im.colorspace_settings.name = "Linear Rec.709"
    px = np.ones((h, w, 4), np.float32); px[..., :3] = x
    im.pixels.foreach_set(np.ascontiguousarray(px[::-1]).ravel())
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "PNG"; I.color_depth = "16"; I.color_mode = "RGB"   # display format: the view transform applies (EXR would stay scene-linear)
    I.color_management = "OVERRIDE"; I.display_settings.display_device = "Display P3"; I.view_settings.view_transform = "AgX"
    I.view_settings.exposure = 0.0
    if look: I.view_settings.look = look
    import tempfile; fd, tmp = tempfile.mkstemp(suffix=".png"); os.close(fd)
    im.save_render(tmp, scene=S)   # AgX -> Display P3, 16-bit encoded
    back = bpy.data.images.load(tmp); back.colorspace_settings.name = "Non-Color"
    a = np.empty(h * w * 4, np.float32); back.pixels.foreach_get(a); os.remove(tmp)
    return np.clip(a.reshape(h, w, 4)[::-1, :, :3], 0.0, 1.0)


def run(lin, ev, look, png16, png8, seed=0):
    x = lin[..., :3].astype(np.float32) * (2.0 ** ev)
    g = glare(x)
    off = (x @ LUM) <= 1.0
    if off.any():
        rel = np.abs(g - x)[off].sum() / x[off].sum()   # energy-weighted mean change of the pixels at or below white
        assert rel < 0.005, f"glare changes below-white pixels by {rel:.4f} on average (max 0.005)"
    xc = x * np.minimum(1.0, 0.99 / np.maximum(x @ LUM, 1e-6))[..., None]   # same frame with nothing above white
    assert np.array_equal(glare(xc), xc), "glare must act only on pixels above display white"
    d = agx_p3(g, look)                                   # Display P3 encoded
    m = vignette_mask(*d.shape[:2]); c = m[m.shape[0] // 2, m.shape[1] // 2]
    assert abs(m[0, 0] / c - VIG_CORNER) <= 0.01 and abs(m[-1, -1] / c - VIG_CORNER) <= 0.01, (m[0, 0], c)
    dl = _dec(d) * m[..., None]                            # vignette in display-linear light
    p3 = _enc(dl)
    _png(png16, np.round(p3 * 65535).astype(np.uint32), 16, _icc("srgb_p3d65_display.icc"), "Display P3")
    s = _enc(np.clip(dl @ P3_TO_709.T, 0.0, 1.0)) * 255.0  # 8-bit sRGB fallback, TPDF dither (+-1 LSB)
    rng = np.random.default_rng(seed); s = s + rng.random(s.shape) - rng.random(s.shape)
    _png(png8, np.clip(np.round(s), 0, 255).astype(np.uint32), 8, _icc("srgb_rec709_display.icc"), "sRGB")
    dep, icc = png_info(png16); assert dep == 16 and icc == _icc("srgb_p3d65_display.icc"), "PNG16 must be 16-bit Display P3"
    dep8, icc8 = png_info(png8); assert dep8 == 8 and icc8 == _icc("srgb_rec709_display.icc")
    return x, g


if __name__ == "__main__":
    import bpy
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from gpurender import splitlib as L
    blend, exr, o16, o8 = sys.argv[1:5]
    bpy.ops.wm.open_mainfile(filepath=blend); v = bpy.context.scene.view_settings
    ev = float(sys.argv[5]) if len(sys.argv) > 5 else v.exposure; look = v.look if v.look not in ("None", "") else None
    lin = L.read_exr(exr)
    x, g = run(lin, ev, look, o16, o8)
    over = (x @ LUM) > 1.0
    print(f"viewpost ok: {lin.shape[1]}x{lin.shape[0]} ev {ev:+.2f} look {look}; above-white px {over.mean() * 100:.2f} %; P3 16-bit -> {o16}; sRGB 8-bit -> {o8}")
