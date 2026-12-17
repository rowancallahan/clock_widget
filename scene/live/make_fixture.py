# Synthetic sprite set (no Blender): flat brown board, a dial, two note sheets, hands, pendulum, plus relight crops in the format
# scene/relight/crops.py writes. Lets the web app be tested anywhere.   usage: python3 make_fixture.py outdir   (then pack.py it)
import json, os, sys, math, numpy as np
from PIL import Image, ImageDraw
o = sys.argv[1]; os.makedirs(f"{o}/relight/1500", exist_ok=True)
W, H, TEX = 1280, 800, (544, 704); DC, DR = (380, 440), 230
NOTES = {"Note_0": [760, 90, 960, 350], "Note_1": [1000, 90, 1200, 350]}
N, MAXL = 1024, 16.0; X = (np.arange(N) / (N - 1)) ** 2 * MAXL; LUT = np.clip(np.round(255 * np.minimum(X, 1) ** (1 / 2.2)), 0, 255).astype(np.uint8)
tone = lambda x: LUT[np.minimum(N - 1, np.round(np.sqrt(np.maximum(x, 0) / MAXL) * (N - 1)).astype(int))]
LIGHT, PAPER, DIALC = 0.9, 0.8, (0.8, 0.75, 0.6)
base = np.zeros((H, W, 3), np.uint8); base[:] = (90, 60, 40)
yy, xx = np.mgrid[0:H, 0:W]
dmask = ((xx - DC[0]) ** 2 + (yy - DC[1]) ** 2) <= DR ** 2
for c in range(3): base[..., c][dmask] = tone(np.float32(LIGHT * DIALC[c]))
meta = {"W": W, "H": H, "amp": 4, "layers": {}}
s = 0.125 / (DR - 10)   # metres per pixel on the dial plane
reg = {"dial": {"box": [DC[0] - DR - 3, DC[1] - DR - 3, DC[0] + DR + 4, DC[1] + DR + 4]}}
Hi = [s, 0, -DC[0] * s, 0, -s, DC[1] * s, 0, 0, 1]
rm = {"W": W, "H": H, "base_key": "15:00", "tone": {"n": N, "max": MAXL, "lut": [LUT.tolist()] * 3}, "keys": {"15:00": {}}, "tex": list(TEX), "ink": [25, 25, 55],
      "dial": {"rIn": 0.045, "rOut": 0.125, "glaze": 0.85, "h_pix2plane": Hi}, "regions": reg}
sv = lambda a, p: Image.fromarray(a).save(p)
enc = lambda v: np.uint8(np.round(255 * np.minimum(v, 1) ** (1 / 2.2)))   # light/rest scale 1
srgb = lambda l: np.uint8(np.round(255 * (12.92 * l if l <= .0031308 else 1.055 * l ** (1 / 2.4) - .055)))
def region(name, box, mask, uv=None):
    x0, y0, x1, y1 = box; h, w = y1 - y0, x1 - x0; reg[name] = {"box": box}; d = f"{o}/relight/1500/{name}"
    sv(np.uint8(mask * 255), f"{o}/relight/{name}_mask.png")
    full = lambda v: np.full((h, w), v, np.float32)
    sv(np.repeat(enc(full(LIGHT))[..., None], 3, 2), d + "_light.png"); sv(np.zeros((h, w, 3), np.uint8), d + "_rest.png")
    return h, w, d
x0, y0, x1, y1 = reg["dial"]["box"]; h, w, d = region("dial", reg["dial"]["box"], dmask[y0:y1, x0:x1])
sv(np.repeat(enc(np.full((h, w), 0.0))[..., None], 3, 2), d + "_glight.png"); sv(np.zeros((h, w, 3), np.uint8) + 255 * 0 + np.array([srgb(c) for c in DIALC], np.uint8), d + "_albedo.png")
sv(np.zeros((h, w, 3), np.uint8), d + "_galbedo.png"); rm["keys"]["15:00"]["dial"] = {"light": 1, "rest": 1, "glight": 1}
for n, b in NOTES.items():
    bx0, by0, bx1, by1 = b; box = [bx0, by0, bx1, by1]; h, w, d = region(n, box, np.ones((by1 - by0, bx1 - bx0)))
    u = np.tile(np.arange(w)[None] / (w - 1), (h, 1)); v = 1 - np.tile(np.arange(h)[:, None] / (h - 1), (1, w))
    ui, vi = np.round(u * 4095).astype(int), np.round(v * 4095).astype(int)
    sv(np.stack([ui >> 4, vi >> 4, ((ui & 15) << 4) | (vi & 15)], -1).astype(np.uint8), f"{o}/relight/{n}_uv.png")
    sv(np.zeros((h, w, 3), np.uint8) + srgb(PAPER), d + "_albedo.png"); rm["keys"]["15:00"][n] = {"light": 1, "rest": 1}
    reg[n]["paper"] = [PAPER] * 3; reg[n]["foot"] = [TEX[0] / w, TEX[1] / h]
    base[by0:by1, bx0:bx1] = tone(np.float32(LIGHT * PAPER))
json.dump(rm, open(f"{o}/relight/meta.json", "w")); sv(base, f"{o}/base.png")
def layer(name, angles, box, draw):
    fr = []
    for i, a in enumerate(angles):
        im = Image.new("RGBA", (box[2] - box[0], box[3] - box[1])); draw(ImageDraw.Draw(im), a, (DC[0] - box[0], DC[1] - box[1]) if name != "pendulum" else (box[2] - box[0]) // 2); im.save(f"{o}/{name}_{i:03d}.png")
    meta["layers"][name] = {"box": box, "angles": angles}
ln = lambda L, wd, col: lambda g, a, c: g.line([c, (c[0] + L * math.sin(math.radians(a)), c[1] - L * math.cos(math.radians(a)))], fill=col, width=wd)
bx = [DC[0] - DR, DC[1] - DR, DC[0] + DR, DC[1] + DR]
layer("hour", [i * 7.5 for i in range(48)], bx, ln(110, 9, (20, 20, 20, 255)))
layer("minute", [i * 6.0 for i in range(60)], bx, ln(170, 6, (20, 20, 20, 255)))
layer("second", [i * 6.0 for i in range(60)], bx, ln(190, 2, (180, 30, 30, 255)))
pb = [520, 560, 600, 790]   # pendulum hangs below the dial, swings about its top
layer("pendulum", [-4 + 8 * i / 15 for i in range(16)], pb, lambda g, a, c: g.line([(c, 0), (c + 200 * math.sin(math.radians(a)), 200 * math.cos(math.radians(a)))], fill=(60, 40, 20, 255), width=4))
json.dump(meta, open(f"{o}/meta.json", "w"))
