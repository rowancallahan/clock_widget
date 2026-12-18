# Dial relight layers -> the app's data (sprites/dial.js) and the test reference. Same post chain as the sprites (gpurender/viewpost.py):
# exposure, the base frame's glare delta (sprite time only), AgX -> Display P3 -> sRGB 8 bit, vignette at the full-frame position.
# Per key, exposed scene-linear float16 crops: none, d0 = black - none, d1 = white - black. The app draws, where a sector covers m of a pixel:
#   L = none + m (d0 + c d1)    (c = linear albedo of the event colour), then a 3D LUT of the AgX view (built here with Blender's OCIO), vignette.
# usage: python dial_post.py spritedir      -> spritedir/dial.js, spritedir/dial/test_ref.png (+ .json)
# Asserts: the LUT reproduces the direct AgX chain on the test crop within 0.6/255 mean; the composite of the 3 sample sectors from the
# layers matches the real render of those sectors (dial.py "test") within 2/255 mean over the dial disc (r <= 1.06 R1) (the browser test repeats this on the app).
import base64, json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from gpurender import splitlib as L, viewpost as VP
from PIL import Image
d = sys.argv[1]; G = json.load(open(f"{d}/live_geo.json")); D = json.load(open(f"{d}/dial/dial.json"))
W, H = G["W"], G["H"]; x0, y0 = D["box"][:2]; look = D["look"]
ev0 = next(k["exposure"] for k in D["keys"] if k["t"] == D["sprite_time"])
base = L.read_exr(f"{d}/base.exr"); assert base.shape[:2] == (H, W)
rd = lambda f: L.read_exr(f"{d}/dial/{f}.exr")[..., :3]
h, w = rd(D["keys"][0]["t"].replace(":", "") + "_none").shape[:2]; rect = (x0, y0, x0 + w, y0 + h)
delta = VP.glare_delta(base[..., :3] * 2.0 ** ev0)
b64 = lambda a: base64.b64encode(np.ascontiguousarray(a, "<f2").tobytes()).decode()
keys = []
for k in D["keys"]:
    n, s = k["t"].replace(":", ""), 2.0 ** k["exposure"]
    none, blk, wht = (rd(f"{n}_{t}") * s for t in ("none", "black", "white"))
    assert none.shape == blk.shape == wht.shape == (h, w, 3), (n, none.shape)
    if k["t"] == D["sprite_time"]: none = none + delta[y0:y0 + h, x0:x0 + w]
    hh, mm = map(int, k["t"].split(":")); keys.append({"t": hh * 60 + mm, "ev": k["exposure"], "none": none, "d0": blk - none, "d1": wht - blk})
    print(f"dial key {k['t']}: d1 (sector irradiance) mean {(wht - blk).mean():.4f}, d0 mean {(blk - none).mean():+.4f}")
keys.sort(key=lambda k: k["t"])   # the app looks up the keys around the current minute in this order
# ---- 3D LUT: exposed linear Rec.709 (log2 domain) -> display-linear Rec.709 after AgX/P3, stored sRGB-encoded as uint16
NL, LO, HI = 64, -15.0, 4.0
g = 2.0 ** np.linspace(LO, HI, NL, dtype=np.float32)
grid = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1)            # [r][g][b]
out = np.clip(VP._dec(VP.agx_p3(grid.reshape(NL * NL, NL, 3), look)) @ VP.P3_TO_709.T, 0, 1)   # agx_p3 resets Blender's scene: after reading the EXRs
lut = np.round(VP._enc(out) * 65535).astype("<u2").reshape(NL, NL, NL, 3)


def lut_apply(x):   # == the app's lut() (trilinear in log2 input, sRGB-encoded output): display-linear Rec.709
    t = np.clip((np.log2(np.maximum(x, 2.0 ** LO)) - LO) / (HI - LO) * (NL - 1), 0, NL - 1 - 1e-6); i = t.astype(int); f = t - i
    o = 0
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                wgt = (f[..., 0] if dr else 1 - f[..., 0]) * (f[..., 1] if dg else 1 - f[..., 1]) * (f[..., 2] if db else 1 - f[..., 2])
                o = o + wgt[..., None] * lut[i[..., 0] + dr, i[..., 1] + dg, i[..., 2] + db] / 65535.0
    return VP._dec(o)


FEATHER = 6.0   # px


def coverage(events):   # == the app's sector mask: 4x4 subsamples through the inverse dial homography; returns (m, c, feather alpha)
    Hi = np.linalg.inv(np.array(G["dial"]["H"])); r0, r1 = G["dial"]["r0"], G["dial"]["r1"]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64); m = np.zeros((h, w)); c = np.zeros((h, w, 3))
    for sy in range(4):
        for sx in range(4):
            X, Y = x0 + xx + (sx + 0.5) / 4, y0 + yy + (sy + 0.5) / 4
            u, v, q = (Hi[i, 0] * X + Hi[i, 1] * Y + Hi[i, 2] for i in range(3)); u, v = u / q, v / q
            th = np.degrees(np.arctan2(u, v)) % 360
            for h0, h1, col in events:
                a0 = (h0 % 12) * 30; inn = ((th - a0) % 360) < (h1 - h0) * 30
                m += inn / 16; c += inn[..., None] * np.array(col) / 16
    fe = np.clip((np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)) + 0.5) / FEATHER, 0, 1)   # the box blends into the base
    return np.minimum(m, 1), c / np.maximum(m, 1e-9)[..., None], fe


vig = VP.vignette_mask(H, W)[y0:y0 + h, x0:x0 + w][..., None]
enc8 = lambda dl: np.clip(np.round(VP._enc(dl) * 255), 0, 255)
# ---- reference: the real render of the sample sectors through the exact sprite chain (dithered 8-bit sRGB, like base.png)
k0 = next(k for k in keys if k["t"] == int(D["sprite_time"][:2]) * 60 + int(D["sprite_time"][3:]))
test = L.read_exr(f"{d}/dial/test.exr")[..., :3] * 2.0 ** ev0 + delta[y0:y0 + h, x0:x0 + w]
dl_direct = VP._dec(VP.agx_p3(test, look)) * vig
ref8 = np.clip(np.round(VP._enc(np.clip(dl_direct @ VP.P3_TO_709.T, 0, 1)) * 255 + VP.dither_field(H, W)[y0:y0 + h, x0:x0 + w]), 0, 255).astype(np.uint8)
e_lut = np.abs(enc8(lut_apply(test) * vig) - enc8(np.clip(dl_direct @ VP.P3_TO_709.T, 0, 1))).mean()
print(f"LUT vs direct AgX on the test crop: {e_lut:.3f}/255 mean"); assert e_lut < 0.6, e_lut
m, c, fe = coverage(D["test_events"])
lin = k0["none"] + m[..., None] * (k0["d0"] + c * k0["d1"])
base8 = np.asarray(Image.open(f"{d}/base.png").convert("RGB")).astype(float)[y0:y0 + h, x0:x0 + w]
app8 = np.round(fe[..., None] * enc8(lut_apply(lin) * vig) + (1 - fe[..., None]) * base8)
Hi = np.linalg.inv(np.array(G["dial"]["H"])); yy, xx = np.mgrid[0:h, 0:w] + 0.5
q = [Hi[i, 0] * (x0 + xx) + Hi[i, 1] * (y0 + yy) + Hi[i, 2] for i in range(3)]; disc = np.hypot(q[0] / q[2], q[1] / q[2]) <= 1.06 * G["dial"]["r1"]
assert (fe[disc] == 1).all(), "the feather band reaches into the dial disc"
E = np.abs(app8 - ref8); err, err_s, err_b = E[disc].mean(), E[m > 0].mean(), E.mean()
print(f"layer composite vs real sector render: {err:.3f}/255 mean over the dial disc ({disc.sum()} px), {err_s:.3f} over the sector pixels, {err_b:.3f} over the whole box (incl. the feather band into the base)")
if w >= 48: assert err < 2.0, f"dial composite differs from the sector render by {err:.2f}/255 (max 2)"
else: print(f"WARNING: dial crop {w}x{h} px is too small for the 2/255 check (needs >= 48 px wide, e.g. W >= 1440): not asserted")
Image.fromarray(ref8).save(f"{d}/dial/test_ref.png")
Image.fromarray(disc.astype(np.uint8) * 255).save(f"{d}/dial/test_disc.png")
json.dump({"box": list(rect), "events": D["test_events"], "light": D["sprite_time"], "py_err": round(float(err), 4)}, open(f"{d}/dial/test_ref.json", "w"))
# ---- the app's data, as a script (file:// pages cannot fetch or read back image pixels)
J = {"box": list(rect), "feather": FEATHER, "H": G["dial"]["H"], "r0": G["dial"]["r0"], "r1": G["dial"]["r1"], "W": W, "Hf": H, "vig": VP.VIG_CORNER,
     "lut": {"n": NL, "lo": LO, "hi": HI, "data": base64.b64encode(lut.tobytes()).decode()},
     "keys": [{"t": k["t"], "ev": k["ev"], "none": b64(k["none"]), "d0": b64(k["d0"]), "d1": b64(k["d1"])} for k in keys]}
open(f"{d}/dial.js", "w").write("window.DIAL=" + json.dumps(J) + ";\n")
print(f"dial.js: {len(keys)} keys, crop {w}x{h}, {os.path.getsize(f'{d}/dial.js') / 1e6:.2f} MB")
