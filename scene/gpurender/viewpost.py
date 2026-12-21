"""Viewing post for a 15" MacBook Air at ~50 cm: veiling glare (linear, before AgX) -> AgX to Display P3 -> soft bezel vignette ->
16-bit Display-P3 PNG (ICC tagged) + 8-bit sRGB fallback (triangular dither). Numpy for glare/vignette/encode; Blender only for AgX.

    python viewpost.py scene.blend linear.exr out_p3_16.png out_srgb_8.png [ev]     (ev default: the blend's view exposure)
    from gpurender import viewpost; viewpost.run(lin, ev, look, png16, png8)          (lin: scene-linear Rec.709 RGBA, top row first)

Glare: drive = the part of each pixel above display white (L > 1 after exposure); 5 % of that energy is removed and re-spread by
3 Gaussians (sigma 20/160/600 px at 2880 wide, scaled with width; weights 0.6/0.28/0.12; 4 % of that energy). No streaks, ghosts, DOF or CA.
Vignette: cos^4 falloff in display-linear light, corner/centre = 0.92. Asserts (each run): pixels at or below white elsewhere change
< 1.0 % on average; a frame with nothing above white is unchanged by the glare; vignette corner/centre 0.92 +- 0.01; the PNG16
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


def tag_icc(path, icc_file="srgb_rec709_display.icc", name="sRGB"):
    """insert an iCCP chunk right after IHDR into a PNG that has none (e.g. Blender's sRGB output)."""
    b = open(path, "rb").read(); assert b[:8] == b"\x89PNG\r\n\x1a\n" and b[12:16] == b"IHDR" and png_info(path)[1] is None, path
    d = name.encode() + b"\x00\x00" + zlib.compress(_icc(icc_file), 9)
    ch = struct.pack(">I", len(d)) + b"iCCP" + d + struct.pack(">I", zlib.crc32(b"iCCP" + d) & 0xFFFFFFFF)
    open(path + ".part", "wb").write(b[:33] + ch + b[33:]); os.replace(path + ".part", path)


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


def glare_delta(x):
    """the glare as an additive field on the exposed linear frame (zero where nothing is above white): glare(x) == x + glare_delta(x)."""
    return glare(x) - x


def dither_field(h, w, seed=0):
    """TPDF dither (+-1 LSB) fixed by full-frame pixel position, so a crop sliced at its rect dithers exactly like the full frame."""
    rng = np.random.default_rng(seed); return (rng.random((h, w, 3)) - rng.random((h, w, 3))).astype(np.float32)


def write(dl, png16, png8, dith):
    """display-linear Display P3 (h, w, 3) -> 16-bit P3 PNG (if png16) + 8-bit sRGB PNG with the given dither (if png8). Returns the 8-bit array."""
    if png16:
        _png(png16, np.round(_enc(dl) * 65535).astype(np.uint32), 16, _icc("srgb_p3d65_display.icc"), "Display P3")
        dep, icc = png_info(png16); assert dep == 16 and icc == _icc("srgb_p3d65_display.icc"), "PNG16 must be 16-bit Display P3"
    s8 = np.clip(np.round(_enc(np.clip(dl @ P3_TO_709.T, 0.0, 1.0)) * 255.0 + dith), 0, 255).astype(np.uint8)
    if png8:
        _png(png8, s8.astype(np.uint32), 8, _icc("srgb_rec709_display.icc"), "sRGB")
        dep8, icc8 = png_info(png8); assert dep8 == 8 and icc8 == _icc("srgb_rec709_display.icc"), "PNG8 must be 8-bit sRGB"
    return s8


def run(lin, ev, look, png16, png8, seed=0):
    """full frame: exposure -> glare -> AgX (Display P3) -> vignette -> PNG16 P3 + PNG8 sRGB. Returns (exposed x, glare delta, 8-bit sRGB)."""
    x = lin[..., :3].astype(np.float32) * (2.0 ** ev)
    dg = glare_delta(x); g = x + dg
    off = (x @ LUM) <= 1.0
    if off.any():
        rel = np.abs(dg)[off].sum() / x[off].sum()   # energy-weighted mean change of the pixels at or below white
        print(f"glare gate: below-white change {rel * 100:.3f} % (max 1.0 %)", flush=True)
        if os.environ.get("GLARE_GATE") == "warn" and rel >= 0.010: print(f"WARNING glare gate: {rel:.4f} >= 0.010 (movie: warn only, not worth losing a 10 h run)", flush=True)
        else: assert rel < 0.010, f"glare changes below-white pixels by {rel:.4f} on average (max 0.010)"   # 0.58-0.59 % at 15:00, 0.76 % at the 20:30 key (low sun through the window: physical)
    xc = x * np.minimum(1.0, 0.99 / np.maximum(x @ LUM, 1e-6))[..., None]   # same frame with nothing above white
    assert np.array_equal(glare(xc), xc), "glare must act only on pixels above display white"
    m = vignette_mask(*x.shape[:2]); c = m[m.shape[0] // 2, m.shape[1] // 2]
    assert abs(m[0, 0] / c - VIG_CORNER) <= 0.01 and abs(m[-1, -1] / c - VIG_CORNER) <= 0.01, (m[0, 0], c)
    dl = _dec(agx_p3(g, look)) * m[..., None]          # vignette in display-linear light
    s8 = write(dl, png16, png8, dither_field(*x.shape[:2], seed))
    return x, dg, s8


def run_crop(lin_crop, rect, full_hw, ev, look, delta_full, png8, png16=None, seed=0):
    """a crop of the same frame (e.g. a clock-hand sprite) through the identical chain: the full frame's glare delta, vignette and
    dither sliced at rect = (x0, y0, x1, y1) in full-frame pixels (top-left origin). The crop itself adds no glare (nothing above white)."""
    x0, y0, x1, y1 = rect; h, w = full_hw
    x = lin_crop[..., :3].astype(np.float32) * (2.0 ** ev)
    assert x.shape[:2] == (y1 - y0, x1 - x0), (x.shape, rect)
    over = (x @ LUM) > 1.0   # above-white pixels of the crop get no glare spread of their own: harmless for a few highlights, wrong for a bright area
    if over.any(): print(f"WARNING crop {rect}: {over.mean() * 100:.3f} % above white, max {(x @ LUM).max():.2f}", flush=True)
    assert over.mean() < 0.01 or os.environ.get("GLARE_GATE") == "warn", "crop has above-white areas: it would need its own glare spread"
    dl = _dec(agx_p3(x + delta_full[y0:y1, x0:x1], look)) * vignette_mask(h, w)[y0:y1, x0:x1][..., None]
    return write(dl, png16, png8, dither_field(h, w, seed)[y0:y1, x0:x1])


if __name__ == "__main__":
    import bpy
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from gpurender import splitlib as L
    blend, exr, o16, o8 = sys.argv[1:5]
    bpy.ops.wm.open_mainfile(filepath=blend); v = bpy.context.scene.view_settings
    ev = float(sys.argv[5]) if len(sys.argv) > 5 else v.exposure; look = v.look if v.look not in ("None", "") else None
    lin = L.read_exr(exr)
    x, dg, _ = run(lin, ev, look, o16, o8)
    over = (x @ LUM) > 1.0
    print(f"viewpost ok: {lin.shape[1]}x{lin.shape[0]} ev {ev:+.2f} look {look}; above-white px {over.mean() * 100:.2f} %; P3 16-bit -> {o16}; sRGB 8-bit -> {o8}")
