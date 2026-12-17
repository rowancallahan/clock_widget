"""Browser-path data: small PNG crops of the dial and note regions, per key time, so scene/live/player.html can recolour them
on a canvas with no Python.   usage:
    python crops.py tone scene.blend tone.json                       view-transform LUT taken from the scene (needs bpy)
    python crops.py export geo.json tone.json outdir base_key HH:MM=render.exr [HH:MM=render.exr ...]
Output  outdir/meta.json, outdir/<region>_mask.png|_uv.png (static), outdir/<HH:MM>/<region>_{light,rest,albedo,glight,galbedo}.png.
light/rest/glight are linear HDR stored as 8 bit:  v = (x / scale)^(1/2.2), scale in meta.  albedo is sRGB.
The EXRs must come from the scene WITHOUT the moving parts (hands, pendulum): the crops replace pixels of the player's base layer."""
import json, os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import relight as R
LUT_N, LUT_MAX = 1024, 16.0      # index = sqrt(x / LUT_MAX) * (LUT_N - 1)
NOTES = ("Note_0", "Note_1", "Note_2", "Note_3")


def tone(blend, out):
    """Display value (0..255) of grey linear ramps through the scene's own view transform (AgX + exposure). One LUT per channel."""
    import bpy
    x = (np.arange(LUT_N) / (LUT_N - 1)) ** 2 * LUT_MAX; ramp = np.repeat(np.repeat(x[None, :, None], 8, 0), 3, 2).astype(np.float32)
    R.save_png(ramp, "/tmp/_ramp.png", blend); im = np.asarray(Image.open("/tmp/_ramp.png").convert("RGB"))[4]
    json.dump({"n": LUT_N, "max": LUT_MAX, "lut": [im[:, c].tolist() for c in range(3)]}, open(out, "w"))
    print("tone lut", im[0], im[-1])


def enc_hdr(x):   # -> uint8 image, scale
    s = max(float(x.max()), 1e-4); return (np.clip(x / s, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8), s


def save(arr, path): Image.fromarray(arr).save(path, optimize=True)


def pack_uv(uv, cov):
    u = np.clip((uv[..., 0] * 4095 + .5).astype(int), 0, 4095); v = np.clip((uv[..., 1] * 4095 + .5).astype(int), 0, 4095)
    out = np.stack([u >> 4, v >> 4, ((u & 15) << 4) | (v & 15)], -1).astype(np.uint8); out[~cov] = 0; return out


def export(geo_json, tone_json, outdir, base_key, exrs):
    geo = json.load(open(geo_json)); T = json.load(open(tone_json)); W, H = geo["W"], geo["H"]; os.makedirs(outdir, exist_ok=True)
    Hp, Hi = R.fit_homography(geo["dial"]["corr"])
    t = np.linspace(0, 6.2832, 73); q = R.apply_h(Hp, np.stack([R.DIAL_R_OUT * np.cos(t), R.DIAL_R_OUT * np.sin(t)], -1))
    boxes = {"dial": [max(int(q[:, 0].min()) - 3, 0), max(int(q[:, 1].min()) - 3, 0), min(int(q[:, 0].max()) + 4, W), min(int(q[:, 1].max()) + 4, H)]}
    uvs = {}
    for n in NOTES:
        uv, cov = R.raster_uv(geo["notes"][n], W, H); ys, xs = np.nonzero(cov)
        boxes[n] = [int(xs.min()) - 1, int(ys.min()) - 1, int(xs.max()) + 2, int(ys.max()) + 2]; uvs[n] = (uv, cov)
    meta = {"W": W, "H": H, "base_key": base_key, "tone": T, "keys": {}, "tex": list(R.TEX), "ink": list(R.INK),
            "dial": {"rIn": R.DIAL_R_IN, "rOut": R.DIAL_R_OUT, "glaze": R.GLAZE, "h_pix2plane": Hi.ravel().tolist()},
            "regions": {k: {"box": b} for k, b in boxes.items()}}
    for n in NOTES: meta["regions"][n]["paper"] = geo["notes"][n]["paper"]; meta["regions"][n]["foot"] = R.footprint(*uvs[n])
    first = True
    for key, path in exrs:
        P = R.read_exr(path); R.smooth_light(P, ["Clock_Body", *NOTES]); os.makedirs(f"{outdir}/{key.replace(':', '')}", exist_ok=True); meta["keys"][key] = {}
        for name, obj in [("dial", "Clock_Body")] + [(n, n) for n in NOTES]:
            x0, y0, x1, y1 = boxes[name]; sl = (slice(y0, y1), slice(x0, x1)); g = name == "dial"
            ld = P["ld"][sl]; lg = P["lg"][sl]; dc = P["dc"][sl]; gc = P["gc"][sl]
            rest = np.maximum(P["beauty"][sl] - ld * dc - (lg * gc if g else 0), 0)
            m = R.crypto_mask(P, obj)[sl]
            if first:
                save((np.clip(m, 0, 1) * 255 + .5).astype(np.uint8), f"{outdir}/{name}_mask.png")
                if not g: save(pack_uv(uvs[name][0][sl], uvs[name][1][sl]), f"{outdir}/{name}_uv.png")
            d = f"{outdir}/{key.replace(':', '')}/{name}"; sc = {}
            for tag, arr in (("light", ld), ("rest", rest)) + ((("glight", lg),) if g else ()):
                a, sc[tag] = enc_hdr(arr); save(a, f"{d}_{tag}.png")
            save((R.srgb_enc(np.clip(dc, 0, 1)) * 255 + .5).astype(np.uint8), f"{d}_albedo.png")
            if g: save((R.srgb_enc(np.clip(gc, 0, 1)) * 255 + .5).astype(np.uint8), f"{d}_galbedo.png")
            meta["keys"][key][name] = sc
        first = False
    json.dump(meta, open(f"{outdir}/meta.json", "w"))
    tot = sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(outdir) for f in fs); print("crops", boxes, f"{tot / 1e3:.0f} kB total")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "tone": tone(a[1], a[2])
    else: export(a[1], a[2], a[3], a[4], [tuple(s.split("=")) for s in a[5:]])
