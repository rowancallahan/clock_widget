"""Measure the ridge ladder in a main-camera render (x 1.62 y -0.5 z 1.4 yaw 6 pitch 0, hfov 82) and ASSERT it.
  python scene/exterior/ladder_check.py <render.png> [x0 x1]
Also run inside the build (hills.py registers it on render_write when no CAM_POSE is set).
Bands: the strip just below each crest row (crest angles parsed from hills.RIDGES). Median linear luminance per band, near -> far, must rise strictly;
far crest band / the strip just above it (sky or Alps) must be 0.82-0.92."""
import ast, math, os, re, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CRESTS = tuple(r[1] for r in ast.literal_eval(re.search(r"^RIDGES = (\(.*?\))\s*#", open(os.path.join(HERE, "hills.py")).read(), re.M).group(1)))


PANE = (413 / 932, 487 / 932)            # the window's middle pane rows (fractions of the image height) at the main camera; crests under the rail are not measurable


def measure(path, x0=None, x1=None):
    """-> (crest rows, band luminances, sky-above luminances) for the crests inside the pane, near -> far, medians over the same columns."""
    im = np.asarray(Image.open(path).convert("RGB"), float) / 255
    h, w = im.shape[:2]
    x0, x1 = (x0, x1) if x0 is not None else (int(w * 0.40), int(w * 0.53))
    f = (w / 2) / math.tan(math.radians(41.0))
    ys = [h / 2 - f * math.tan(math.radians(a)) for a in CRESTS]
    top, bot = PANE[0] * h + 3, PANE[1] * h - 3
    Y = (lambda l: 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2])(im ** 2.2)
    rows, band, above = [], [], []
    for k in range(len(CRESTS)):
        if not (top + 6 < ys[k] < bot - 4):
            continue
        ya = int(round(ys[k])) + 1
        yb = min(int(round(ys[k - 1])) - 1 if k else int(bot), int(bot))
        rows.append(ys[k])
        band.append(float(np.median(Y[ya:max(yb, ya + 2), x0:x1])))
        above.append(float(np.median(Y[int(ys[k]) - 5:int(ys[k]) - 1, x0:x1])))      # just above the crest line: the next ridge or the sky
    return rows, band, above


def check(path, x0=None, x1=None):
    """Contrast form: C_i = 1 - L_ridge_i / L_sky(just above crest i). C_i must fall strictly with distance; the far crest C in 0.08-0.18."""
    ys, band, above = measure(path, x0, x1)
    C = [1 - b / a for b, a in zip(band, above)]
    print("ladder crest rows:", [round(y) for y in ys])
    print("ladder band L:", [round(b, 4) for b in band], " L above crest:", [round(a, 4) for a in above])
    print("ladder contrast C_i (near -> far):", [round(c, 3) for c in C])
    assert len(C) >= 4, ("too few crests inside the pane", len(C))
    assert all(C[i + 1] < C[i] for i in range(len(C) - 1)), C
    assert 0.08 <= C[-1] <= 0.18, C[-1]
    print("ladder check OK")


if __name__ == "__main__":
    check(sys.argv[1], *(int(v) for v in sys.argv[2:4]))
