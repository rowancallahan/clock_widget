"""Reflected room vs sky in one window pane, from two renders of the same view: with glass and with Win_Glass hidden.
    python scene/check_glass_reflection.py with.png without.png x0,y0,x1,y1 [max_ratio=0.35]
Reflection R = with - T * without (T = 0.92: two faces at IOR 1.52), in linear luminance; asserts mean(R)/mean(sky) and the 95th
percentile of R/sky are both below max_ratio (a faint ghost is fine, a reflection as bright as the sky is not)."""
import sys
import numpy as np
from PIL import Image


def lin(p):
    a = np.asarray(Image.open(p).convert("RGB"), float) / 255
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4) @ [0.2126, 0.7152, 0.0722]


w, n = lin(sys.argv[1]), lin(sys.argv[2]); assert w.shape == n.shape
x0, y0, x1, y1 = map(int, sys.argv[3].split(",")); mx = float(sys.argv[4]) if len(sys.argv) > 4 else 0.35
sky = n[y0:y1, x0:x1]; R = np.clip(w[y0:y1, x0:x1] - 0.92 * sky, 0, None)
r, p95 = R.mean() / sky.mean(), np.percentile(R / np.maximum(sky, 1e-4), 95)
print(f"pane {sys.argv[3]}: sky {sky.mean():.4f} reflected {R.mean():.4f} ratio {r:.3f} p95 {p95:.3f} (max {mx})")
assert r < mx and p95 < mx, "reflected room too bright against the sky in this pane"
