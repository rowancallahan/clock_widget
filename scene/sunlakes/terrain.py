"""Nested DEM around Park Lake (Sun Lakes-Dry Falls, WA) in the scene's world frame -> data/dem.npz.

    python scene/sunlakes/terrain.py        # downloads (cached in data/cache/), writes data/dem.npz

WORLD FRAME (shared by every sunlakes module)
    origin  = ORIGIN (WGS84 lat, lon) = 47.59157 N, -119.39841 E: the camera's lawn spot on the NORTH shore of
              Park Lake (resort lawn, looking SSW across the lake at the south wall), solved by camera.py; the camera
              is about 17 m from the origin (see data/camera.json "position"). Moved on 2026-12-21 from a provisional
              south-shore origin (47.58733, -119.39675), which the full-heading search rejected.
    x       = metres east, y = metres north (azimuthal-equidistant projection centred on ORIGIN, so true north
              at the origin, distances exact along rays from the origin);
    z       = metres above the Park Lake surface (LAKE_ELEV = 334.78 m NAVD88 from the hydro-flattened lidar),
              with the Earth-curvature drop (refraction k = 0.13) already subtracted: z = h - LAKE_ELEV - d^2 / (2 R / (1 - k)),
              d = sqrt(x^2 + y^2). So the scene renders as a flat world and far terrain sinks correctly
              (0.07 m at 1 km, 1.7 m at 5 km, 6.8 m at 10 km). Water is z <= WATER_EPS.

LEVELS (square grids centred on the origin, n = 2 * half / step + 1 odd; row i = north, col j = east, from the SW corner)
    0:   1 m, +-600 m     USGS 3DEP 1 m lidar DEM (WA_NorthCentral_2021_B21, NAD83 UTM 11N, NAVD88)
    1:   2 m, +-2400 m    3DEP 1 m lidar (block-averaged 2x2 in the resampling)
    2:   6 m, +-6000 m    3DEP 1 m lidar
    3:  50 m, +-30 km     AWS Terrarium z12 (~26 m; = 3DEP 1/3" in the US)
    4: 300 m, +-150 km    AWS Terrarium z9
    Points of a level outside the four lidar tiles come from Terrarium z13 (asserted: none for levels 0-2).
    Stored as int16 row deltas of q, z = cumsum(z{k}, axis=1) * qscale{k} + qoff{k} (2 cm for the lidar levels, 10 cm beyond).

API
    levels, meta = load()            # levels = [(z float32 [n, n], step m), ...] finest first; meta dict
    z = sample(levels, x, y)          # bilinear, finest level containing each point (asserts inside the DEM)
    ll = enu_to_ll(x, y); xy = ll_to_enu(lat, lon)
"""
import io, json, math, os, sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyproj
import requests
import tifffile
from PIL import Image
from scipy.ndimage import uniform_filter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "terrain"))
import dem as langhe_dem   # noqa: E402  (scene/terrain/dem.py: to_px, sample)

ORIGIN = (47.59157, -119.39841)
LAKE_ELEV = 334.78
WATER_EPS = 0.03
R_EFF = 6371000.0 / (1 - 0.13)
LEVELS = [(1.0, 600.0, "lidar"), (2.0, 2400.0, "lidar"), (6.0, 6000.0, "lidar"), (50.0, 30000.0, 12), (300.0, 150000.0, 9)]
QSCALE = [0.02, 0.02, 0.02, 0.1, 0.1]
LIDAR = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/WA_NorthCentral_2021_B21/TIFF/USGS_1M_11_{t}_WA_NorthCentral_2021_B21.tif"
LIDAR_TILES = ["x31y528", "x32y528", "x31y527", "x32y527"]
TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
CACHE = os.path.join(HERE, "data", "cache")
OUT = os.path.join(HERE, "data", "dem.npz")
NETLOG = os.path.join(HERE, "out", "netlog.txt")

AEQD = f"+proj=aeqd +lat_0={ORIGIN[0]} +lon_0={ORIGIN[1]} +ellps=WGS84 +units=m"
_to_ll = pyproj.Transformer.from_crs(AEQD, "EPSG:4326", always_xy=True)
_from_ll = pyproj.Transformer.from_crs("EPSG:4326", AEQD, always_xy=True)
_to_utm = pyproj.Transformer.from_crs(AEQD, "EPSG:26911", always_xy=True)


def enu_to_ll(x, y):
    lon, lat = _to_ll.transform(x, y)
    return lat, lon


def ll_to_enu(lat, lon):
    return _from_ll.transform(lon, lat)


def fetch(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.makedirs(os.path.dirname(NETLOG), exist_ok=True)
        open(NETLOG, "a").write(url + "\n")
        r = requests.get(url, timeout=600)
        assert r.status_code == 200, (r.status_code, url)
        open(path + ".part", "wb").write(r.content)
        os.replace(path + ".part", path)
    return path


def bilinear(a, fi, fj):
    i0, j0 = np.floor(fi).astype(int), np.floor(fj).astype(int)
    ti, tj = fi - i0, fj - j0
    return (a[i0, j0] * (1 - ti) * (1 - tj) + a[i0, j0 + 1] * (1 - ti) * tj + a[i0 + 1, j0] * ti * (1 - tj) + a[i0 + 1, j0 + 1] * ti * tj)


def lidar(grids):
    """grids = [(X, Y, step)] ENU points -> heights (NaN outside the tiles). Each tile is read once (400 MB float32);
    for step > 1 the 1 m tile is box-filtered to the grid step first so the coarse grid is not aliased."""
    outs = [np.full(X.shape, np.nan) for X, _, _ in grids]
    utm = [_to_utm.transform(X, Y) for X, Y, _ in grids]
    for t in LIDAR_TILES:
        f = fetch(LIDAR.format(t=t), os.path.join(CACHE, "3dep", os.path.basename(LIDAR.format(t=t))))
        with tifffile.TiffFile(f) as tf:
            tp, sc = tf.geotiff_metadata["ModelTiepoint"], tf.geotiff_metadata["ModelPixelScale"]
            assert tf.geotiff_metadata["ProjectedCSTypeGeoKey"] == 26911 and sc[:2] == [1.0, 1.0], t
            a = tf.pages[0].asarray()
        nodata = a < -1000
        a[nodata] = 0
        for (E, N), (_, _, step), out in zip(utm, grids, outs):
            fj, fi = E - tp[3] - 0.5, tp[4] - N - 0.5      # pixel-centre coordinates (PixelIsArea)
            m = np.isnan(out) & (fi >= 0) & (fj >= 0) & (fi < a.shape[0] - 1) & (fj < a.shape[1] - 1)
            b, bad = (a, nodata) if step == 1 else (uniform_filter(a, int(step), mode="nearest"), uniform_filter(nodata.astype(np.float32), int(step), mode="nearest") > 0)
            v = bilinear(b, fi[m], fj[m])
            v[bilinear(bad.astype(np.float32), fi[m], fj[m]) > 0] = np.nan     # stays NaN next to nodata
            out[m] = v
            print(f"  lidar {t} @ {step:g} m: {np.isfinite(out[m]).sum()} pts")
            del b
        del a
    return outs


def terrarium(z, x, y):
    lat, lon = enu_to_ll(x, y)
    px, py = langhe_dem.to_px(lat, lon, z)
    fx, fy = px - 0.5, py - 0.5
    tx0, tx1, ty0, ty1 = int(fx.min() // 256), int(fx.max() // 256) + 1, int(fy.min() // 256), int(fy.max() // 256) + 1

    def tile(k):
        f = fetch(TERRARIUM.format(z=z, x=k[0], y=k[1]), os.path.join(CACHE, f"{z}_{k[0]}_{k[1]}.png"))
        a = np.asarray(Image.open(f).convert("RGB"), np.float64)
        return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768.0
    keys = [(i, j) for j in range(ty0, ty1 + 1) for i in range(tx0, tx1 + 1)]
    with ThreadPoolExecutor(8) as ex:
        tiles = dict(zip(keys, ex.map(tile, keys)))
    mos = np.block([[tiles[(i, j)] for i in range(tx0, tx1 + 1)] for j in range(ty0, ty1 + 1)])
    return bilinear(mos, fy - ty0 * 256, fx - tx0 * 256)


def grid(step, half):
    n = int(round(2 * half / step)) + 1
    c = (np.arange(n) - (n - 1) / 2) * step
    return np.meshgrid(c, c)


def finish(X, Y, h, step):
    miss = np.isnan(h)
    assert step > 2 or not miss.any(), f"level {step} m leaves lidar coverage"
    if miss.any():
        h[miss] = terrarium(13, X[miss], Y[miss])
    z = np.maximum(h, 0.0) - LAKE_ELEV - (X ** 2 + Y ** 2) / (2 * R_EFF)
    print(f"{step:g} m: {X.shape[0]}^2, {miss.mean() * 100:.1f}% terrarium, z {z.min():.1f}..{z.max():.1f}")
    return z


def main():
    d = {"origin_latlon": np.array(ORIGIN), "lake_elev": LAKE_ELEV, "r_eff": R_EFF,
         "sources": np.array([str(s) for *_, s in LEVELS])}
    grids = [(*grid(step, half), step) for step, half, _ in LEVELS]
    lid = iter(lidar([g for g, (*_, src) in zip(grids, LEVELS) if src == "lidar"]))
    for k, ((X, Y, step), (_, _, src)) in enumerate(zip(grids, LEVELS)):
        z = finish(X, Y, next(lid) if src == "lidar" else terrarium(src, X, Y), step)
        off = math.floor(z.min())
        q = np.round((z - off) / QSCALE[k]).astype(np.int32)
        dq = np.diff(q, axis=1, prepend=0)                  # row deltas: zlib packs them ~2x better
        assert q.max() < 65535 and np.abs(dq).max() < 32767, (k, z.max())
        d[f"z{k}"], d[f"step{k}"], d[f"qscale{k}"], d[f"qoff{k}"] = dq.astype(np.int16), step, QSCALE[k], off
    np.savez_compressed(OUT, **d)
    print(OUT, os.path.getsize(OUT) // 1024, "kB")


def load(path=OUT):
    z = np.load(path)
    n = len(z["sources"])
    levels = [(np.cumsum(z[f"z{k}"].astype(np.int32), axis=1).astype(np.float32) * float(z[f"qscale{k}"]) + float(z[f"qoff{k}"]), float(z[f"step{k}"])) for k in range(n)]
    meta = {"origin_latlon": tuple(z["origin_latlon"]), "lake_elev": float(z["lake_elev"]), "r_eff": float(z["r_eff"]),
            "sources": [str(s) for s in z["sources"]]}
    assert np.allclose(meta["origin_latlon"], ORIGIN), "dem.npz built for another ORIGIN: rerun terrain.py"
    return levels, meta


def sample(levels, x, y):
    return langhe_dem.sample(levels, x, y)


if __name__ == "__main__":
    main()
