"""Eye-like viewing post ("like your eye saw it"), built on gpurender/viewpost.py (glare, vignette mask, PNG/ICC writers, dither).

    python eyepost.py render  in.exr  el_deg  ev  out_prefix     linear EXR (Rec.709) -> <prefix>_p3_16.png + <prefix>_srgb_8.png
    python eyepost.py photo   in.jpg  out_prefix                  display-referred photo -> eye version (+ before/after sheet)
    from eyepost import eye; dl = eye(x_exposed_linear_709, el)   -> display-linear Display P3 (h, w, 3) in 0..1

Chain (scene-linear Rec.709 in, exposure already applied, 1.0 = display white for the frame's adaptation):
 1. veiling glare: viewpost.glare (only the energy above display white, i.e. the sun, its aureole and the sun-lit sky near it; 4 % re-spread by
    3 Gaussians, energy conserving), driven by a copy capped at GLARE_CAP (12) x white so that the sun disc gives a gentle veil, not a
    flood (uncapped, the Nishita disc at ~1e5 x white whitened a third of the frame). Nothing below white is touched, so shadows keep their depth (no camera flare / haze).
 2. Purkinje shift at dusk: gpurender/timeofday.purkinje(x, el) (identity at el >= -4 deg).
 3. local adaptation instead of a camera tone curve: log2 luminance is split by an edge-aware guided filter (radius RADIUS x width, eps
    EPS stops^2) into a base (adaptation field) and detail. The base is compressed towards the frame's own adaptation level G (log-mean of
    the base): regions darker than G by COMPRESS (0.92: the rendered sun : shade ratio on the lawn, 8.6, stays 7.3; 0.85 made it 6.4), brighter ones by COMPRESS_HI (0.90:
    the sky and sunlit surfaces keep their brightness; the soft shoulder of step 4 takes the rest), the detail is kept x DETAIL (1.10), plus a fine-scale
    (sigma ~1.2 px) micro-contrast boost x MICRO (+0.30 of the fine detail, in log luminance: crisp edges, no colour fringes). Shadows open
    up, bright areas come down, and the global level (night stays dark) is left to the exposure.
 4. soft display shoulder: identity up to 0.62 of white, then an exponential roll-off to 1.0 (no S-curve, no toe: mid-tones and shadows
    keep their linear relation), colour by luminance ratio, out-of-gamut colours pulled towards their own luminance (no hue shift).
 4b. at a sun below 12 deg (July mornings and evenings) steps 3's compression is stronger (sky: COMPRESS_HI - LOW_HI, shade: COMPRESS - 0.14) and dim colours fade by MESOPIC.
 5. vignette: viewpost.vignette_mask scaled to corner/centre = VIG (0.97: the eye has none, a hint keeps the frame from looking flat).
 6. Rec.709 -> Display P3 (linear), viewpost.write: 16-bit Display P3 PNG + 8-bit sRGB PNG with TPDF dither (no banding).
No noise is added, no chromatic aberration, no bloom on mid-tones. For photos (display-referred JPEG): sRGB decode as an approximation of
scene-linear, lateral chromatic aberration of the lens removed (radial R/B scale fitted to G edges, reported), chroma denoised (guided by
luminance), then steps 3-6 (no glare: a JPEG has no above-white energy, and the sun is outside the frame).
"""
import math, os, sys
import numpy as np
from scipy.ndimage import uniform_filter, gaussian_filter, map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from gpurender import viewpost as VP  # noqa: E402

RADIUS, EPS = 1 / 40.0, 0.35
COMPRESS, COMPRESS_HI, DETAIL, MICRO, MICRO_SIGMA = 0.92, 0.90, 1.10, 0.30, 1.2
SHOULDER = 0.62
VIG = 0.97
CH_MAX = 0.955          # largest display-linear channel (sRGB 250/255): a smooth shoulder instead of 8-bit clipping
GLARE_CAP = 12.0
LOW_HI, MESOPIC = 0.30, 0.25   # at low sun: extra compression of the bright sky; colour lost in dim areas
LUM = VP.LUM
M709_TO_P3 = np.linalg.inv(VP.P3_TO_709).astype(np.float32)


def guided(I, r, eps):
    """He et al. guided filter of I by itself (box radius r)."""
    k = 2 * r + 1
    m = uniform_filter(I, k, mode="reflect"); v = uniform_filter(I * I, k, mode="reflect") - m * m
    a = v / (v + eps); b = m - a * m
    return uniform_filter(a, k, mode="reflect") * I + uniform_filter(b, k, mode="reflect")


def local_adapt(x, compress=COMPRESS, compress_hi=COMPRESS_HI, detail=DETAIL, micro=MICRO):
    """x: (h, w, 3) linear, exposed. Returns (y, info): luminance remapped by local adaptation, colour by ratio."""
    h, w = x.shape[:2]
    Y = np.maximum(x @ LUM, 1e-7); l = np.log2(Y)
    r = max(4, int(round(w * RADIUS)))
    base = guided(l, r, EPS)
    G = float(np.mean(base))
    fine = l - gaussian_filter(l, MICRO_SIGMA, mode="reflect")
    dB = base - G
    lo = G + np.where(dB < 0, compress, compress_hi) * dB + detail * (l - base) + micro * fine
    Yo = 2.0 ** lo
    y = x * (Yo / Y)[..., None]
    return y, dict(G=G, range_in=float(np.percentile(base, 99) - np.percentile(base, 1)), r=r)


def shoulder(y):
    """Luminance shoulder: identity below SHOULDER, exponential roll-off to 1; chroma kept, then gamut-pulled towards luminance."""
    Y = np.maximum(y @ LUM, 1e-9); s = SHOULDER
    Yd = np.where(Y < s, Y, s + (CH_MAX - s) * (1 - np.exp(-(Y - s) / (CH_MAX - s))))
    z = y * (Yd / Y)[..., None]
    mx = z.max(-1)
    over = mx > CH_MAX
    if over.any():   # mix towards grey of the same luminance until the largest channel fits under CH_MAX (8-bit <= 250 + dither: no clipped sky)
        Yz = np.minimum((z @ LUM)[..., None], CH_MAX); t = np.clip((mx - CH_MAX) / np.maximum(mx - Yz[..., 0], 1e-9), 0, 1)[..., None]
        z = np.where(over[..., None], z + (Yz - z) * t, z)
    return np.clip(z, 0.0, CH_MAX)


def vignette(h, w):
    m = VP.vignette_mask(h, w); m = m / m[h // 2, w // 2]
    return 1.0 - (1.0 - m) * (1.0 - VIG) / (1.0 - VP.VIG_CORNER)


def _ss(t):
    t = min(max(t, 0.0), 1.0); return t * t * (3 - 2 * t)


def eye(x, el=30.0, glare=True):
    """exposed scene-linear Rec.709 (h, w, 3) -> display-linear Display P3 (h, w, 3) in 0..1."""
    from gpurender import timeofday
    x = x.astype(np.float32)
    if glare:   # viewpost.glare on a copy whose luminance is capped at GLARE_CAP x white: the sun disc (~1e5 x white) would otherwise flood the frame
        Y = np.maximum(x @ LUM, 1e-9); xc = x * np.minimum(1.0, GLARE_CAP / Y)[..., None]
        x = x + (VP.glare(xc) - xc)
    x = timeofday.purkinje(x, el)
    low = _ss((12.0 - el) / 10.0) * _ss((el + 14.0) / 6.0)      # low sun and twilight (0 above 12 deg: the photo season is untouched)
    if low > 0:   # shaded land under a bright sky: the eye adapts to each on its own, so the sky keeps its colour; dim colours lose some strength (mesopic vision)
        Y = (x @ LUM)[..., None]; x = Y + (x - Y) * (1.0 - low * MESOPIC * (1.0 - np.clip(Y / 0.25, 0, 1)))
    y, info = local_adapt(np.maximum(x, 0), COMPRESS - 0.14 * low, COMPRESS_HI - LOW_HI * low)
    d = shoulder(y) * vignette(*x.shape[:2])[..., None]
    p3 = np.clip(d @ M709_TO_P3.T, 0.0, 1.0)
    eye.info = info
    return p3


def write(p3_lin, png16, png8, seed=0):
    return VP.write(p3_lin, png16, png8, VP.dither_field(*p3_lin.shape[:2], seed))


# ----------------------------------------------------------------------------- photo path
def srgb_to_lin(a):
    return VP._dec(a)


def ca_fit(lin):
    """Lateral CA: radial scale of R and B about the centre that best aligns their high-pass edges with G. Returns (sR, sB)."""
    h, w = lin.shape[:2]; yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); cy, cx = (h - 1) / 2, (w - 1) / 2
    hp = lambda c: c - gaussian_filter(c, 2.0)
    g = hp(lin[..., 1]); wgt = np.abs(g) > np.percentile(np.abs(g), 97)
    best = []
    for ch in (0, 2):
        sc = []
        for s in np.linspace(0.996, 1.004, 17):
            c = map_coordinates(lin[..., ch], [cy + (yy - cy) / s, cx + (xx - cx) / s], order=1, mode="nearest")
            e = hp(c); sc.append((np.corrcoef(e[wgt], g[wgt])[0, 1], s))
        best.append(max(sc)[1])
    return tuple(best)


def ca_fix(lin, sR, sB):
    h, w = lin.shape[:2]; yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); cy, cx = (h - 1) / 2, (w - 1) / 2
    out = lin.copy()
    for ch, s in ((0, sR), (2, sB)):
        out[..., ch] = map_coordinates(lin[..., ch], [cy + (yy - cy) / s, cx + (xx - cx) / s], order=1, mode="nearest")
    return out


def chroma_denoise(lin, r=2, eps=1e-4):
    """Chroma (ratio to luminance) smoothed by a guided filter whose guide is the luminance: removes colour noise, keeps edges."""
    Y = np.maximum(lin @ LUM, 1e-6); C = lin / Y[..., None]
    k = 2 * r + 1; mI = uniform_filter(Y, k); vI = uniform_filter(Y * Y, k) - mI * mI
    out = np.empty_like(C)
    for i in range(3):
        mp = uniform_filter(C[..., i], k); cov = uniform_filter(Y * C[..., i], k) - mI * mp
        a = cov / (vI + eps); b = mp - a * mI
        out[..., i] = uniform_filter(a, k) * Y + uniform_filter(b, k)
    return out * Y[..., None]


def photo(path, prefix):
    from PIL import Image
    a = np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255.0
    lin = srgb_to_lin(a).astype(np.float32)
    sR, sB = ca_fit(lin)
    lin = chroma_denoise(ca_fix(lin, sR, sB))
    p3 = eye(lin, el=30.0, glare=False)
    s8 = write(p3, prefix + "_p3_16.png", prefix + "_srgb_8.png")
    print(f"eyepost photo: CA scale R {sR:.4f} B {sB:.4f} (1 = none); adaptation {eye.info}", flush=True)
    return a, s8, (sR, sB)


def sheet(images, labels, path, width=1280):
    """Side-by-side/stacked 8-bit sRGB sheet with labels (PIL)."""
    from PIL import Image, ImageDraw
    ims = [Image.fromarray(np.asarray(i, np.uint8)) for i in images]
    w = width // len(ims) if len(ims) > 1 else width
    ims = [im.resize((w, round(im.height * w / im.width)), Image.LANCZOS) for im in ims]
    H = max(im.height for im in ims); out = Image.new("RGB", (w * len(ims), H + 22), (16, 16, 16)); d = ImageDraw.Draw(out)
    for k, (im, lb) in enumerate(zip(ims, labels)):
        out.paste(im, (k * w, 22)); d.text((k * w + 6, 5), lb, fill=(230, 230, 230))
    out.save(path)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "photo":
        src, pre = sys.argv[2:4]
        a, s8, _ = photo(src, pre)
        sheet([np.round(a * 255), s8], ["photo (camera JPEG)", "eyepost: local adaptation, CA removed, chroma denoise"], pre + "_before_after.png", 2560)
    elif mode == "render":
        exr, el, ev, pre = sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
        from gpurender import splitlib as L
        lin = L.read_exr(exr)[..., :3] * 2.0 ** ev
        p3 = eye(lin, el); write(p3, pre + "_p3_16.png", pre + "_srgb_8.png")
        print(f"eyepost render: el {el} ev {ev:+.2f}; adaptation {eye.info}")
    else:
        raise SystemExit(__doc__)
