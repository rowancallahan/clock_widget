"""Fast CPU Cycles previews of a built study .blend (see docs/fast-iteration.md).

    python scene/render_fast.py scene/out/study.blend --preset layout|look|final --out x.png
    optional: --border x0,y0,x1,y1 --base prev.png   re-render only that region (fractions, origin bottom-left)
                                                     and paste it over prev.png (same size) -> ~5x faster for 20 %.
Output is always 1280x800 (layout renders at 50 % and is upscaled).
"""
import argparse, os, sys, time
import bpy
import numpy as np

W, H = 1280, 800
PRESETS = {  # pct = render resolution %, spp = samples, thr/min = adaptive threshold / min samples
    "layout": dict(pct=50, spp=16, thr=0.1, min=4),
    "look": dict(pct=100, spp=12, thr=0.1, min=4),
    "final": dict(pct=100, spp=64, thr=0.01, min=0),
}

ap = argparse.ArgumentParser()
ap.add_argument("blend")
ap.add_argument("--preset", required=True, choices=PRESETS)
ap.add_argument("--out", required=True)
ap.add_argument("--border")
ap.add_argument("--base")
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
assert os.path.isfile(a.blend) and a.out.endswith(".png")
assert (a.border is None) == (a.base is None), "--border and --base go together"
p = PRESETS[a.preset]

bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))   # cwd-independent; textures are relative to the .blend
S = bpy.context.scene
c, r = S.cycles, S.render
assert r.engine == "CYCLES"
c.device = "CPU"
r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, p["pct"]
c.samples = p["spp"]
c.use_adaptive_sampling, c.adaptive_threshold, c.adaptive_min_samples = True, p["thr"], p["min"]
c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
c.denoising_prefilter, c.denoising_input_passes = "ACCURATE", "RGB_ALBEDO_NORMAL"   # measured: albedo+normal passes are free and halve the RMSE
r.image_settings.file_format = "PNG"
r.use_border = a.border is not None
if a.border:
    x0, y0, x1, y1 = map(float, a.border.split(","))
    assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
    r.border_min_x, r.border_min_y, r.border_max_x, r.border_max_y = x0, y0, x1, y1
    r.use_crop_to_border = False

tmp = os.path.abspath(a.out) + ".tmp.png"
r.filepath = tmp
t = time.time()
bpy.ops.render.render(write_still=True)
dt = time.time() - t

img = bpy.data.images.load(tmp)
assert tuple(img.size) == (W * p["pct"] // 100, H * p["pct"] // 100)
if img.size[0] != W:
    img.scale(W, H)
if a.border:
    base = bpy.data.images.load(os.path.abspath(a.base))
    assert tuple(base.size) == (W, H)
    new = np.empty(W * H * 4, np.float32); old = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(new); base.pixels.foreach_get(old)
    new, old = new.reshape(H, W, 4), old.reshape(H, W, 4)   # rows bottom-up, same as border_min_y
    xa, xb, ya, yb = round(x0 * W), round(x1 * W), round(y0 * H), round(y1 * H)
    old[ya:yb, xa:xb] = new[ya:yb, xa:xb]
    img.pixels.foreach_set(old.ravel())
img.filepath_raw = os.path.abspath(a.out)
img.file_format = "PNG"
img.save()
os.remove(tmp)
assert os.path.getsize(a.out) > 0
print(f"render_fast {a.preset}: {dt:.1f}s render -> {a.out}")
