# Test movie for the per-frame notes ink: one frame per light key = the base frame with the notes board replaced by that key's blank crop
# (notes_keys.py), written like movie.py (exr/frame_HHMM.exr linear, png8/frame_HHMM.png through purkinje + exposure + viewpost, frames.json
# without a blend table: the app crossfades the frames present). Plus the NOTE_TEXT=1 reference through the identical full-frame post.
# usage: python notes_night.py spritedir keysdir moviedir   -> moviedir/{exr,png8}/frame_HHMM.*, frames.json; keysdir/ref_HHMM.png (board box)
import bpy, sys, os, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from gpurender import splitlib as L, viewpost as VP, timeofday as TOD, sun
from PIL import Image
d, kd, md = sys.argv[1:4]
x0, y0, x1, y1 = json.load(open(f"{d}/notes/ref.json"))["box"]; look = json.load(open(f"{d}/dial/dial.json"))["look"]
base = L.read_exr(f"{d}/base.exr"); keys = sorted(f[6:10] for f in os.listdir(kd) if f.startswith("blank_") and f.endswith(".exr"))
assert keys, f"no blank_HHMM.exr in {kd}"
for s in ("exr", "png8"): os.makedirs(f"{md}/{s}", exist_ok=True)
for n in keys:
    el = sun.at(f"{n[:2]}:{n[2:]}")["el"]; post = lambda lin, png8: VP.run(np.concatenate([TOD.purkinje(lin[..., :3], el), lin[..., 3:]], 2), TOD.exposure(el), look, None, png8)[2]
    for t in ("blank", "ref"):
        c = L.read_exr(f"{kd}/{t}_{n}.exr"); assert c.shape[:2] == (y1 - y0, x1 - x0), (t, n, c.shape)
        lin = base.copy(); lin[y0:y1, x0:x1, :3] = c[..., :3]; lin[..., 3] = 1
        if t == "blank":
            L.write_exr(bpy.context.scene, lin, f"{md}/exr/frame_{n}.exr", "32"); post(lin, f"{md}/png8/frame_{n}.png")
        else:
            Image.fromarray(post(lin, None)[y0:y1, x0:x1]).save(f"{kd}/ref_{n}.png")
    print("notes night frame", n, "el", round(el, 2), "ev", round(TOD.exposure(el), 3), flush=True)
json.dump({"blend": {}}, open(f"{md}/frames.json", "w"))
