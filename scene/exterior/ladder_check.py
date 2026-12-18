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


def measure(path, x0=None, x1=None):
    im = np.asarray(Image.open(path).convert("RGB"), float) / 255
    h, w = im.shape[:2]
    x0, x1 = (x0, x1) if x0 is not None else (int(w * 0.40), int(w * 0.53))
    f = (w / 2) / math.tan(math.radians(41.0))
    ys = [h / 2 - f * math.tan(math.radians(a)) for a in CRESTS]
    Y = (lambda l: 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2])(im ** 2.2)
    band = []
    for k in range(len(CRESTS)):
        ya = int(round(ys[k])) + 1
        yb = int(round(ys[k - 1])) - 1 if k else ya + 10
        band.append(float(np.median(Y[ya:max(yb, ya + 2), x0:x1])))
    above = float(np.median(Y[int(ys[-1]) - 12:int(ys[-1]) - 3, x0:x1]))
    return ys, band, above


def check(path, x0=None, x1=None):
    ys, band, above = measure(path, x0, x1)
    ratio = band[-1] / above
    print("ladder crest rows:", [round(y) for y in ys])
    print("ladder median luminance per band (near -> far):", [round(b, 4) for b in band], " far crest / sky-above:", round(ratio, 3))
    assert all(band[i + 1] > band[i] for i in range(len(band) - 1)), band
    assert 0.82 <= ratio <= 0.92, ratio
    print("ladder check OK")


if __name__ == "__main__":
    check(sys.argv[1], *(int(v) for v in sys.argv[2:4]))
