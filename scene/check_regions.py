"""Brightness check for the bounce fills (lookdev/farm.bounce_fills), default 55 deg view at 1280x800, render_fast look preset:
    python scene/check_regions.py before.png after.png [--assert]
linear luminance ratios after/before: clock dial >= 1.6, bookcase spines >= 1.4, rest of the frame within +-5 %."""
import sys, numpy as np
from PIL import Image
def lin(p):
    a = np.asarray(Image.open(p).convert("RGB"), float) / 255
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4) @ [0.2126, 0.7152, 0.0722]
DIAL, SPINE = (282, 292, 362, 372), (448, 578, 760, 712)
a, b = lin(sys.argv[1]), lin(sys.argv[2])
m = np.ones(a.shape, bool)
for x0, y0, x1, y1 in (DIAL, SPINE): m[y0:y1, x0:x1] = False
r = lambda img, box: img[box[1]:box[3], box[0]:box[2]].mean()
d, s, o = r(b, DIAL) / r(a, DIAL), r(b, SPINE) / r(a, SPINE), b[m].mean() / a[m].mean()
print(f"dial x{d:.2f} (>=1.6)  spines x{s:.2f} (>=1.4)  rest x{o:.3f} (0.95..1.05)")
if "--assert" in sys.argv: assert d >= 1.6 and s >= 1.4 and 0.95 <= o <= 1.05
