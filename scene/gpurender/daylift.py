"""Brighten the room (not the view in the window) of the finished movie frames, so that it gets lighter as the day comes: the exposure alone dims it, because it follows the window.
usage: python daylift.py MOVIEDIR OUTDIR [--only 0700,0800]   MOVIEDIR/png8/frame_HHMM.png -> OUTDIR/frame_HHMM.png (8 bit, same ICC) + OUTDIR/daylift.json (gain per frame, for the app's sprites)
y' = 1 - (1 - y)^g on linear luminance: g x in the darks, never clips. Room mean -> TARGET(sun elevation), g >= 1; night frames (sun below -4 deg) unchanged; the pinned notes get 45 % of the lift."""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image
from scipy.ndimage import binary_opening, gaussian_filter
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import sun
WIN, NOTES = (1100, 620, 1570, 1180), ((1896, 744, 2024, 906), (2096, 758, 2222, 920)); LUM = np.array([.2126, .7152, .0722], np.float32)   # px of 2880x1864
T = np.arange(256) / 255; LIN = np.where(T <= .04045, T / 12.92, ((T + .055) / 1.055) ** 2.4).astype(np.float32)
enc = lambda v: np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055)
el = lambda n: sun.at(f"{n[:2]}:{n[2:]}")["el"]
target = lambda e: .060 * (1 + .6 * (min(max(e, 0), 60) / 60) ** .7)


def load(p): im = Image.open(p); assert im.size == (2880, 1864) and im.mode == "RGB", (p, im.size, im.mode); return LIN[np.asarray(im)], im.info["icc_profile"]


def masks(d):   # how much of the lift each pixel gets: 0 in the panes (they brighten far more than the room from 05:40 to 08:00), 0.45 on the notes, else 1
    a, b = (load(f"{d}/png8/frame_{n}.png")[0] @ LUM for n in ("0540", "0800")); x0, y0, x1, y1 = WIN; box = np.zeros(a.shape, bool); box[y0:y1, x0:x1] = True
    m = gaussian_filter((binary_opening((b / (a + .003) > 2.2) & box, iterations=3)).astype(np.float32), 1.6); assert .02 < m.mean() < .05, m.mean()
    k = np.zeros(a.shape, np.float32)
    for x0, y0, x1, y1 in NOTES: k[y0:y1, x0:x1] = 1
    return 1 - np.clip(m * 1.5 - .15, 0, 1), 1 - .55 * gaussian_filter(k, 5)


def stat(q):   # (room mean, the gain that brings it to the target)
    d, n = q; r, k = R[::3, ::3], N[::3, ::3]; y = np.clip(load(f"{d}/png8/frame_{n}.png")[0][::3, ::3] @ LUM, 1e-6, .9995); room = lambda g: float(((1 - (1 - y) ** (1 + (g - 1) * r * k)) * r).sum() / r.sum())
    if el(n) < -4 or room(1) >= target(el(n)): return room(1), 1.0
    lo, hi = 1.0, 8.0; assert room(hi) > target(el(n)), n
    for _ in range(18): m = (lo + hi) / 2; lo, hi = (m, hi) if room(m) < target(el(n)) else (lo, m)
    return room(1), hi



def lift(q):
    d, o, n, g = q; x, icc = load(f"{d}/png8/frame_{n}.png")
    if g > 1:
        y = np.clip(x @ LUM, 1e-6, .9995); k = (1 - (1 - y) ** (1 + (g - 1) * R * N)) / y; z = enc(np.minimum(x * k[..., None], 1)) * 255 + (np.random.default_rng(1).random(x.shape, np.float32) - .5) * (k[..., None] > 1.02)
        im = Image.fromarray(np.clip(np.rint(z), 0, 255).astype(np.uint8)); y = (LIN[np.asarray(im)[::3, ::3]] @ LUM)
    else: im = Image.fromarray(np.rint(enc(x) * 255).astype(np.uint8)); y = x[::3, ::3] @ LUM
    im.save(f"{o}/frame_{n}.png", icc_profile=icc, compress_level=3); return float((y * R[::3, ::3]).sum() / R[::3, ::3].sum())


def init(d): global R, N; R, N = masks(d)


if __name__ == "__main__":
    d, o = sys.argv[1:3]; names = sorted(f[6:10] for f in os.listdir(f"{d}/png8") if f.startswith("frame_")); only = sys.argv[4].split(",") if len(sys.argv) > 3 else names; os.makedirs(o, exist_ok=True)
    with ProcessPoolExecutor(3, initializer=init, initargs=(d,)) as P:
        s, g = zip(*P.map(stat, [(d, n) for n in only])); G = dict(zip(only, g))
        a = list(P.map(lift, [(d, o, n, G[n]) for n in only]))
    json.dump(G, open(f"{o}/daylift.json", "w"), indent=0)
    for n, v, w in zip(only, s, a): print(f"LIFT {n} el {el(n):6.1f} room {v:.4f} -> {w:.4f} gain {G[n]:.2f}")
    am = [w for n, w in zip(only, a) if "0540" <= n <= "1200"]; assert all(q > p * .985 for p, q in zip(am, am[1:])), "the room dims during the morning"
