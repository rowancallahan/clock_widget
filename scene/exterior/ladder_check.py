"""Measure the ridge ladder in a render (main camera: x 1.62 y -0.5 z 1.4 yaw 6 hfov 82, pitch 0).
python scene/exterior/ladder_check.py <render.png> [x0 x1]   -> per-band median luminance (must rise with distance), crest/sky ratio (0.82-0.92)."""
import math, sys
import numpy as np
from PIL import Image
sys.path.insert(0, __file__.rsplit("/", 1)[0])
CRESTS = (-2.0, -1.2, -0.4, 0.4, 1.2)                 # hills.RIDGES angles
im = np.asarray(Image.open(sys.argv[1]).convert("RGB"), float) / 255
h, w = im.shape[:2]
x0, x1 = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (int(w * 0.40), int(w * 0.53))
f = (w / 2) / math.tan(math.radians(41.0))
y_of = lambda ang: h / 2 - f * math.tan(math.radians(ang)) * 1.0 + 0       # pitch 0
Y = (lambda l: 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2])(im ** 2.2)
band = []
ys = [y_of(a) for a in CRESTS]
print("crest rows:", [round(y) for y in ys])
for k in range(len(CRESTS)):
    ya = int(round(ys[k] + 1)); yb = int(round(ys[k - 1] - 1)) if k else ya + 8      # band k = just below crest k
    yb = max(yb, ya + 3)
    band.append(float(np.median(Y[ya:ya + max(3, int(abs(ys[k] - (ys[k + 1] if k + 1 < len(ys) else ys[k] - 10))) - 1), x0:x1])))
print("median luminance per band (near -> far):", [round(b, 4) for b in band])
sky = float(np.median(Y[int(ys[-1]) - 14:int(ys[-1]) - 6, x0:x1]))
print("sky just above the far crest:", round(sky, 4), " far crest band / sky:", round(band[-1] / sky, 3))
assert all(band[i + 1] > band[i] for i in range(len(band) - 1)), band
assert 0.82 <= band[-1] / sky <= 0.92, band[-1] / sky
print("ladder check OK")
