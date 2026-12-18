# FLIP (NVIDIA perceptual error) between a reference and a test image on a crop, e.g. interior key (denoised, SS=2, blend-back) vs a high-spp reference.
# usage: python flip_check.py ref.exr test.exr [x0 y0 x1 y1] [max_mean_flip=0.05]     needs `pip install flip-evaluator`; EXRs are read with bpy, tone-mapped (Reinhard) for FLIP
import sys, numpy as np, bpy, flip_evaluator as fe
def rd(p):
    im = bpy.data.images.load(p, check_existing=False); im.colorspace_settings.name = "Linear Rec.709"; w, h = im.size
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); return a.reshape(h, w, 4)[::-1, :, :3]
a, b = rd(sys.argv[1]), rd(sys.argv[2]); assert a.shape == b.shape
if len(sys.argv) > 6: x0, y0, x1, y1 = map(int, sys.argv[3:7]); a, b = a[y0:y1, x0:x1], b[y0:y1, x0:x1]
tm = lambda x: np.clip((x / (1 + x)) ** (1 / 2.2), 0, 1).astype(np.float32)
_, mean, _ = fe.evaluate(tm(a), tm(b), "LDR", inputsRGB=True)
lim = float(sys.argv[7]) if len(sys.argv) > 7 else 0.05
print(f"FLIP mean {mean:.4f} (limit {lim})"); assert mean <= lim, f"FLIP mean {mean:.4f} > {lim}"
