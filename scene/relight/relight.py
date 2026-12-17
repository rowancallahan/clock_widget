"""Albedo-swap relight from a multilayer EXR (passes: see scene/gpurender/passes.py).
    new = beauty + (DiffDir + DiffInd) * (new_albedo - DiffCol)      inside Cryptomatte object masks
usage: python relight.py render.exr geo.json today.json out.png [--blend scene.blend] [--hour 15]"""
import json, os, sys
import numpy as np, OpenEXR
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import today as T
FONT = os.path.join(HERE, "..", "overlay", "Caveat.ttf")
DIAL_R_IN, DIAL_R_OUT, GLAZE = 0.045, 0.125, 0.85     # sector band in metres on the dial plane; glaze opacity
TEX = (544, 704)                                      # note texture size, US Letter portrait (216 x 279 mm)
INK = (25, 25, 55)                                    # sRGB ink colour


# ------------------------------------------------------------------ EXR + Cryptomatte
def read_exr(path):
    f = OpenEXR.File(path); parts = {p.name().split(".", 1)[1]: p for p in f.parts}
    ch = lambda n: next(iter(parts[n].channels.values())).pixels.astype(np.float32)
    P = {"beauty": ch("Combined")[..., :3], "dd": ch("Diffuse Direct"), "di": ch("Diffuse Indirect"), "dc": ch("Diffuse Color"),
         "gd": ch("Glossy Direct"), "gi": ch("Glossy Indirect"), "gc": ch("Glossy Color"),
         "nrm": np.stack([parts["Normal"].channels[f"ViewLayer.Normal.{c}"].pixels for c in "XYZ"], -1).astype(np.float32),
         "z": parts["Depth"].channels["ViewLayer.Depth.Z"].pixels.astype(np.float32)}
    hdr = f.parts[0].header; mk = [k for k in hdr if k.endswith("/manifest")]; assert len(mk) == 1, mk
    P["manifest"] = json.loads(hdr[mk[0]])
    P["crypto"] = [{c: parts[f"CryptoObject0{i}"].channels[f"ViewLayer.CryptoObject0{i}.{c}"].pixels for c in "rgba"} for i in range(3)]
    assert P["beauty"].shape == P["dd"].shape == P["dc"].shape
    return P


def crypto_mask(P, name):
    """Coverage (H,W) of one object. The manifest stores the 32-bit pattern of each id float as hex."""
    bits = np.uint32(int(P["manifest"][name], 16)); cov = np.zeros(P["beauty"].shape[:2], np.float32)
    for L in P["crypto"]:
        for i, c in (("r", "g"), ("b", "a")): cov += np.where(L[i].view(np.uint32) == bits, L[c], 0)
    return cov


def smooth_light(P, names, rad=5, sig_s=2.5):
    """The light passes are raw (noisy) while Combined is denoised, so noise would be added wherever the albedo changes.
    Cross-bilateral smoothing of DiffDir+DiffInd and GlossDir+GlossInd inside each object's bbox, guided by normal, depth and
    shading (denoised beauty / albedo), so it does not blur across creases or shadow edges. Sets P['ld'], P['lg']."""
    P["ld"], P["lg"] = P["dd"] + P["di"], P["gd"] + P["gi"]; P["ld_raw"], P["lg_raw"] = P["ld"].copy(), P["lg"].copy()
    lum = lambda x: x @ np.array([.2126, .7152, .0722], np.float32)
    shade = np.log(lum(P["beauty"]) / (lum(P["dc"]) + lum(P["gc"]) + 0.02) + 1e-3)
    for n in names:
        ys, xs = np.nonzero(crypto_mask(P, n) > 0)
        if not len(ys): continue
        y0, y1, x0, x1 = max(ys.min() - rad, 0), ys.max() + rad + 1, max(xs.min() - rad, 0), xs.max() + rad + 1; sl = (slice(y0, y1), slice(x0, x1))
        G = np.concatenate([P["nrm"][sl] / 0.15, (np.log(np.maximum(P["z"][sl], 1e-3)) / 0.05)[..., None], shade[sl][..., None] / 0.35], -1)
        for key in ("ld", "lg"):
            L = P[key][sl]; acc = np.zeros_like(L); wsum = np.zeros(L.shape[:2] + (1,), np.float32)
            Lp = np.pad(L, ((rad, rad), (rad, rad), (0, 0)), mode="edge"); Gp = np.pad(G, ((rad, rad), (rad, rad), (0, 0)), mode="edge"); h, w = L.shape[:2]
            for dy in range(-rad, rad + 1):
                for dx in range(-rad, rad + 1):
                    gs = Gp[rad + dy:rad + dy + h, rad + dx:rad + dx + w]
                    wt = np.exp(-(dx * dx + dy * dy) / (2 * sig_s ** 2) - 0.5 * ((G - gs) ** 2).sum(-1, keepdims=True)).astype(np.float32)
                    acc += wt * Lp[rad + dy:rad + dy + h, rad + dx:rad + dx + w]; wsum += wt
            P[key][sl] = acc / wsum
    return P


# ------------------------------------------------------------------ geometry helpers
def apply_h(H, xy):
    p = np.concatenate([xy, np.ones(xy.shape[:-1] + (1,))], -1) @ H.T; return p[..., :2] / p[..., 2:3]


def fit_homography(corr):
    """corr rows (a, b, x, y): plane metres -> pixels.  Returns (plane->pixel, pixel->plane) 3x3."""
    def dlt(src, dst):
        A = [r for (u, v), (x, y) in zip(src, dst) for r in ([u, v, 1, 0, 0, 0, -x * u, -x * v, -x], [0, 0, 0, u, v, 1, -y * u, -y * v, -y])]
        h = np.linalg.svd(np.array(A))[2][-1]; return h.reshape(3, 3) / h[8]
    c = np.array(corr); Hp = dlt(c[:, :2], c[:, 2:]); Hi = np.linalg.inv(Hp)
    err = np.abs(apply_h(Hp, c[:, :2]) - c[:, 2:]).max(); assert err < 0.05, f"homography err {err}px"
    return Hp, Hi


def raster_uv(note, W, H):
    """Per-pixel UV of a projected note mesh (perspective-correct). Returns uv (H,W,2) and coverage bool (H,W)."""
    V = np.array(note["verts"]); UV = np.array(note["uvs"]); uv = np.zeros((H, W, 2), np.float32); cov = np.zeros((H, W), bool)
    for t in note["tris"]:
        p, z, u = V[t, :2], V[t, 2], UV[t]
        x0, x1 = max(int(p[:, 0].min()), 0), min(int(p[:, 0].max()) + 2, W); y0, y1 = max(int(p[:, 1].min()), 0), min(int(p[:, 1].max()) + 2, H)
        if x0 >= x1 or y0 >= y1: continue
        X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        d = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (p[0, 1] - p[2, 1])
        if abs(d) < 1e-9: continue
        l0 = ((p[1, 1] - p[2, 1]) * (X - p[2, 0]) + (p[2, 0] - p[1, 0]) * (Y - p[2, 1])) / d
        l1 = ((p[2, 1] - p[0, 1]) * (X - p[2, 0]) + (p[0, 0] - p[2, 0]) * (Y - p[2, 1])) / d
        l = np.stack([l0, l1, 1 - l0 - l1], -1); ins = (l >= -1e-6).all(-1)
        w = l / z; w /= w.sum(-1, keepdims=True); val = w @ u
        uv[y0:y1, x0:x1][ins] = val[ins]; cov[y0:y1, x0:x1] |= ins
    return uv, cov


def srgb_dec(c): c = np.asarray(c, np.float32); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)
def srgb_enc(c): c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


# ------------------------------------------------------------------ new albedos
def glaze_factor(a, b, secs):
    """Multiplicative glaze on the dial paint at plane coords (a right, b up) in metres: 1 outside the sectors."""
    r = np.hypot(a, b); ang = np.degrees(np.arctan2(a, b)) % 360; f = np.ones(a.shape + (3,), np.float32)
    for a0, a1, c in secs:
        m = (r >= DIAL_R_IN) & (r <= DIAL_R_OUT) & (ang >= a0) & (ang < a1)
        f[m] = (1 - GLAZE) + GLAZE * srgb_dec(np.array(c) / 255.0)
    return f


def dial_albedo(geo, secs, ss=3):
    """Closure P -> (new DiffCol, new GlossCol): both x glaze. The glaze tints the dial's base colour, and in this asset the
    dial is metallic (its paint lives in GlossCol, DiffCol is ~0), so both must follow. Edges anti-aliased by ss x ss supersampling."""
    Hp, Hi = fit_homography(geo["dial"]["corr"]); W, H = geo["W"], geo["H"]
    t = np.linspace(0, 6.2832, 73); q = apply_h(Hp, np.stack([DIAL_R_OUT * np.cos(t), DIAL_R_OUT * np.sin(t)], -1))
    x0, x1, y0, y1 = [int(v) for v in (q[:, 0].min() - 3, q[:, 0].max() + 4, q[:, 1].min() - 3, q[:, 1].max() + 4)]
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)

    def f(P):
        Fs = 0
        for i in range(ss):
            for j in range(ss):
                X, Y = np.meshgrid(np.arange(x0, x1) + (i + .5) / ss, np.arange(y0, y1) + (j + .5) / ss)
                ab = apply_h(Hi, np.stack([X, Y], -1)); Fs = Fs + glaze_factor(ab[..., 0], ab[..., 1], secs)
        F = np.ones_like(P["dc"]); F[y0:y1, x0:x1] = Fs / ss ** 2; return P["dc"] * F, P["gc"] * F
    return f


def note_ink(lines, size=TEX):
    """Handwriting coverage (h,w) float 0..1 in the note's UV space (row 0 = top = v 1)."""
    S = 2; w, h = size[0] * S, size[1] * S; im = Image.new("L", (w, h), 0); d = ImageDraw.Draw(im)
    font = ImageFont.truetype(FONT, int(h / 13)); y = int(h * 0.09)
    for ln, done in lines:
        tw = d.textlength("- " + ln, font=font); assert tw < w * 0.88, f"line too long for the note: {ln!r}"
        d.text((int(w * 0.08), y), "- " + ln, font=font, fill=255)
        if done: d.rectangle([int(w * 0.08) - 4, y + int(h / 22), int(w * 0.08) + tw + 4, y + int(h / 22) + max(3, h // 230)], fill=255)   # struck through
        y += int(h / 9)
    assert y < h, "too many lines"
    return np.asarray(im.resize(size, Image.LANCZOS), np.float32) / 255.0


def footprint(uv, cov):
    """Texels per screen pixel (u, v) of a note, median over the sheet."""
    gx = np.gradient(uv, axis=1); gy = np.gradient(uv, axis=0); m = cov & np.roll(cov, 1, 0) & np.roll(cov, -1, 0) & np.roll(cov, 1, 1) & np.roll(cov, -1, 1)
    return [float(np.median(np.hypot(gx[..., k][m], gy[..., k][m])) * TEX[k]) for k in (0, 1)]


def blur_ink(ink, foot, k=0.4):
    """Gaussian prefilter, sigma = k x footprint (~Cycles' 1.5 px pixel filter), so a 1 px stroke is area-averaged, not point-sampled."""
    out = ink
    for axis, f in ((1, foot[0]), (0, foot[1])):
        sg = max(k * f, 1e-3); r = int(3 * sg) + 1; ker = np.exp(-0.5 * (np.arange(-r, r + 1) / sg) ** 2); ker /= ker.sum()
        pad = [(0, 0), (0, 0)]; pad[axis] = (r, r); q = np.pad(out, pad, mode="constant")
        out = sum(w * np.take(q, np.arange(i, i + out.shape[axis]), axis=axis) for i, w in enumerate(ker))
    return out.astype(np.float32)


def sample_bilinear(img, uv):   # img (h,w) top-down, uv with v up
    h, w = img.shape; x = uv[..., 0] * w - .5; y = (1 - uv[..., 1]) * h - .5
    x0 = np.clip(np.floor(x).astype(int), 0, w - 2); y0 = np.clip(np.floor(y).astype(int), 0, h - 2)
    fx = np.clip(x - x0, 0, 1); fy = np.clip(y - y0, 0, 1)
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def note_texture(paper_lin, ink):   # (h,w,3) linear albedo in UV space
    return paper_lin[None, None] * (1 - ink[..., None]) + srgb_dec(np.array(INK) / 255.0)[None, None] * ink[..., None]


def note_albedo(geo, name, lines):
    """Closure P -> full-frame albedo: paper with handwriting (ink replaces paper colour where covered)."""
    W, H = geo["W"], geo["H"]; uv, cov = raster_uv(geo["notes"][name], W, H); ink = blur_ink(note_ink(lines), footprint(uv, cov))
    inkc = srgb_dec(np.array(INK) / 255.0)[None]

    def f(P):
        out = P["dc"].copy(); k = sample_bilinear(ink, uv[cov])[:, None]
        out[cov] = P["dc"][cov] * (1 - k) + inkc * k; return out
    return f


# ------------------------------------------------------------------ relight + output
def relight(exr, albedos, png=None, blend=None, smooth=True):
    """albedos: {object name: new diffuse albedo (H,W,3 linear), or (new diffuse, new glossy) albedo, or a closure(P) -> either}.
    new = beauty + (DiffDir+DiffInd)(newD - DiffCol) [+ (GlossDir+GlossInd)(newG - GlossCol)] inside the object's mask. Linear (H,W,3)."""
    P = exr if isinstance(exr, dict) else read_exr(exr); out = P["beauty"].copy()
    if "ld_raw" not in P: smooth_light(P, list(albedos))
    ld, lg = (P["ld"], P["lg"]) if smooth else (P["ld_raw"], P["lg_raw"])
    for name, a in albedos.items():
        new = a(P) if callable(a) else a; nd, ng = new if isinstance(new, tuple) else (new, None)
        assert nd.shape == P["dc"].shape, (name, nd.shape); m = crypto_mask(P, name)[..., None]
        out += ld * (nd - P["dc"]) * m
        if ng is not None: out += lg * (ng - P["gc"]) * m
    if png: save_png(out, png, blend)
    return out


def save_png(lin, path, blend=None):
    """blend=None: plain sRGB. blend=scene.blend: that scene's own view transform (AgX, exposure) via bpy, identical to a render."""
    if blend is None: Image.fromarray((srgb_enc(lin) * 255 + .5).astype(np.uint8)).save(path); return
    import bpy
    bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; h, w = lin.shape[:2]
    img = bpy.data.images.new("rl", w, h, alpha=False, float_buffer=True); img.colorspace_settings.name = "Linear Rec.709"
    img.pixels.foreach_set(np.concatenate([lin[::-1], np.ones((h, w, 1), np.float32)], -1).ravel())
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "PNG"; I.color_depth = "8"
    img.save_render(path, scene=S)


def albedos_for(geo, d, hour):
    al = {"Clock_Body": dial_albedo(geo, T.sectors(d, hour))}
    for n, ls in T.note_split(d).items(): al[n] = note_albedo(geo, n, ls)
    return al


if __name__ == "__main__":
    a = sys.argv[1:]; blend = a[a.index("--blend") + 1] if "--blend" in a else None
    hour = float(a[a.index("--hour") + 1]) if "--hour" in a else 15.0
    exr, gj, tj, out = a[:4]
    relight(exr, albedos_for(json.load(open(gj)), T.load(tj), hour), out, blend)
