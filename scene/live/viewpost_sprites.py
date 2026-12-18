# The app's viewing post for the live clock layers (gpurender/viewpost.py): base + every hand/pendulum crop go from the linear EXRs that
# sprites.py writes (VIEWPOST=1) to 8-bit sRGB PNGs through the same chain as the frames: glare (the base frame's field, sliced for the
# crops), AgX -> Display P3, vignette and dither at their own full-frame pixel positions. Then post.py (alpha) and pack.py run as before.
# usage: python viewpost_sprites.py sprites.blend spritedir
# Assert: for one crop per layer, pasting it into the base frame and running the full-frame post gives the crop's pixels within 1/255 mean.
import json, os, sys
import bpy
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from gpurender import splitlib as L, viewpost as VP
blend, d = sys.argv[1], sys.argv[2]
bpy.ops.wm.open_mainfile(filepath=blend); v = bpy.context.scene.view_settings
ev, look = v.exposure, (None if v.look in ("None", "") else v.look)
M = json.load(open(f"{d}/meta.json")); ev = M.get("exposure", ev)   # a light-key set (SPRITE_KEY) carries its own exposure
base = L.read_exr(f"{d}/base.exr"); h, w = base.shape[:2]; assert (w, h) == (M["W"], M["H"])
x, delta, s8 = VP.run(base, ev, look, f"{d}/base_p3.png", f"{d}/base.png")
n = 0
for k, Ly in M["layers"].items():
    idx = M["only"][k] if "only" in M else range(len(Ly["angles"]))   # suite.sh --contrast-only renders a few angles
    for i in idx:
        c = L.read_exr(f"{d}/{k}_{i:03d}.exr"); x0, y0 = Ly["box"][:2]; rect = (x0, y0, x0 + c.shape[1], y0 + c.shape[0])
        out = VP.run_crop(c, rect, (h, w), ev, look, delta, f"{d}/{k}_{i:03d}.png")
        if i == idx[0]:   # the assert: crop over base == full-frame post of the composed frame, at the rect
            full = base.copy(); full[rect[1]:rect[3], rect[0]:rect[2]] = c
            _, _, f8 = VP.run(full, ev, look, None, None)
            err = np.abs(f8[rect[1]:rect[3], rect[0]:rect[2]].astype(float) - out.astype(float)).mean() / 255
            assert err < 1 / 255, f"{k}: sprite crop differs from the full-frame post by {err * 255:.3f}/255 mean (max 1/255)"
            print(f"viewpost sprites {k}: crop vs full-frame post {err * 255:.4f}/255 mean")
        n += 1
print(f"viewpost sprites ok: base + {n} crops")
