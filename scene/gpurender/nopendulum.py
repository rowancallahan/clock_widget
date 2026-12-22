# Take the resting pendulum out of the movie frames: the app draws its own swinging one, and two bobs showed. The hole is filled from the
# hands- and pendulum-free sprite bases (light keys), matched to each frame by a linear 3x3 + offset colour fit on the glass around the hole.
# usage: python nopendulum.py OUT [--only 1300,2200] [--to DIR]   (OUT has sprites/, sprites_k/, movie/png8; default: replaces png8 in place)
import json, os, sys, argparse, numpy as np
from multiprocessing import Pool
from PIL import Image, ImageFilter
p = argparse.ArgumentParser(); p.add_argument("O"); p.add_argument("--only"); p.add_argument("--to"); a = p.parse_args(); D = f"{a.O}/movie/png8"; T = a.to or D; os.makedirs(T, exist_ok=True)
M = json.load(open(f"{a.O}/sprites/meta.json")); L = M["layers"]["pendulum"]; x0, y0, x1, y1 = L["box"]; B = (x0, y0, x1, y1)
dec = lambda v: np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4); enc = lambda v: np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055)
crop = lambda f: dec(np.asarray(Image.open(f).convert("RGB").crop(B), np.float64) / 255)
K = {15 * 60: crop(f"{a.O}/sprites/base.png")} | {int(k[:2]) * 60 + int(k[2:]): crop(f"{a.O}/sprites_k/{k}/base.png") for k in os.listdir(f"{a.O}/sprites_k")}; ks = sorted(K)
rest = [i for i, g in enumerate(L["angles"]) if abs(g) < .5]; assert len(rest) == 2
al = np.max([np.asarray(Image.open(f"{a.O}/sprites/pendulum_{i:03d}.png"))[..., 3] for i in rest], 0)
grow = lambda m, n: np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(n))) > 0
hole = grow(al > 4, 13); soft = np.asarray(Image.fromarray((grow(hole, 5) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), float)[..., None] / 255
ring = grow(hole, 41) & ~grow(hole, 9); assert ring.sum() > 3000 and hole.mean() < .5, (ring.sum(), hole.mean())
def one(n):
    t = int(n[:2]) * 60 + int(n[2:]); i = max([j for j, k in enumerate(ks) if k <= t], default=len(ks) - 1); j = (i + 1) % len(ks); w = ((t - ks[i]) % 1440) / ((ks[j] - ks[i]) % 1440)
    b = K[ks[i]] * (1 - w) + K[ks[j]] * w; im = Image.open(f"{D}/frame_{n}.png"); assert im.mode == "RGB" and im.info["icc_profile"]; f = dec(np.asarray(im.crop(B), np.float64) / 255)
    A = np.c_[b.reshape(-1, 3), np.ones(b.shape[0] * b.shape[1])]; r = ring.ravel(); X = np.linalg.lstsq(A[r], f.reshape(-1, 3)[r], rcond=None)[0]
    fill = np.clip(A @ X, 0, 1).reshape(f.shape); err = np.abs(enc(fill) - enc(f))[ring].mean() * 255; o = f * (1 - soft) + fill * soft
    im.paste(Image.fromarray((np.clip(enc(o), 0, 1) * 255 + .5).astype(np.uint8)), B[:2]); im.save(f"{T}/.{n}.part.png", compress_level=3, icc_profile=im.info["icc_profile"]); os.replace(f"{T}/.{n}.part.png", f"{T}/frame_{n}.png"); return n, err
if __name__ == "__main__":
    ns = a.only.split(",") if a.only else sorted(f[6:10] for f in os.listdir(D) if f.startswith("frame_"))
    with Pool(4) as P: R = P.map(one, ns, chunksize=4)
    print("pendulum out:", len(R), "frames; worst ring error /255:", sorted(((round(e, 2), n) for n, e in R), reverse=True)[:5]); assert max(e for _, e in R) < 5, "the fill does not match the glass"
