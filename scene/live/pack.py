# Pack sprite frames into one horizontal strip per layer + base.jpg + meta.json (the web player's format).
# usage: python3 pack.py spritedir outdir
import json, sys, os, numpy as np
from PIL import Image
d, o = sys.argv[1], sys.argv[2]; os.makedirs(o, exist_ok=True)
M = json.load(open(f"{d}/meta.json"))
Image.open(f"{d}/base.png").convert("RGB").save(f"{o}/base.jpg", quality=90)
for k, L in M["layers"].items():
    fr = [np.asarray(Image.open(f"{d}/{k}_{i:03d}.png")) for i in range(len(L["angles"]))]
    assert all(f.shape == fr[0].shape and f.shape[2] == 4 for f in fr), k
    Image.fromarray(np.concatenate(fr, axis=1)).save(f"{o}/{k}.png", optimize=True)
json.dump(M, open(f"{o}/meta.json", "w"), indent=1)
# player expects sprites/ next to index.html
import shutil; os.makedirs(f"{o}/sprites", exist_ok=True)
for f in os.listdir(o):
    if f != "sprites" and f != "index.html": shutil.move(f"{o}/{f}", f"{o}/sprites/{f}")
shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "player.html"), f"{o}/index.html")
print("packed", list(M["layers"]))
