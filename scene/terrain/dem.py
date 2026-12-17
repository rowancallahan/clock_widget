"""Real terrain around the La Morra cedar (Annunziata): AWS Terrain Tiles (Terrarium PNG) -> local ENU heightmaps.

    python scene/terrain/dem.py          # writes scene/terrain/langhe_dem.npz (tiles cached in terrain/cache/)

Three nested levels, each a square grid in metres east/north of CENTER (row i = north, col j = east, both from the
SW corner), heights stored as uint16 = (h + 500 m) * 10.
"""
import io, math, os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CENTER = (44.64155, 7.93264)    # Monfalletto/Annunziata knoll (500 m summit on the La Morra ridge) standing in for the cedar. The cedar coordinate in docs/reference-langhe.md (44.64167, 7.96075) is 275 m a.s.l. in the valley, where the ridge hides Monviso
LEVELS = [(13, 6000.0), (11, 35000.0), (10, 100000.0)]   # (zoom, half-extent m): 13.6 m, 54 m, 109 m per pixel
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
M_LAT = 111132.0
OUT = os.path.join(HERE, "langhe_dem.npz")


def mpp(z, lat):
    return 156543.03392 * math.cos(math.radians(lat)) / 2 ** z


def to_px(lat, lon, z):
    n = 256 * 2.0 ** z
    x = (np.asarray(lon) + 180.0) / 360.0 * n
    y = (1 - np.log(np.tan(np.radians(lat)) + 1 / np.cos(np.radians(lat))) / np.pi) / 2 * n
    return x, y


def tile(z, x, y):
    f = os.path.join(HERE, "cache", f"{z}_{x}_{y}.png")
    if not os.path.exists(f):
        r = requests.get(URL.format(z=z, x=x, y=y), timeout=60)
        assert r.status_code == 200, (r.status_code, z, x, y)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, "wb").write(r.content)
    a = np.asarray(Image.open(f).convert("RGB"), np.float64)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768.0


def level(z, half):
    step = mpp(z, CENTER[0])
    n = int(round(2 * half / step)) + 1
    e = (np.arange(n) - (n - 1) / 2) * step           # east offsets, m
    nn = e.copy()                                      # north offsets, m
    lat = CENTER[0] + nn / M_LAT
    LAT = np.repeat(lat[:, None], n, 1)
    LON = CENTER[1] + e[None, :] / (M_LAT * np.cos(np.radians(LAT)))
    px, py = to_px(LAT, LON, z)
    tx0, tx1, ty0, ty1 = int(px.min() // 256), int(px.max() // 256), int(py.min() // 256), int(py.max() // 256)
    keys = [(x, y) for y in range(ty0, ty1 + 1) for x in range(tx0, tx1 + 1)]
    with ThreadPoolExecutor(8) as ex:
        tiles = dict(zip(keys, ex.map(lambda k: tile(z, *k), keys)))
    mos = np.maximum(np.block([[tiles[(x, y)] for x in range(tx0, tx1 + 1)] for y in range(ty0, ty1 + 1)]), 0.0)   # sea floor (Ligurian Sea, far south-east of the view) clipped to sea level
    fx, fy = px - tx0 * 256 - 0.5, py - ty0 * 256 - 0.5   # pixel centres
    i0, j0 = np.floor(fy).astype(int), np.floor(fx).astype(int)
    assert i0.min() >= 0 and j0.min() >= 0 and i0.max() + 1 < mos.shape[0] and j0.max() + 1 < mos.shape[1]
    ty, tx = fy - i0, fx - j0
    h = (mos[i0, j0] * (1 - ty) * (1 - tx) + mos[i0, j0 + 1] * (1 - ty) * tx + mos[i0 + 1, j0] * ty * (1 - tx) + mos[i0 + 1, j0 + 1] * ty * tx)
    assert 0 <= h.min() and h.max() < 4900, (h.min(), h.max())
    print(f"z{z}: {n}x{n} @ {step:.1f} m/px, {len(keys)} tiles, h {h.min():.0f}..{h.max():.0f} m")
    return np.round((h + 500) * 10).astype(np.uint16), step


def main():
    d = {"center_latlon": np.array(CENTER), "zooms": np.array([z for z, _ in LEVELS])}
    for k, (z, half) in enumerate(LEVELS):
        d[f"h{k}"], step = level(z, half)
        d[f"mpp{k}"] = step
    np.savez_compressed(OUT, **d)
    print(OUT, os.path.getsize(OUT) // 1024, "kB")


def load(path=OUT):
    """-> list of (heights float32 [i north, j east], metres per pixel); grid centre = CENTER."""
    z = np.load(path)
    return [((z[f"h{k}"].astype(np.float32) / 10 - 500), float(z[f"mpp{k}"])) for k in range(len(z["zooms"]))], tuple(z["center_latlon"])


def sample(levels, E, N):
    """Bilinear height (m) at east/north offsets (m) from CENTER; finest level that contains the point."""
    E, N = np.asarray(E, float), np.asarray(N, float)
    out = np.full(np.broadcast(E, N).shape, np.nan)
    for h, step in reversed(levels):    # coarse first, finer overwrite
        n = h.shape[0]
        fj, fi = E / step + (n - 1) / 2, N / step + (n - 1) / 2
        ok = (fi >= 0) & (fi <= n - 1.001) & (fj >= 0) & (fj <= n - 1.001)
        i0, j0 = np.floor(np.where(ok, fi, 0)).astype(int), np.floor(np.where(ok, fj, 0)).astype(int)
        ty, tx = np.where(ok, fi - i0, 0), np.where(ok, fj - j0, 0)
        v = h[i0, j0] * (1 - ty) * (1 - tx) + h[i0, j0 + 1] * (1 - ty) * tx + h[i0 + 1, j0] * ty * (1 - tx) + h[i0 + 1, j0 + 1] * ty * tx
        out = np.where(ok, v, out)
    assert not np.isnan(out).any(), "point outside DEM"
    return out


if __name__ == "__main__":
    main()
