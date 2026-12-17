# Pack sprite frames into one horizontal strip per layer + base.jpg + meta.json (the web player's format).
# usage: python3 pack.py spritedir outdir [framesdir]      framesdir = frames.json + frame images (mock_frames.sh); the player needs it
import json, sys, os, numpy as np
from PIL import Image
d, o = sys.argv[1], sys.argv[2]; FRAMES = sys.argv[3] if len(sys.argv) > 3 else None; os.makedirs(o, exist_ok=True)
M = json.load(open(f"{d}/meta.json"))
Image.open(f"{d}/base.png").convert("RGB").save(f"{o}/base.jpg", quality=90)
for k, L in M["layers"].items():
    fr = [np.asarray(Image.open(f"{d}/{k}_{i:03d}.png")) for i in range(len(L["angles"]))]
    assert all(f.shape == fr[0].shape and f.shape[2] == 4 for f in fr), k
    Image.fromarray(np.concatenate(fr, axis=1)).save(f"{o}/{k}.png", optimize=True)
import shutil
if os.path.isdir(f"{d}/relight"):   # crops from scene/relight/crops.py; makes the player fetch today.json
    shutil.copytree(f"{d}/relight", f"{o}/relight"); M["relight"] = "relight/meta.json"
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "overlay", "Caveat.ttf"), f"{o}/Caveat.ttf")
json.dump(M, open(f"{o}/meta.json", "w"), indent=1)
# player expects sprites/ next to index.html
os.makedirs(f"{o}/sprites", exist_ok=True)
for f in os.listdir(o):
    if f != "sprites" and f != "index.html": shutil.move(f"{o}/{f}", f"{o}/sprites/{f}")
HERE = os.path.dirname(os.path.abspath(__file__))
shutil.copy(f"{HERE}/player.html", f"{o}/index.html")   # wallpaper: scene, clock, notes, no controls
for f in ("edit.html", "store.js"): shutil.copy(f"{HERE}/{f}", f"{o}/{f}")   # edit.html: to-dos + calendar (the Mac app's "Edit notes")
shutil.copy(f"{HERE}/../../web/loops.js", f"{o}/loops.js")   # wind + sill dapple, used when frames.json has "loops"
if FRAMES: shutil.copytree(FRAMES, f"{o}/frames", dirs_exist_ok=True)
print("packed", list(M["layers"]))
