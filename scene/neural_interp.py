"""Prototype: interpolate a mid-time frame from two keyframes, compare with a true render.
usage: python scene/neural_interp.py DIR   (DIR has tHHMM.png; writes scene/previews/neural_*.png, neural_errors.txt)
Methods: crossfade (linear light), flow warp (OpenCV DIS, both directions, fwd-bwd occlusion weights). RIFE/FILM are not run: no torch weights reachable here."""
import sys, os, numpy as np, cv2
from PIL import Image
D = sys.argv[1]; OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "previews")
def load(t): return np.asarray(Image.open(f"{D}/t{t}.png").convert("RGB"), np.float32) / 255
lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4).astype(np.float32)
srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.clip(x, 0, None) ** (1 / 2.4) - .055).astype(np.float32)
gray = lambda x: (cv2.cvtColor(x, cv2.COLOR_RGB2GRAY) * 255).astype(np.uint8)
dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
def warp(im, f):  # im sampled at x+f
    h, w = im.shape[:2]; g = np.mgrid[0:h, 0:w].astype(np.float32)
    return cv2.remap(im, g[1] + f[..., 0], g[0] + f[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
def flow_mid(a, b):  # a,b linear; returns linear midpoint
    ga, gb = gray(srgb(a)), gray(srgb(b))
    f01 = dis.calc(ga, gb, None); f10 = dis.calc(gb, ga, None)   # f01: pos in a -> pos in b
    m0, m1 = .5 * f10, .5 * f01          # mid->a is ~ +0.5*f10 ; mid->b is ~ +0.5*f01 (flows read at the mid pixel)
    wa, wb = warp(a, m0), warp(b, m1)
    # occlusion: fwd-bwd consistency of each warped sample; fall back to the consistent side
    c0 = np.linalg.norm(warp(f01, m0) + 2 * m0, axis=-1)   # a->b flow at a's location vs mid->a: |f01(a-pos) + 2*m0|
    c1 = np.linalg.norm(warp(f10, m1) + (m1 * 2), axis=-1)
    w0 = 1 / (1 + c0 ** 2); w1 = 1 / (1 + c1 ** 2); s = (w0 + w1)[..., None]
    return (wa * w0[..., None] + wb * w1[..., None]) / s
def met(p, t):
    d = (srgb(p) - srgb(t)) * 255
    mae = np.abs(d).mean(); mse = (d ** 2).mean(); psnr = 10 * np.log10(255 ** 2 / mse)
    bl = lambda x: cv2.GaussianBlur(srgb(x), (0, 0), 1.5)   # 16 spp noise floor: also score after blur
    maeb = np.abs((bl(p) - bl(t)) * 255).mean()
    L = lambda x: srgb(x) @ np.array([.2126, .7152, .0722], np.float32)
    thr = np.percentile(L(t), 90); mp, mt = L(p) > thr, L(t) > thr   # bright (sun-lit) region, top 10 % of true frame
    edge = np.logical_xor(mp, mt).sum() / max(cv2.Canny((mt * 255).astype(np.uint8), 50, 150).astype(bool).sum(), 1)
    return mae, psnr, maeb, edge
pairs = [("1648","1656","1652"),("1644","1700","1652"),("1656","1704","1700"),("1652","1708","1700"),("1644","1716","1700"),("1700","1716","1708"),("1644","1728","1708")]
rows = ["pair(gap min) | method | MAE/255 | PSNR dB | MAE after 1.5px blur | sun-edge err px (XOR area/perimeter)"]; sheets = []
for a, b, m in pairs:
    A, B, T = lin(load(a)), lin(load(b)), lin(load(m)); gap = (int(b[:2])*60+int(b[2:])) - (int(a[:2])*60+int(a[2:]))
    res = {"crossfade": (A + B) / 2, "flow": flow_mid(A, B), "hold(A)": A}
    for k, v in res.items(): rows.append(f"{a}-{b}->{m} ({gap}) | {k} | %.3f | %.2f | %.3f | %.2f" % met(v, T))
    sheets.append(np.hstack([srgb(x) for x in (A, B, T, res["crossfade"], res["flow"])] + [np.clip(np.abs(srgb(res["flow"]) - srgb(T)) * 4, 0, 1)]))
Image.fromarray((np.vstack(sheets) * 255 + .5).astype(np.uint8)).save(f"{OUT}/neural_interp_sheet.png")   # cols: A, B, true, crossfade, flow, |flow-true|x4
open(f"{OUT}/neural_errors.txt", "w").write("\n".join(rows) + "\n"); print("\n".join(rows))
