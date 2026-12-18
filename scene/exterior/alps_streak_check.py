"""Column-wise luminance continuity check on a rendered image: python alps_streak_check.py img.png row0 row1 col0 col1 [tol=0.04]
The rectangle must hold only the Alps shell (no mullions); asserts no adjacent-column step above tol of the local mean."""
import sys
import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter1d

f, r0, r1, c0, c1 = sys.argv[1], *map(int, sys.argv[2:6])
tol = float(sys.argv[6]) if len(sys.argv) > 6 else 0.04
L = (np.asarray(Image.open(f).convert("RGB"), float) / 255) @ [0.2126, 0.7152, 0.0722]
col = L[r0:r1, c0:c1].mean(0)
step = np.abs(np.diff(col)) / uniform_filter1d(col, 9)[1:]
print(f"{f}: max adjacent-column step {step.max():.3f} (tol {tol})")
assert step.max() < tol, f"column discontinuity at x={c0 + int(step.argmax())}"
