"""Relight vs a true re-render. usage: python test_relight.py workdir today.json hour
workdir holds: base.exr + base.png (blank scene, PASSES=1), truth.png (same scene re-rendered with the new textures, other noise seed),
geo.json, blank.blend (for the view transform). Writes relit.png, identity.png, compare.png and prints RMSE (0..255 display units)."""
import json, os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import relight as R, today as T
wd, tj, hour = sys.argv[1], sys.argv[2], float(sys.argv[3])
geo = json.load(open(f"{wd}/geo.json")); d = T.load(tj); P = R.read_exr(f"{wd}/base.exr")
al = R.albedos_for(geo, d, hour); lin = R.relight(P, al)
changed = np.abs(lin - P["beauty"]).max(-1) > 1e-4
masks = {n: R.crypto_mask(P, n) > 0.5 for n in ["Clock_Body", "Note_0", "Note_1"]}
R.save_png(lin, f"{wd}/relit.png", f"{wd}/blank.blend"); R.save_png(P["beauty"], f"{wd}/identity.png", f"{wd}/blank.blend")
ld = lambda n: np.asarray(Image.open(f"{wd}/{n}.png").convert("RGB"), np.float32)
rel, ident, base, truth = ld("relit"), ld("identity"), ld("base"), ld("truth")
rm = lambda a, b, m=None: float(np.sqrt(((a - b)[m] ** 2).mean())) if m is not None else float(np.sqrt(((a - b) ** 2).mean()))
print(f"display path check, beauty through the scene view transform vs base.png: RMSE {rm(ident, base):.3f}")
# regions: pixels the relight changed, split per object; plus unchanged pixels inside the same masks (= re-render noise floor)
dial_box = changed & masks["Clock_Body"]; notes_c = changed & (masks["Note_0"] | masks["Note_1"])
inmask = masks["Clock_Body"] | masks["Note_0"] | masks["Note_1"]
H_, W_ = changed.shape; yy, xx = np.mgrid[0:H_, 0:W_]
rows = [("whole frame", None), ("dial, changed pixels", dial_box), ("notes, changed pixels", notes_c),
        ("all changed pixels", changed), ("unchanged pixels in the same objects (noise floor)", inmask & ~changed)]
print(f"{'region':55s} {'n':>7s} {'relit vs truth':>15s} {'base vs truth (no relight)':>27s}")
for name, m in rows:
    n = int(m.sum()) if m is not None else rel.shape[0] * rel.shape[1]
    print(f"{name:55s} {n:7d} {rm(rel, truth, m):15.2f} {rm(base, truth, m):27.2f}")
# side by side: truth | relit | |diff|x4 on the dial and note crops
def crop(a, b): return a[b[1]:b[3], b[0]:b[2]]
boxes = [[0, 120, 135, 330], [595, 240, 700, 330]]
tiles = []
for b in boxes:
    t, r = crop(truth, b), crop(rel, b); tiles.append(np.concatenate([t, r, np.clip(np.abs(t - r) * 4, 0, 255)], 1))
h = max(t.shape[0] for t in tiles); tiles = [np.pad(t, ((0, h - t.shape[0]), (0, 0), (0, 0))) for t in tiles]
Image.fromarray(np.concatenate(tiles, 1).astype(np.uint8)).resize((np.concatenate(tiles, 1).shape[1] * 3, h * 3), Image.NEAREST).save(f"{wd}/compare.png")
