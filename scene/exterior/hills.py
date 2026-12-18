"""Landform and far layers from the real DEM (scene/terrain/langhe_dem.npz): `--ext hills`.

Observer = La Morra ridge knoll (DEM centre 44.64155 N 7.93264 E, 500 m). One polar mesh (0.5 m .. 20 km, bearing -90..+110 deg
from the window normal, finest in the view) carries ground and the Langhe ridgelines to 20 km; no Alps (scene-ext-alps owns the skyline above ~20 km).
  * relief: heights below 1000 m are stretched x1.15 about 200 m (Langhe only; the Alps keep their real height)
  * colour from slope/aspect: vineyards on south slopes, woods on north/steep slopes, fields (hay/maize) in the valleys;
    alpine pasture/rock above 1700/2300 m, snow only above ~3000 m (July)
  * earth curvature with refraction k=0.13, aerial perspective via B.hazify
REPLACES built-ins: object "Terrain" (near mesh + its vineyard shader) and "Alps_Hills0-2", "Alps_Range" (deleted).
REMOVES VineRows too (vineyard.py replaces it). RE-SEATS (not removed): Cedar, Tree_* are moved vertically onto the new ground.

terrain_height(x, y): ground z (room-local, same frame as B.new_obj(..., room)) at room-local x, y (numpy arrays ok; -x is out of the
window). Valid after apply(); near the house it equals the built-in HOUSE_Z so walls still meet the ground.
slope_aspect(x, y) -> (slope = rise/run, south = +1 on a south-facing slope .. -1 north-facing) for other modules.
"""
import math, os, sys
math_ = math

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "terrain"))
import dem  # noqa: E402

R_EARTH, K_REF = 6371000.0, 0.13
QUALITY = os.environ.get("EXT_QUALITY", "preview")      # "final": 2.5x denser mesh, 4k textures, 3x micro-relief, true (Cycles) displacement
assert QUALITY in ("preview", "final"), QUALITY
FIN = QUALITY == "final"
GROUND_TEX = {"grass": "aerial_grass_rock", "wood": "forest_floor"}   # Poly Haven, CC0
EXAG, BASE = 1.15, 200.0
RMAX = float(os.environ.get('HILLS_RMAX', 60000.0))   # mesh ends here (real DEM: Langhe, Roero, the Cuneo plain); the Alps skyline above it belongs to the alps module
NEAR_SLOPE = float(os.environ.get("HILLS_NEAR_SLOPE", 0.04))   # >0: designed near profile (rise/run) instead of the DROP bench below
BAND_ALB = tuple(float(v) for v in os.environ.get("HILLS_BAND_ALB", "1,1,1,1,1,1,1").split(","))   # per-ridge-band albedo multiplier (same band edges as aerial RIDGE_BANDS), art direction for the value ladder
BAND_W = 60.0
DROP, DROP_SLOPE = float(os.environ.get("HILLS_DROP", 14.0)), float(os.environ.get("HILLS_DROP_SLOPE", 0.14))                             # m the near ground is lowered at slope 0.45 from 8 m (a bench at 40 m) from the house (ridge-crest cascina)                 # Langhe relief stretch about BASE m a.s.l.
RIDGES = ((9000.0, -0.4, 1000.0), (14000.0, 0.4, 1500.0), (21000.0, 1.2, 2200.0), (30000.0, 1.8, 3500.0), (40000.0, 2.4, 4500.0))   # (distance m, crest elevation angle deg from the window, half width m): five stepped crests, none nearer than 7 km so every placement module (trees, streams, vines) sees the raw DEM; the far ones are lifted above the geometric horizon on purpose (art-directed foothills, last two pre-Alpine)


def _ex2(h):
    """Stretch Langhe relief x1.15 about 200 m; the Alps (>1600 m) keep their real height."""
    h = np.asarray(h, float)
    w = np.clip((h - 900.0) / 700.0, 0, 1)
    w = w * w * (3 - 2 * w)
    hi = h + 0.075 * np.maximum(h - 2000.0, 0)                          # the 109 m DEM rounds off peaks (Monviso 3712 vs 3841 m)
    return (BASE + (h - BASE) * EXAG) * (1 - w) + hi * w


S2_DATE, S2_FILL, S2_BOX = "20240729", "20240709", (395000, 4923000, 436000, 4964000)       # Sentinel-2 L2A true colour (ESA/Copernicus, free and open), tiles 32TLQ + 32TMQ, 10 m
S2_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "s2", f"tci_{S2_DATE}_{S2_FILL}_scl_E{S2_BOX[0]}_N{S2_BOX[1]}_10m.png")


def _s2_fetch():
    """Cloud-free mosaic over S2_BOX from the public sentinel-cogs bucket (needs rasterio): TCI of S2_DATE, with clouds, cloud shadows
    and snow (SCL classes 3, 8, 9, 10, 11) and over-bright pixels filled from S2_FILL; pixels bad in both keep a 0 alpha. Cached as RGBA PNG."""
    import rasterio
    from rasterio.windows import from_bounds
    from PIL import Image
    n = (S2_BOX[2] - S2_BOX[0]) // 10

    def grab(date, band, bands):
        out = np.zeros((n, n, bands), np.uint8)
        for tile in ("LQ", "MQ"):
            u = f"https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/32/T/{tile}/2024/7/S2A_32T{tile}_{date}_0_L2A/{band}.tif"
            with rasterio.open(u) as r:
                x0, x1 = max(S2_BOX[0], r.bounds.left), min(S2_BOX[2], r.bounds.right)
                a = r.read(window=from_bounds(x0, S2_BOX[1], x1, S2_BOX[3], r.transform), out_shape=(bands, n, int(round((x1 - x0) / 10))))
                c0 = int(round((x0 - S2_BOX[0]) / 10))
                out[:, c0:c0 + a.shape[2]] = np.moveaxis(a, 0, 2)
        return out

    def good(date):
        tci, scl = grab(date, "TCI", 3), grab(date, "SCL", 1)[..., 0]
        bad = np.isin(scl, (0, 1, 3, 8, 9, 10, 11)) | (tci.min(-1) > 0.72 * 255)
        # grow the mask by 3 px: cloud edges and shadow fringes
        from numpy.lib.stride_tricks import sliding_window_view
        bp = np.pad(bad, 3, mode="edge")
        bad = sliding_window_view(bp, (7, 7)).any(axis=(-1, -2))
        return tci, ~bad
    t1, g1 = good(S2_DATE)
    t2, g2 = good(S2_FILL)
    tci = np.where(g1[..., None], t1, t2)
    ok = g1 | g2
    os.makedirs(os.path.dirname(S2_FILE), exist_ok=True)
    Image.fromarray(np.concatenate([tci, (ok * 255).astype(np.uint8)[..., None]], -1), "RGBA").save(S2_FILE)
    print(f"s2: {g1.mean():.3f} clear on {S2_DATE}, {(~g1 & g2).mean():.3f} filled from {S2_FILL}, {(~ok).mean():.4f} unusable")


def _s2_sample(center, E, N):
    """sRGB (0..1) of the Sentinel-2 image at ENU offsets E, N (m) from the DEM centre -> (rgb [...,3], valid [...])."""
    from pyproj import Transformer
    if "s2" not in _CACHE:
        if not os.path.exists(S2_FILE):
            _s2_fetch()
        from PIL import Image
        _CACHE["s2"] = np.asarray(Image.open(S2_FILE).convert("RGBA"), np.float32) / 255.0
        _CACHE["tr"] = Transformer.from_crs(4326, 32632, always_xy=True)
    img = _CACHE["s2"]
    lat = center[0] + N / dem.M_LAT
    lon = center[1] + E / (dem.M_LAT * np.cos(np.radians(lat)))
    ux, uy = _CACHE["tr"].transform(lon, lat)
    px, py = (ux - S2_BOX[0]) / 10.0 - 0.5, (S2_BOX[3] - uy) / 10.0 - 0.5
    ok0 = (px >= 0) & (py >= 0) & (px < img.shape[1] - 1.001) & (py < img.shape[0] - 1.001)
    i0, j0 = np.floor(np.where(ok0, py, 0)).astype(int), np.floor(np.where(ok0, px, 0)).astype(int)
    ty, tx = np.where(ok0, py - i0, 0)[..., None], np.where(ok0, px - j0, 0)[..., None]
    c = img[i0, j0] * (1 - ty) * (1 - tx) + img[i0, j0 + 1] * (1 - ty) * tx + img[i0 + 1, j0] * ty * (1 - tx) + img[i0 + 1, j0 + 1] * ty * tx
    ok = ok0 & (c[..., 3] > 0.5)
    return c[..., :3], ok


S2F_BOX, S2F_PX = (335000, 4915000, 436000, 5000000), 40          # Sentinel-2 over the whole far wedge (to ~60 km) at 40 m/px (COG overview, averaged)
S2F_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "s2", f"far_{S2_DATE}_{S2_FILL}_E{S2F_BOX[0]}_N{S2F_BOX[1]}_{S2F_PX}m.png")


def _s2f_fetch():
    """Same cloud-masked two-date TCI mosaic as _s2_fetch, over S2F_BOX at S2F_PX m/px (rasterio reads the COG overviews, averaged)."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds
    from PIL import Image
    nx_, ny_ = (S2F_BOX[2] - S2F_BOX[0]) // S2F_PX, (S2F_BOX[3] - S2F_BOX[1]) // S2F_PX

    def grab(date, band, bands, rs):
        out = np.zeros((ny_, nx_, bands), np.uint8)
        for tile in ("LQ", "MQ"):
            u = f"https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/32/T/{tile}/2024/7/S2A_32T{tile}_{date}_0_L2A/{band}.tif"
            with rasterio.open(u) as r:
                x0_, x1_ = max(S2F_BOX[0], r.bounds.left), min(S2F_BOX[2], r.bounds.right)
                a = r.read(window=from_bounds(x0_, S2F_BOX[1], x1_, S2F_BOX[3], r.transform), out_shape=(bands, ny_, int(round((x1_ - x0_) / S2F_PX))), resampling=rs)
                c0 = int(round((x0_ - S2F_BOX[0]) / S2F_PX))
                out[:, c0:c0 + a.shape[2]] = np.moveaxis(a, 0, 2)
        return out

    def good(date):
        tci, scl = grab(date, "TCI", 3, Resampling.average), grab(date, "SCL", 1, Resampling.nearest)[..., 0]
        bad = np.isin(scl, (0, 1, 3, 8, 9, 10, 11)) | (tci.min(-1) > 0.72 * 255)
        from numpy.lib.stride_tricks import sliding_window_view
        bad = sliding_window_view(np.pad(bad, 2, mode="edge"), (5, 5)).any(axis=(-1, -2))
        return tci, ~bad
    t1, g1 = good(S2_DATE)
    t2, g2 = good(S2_FILL)
    tci = np.where(g1[..., None], t1, t2)
    ok = g1 | g2
    os.makedirs(os.path.dirname(S2F_FILE), exist_ok=True)
    Image.fromarray(np.concatenate([tci, (ok * 255).astype(np.uint8)[..., None]], -1), "RGBA").save(S2F_FILE)
    print(f"s2 far: {g1.mean():.3f} clear on {S2_DATE}, {(~g1 & g2).mean():.3f} filled from {S2_FILL}, {(~ok).mean():.4f} unusable")


def _s2f_sample(center, E, N):
    """sRGB of the far Sentinel-2 mosaic at ENU offsets -> (rgb, valid)."""
    from pyproj import Transformer
    if "s2f" not in _CACHE:
        if not os.path.exists(S2F_FILE):
            _s2f_fetch()
        from PIL import Image
        _CACHE["s2f"] = np.asarray(Image.open(S2F_FILE).convert("RGBA"), np.float32) / 255.0
        _CACHE.setdefault("tr", Transformer.from_crs(4326, 32632, always_xy=True))
    img = _CACHE["s2f"]
    lat = center[0] + N / dem.M_LAT
    lon = center[1] + E / (dem.M_LAT * np.cos(np.radians(lat)))
    ux, uy = _CACHE["tr"].transform(lon, lat)
    px, py = (ux - S2F_BOX[0]) / S2F_PX - 0.5, (S2F_BOX[3] - uy) / S2F_PX - 0.5
    ok0 = (px >= 0) & (py >= 0) & (px < img.shape[1] - 1.001) & (py < img.shape[0] - 1.001)
    i0, j0 = np.floor(np.where(ok0, py, 0)).astype(int), np.floor(np.where(ok0, px, 0)).astype(int)
    ty, tx = np.where(ok0, py - i0, 0)[..., None], np.where(ok0, px - j0, 0)[..., None]
    c = img[i0, j0] * (1 - ty) * (1 - tx) + img[i0, j0 + 1] * (1 - ty) * tx + img[i0 + 1, j0] * ty * (1 - tx) + img[i0 + 1, j0 + 1] * ty * tx
    return c[..., :3], ok0 & (c[..., 3] > 0.5)


def _s2_class(c):
    """Cover weights from true colour: (woods, tilled/hay field, cloud). Woods are dark; dry fields are bright with red > green."""
    lum = 0.3 * c[..., 0] + 0.59 * c[..., 1] + 0.11 * c[..., 2]
    wood = np.clip((0.27 - lum) / 0.07, 0, 1)
    field = np.clip((c[..., 0] - c[..., 1] - 0.01) / 0.07, 0, 1) * np.clip((lum - 0.25) / 0.08, 0, 1)
    cloud = np.clip((c.min(-1) - 0.62) / 0.15, 0, 1)
    return wood * (1 - cloud), field * (1 - cloud), cloud


st_ = lambda x, a, b: np.clip((x - a) / (b - a), 0, 1)


def _ridged(E, N, s, seed):
    return 1.0 - np.abs(2.0 * _vnoise(E, N, s, seed) - 1.0)


ORTHO_WMS = "https://geomap.reteunitaria.piemonte.it/mapproxy/service"
ORTHO_LAYER = "rp_ortofoto_2010"          # Regione Piemonte colour orthophoto 2010 (CSI Piemonte). Licence not stated in GetCapabilities (AccessConstraints none, Fees None); open data, CC-BY 4.0 UNVERIFIED
ORTHO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "hills", "ortho")
ORTHO_PX = 1.2                            # m per pixel of the fetched tiles


def _ortho_mosaic(center, box_latlon):
    """Fetch (politely, <= 2 req/s, cached) the WMS tiles that cover box_latlon = (lat0, lat1, lon0, lon1); -> (rgb uint8 [h, w, 3], lat1, lon0, dlat, dlon)."""
    import time, io, requests
    from PIL import Image
    lat0, lat1, lon0, lon1 = box_latlon
    latc = 0.5 * (lat0 + lat1)
    dlat, dlon = ORTHO_PX / dem.M_LAT, ORTHO_PX / (dem.M_LAT * math.cos(math.radians(latc)))
    TW, TH_ = 1200, 800
    nx_, ny_ = int(math.ceil((lon1 - lon0) / (dlon * TW))), int(math.ceil((lat1 - lat0) / (dlat * TH_)))
    mos = np.zeros((ny_ * TH_, nx_ * TW, 3), np.uint8)
    os.makedirs(ORTHO_DIR, exist_ok=True)
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    sess = requests.Session()
    sess.mount('https://', HTTPAdapter(max_retries=Retry(total=8, connect=8, read=8, backoff_factor=3, status_forcelist=(429, 500, 502, 503, 504))))   # polite retries on resets
    for ty in range(ny_):
        for tx in range(nx_):
            t_lat1, t_lon0 = lat1 - ty * dlat * TH_, lon0 + tx * dlon * TW
            t_lat0, t_lon1 = t_lat1 - dlat * TH_, t_lon0 + dlon * TW
            fn = os.path.join(ORTHO_DIR, f"{ORTHO_LAYER}_{t_lat0:.5f}_{t_lon0:.5f}_{ORTHO_PX}.jpg")
            if not os.path.exists(fn):
                time.sleep(0.6)
                r = sess.get(ORTHO_WMS, params=dict(service="WMS", version="1.3.0", request="GetMap", layers=ORTHO_LAYER, styles="", crs="EPSG:4326",
                                                         bbox=f"{t_lat0:.6f},{t_lon0:.6f},{t_lat1:.6f},{t_lon1:.6f}", width=TW, height=TH_, format="image/jpeg"),
                                 headers={"User-Agent": "clock-widget-scene/1.0 (render study)"}, timeout=120)
                assert r.status_code == 200 and r.headers["content-type"].startswith("image/"), (r.status_code, r.text[:200])
                open(fn, "wb").write(r.content)
            mos[ty * TH_:(ty + 1) * TH_, tx * TW:(tx + 1) * TW] = np.asarray(Image.open(fn).convert("RGB"))
    return mos, lat1, lon0, dlat, dlon


def _radial_blur(a, u, h=450.0, px_ang=0.0005):
    """Variable box blur along axis 0 (rows = distance u from the window, ascending). At grazing angles one screen pixel covers u^2 * px_ang / h metres
    along the view direction, so a map sampled at 7-40 m aliases into horizontal streaks; averaging over half that footprint removes them."""
    u = np.asarray(u, float)
    step = u[1] - u[0]
    r = np.clip(0.5 * px_ang * u ** 2 / h / step, 0, 90).astype(int)
    i = np.arange(len(u))
    lo, hi = np.clip(i - r, 0, len(u) - 1), np.clip(i + r, 0, len(u) - 1)
    out = np.empty(a.shape, np.float32)
    for c in range(a.shape[-1]):
        cs = np.concatenate([np.zeros((1,) + a.shape[1:-1]), np.cumsum(a[..., c].astype(np.float64), axis=0)], 0)
        out[..., c] = ((cs[hi + 1] - cs[lo]) / (hi - lo + 1).reshape((-1,) + (1,) * (a.ndim - 2))).astype(np.float32)
    return out


def _box_blur(a, rad):
    """Separable box blur by cumulative sums (edge-clamped)."""
    out = a.astype(np.float32)
    for ax in (0, 1):
        c = np.cumsum(np.pad(out, [(rad + 1, rad) if i == ax else (0, 0) for i in range(out.ndim)], mode="edge"), axis=ax)
        n = out.shape[ax]
        hi = np.take(c, np.arange(2 * rad + 1, 2 * rad + 1 + n), axis=ax)
        lo = np.take(c, np.arange(0, n), axis=ax)
        out = (hi - lo) / (2 * rad + 1)
    return out

_CACHE = {}


def _vnoise(E, N, s, seed):
    """Smooth value noise in [0,1], lattice spacing s metres (hash based, any array shape)."""
    x, y = np.asarray(E, float) / s, np.asarray(N, float) / s
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - i, y - j
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)

    def h(a, b):
        n = (a * 374761393 + b * 668265263 + seed * 1442695041) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFFFF) / float(0xFFFFFF)
    return (h(i, j) * (1 - fx) + h(i + 1, j) * fx) * (1 - fy) + (h(i, j + 1) * (1 - fx) + h(i + 1, j + 1) * fx) * fy


def apply(B, room, el, az):
    levels, center = dem.load()
    waz = math.radians(B.WALL_AZ)
    e_out = np.array([math.sin(waz), math.cos(waz)])                   # (E, N) of the window normal
    e_r = np.array([math.sin(waz + math.pi / 2), math.cos(waz + math.pi / 2)])
    wall = B.RX / 2 + B.WALL_T
    x0 = -wall
    P0 = -((B.CRATE_U + wall) * e_out + B.CRATE_V * e_r)               # room centre in ENU metres from the DEM centre (the cedar knoll)
    h_house = float(dem.sample(levels, P0[0], P0[1]))
    assert 450 < h_house < 520, h_house
    ex_house = float(_ex2(np.array(h_house)))
    cur = 1.0 / (2 * R_EARTH / (1 - K_REF))

    def enu(x, y):
        out = -np.asarray(x, float)
        v = np.asarray(y, float)
        return P0[0] + out * e_out[0] + v * e_r[0], P0[1] + out * e_out[1] + v * e_r[1], np.hypot(out, v)

    def raw_h(E, N):
        return dem.sample(levels, E, N)

    def height_enu(E, N, d, micro=True):
        """DEM only beyond ~500 m (lightly smoothed, no fractal detail: the real relief is smooth and rolling); near the house a
        little hand-made detail below the 13.6 m DEM pixel. Micro-displacement (clods, tussocks) within 250 m."""
        h = raw_h(E, N)
        d = np.asarray(d, float) + 0 * h
        if d.max() > 400.0:
            ws = np.clip((d - 400.0) / 1500.0, 0, 1)
            sm = np.clip(d * 0.05, 40.0, 1200.0)                       # smoothing radius grows with distance: DEM speckle becomes soft rolling ridges
            ring = ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7))
            hs = (h + sum(raw_h(E + sx * sm, N + sy * sm) for sx, sy in ring) + sum(raw_h(E + 2 * sx * sm, N + 2 * sy * sm) for sx, sy in ring) * 0.5) / 13.0
            h = h * (1 - ws) + hs * ws
        near_d = np.clip((500.0 - d) / 300.0, 0, 1)
        det = ((_vnoise(E, N, 47.0, 2) - 0.5) * 1.6 + (_vnoise(E, N, 15.0, 3) - 0.5) * 0.8) * near_d
        near = np.clip(1.0 - d / 250.0, 0, 1) * (3.0 if FIN else 1.0)
        det = det + micro * near * ((_vnoise(E, N, 4.0, 6) - 0.5) * 0.5 + (_vnoise(E, N, 1.1, 7) - 0.5) * 0.14 + (_vnoise(E, N, 0.3, 8) - 0.5) * 0.04)
        z = _ex2(h + det) - ex_house + B.HOUSE_Z - d ** 2 * cur
        # ridge ladder: four crests lifted to rising elevation angles seen from the window, so each is visibly higher in frame than the one before
        lat = _vnoise(E, N, 2600.0, 41)
        for rk, ang_k, wk in RIDGES:
            zt = 1.4 + rk * math.tan(math.radians(ang_k)) * (1.0 - 0.0)
            dw = d + 1.1 * wk * (_vnoise(E, N, 5000.0, 80 + int(rk) % 53) - 0.5) * 2.0                      # curved, broken ridges (not straight horizontal bands)
            seg = 0.55 + 0.45 * np.clip((_vnoise(E, N, 6500.0, 90 + int(rk) % 41) - 0.25) / 0.2, 0, 1)
            z = z + np.exp(-(((dw - rk) / wk) ** 2)) * np.maximum(0.0, zt - z) * seg * (0.85 + 0.15 * _vnoise(E + 900 * rk, N, 1500.0, int(rk) % 97))
        return z

    def terrain_height(x, y, micro=True):
        """micro=False drops the sub-4 m clod/tussock octaves (smooth ground for long thin objects such as vine rows)."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        E, N, d = enu(x, y)
        z = height_enu(E, N, d, micro)
        if NEAR_SLOPE > 0:   # belvedere: a gentle designed fall (rows stay visible from the window), the DEM relief returns between 200 and 500 m
            zm = height_enu(E, N, d, False)
            n_ = np.clip((d - 200.0) / 300.0, 0, 1); n_ = 1 - n_ * n_ * (3 - 2 * n_)
            z = (B.HOUSE_Z - NEAR_SLOPE * np.maximum(d - 18.0, 0)) * n_ + zm * (1 - n_) + (z - zm)
        # blend to the built-in level at the house so walls, meadow edge and window sills stay where build.py put them
        w = np.clip((d - 6.0) / 40.0, 0, 1)
        w = w * w * (3 - 2 * w)
        if NEAR_SLOPE <= 0:
            dd = np.clip((d - 8.0) / 22.0, 0, 1)                       # the ground falls away below the sill: look down and out
            z = z - np.minimum(DROP, DROP_SLOPE * np.maximum(d - 8.0, 0) * (dd * dd * (3 - 2 * dd)) ** 0.5)
        return B.HOUSE_Z * (1 - w) + z * w

    def slope_aspect(x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        d_ = np.maximum(15.0, np.hypot(x, y) * 0.01)
        E, N, _ = enu(x, y)
        gE = (raw_h(E + d_, N) - raw_h(E - d_, N)) / (2 * d_) * EXAG
        gN = (raw_h(E, N + d_) - raw_h(E, N - d_)) / (2 * d_) * EXAG
        sl = np.hypot(gE, gN)
        return sl, gN / np.maximum(sl, 1e-6)                           # terrain rises to the north => faces south

    me_ = sys.modules[__name__]
    me_.terrain_height, me_.slope_aspect = terrain_height, slope_aspect

    bpy = B.bpy
    for o in list(bpy.data.objects):                                    # built-ins this module replaces
        if o.name == "Terrain" or o.name.startswith("Alps_Hills") or (o.name.startswith("Alps_Range") and "sky" not in sys.modules):   # keep sky's Alps
            bpy.data.objects.remove(o, do_unlink=True)
    for o in bpy.data.objects:                                          # built-ins re-seated onto the new ground
        if o.parent == room and (o.name == "Cedar" or o.name.startswith("Tree_")) and o.type == "EMPTY":
            x, y = o.location.x, o.location.y
            o.location.z += float(terrain_height(x, y, micro=False)) - float(B.terrain_h(x0 - x, y))
    vr = bpy.data.objects.get("VineRows")
    if vr is not None:   # hidden: the vineyard module replaces the built-in rows
        bpy.data.objects.remove(vr, do_unlink=True)
    if False:
        v = np.empty(len(vr.data.vertices) * 3, np.float32)
        vr.data.vertices.foreach_get("co", v)
        v = v.reshape(-1, 3)
        v[:, 2] += terrain_height(v[:, 0], v[:, 1], micro=False) - B.terrain_h(x0 - v[:, 0], v[:, 1])
        vr.data.vertices.foreach_set("co", v.ravel())
        vr.data.update()

    B.terrain_h = lambda u, v, dip=True: terrain_height(x0 - np.asarray(u, float), np.asarray(v, float))   # every module after hills (meadow, trees, vineyard) now sees this ground, plan coordinates (u out, v lateral)

    # ---- polar mesh: rows = radius from the window wall (u), cols = bearing from the window normal
    r = [0.5]
    while r[-1] < RMAX:
        r.append(r[-1] + (min(r[-1] * 0.0100, 40.0) if r[-1] < 1000 else min(r[-1] * 0.0058, 110.0)) / (2.0 if FIN else 1.0))
    r = np.array(r)
    th = np.radians(np.concatenate([np.arange(-90, -50, 0.5), np.arange(-50, 40, 0.04 if FIN else 0.1), np.arange(40, 110.01, 0.5)]))
    RR, TH = np.meshgrid(r, th, indexing="ij")
    U, V = RR * np.cos(TH), RR * np.sin(TH)                              # outward from the wall, lateral
    X = x0 - U
    Z = terrain_height(X, V)
    Z = Z - 0.12 * st_(RR, 200.0, 350.0) * (1 - st_(RR, 5000.0, 5300.0))   # underlay beneath the screen-space grid (HillsNear) built below
    E, N, D = enu(X, V)
    hh = raw_h(E, N)
    sl, south = slope_aspect(X, V)
    ny, nx = Z.shape
    print(f"hills: {ny}x{nx} = {ny * nx / 1e6:.2f} M verts, Z {Z.min():.0f}..{Z.max():.0f} m")

    # ---- land cover from slope / aspect / elevation (linear sRGB-ish albedos)
    st = lambda x, a_, b_: np.clip((x - a_) / (b_ - a_), 0, 1)          # soft step: no jagged parcel edges on the mesh
    st = lambda x, a_, b_: np.clip((x - a_) / (b_ - a_), 0, 1)
    # ---- river (the Tanaro): a polyline snapped to the lowest DEM floor across the valley (cross-section minimum), Cherasco -> Alba
    def _en(la, lo):
        return np.array([(lo - center[1]) * dem.M_LAT * math.cos(math.radians(la)), (la - center[0]) * dem.M_LAT])
    rA, rB = _en(44.6486, 7.8586), _en(44.708, 8.04)
    rd = (rB - rA) / np.linalg.norm(rB - rA)
    rn = np.array([-rd[1], rd[0]])
    roff = np.arange(-3000.0, 3001.0, 60.0)
    rpts = []
    for t_ in np.arange(0.0, np.linalg.norm(rB - rA), 400.0):
        Pq = rA + rd * t_ + rn[None] * roff[:, None]
        hq = np.convolve(raw_h(Pq[:, 0], Pq[:, 1]), np.ones(5) / 5, "same")
        hq[:3] = hq[-3:] = 1e9
        rpts.append(Pq[hq.argmin()])
    rpts = np.array(rpts)
    rpts = np.array([rpts[max(0, i - 3):i + 4].mean(0) for i in range(len(rpts))])
    assert len(rpts) > 20

    def river_dist(E, N):
        best = np.full(np.shape(E), 1e9)
        for a_, b_ in zip(rpts[:-1], rpts[1:]):
            ab = b_ - a_
            t = np.clip(((E - a_[0]) * ab[0] + (N - a_[1]) * ab[1]) / (ab @ ab), 0, 1)
            best = np.minimum(best, np.hypot(E - (a_[0] + t * ab[0]), N - (a_[1] + t * ab[1])))
        return best

    def river_overlay(col, E, N, D):
        """Water line plus a riparian tree band; widths grow with distance so it stays a visible line. -> (col, wood boost)."""
        dr = river_dist(E, N)
        rw = 30.0 + 0.0015 * D
        water = 1 - st(dr, 0.5 * rw, 0.5 * rw + 6.0 + 0.0008 * D)
        ripa = (1 - st(dr, 0.5 * rw + 15.0, 0.5 * rw + 60.0 + 0.002 * D)) * st(_vnoise(E, N, 55.0, 71), 0.28, 0.45)
        col = col * (1 - ripa[..., None] * 0.9) + np.array([0.020, 0.038, 0.013]) * (ripa[..., None] * 0.9)
        col = col * (1 - water[..., None]) + np.array([0.030, 0.042, 0.046]) * water[..., None]
        return col, 0.9 * ripa

    def cover_map(E, N, D, hh, sl, south, blur=True):
        """Art-directed land cover (linear albedo [...,3]) plus wood / vineyard / field weights, from slope, aspect and elevation, guided by Sentinel-2."""
        n1, n2, n3 = _vnoise(E, N, 450.0, 11), _vnoise(E, N, 110.0, 12), _vnoise(E, N, 22.0, 13)
        parcel = _vnoise(E, N, 90.0, 14)
        low = np.clip((520 - hh) / 120, 0, 1)                                # Langhe zone
        flat = np.clip(1 - sl / 0.10, 0, 1)                                  # valley floors, ridge tops
        vine_ok = np.clip((south - 0.0) / 0.5, 0, 1) * np.clip((sl - 0.04) / 0.06, 0, 1) * np.clip(1 - (sl - 0.30) / 0.15, 0, 1) * low * st(_vnoise(E, N, 260.0, 31), 0.22, 0.32)
        wood = np.clip(np.clip((-south + 0.1) / 0.5, 0, 1) * np.clip((sl - 0.06) / 0.08, 0, 1) + np.clip((sl - 0.30) / 0.15, 0, 1) + 0.9 * np.clip((n1 - 0.78) / 0.1, 0, 1), 0, 1)
        wood = np.clip(wood * (0.75 + 0.5 * n2), 0, 1)
        wood = np.maximum(wood, np.clip((hh - 600) / 400, 0, 1) * np.clip((1750 - hh) / 250, 0, 1))
        rm_ = np.zeros_like(wood)
        for rk_, _a, wk_ in RIDGES:                                          # the ladder crests are wooded: dark value steps against the lighter fields behind
            rm_ = np.maximum(rm_, np.exp(-(((D - rk_) / (0.9 * wk_)) ** 2)))
        wood = np.maximum(wood, 0.65 * rm_ * st(hh, 150.0, 250.0))
        c_green, c_hay, c_maize, c_till = (np.array(c) for c in ([0.040, 0.075, 0.012], [0.150, 0.115, 0.040], [0.050, 0.090, 0.014], [0.125, 0.090, 0.050]))
        w_hay, w_maize, w_till = (1 - st(parcel, 0.10, 0.18)) * np.clip(D / 400.0 - 0.1, 0, 1), st(parcel, 0.10, 0.18) * (1 - st(parcel, 0.30, 0.38)) * 0.6, st(parcel, 0.80, 0.86) * 0.5
        w_green = 1 - w_hay - w_maize - w_till
        fc = c_hay * w_hay[..., None] + c_maize * w_maize[..., None] + c_till * w_till[..., None] + c_green * w_green[..., None]
        q = np.floor(_vnoise(E, N, 170.0, 32) * 4.0).clip(0, 3).astype(int)         # art-directed vineyard parcels: deep green, olive, grassy, tilled ochre
        pal = np.array([[0.040, 0.078, 0.018], [0.068, 0.092, 0.028], [0.100, 0.110, 0.045], [0.140, 0.100, 0.060]])
        vine_c = pal[q] * (0.85 + 0.3 * n3[..., None])
        col = fc * (0.85 + 0.3 * n3[..., None])
        col = col * (1 - vine_ok[..., None]) + vine_c * vine_ok[..., None]
        wood_c = np.array([0.026, 0.045, 0.017]) * (0.7 + 0.6 * n3[..., None])
        col = col * (1 - wood[..., None]) + wood_c * wood[..., None]
        alp = np.clip((hh - 1700) / 500, 0, 1)[..., None]
        col = col * (1 - alp) + np.array([0.10, 0.105, 0.05]) * alp
        rock = np.clip((hh - 2200) / 500, 0, 1) * np.clip(0.35 + sl * 1.2, 0, 1)
        col = col * (1 - rock[..., None]) + np.array([0.15, 0.135, 0.12]) * rock[..., None]
        # July snow: only above ~3000 m, patchy, more on north slopes and flats
        snow = np.clip((hh - 3000) / 350, 0, 1) * np.clip(0.55 + 0.5 * (-south) + 0.6 * (n2 - 0.5) - sl * 0.25, 0, 1)
        snow = np.clip(snow * 1.4, 0, 1)
        assert not (snow[hh < 2950] > 1e-6).any(), "snow below 2950 m"
        col = col * (1 - snow[..., None]) + np.array([0.60, 0.63, 0.70]) * snow[..., None]
        col = col * (0.93 + 0.14 * n2[..., None])
        # Sentinel-2 true colour draped over 80 m .. 19 km (the very near ground stays the neutral meadow); procedural detail rides on top
        rgb, okS = _s2_sample(center, E, N)
        wd_img, fld_img, cloud = _s2_class(rgb)
        wS = okS * st(D, 80.0, 400.0) * (1 - st(D, 17500.0, 19500.0)) * (1 - cloud)
        lin = np.clip(rgb, 0, 1) ** 2.2
        lin = 0.55 * lin / (1.0 + 4.0 * lin)                                 # TCI is contrast-stretched: compress highlights to real albedo
        far_i = np.nonzero(D.ravel() > 2500.0)[0] if blur else []                            # haze band: low-pass the drape with distance, then converge on one colour
        if len(far_i):
            Ef, Nf, Df = E.ravel()[far_i], N.ravel()[far_i], D.ravel()[far_i]
            rr = np.clip(0.05 * Df - 100.0, 0.0, 1500.0)
            acc = lin.reshape(-1, 3)[far_i].copy()
            for ax, ay in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7)):
                c8, o8 = _s2_sample(center, Ef + ax * rr, Nf + ay * rr)
                c8 = np.clip(c8, 0, 1) ** 2.2
                c8 = 0.55 * c8 / (1.0 + 4.0 * c8)
                acc += np.where(o8[:, None], c8, acc / 1.0 * 0 + lin.reshape(-1, 3)[far_i])
            lin = lin.reshape(-1, 3)
            lin[far_i] = acc / 9.0
            lin = lin.reshape(E.shape + (3,))
        # no colour convergence here: the aerial module owns the haze, and my own warm convergence read as a peach wash
        cell = np.floor(E / 170.0).astype(np.int64) * 7919 + np.floor(N / 170.0).astype(np.int64) * 104729   # Langhe patchwork beyond 3 km: per-parcel tone
        rnd = ((cell * 2654435761) & 0xFFFF) / 65535.0
        mosaic = 1.0 + (rnd - 0.5) * 0.7 * st(D, 1000.0, 2500.0) * (1 - st(D, 3500.0, 5500.0))
        lin = lin * mosaic[..., None]
        Y = (0.3 * lin[..., 0] + 0.59 * lin[..., 1] + 0.11 * lin[..., 2])[..., None]
        lin = lin * (1 - 0.35 * fld_img[..., None]) + 0.35 * fld_img[..., None] * Y * np.array([1.15, 1.0, 0.6])   # stubble/hay: warm straw, not the pink of the stretched TCI
        lin = np.minimum(lin, 0.115) * (1 - 0.4 * wd_img[..., None])           # clamp highlights; woods clearly darker than vineyards
        wA = wS * (0.3 + 0.7 * st(D, 5000.0, 9000.0))                        # art-directed map leads, the imagery only inspires it
        col = col * (1 - wA[..., None]) + lin * wA[..., None]
        wood = np.where(okS, np.maximum(wood, 0.6 * wd_img * st(D, 80.0, 400.0)), wood)
        vine_ok = vine_ok * (1 - 0.6 * wd_img) * (1 - fld_img * 0.5) * np.where(okS, 1.0, 1.0)
        field_w = fld_img * okS * (1 - wd_img)
        hz_p = st(_vnoise(E, N, 230.0, 51), 0.605, 0.645)                   # hazelnut orchards (noccioleti): about 12% of the parcels, cooler and higher ground
        hazel = hz_p * st(hh, 150.0, 220.0) * (1 - np.clip(wood * 1.5, 0, 1)) * (1 - 0.7 * vine_ok) * st(D, 150.0, 400.0)
        col = col * (1 - 0.75 * hazel[..., None]) + np.array([0.026, 0.050, 0.014]) * 0.75 * hazel[..., None]
        col, rwood = river_overlay(col, E, N, D)
        wood = np.maximum(wood, rwood)
        return col, wood, vine_ok, field_w, okS, wd_img, fld_img, cloud, snow, hazel

    col, wood, vine_ok, field_w, okS, wd_img, fld_img, cloud, snow, hazel_v = cover_map(E, N, D, hh, sl, south)
    print(f"cover: imagery {okS.mean():.2f} wood-img {wd_img.mean():.2f} field-img {fld_img.mean():.2f} cloud {cloud.mean():.3f}")
    print(f"cover: vine {vine_ok.mean():.2f} wood {wood.mean():.2f} snow-px {(snow > 0.3).mean():.4f}; peak {hh.max():.0f} m")

    # ---- cover MAP: the same art-directed cover rasterised at ~7 m/px in room-local (u, v) and sampled in the shader by world XY, so the
    # colour does not smear along the 100 m mesh quads (the per-vertex colour stays as the far fallback beyond ~10 km)
    MU0, MU1, MV0, MV1, MW, MH = -500.0, 20500.0, -14000.0, 14000.0, 4096, 3072
    import hashlib
    key = hashlib.sha1((open(__file__, "rb").read() + f"{B.WALL_AZ}{B.CRATE_U}{B.CRATE_V}{B.RX}{B.WALL_T}".encode())).hexdigest()[:12]
    mdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "hills")
    f_col, f_cov = os.path.join(mdir, f"cover_col_{key}.exr"), os.path.join(mdir, f"cover_wfx_{key}.exr")
    if not (os.path.exists(f_col) and os.path.exists(f_cov)):
        os.makedirs(mdir, exist_ok=True)
        mc, mw = np.zeros((MH, MW, 4), np.float32), np.zeros((MH, MW, 4), np.float32)
        us_, vs_ = MU0 + (np.arange(MH) + 0.5) * (MU1 - MU0) / MH, MV0 + (np.arange(MW) + 0.5) * (MV1 - MV0) / MW
        for r0 in range(0, MH, 192):
            Ug, Vg = np.meshgrid(us_[r0:r0 + 192], vs_, indexing="ij")
            Xg = x0 - Ug
            Eg, Ng, Dg = enu(Xg, Vg)
            hg = raw_h(Eg, Ng)
            slg, sog = slope_aspect(Xg, Vg)
            cm_ = cover_map(Eg, Ng, Dg, hg, slg, sog, blur=False)
            c_, w_, v_, f_, hz_ = cm_[0], cm_[1], cm_[2], cm_[3], cm_[9]
            mc[r0:r0 + 192, :, :3] = c_; mc[r0:r0 + 192, :, 3] = 1
            mw[r0:r0 + 192, :, 0], mw[r0:r0 + 192, :, 1], mw[r0:r0 + 192, :, 2], mw[r0:r0 + 192, :, 3] = w_, v_, f_, hz_
        mc = _radial_blur(mc, us_)
        mw = _radial_blur(mw, us_)
        for fn_, arr_ in ((f_col, mc), (f_cov, mw)):
            im_ = bpy.data.images.new("tmp", MW, MH, alpha=True, float_buffer=True)
            im_.colorspace_settings.name = "Non-Color"; im_.pixels.foreach_set(arr_.ravel()); im_.filepath_raw = fn_; im_.file_format = "OPEN_EXR"; im_.save(); bpy.data.images.remove(im_)
        print("hills: cover map written", f_col)
    assert os.path.exists(f_col) and os.path.exists(f_cov)

    # ---- ORTHO map (0.25-6 km of the view cone): Regione Piemonte 2010 orthophoto, colour-graded to the scene (baked shadows and haze removed,
    # albedo matched to the palette); a guide, mixed with the art-directed colour in the shader
    OU0, OU1, OV0, OV1, OPX = 200.0, 6200.0, -3300.0, 4900.0, 1.25
    ow, oh = int((OV1 - OV0) / OPX), int((OU1 - OU0) / OPX)
    f_ortho = os.path.join(mdir, f"ortho_graded_{key}.png")
    if not os.path.exists(f_ortho):
        corners = [(u_, v_) for u_ in (OU0, OU1) for v_ in (OV0, OV1)]
        Ec, Nc, _ = enu(*zip(*[(x0 - u_, v_) for u_, v_ in corners]))
        Ec, Nc = np.array(Ec), np.array(Nc)
        pad = 60.0
        la = [center[0] + (Nc.min() - pad) / dem.M_LAT, center[0] + (Nc.max() + pad) / dem.M_LAT]
        lo = [center[1] + (Ec.min() - pad) / (dem.M_LAT * math.cos(math.radians(center[0]))), center[1] + (Ec.max() + pad) / (dem.M_LAT * math.cos(math.radians(center[0])))]
        mos, mlat1, mlon0, dlat_, dlon_ = _ortho_mosaic(center, (la[0], la[1], lo[0], lo[1]))
        from PIL import Image
        out = np.zeros((oh, ow, 4), np.uint8)
        usx, vsx = OU0 + (np.arange(oh) + 0.5) * OPX, OV0 + (np.arange(ow) + 0.5) * OPX
        for r0 in range(0, oh, 256):
            Ug, Vg = np.meshgrid(usx[r0:r0 + 256], vsx, indexing="ij")
            Eg, Ng, _ = enu(x0 - Ug, Vg)
            lat = center[0] + Ng / dem.M_LAT
            lon = center[1] + Eg / (dem.M_LAT * np.cos(np.radians(lat)))
            py, px = (mlat1 - lat) / dlat_ - 0.5, (lon - mlon0) / dlon_ - 0.5
            okp = (py >= 0) & (px >= 0) & (py < mos.shape[0] - 1.001) & (px < mos.shape[1] - 1.001)
            i0, j0 = np.floor(np.where(okp, py, 0)).astype(int), np.floor(np.where(okp, px, 0)).astype(int)
            ty_, tx_ = np.where(okp, py - i0, 0)[..., None], np.where(okp, px - j0, 0)[..., None]
            c = (mos[i0, j0] * (1 - ty_) * (1 - tx_) + mos[i0, j0 + 1] * (1 - ty_) * tx_ + mos[i0 + 1, j0] * ty_ * (1 - tx_) + mos[i0 + 1, j0 + 1] * ty_ * tx_) / 255.0
            out[r0:r0 + 256, :, :3] = np.clip(c * 255, 0, 255).astype(np.uint8)
            out[r0:r0 + 256, :, 3] = (okp * 255).astype(np.uint8)
        # grade: linear, remove low-frequency baked shading (shadows, vignetting, haze), match the palette albedo, compress highlights
        lin = (out[..., :3] / 255.0) ** 2.2
        Y = 0.3 * lin[..., 0] + 0.59 * lin[..., 1] + 0.11 * lin[..., 2]
        low = _box_blur(Y, 48)                                           # about 60 m
        gain = np.clip(0.075 / np.maximum(low, 0.01), 0.5, 1.8) ** 0.6
        lin = lin * gain[..., None]
        okm = out[..., 3] > 0
        lin = lin * (lin[okm].mean() / lin[okm].mean(0))                         # grey-world white balance (the 2010 ortho has a cyan cast)
        Yb = (0.3 * lin[..., 0] + 0.59 * lin[..., 1] + 0.11 * lin[..., 2])[..., None]
        lin = 0.5 * lin + 0.5 * Yb * np.array([0.85, 1.12, 0.55])                 # pull towards July vegetation green
        lin = lin * (np.array([0.066, 0.078, 0.040]).sum() / lin[okm].mean(0).sum())
        lin = 0.62 * lin / (1.0 + 3.5 * lin)
        loc = _box_blur(lin, 24)                                           # about 30 m neighbourhood
        lin = np.minimum(lin, loc * 1.10 + 0.004)                          # no bright smears: value capped at the local field mean +10%
        lin = np.minimum(lin, 0.14)
        lin = _radial_blur(lin, usx)
        out[..., :3] = np.clip((lin ** (1 / 2.2)) * 255, 0, 255).astype(np.uint8)
        Image.fromarray(out, "RGBA").save(f_ortho)
        print("hills: ortho map written", f_ortho, out.shape)
    assert os.path.exists(f_ortho)

    # ---- FAR map (8-60 km, ~28 m/px): the Cuneo plain as a field mosaic (parcels 150-380 m, green / maize / ochre stubble / olive), poplar and hedge
    # rows as dark dashes on parcel edges, town specks, wooded Roero/Langhe ridges from the DEM classes. Sampled by world XY like the cover maps.
    FU0, FU1, FV0, FV1, FW, FH = 0.0, 60000.0, -42000.0, 42000.0, 3072, 2048
    f_far = os.path.join(mdir, f"cover_far_{key}.exr")
    if not os.path.exists(f_far):
        mf = np.zeros((FH, FW, 4), np.float32)
        fu_, fv_ = FU0 + (np.arange(FH) + 0.5) * (FU1 - FU0) / FH, FV0 + (np.arange(FW) + 0.5) * (FV1 - FV0) / FW
        hsh = lambda a, b, sd: (((a * 73856093) ^ (b * 19349663) ^ (sd * 83492791)) & 0xFFFF) / 65535.0
        for r0 in range(0, FH, 128):
            Ug, Vg = np.meshgrid(fu_[r0:r0 + 128], fv_, indexing="ij")
            Eg, Ng, Dg = enu(x0 - Ug, Vg)
            hg = raw_h(Eg, Ng)
            slg, sog = slope_aspect(x0 - Ug, Vg)
            col_f = cover_map(Eg, Ng, Dg, hg, slg, sog, blur=False)[0]
            flatw = np.clip((0.05 - slg) / 0.03, 0, 1) * np.clip((330.0 - hg) / 60.0, 0, 1)
            Ew = Eg + 90.0 * (_vnoise(Eg, Ng, 700.0, 61) - 0.5) * 2
            Nw = Ng + 90.0 * (_vnoise(Eg, Ng, 700.0, 62) - 0.5) * 2
            ps = 160.0 + 220.0 * _vnoise(Eg, Ng, 5000.0, 63)
            cx, cy = np.floor(Ew / ps).astype(np.int64), np.floor(Nw / (ps / 1.3)).astype(np.int64)
            h1, h2, h3 = hsh(cx, cy, 1), hsh(cx, cy, 2), hsh(cx, cy, 3)
            pal_ = np.array([[0.036, 0.095, 0.014], [0.034, 0.086, 0.011], [0.200, 0.150, 0.060], [0.085, 0.105, 0.030]])   # high parcel contrast so the mosaic reads through the haze
            pc = pal_[np.digitize(h1, [0.38, 0.58, 0.80])] * (0.7 + 0.6 * h2[..., None])
            fx, fy = Ew / ps - cx, Nw / (ps / 1.3) - cy
            edge = np.minimum(np.minimum(fx, 1 - fx) * ps, np.minimum(fy, 1 - fy) * ps / 1.3)
            dash = (edge < 10.0) & (h3 < 0.45) & (hsh(np.floor(Ew / 40.0).astype(np.int64), np.floor(Nw / 40.0).astype(np.int64), 4) < 0.8)
            pc = pc * (1 - 0.55 * dash[..., None])                                                      # poplar / hedge rows
            tx_, ty_ = np.floor(Eg / 3000.0).astype(np.int64), np.floor(Ng / 3000.0).astype(np.int64)
            tp = hsh(tx_, ty_, 5) < 0.45
            tcx, tcy = (tx_ + 0.2 + 0.6 * hsh(tx_, ty_, 6)) * 3000.0, (ty_ + 0.2 + 0.6 * hsh(tx_, ty_, 7)) * 3000.0
            trad = 120.0 + 200.0 * hsh(tx_, ty_, 8)
            tw = np.clip(1 - np.hypot(Eg - tcx, Ng - tcy) / trad, 0, 1) ** 0.5 * 0.85 * tp
            town = np.array([0.20, 0.145, 0.115])
            pc = pc * (1 - tw[..., None]) + town * tw[..., None]
            col_f = col_f * (1 - flatw[..., None]) + pc * flatw[..., None]
            # real land cover: Sentinel-2 (40 m) classes, graded like the near drape: woods dark, stubble warm straw, urban grey-terracotta, water dark
            rgb_f, ok_f = _s2f_sample(center, Eg, Ng)
            wd_f, fl_f, cl_f = _s2_class(rgb_f)
            lum_f = 0.3 * rgb_f[..., 0] + 0.59 * rgb_f[..., 1] + 0.11 * rgb_f[..., 2]
            urb = np.clip((lum_f - 0.25) / 0.08, 0, 1) * np.clip(1 - (np.abs(rgb_f[..., 0] - rgb_f[..., 1]) + np.abs(rgb_f[..., 1] - rgb_f[..., 2])) / 0.10, 0, 1) * (1 - wd_f)
            wat = np.clip((rgb_f[..., 2] - rgb_f[..., 0] - 0.01) / 0.03, 0, 1) * np.clip((0.20 - lum_f) / 0.06, 0, 1)
            ln = np.clip(rgb_f, 0, 1) ** 2.2
            ln = 0.55 * ln / (1.0 + 4.0 * ln)
            Yf = (0.3 * ln[..., 0] + 0.59 * ln[..., 1] + 0.11 * ln[..., 2])[..., None]
            ln = ln * (1 - 0.35 * fl_f[..., None]) + 0.35 * fl_f[..., None] * Yf * np.array([1.15, 1.0, 0.6])
            ln = np.minimum(ln, 0.115) * (1 - 0.4 * wd_f[..., None])
            ln = ln * (1 - urb[..., None] * 0.8) + np.array([0.19, 0.145, 0.12]) * urb[..., None] * 0.8
            ln = ln * (1 - wat[..., None]) + np.array([0.030, 0.042, 0.046]) * wat[..., None]
            wS_ = (ok_f * (1 - cl_f) * 0.85)[..., None]
            col_f = col_f * (1 - wS_) + ln * wS_
            # large irregular dark woodland patches (oak copses, hazelnut groves) on the 6-45 km plain: dark patches survive the haze where colour changes do not
            pn = 0.55 * _vnoise(Eg, Ng, 3500.0, 71) + 0.30 * _vnoise(Eg, Ng, 1300.0, 72) + 0.15 * _vnoise(Eg, Ng, 450.0, 73)
            pw = np.clip((pn - 0.57) / 0.06, 0, 1) * np.clip((Dg - 5500.0) / 2500.0, 0, 1) * (1 - np.clip((Dg - 45000.0) / 10000.0, 0, 1))
            col_f = col_f * (1 - 0.9 * pw[..., None]) + np.array([0.016, 0.034, 0.011]) * 0.9 * pw[..., None]
            col_f, _rw = river_overlay(col_f, Eg, Ng, Dg)
            mf[r0:r0 + 128, :, :3] = col_f; mf[r0:r0 + 128, :, 3] = 1
        mf = _radial_blur(mf, fu_)
        im_ = bpy.data.images.new("tmp", FW, FH, alpha=True, float_buffer=True)
        im_.colorspace_settings.name = "Non-Color"; im_.pixels.foreach_set(mf.ravel()); im_.filepath_raw = f_far; im_.file_format = "OPEN_EXR"; im_.save(); bpy.data.images.remove(im_)
        print("hills: far map written", f_far)
    assert os.path.exists(f_far)

    # ---- mesh (foreach_set, no python lists)
    me = bpy.data.meshes.new("Hills")
    idx = np.arange(ny * nx).reshape(ny, nx)
    quad = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    me.vertices.add(ny * nx)
    me.vertices.foreach_set("co", np.stack([X, V, Z], -1).astype(np.float32).ravel())
    me.loops.add(len(quad) * 4)
    me.polygons.add(len(quad))
    me.loops.foreach_set("vertex_index", quad.ravel().astype(np.int32))
    me.polygons.foreach_set("loop_start", (np.arange(len(quad)) * 4).astype(np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(quad), 4, np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(quad), bool))
    me.update(calc_edges=True)
    # analytic vertex normals from the (micro-free) height gradient: the long thin polar triangles otherwise streak along the rows
    hs_n = np.clip(0.004 * RR, 2.0, 150.0)
    gxn = (terrain_height(X + hs_n, V, micro=False) - terrain_height(X - hs_n, V, micro=False)) / (2 * hs_n)
    gyn = (terrain_height(X, V + hs_n, micro=False) - terrain_height(X, V - hs_n, micro=False)) / (2 * hs_n)
    nn_all = np.stack([-gxn, -gyn, np.ones_like(gxn)], -1)
    nn_all /= np.linalg.norm(nn_all, axis=-1, keepdims=True)
    me.normals_split_custom_set_from_vertices(nn_all.reshape(-1, 3).astype(np.float32).tolist())
    del nn_all, gxn, gyn
    attr = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", np.concatenate([col.reshape(-1, 3), np.ones((ny * nx, 1))], -1).astype(np.float32).ravel())
    ca = me.color_attributes.new("Cover", "FLOAT_COLOR", "POINT")        # R = wood weight, G = bare rock/alpine, B = snow
    ca.data.foreach_set("color", np.concatenate([np.stack([wood, vine_ok, field_w], -1).reshape(-1, 3), np.ones((ny * nx, 1))], -1).astype(np.float32).ravel())
    d_up = 15.0
    gE = (raw_h(E + d_up, N) - raw_h(E - d_up, N)) / (2 * d_up)
    gN = (raw_h(E, N + d_up) - raw_h(E, N - d_up)) / (2 * d_up)
    dn = np.hypot(gE, gN) + 1e-6
    dE, dN = -gE / dn, -gN / dn                                          # downslope unit vector (ENU); vine rows run along the contours
    lx, ly = -(dE * e_out[0] + dN * e_out[1]), dE * e_r[0] + dN * e_r[1]  # -> room-local x, y
    da = me.color_attributes.new("Dir", "FLOAT_COLOR", "POINT")
    da.data.foreach_set("color", np.concatenate([np.stack([0.5 + 0.5 * lx, 0.5 + 0.5 * ly, np.zeros_like(lx)], -1).reshape(-1, 3), np.ones((ny * nx, 1))], -1).astype(np.float32).ravel())
    o = B.new_obj("Hills", me, room)
    o["polar"] = [ny, nx, x0]   # grid layout for memcut.thin_polar (render-memory pass in build.py)
    m = bpy.data.materials.new("Hills")
    m.use_nodes = True
    bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = 1.0
    bs.inputs["Specular IOR Level"].default_value = 0.0
    assert bs.inputs["Roughness"].default_value >= 0.9 and bs.inputs["Specular IOR Level"].default_value < 0.05   # terrain is diffuse: no wet sheen
    at = m.node_tree.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "Col"
    nt = m.node_tree
    N_ = nt.nodes.new
    tc, cam = N_("ShaderNodeTexCoord"), N_("ShaderNodeCameraData")
    # world-XY cover maps (colour, wood/vine/field weights), sampled by room-local object coordinates, blended into the vertex data beyond ~9 km
    osep = N_("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], osep.inputs["Vector"])
    uvx = N_("ShaderNodeMath"); uvx.operation = "MULTIPLY_ADD"; uvx.inputs[1].default_value, uvx.inputs[2].default_value = 1.0 / (MV1 - MV0), -MV0 / (MV1 - MV0)
    nt.links.new(osep.outputs["Y"], uvx.inputs[0])
    uvy = N_("ShaderNodeMath"); uvy.operation = "MULTIPLY_ADD"; uvy.inputs[1].default_value, uvy.inputs[2].default_value = -1.0 / (MU1 - MU0), -(wall + MU0) / (MU1 - MU0)
    nt.links.new(osep.outputs["X"], uvy.inputs[0])
    uvc = N_("ShaderNodeCombineXYZ"); nt.links.new(uvx.outputs[0], uvc.inputs["X"]); nt.links.new(uvy.outputs[0], uvc.inputs["Y"])

    def map_img(fn_):
        t_ = N_("ShaderNodeTexImage"); t_.image = bpy.data.images.load(fn_, check_existing=True); t_.image.colorspace_settings.name = "Non-Color"
        t_.image.alpha_mode = "CHANNEL_PACKED"
        t_.interpolation, t_.extension = "Linear", "EXTEND"
        nt.links.new(uvc.outputs["Vector"], t_.inputs["Vector"])
        return t_
    img_col, img_cov = map_img(f_col), map_img(f_cov)
    mfar = N_("ShaderNodeMapRange"); mfar.inputs["From Min"].default_value, mfar.inputs["From Max"].default_value = 9000.0, 12000.0
    mfar.inputs["To Min"].default_value, mfar.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], mfar.inputs["Value"])
    ouvx = N_("ShaderNodeMath"); ouvx.operation = "MULTIPLY_ADD"; ouvx.inputs[1].default_value, ouvx.inputs[2].default_value = 1.0 / (OV1 - OV0), -OV0 / (OV1 - OV0)
    nt.links.new(osep.outputs["Y"], ouvx.inputs[0])
    ouvy = N_("ShaderNodeMath"); ouvy.operation = "MULTIPLY_ADD"; ouvy.inputs[1].default_value, ouvy.inputs[2].default_value = -1.0 / (OU1 - OU0), -(wall + OU0) / (OU1 - OU0)
    nt.links.new(osep.outputs["X"], ouvy.inputs[0])
    ouvc = N_("ShaderNodeCombineXYZ"); nt.links.new(ouvx.outputs[0], ouvc.inputs["X"]); nt.links.new(ouvy.outputs[0], ouvc.inputs["Y"])
    t_o = N_("ShaderNodeTexImage"); t_o.image = bpy.data.images.load(f_ortho, check_existing=True); t_o.image.colorspace_settings.name = "sRGB"
    t_o.image.alpha_mode = "CHANNEL_PACKED"; t_o.interpolation, t_o.extension = "Linear", "CLIP"
    nt.links.new(ouvc.outputs["Vector"], t_o.inputs["Vector"])
    oin = N_("ShaderNodeMapRange"); oin.inputs["From Min"].default_value, oin.inputs["From Max"].default_value = 250.0, 450.0
    oin.inputs["To Min"].default_value, oin.inputs["To Max"].default_value = 0.0, 1.0
    nt.links.new(cam.outputs["View Distance"], oin.inputs["Value"])
    oout = N_("ShaderNodeMapRange"); oout.inputs["From Min"].default_value, oout.inputs["From Max"].default_value = 5200.0, 6000.0
    oout.inputs["To Min"].default_value, oout.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], oout.inputs["Value"])
    ofac = N_("ShaderNodeMath"); ofac.operation = "MULTIPLY"; ofac.inputs[1].default_value = 0.0
    oa = N_("ShaderNodeMath"); oa.operation = "MULTIPLY"; nt.links.new(t_o.outputs["Alpha"], oa.inputs[0]); nt.links.new(oin.outputs["Result"], oa.inputs[1])
    ob = N_("ShaderNodeMath"); ob.operation = "MULTIPLY"; nt.links.new(oa.outputs[0], ob.inputs[0]); nt.links.new(oout.outputs["Result"], ob.inputs[1])
    oc = N_("ShaderNodeMath"); oc.operation = "MULTIPLY"; oc.inputs[1].default_value = 0.5
    nt.links.new(ob.outputs[0], oc.inputs[0])
    colmix, covmix = N_("ShaderNodeMix"), N_("ShaderNodeMix")
    for mx_, im_, an_ in ((colmix, img_col, "Col"), (covmix, img_cov, "Cover")):
        mx_.data_type = "RGBA"
        an = N_("ShaderNodeAttribute"); an.attribute_name = an_
        nt.links.new(mfar.outputs["Result"], mx_.inputs["Factor"]); nt.links.new(an.outputs["Color"], mx_.inputs["A"]); nt.links.new(im_.outputs["Color"], mx_.inputs["B"])
    n1, n2 = N_("ShaderNodeTexNoise"), N_("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value, n1.inputs["Detail"].default_value = 1.3, 8.0
    n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value = 0.12, 4.0
    for n_ in (n1, n2):
        nt.links.new(tc.outputs["Object"], n_.inputs["Vector"])
    mr = N_("ShaderNodeMapRange")                                        # detail fades out with distance (no moire)
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 60.0, 700.0
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], mr.inputs["Value"])
    lum = N_("ShaderNodeMix"); lum.data_type = "FLOAT"
    nt.links.new(n1.outputs["Fac"], lum.inputs["A"]); nt.links.new(n2.outputs["Fac"], lum.inputs["B"]); lum.inputs["Factor"].default_value = 0.4
    gain = N_("ShaderNodeMath"); gain.operation = "MULTIPLY_ADD"; gain.inputs[1].default_value, gain.inputs[2].default_value = 1.1, 0.45
    nt.links.new(lum.outputs["Result"], gain.inputs[0])
    mx = N_("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"
    nt.links.new(mr.outputs["Result"], mx.inputs["Factor"]); fuvx = N_("ShaderNodeMath"); fuvx.operation = "MULTIPLY_ADD"; fuvx.inputs[1].default_value, fuvx.inputs[2].default_value = 1.0 / (FV1 - FV0), -FV0 / (FV1 - FV0)
    nt.links.new(osep.outputs["Y"], fuvx.inputs[0])
    fuvy = N_("ShaderNodeMath"); fuvy.operation = "MULTIPLY_ADD"; fuvy.inputs[1].default_value, fuvy.inputs[2].default_value = -1.0 / (FU1 - FU0), -(wall + FU0) / (FU1 - FU0)
    nt.links.new(osep.outputs["X"], fuvy.inputs[0])
    fuvc = N_("ShaderNodeCombineXYZ"); nt.links.new(fuvx.outputs[0], fuvc.inputs["X"]); nt.links.new(fuvy.outputs[0], fuvc.inputs["Y"])
    t_f = N_("ShaderNodeTexImage"); t_f.image = bpy.data.images.load(f_far, check_existing=True); t_f.image.colorspace_settings.name = "Non-Color"
    t_f.image.alpha_mode = "CHANNEL_PACKED"; t_f.interpolation, t_f.extension = "Linear", "EXTEND"
    nt.links.new(fuvc.outputs["Vector"], t_f.inputs["Vector"])
    farw = N_("ShaderNodeMapRange"); farw.inputs["From Min"].default_value, farw.inputs["From Max"].default_value = 5000.0, 8000.0
    farw.inputs["To Min"].default_value, farw.inputs["To Max"].default_value = 0.0, 1.0
    nt.links.new(cam.outputs["View Distance"], farw.inputs["Value"])
    farmix = N_("ShaderNodeMix"); farmix.data_type = "RGBA"
    nt.links.new(farw.outputs["Result"], farmix.inputs["Factor"]); nt.links.new(colmix.outputs["Result"], farmix.inputs["A"]); nt.links.new(t_f.outputs["Color"], farmix.inputs["B"])
    omix = N_("ShaderNodeMix"); omix.data_type = "RGBA"
    nt.links.new(oc.outputs[0], omix.inputs["Factor"]); nt.links.new(farmix.outputs["Result"], omix.inputs["A"]); nt.links.new(t_o.outputs["Color"], omix.inputs["B"])
    nt.links.new(omix.outputs["Result"], mx.inputs["A"]); nt.links.new(gain.outputs["Value"], mx.inputs["B"])
    # real ground photo scans (Poly Haven, CC0), box-projected on object coords; luminance normalised so the vertex albedo keeps the colour
    ca_n = N_("ShaderNodeAttribute"); ca_n.attribute_name = "Cover"

    def scan(key, size):
        mp = B.fetch.fetch_texture(GROUND_TEX[key], "final" if FIN else "draft", cap="8k")
        out = {}
        for k_, cs in (("Diffuse", "sRGB"), ("nor_gl", "Non-Color")):
            mpn = N_("ShaderNodeMapping"); mpn.inputs["Scale"].default_value = (1 / size,) * 3
            nt.links.new(tc.outputs["Object"], mpn.inputs["Vector"])
            im = N_("ShaderNodeTexImage"); im.image = bpy.data.images.load(mp[k_], check_existing=True); im.image.colorspace_settings.name = cs
            im.projection, im.projection_blend = "BOX", 0.25
            nt.links.new(mpn.outputs["Vector"], im.inputs["Vector"])
            out[k_] = im
        return out
    g_ = scan("grass", 3.0)
    w_ = scan("wood", 3.0)
    tmix = N_("ShaderNodeMix"); tmix.data_type = "RGBA"
    sep = N_("ShaderNodeSeparateColor")
    nt.links.new(covmix.outputs["Result"], sep.inputs["Color"]); nt.links.new(sep.outputs["Red"], tmix.inputs["Factor"])
    nt.links.new(g_["Diffuse"].outputs["Color"], tmix.inputs["A"]); nt.links.new(w_["Diffuse"].outputs["Color"], tmix.inputs["B"])
    tcol = N_("ShaderNodeMix"); tcol.data_type = "RGBA"; tcol.blend_type = "MULTIPLY"
    tcol.inputs["Factor"].default_value = 1.0
    nt.links.new(mx.outputs["Result"], tcol.inputs["A"]); gs = N_("ShaderNodeVectorMath"); gs.operation = "SCALE"; gs.inputs["Scale"].default_value = 2.6   # scans average ~0.3: restore the vertex albedo
    nt.links.new(tmix.outputs["Result"], gs.inputs[0]); nt.links.new(gs.outputs["Vector"], tcol.inputs["B"])
    tfade = N_("ShaderNodeMapRange"); tfade.inputs["From Min"].default_value, tfade.inputs["From Max"].default_value = 30.0, 350.0
    tfade.inputs["To Min"].default_value, tfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], tfade.inputs["Value"])
    tcol2 = N_("ShaderNodeMix"); tcol2.data_type = "RGBA"                  # texture only near the camera, plain vertex colour beyond
    nt.links.new(tfade.outputs["Result"], tcol2.inputs["Factor"]); nt.links.new(mx.outputs["Result"], tcol2.inputs["A"]); nt.links.new(tcol.outputs["Result"], tcol2.inputs["B"])
    # vineyard rows (2.4 m pitch, along the contours) and tree-canopy cells; both fade out with distance (no moire), imagery carries the rest
    dir_n = N_("ShaderNodeAttribute"); dir_n.attribute_name = "Dir"
    dsep = N_("ShaderNodeSeparateXYZ"); dsep2 = N_("ShaderNodeSeparateXYZ")
    dvec = N_("ShaderNodeVectorMath"); dvec.operation = "SUBTRACT"; dvec.inputs[1].default_value = (0.5, 0.5, 0.0)
    nt.links.new(dir_n.outputs["Color"], dvec.inputs[0]); nt.links.new(dvec.outputs["Vector"], dsep.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], dsep2.inputs["Vector"])
    dot = N_("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    pxy = N_("ShaderNodeCombineXYZ"); nt.links.new(dsep2.outputs["X"], pxy.inputs["X"]); nt.links.new(dsep2.outputs["Y"], pxy.inputs["Y"])
    nt.links.new(pxy.outputs["Vector"], dot.inputs[0]); nt.links.new(dvec.outputs["Vector"], dot.inputs[1])
    ph = N_("ShaderNodeMath"); ph.operation = "MULTIPLY"; ph.inputs[1].default_value = 2 * math.pi / 2.4 * 2.0        # unit vector is 0.5-scaled
    nt.links.new(dot.outputs["Value"], ph.inputs[0])
    sn = N_("ShaderNodeMath"); sn.operation = "SINE"; nt.links.new(ph.outputs[0], sn.inputs[0])
    row = N_("ShaderNodeMath"); row.operation = "MULTIPLY_ADD"; row.inputs[1].default_value, row.inputs[2].default_value = 0.5, 0.5
    nt.links.new(sn.outputs[0], row.inputs[0])                                     # 1 on the vine, 0 in the alley
    vfade = N_("ShaderNodeMapRange"); vfade.inputs["From Min"].default_value, vfade.inputs["From Max"].default_value = 150.0, 900.0
    vfade.inputs["To Min"].default_value, vfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], vfade.inputs["Value"])
    vamt = N_("ShaderNodeMath"); vamt.operation = "MULTIPLY"
    gsep = N_("ShaderNodeSeparateColor"); nt.links.new(covmix.outputs["Result"], gsep.inputs["Color"])
    nt.links.new(gsep.outputs["Green"], vamt.inputs[0]); nt.links.new(vfade.outputs["Result"], vamt.inputs[1])
    alley = N_("ShaderNodeMath"); alley.operation = "SUBTRACT"; alley.inputs[0].default_value = 1.0
    nt.links.new(row.outputs[0], alley.inputs[1])
    phB = N_("ShaderNodeMath"); phB.operation = "MULTIPLY"; phB.inputs[1].default_value = 2 * math.pi / 14.4 * 2.0     # every sixth row: a 14.4 m contour band, readable out to km
    nt.links.new(dot.outputs["Value"], phB.inputs[0])
    snB = N_("ShaderNodeMath"); snB.operation = "SINE"; nt.links.new(phB.outputs[0], snB.inputs[0])
    bfade = N_("ShaderNodeMapRange"); bfade.inputs["From Min"].default_value, bfade.inputs["From Max"].default_value = 300.0, 3500.0
    bfade.inputs["To Min"].default_value, bfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], bfade.inputs["Value"])
    bam = N_("ShaderNodeMath"); bam.operation = "MULTIPLY"; nt.links.new(gsep.outputs["Green"], bam.inputs[0]); nt.links.new(bfade.outputs["Result"], bam.inputs[1])
    bm = N_("ShaderNodeMath"); bm.operation = "MULTIPLY"; bm.inputs[1].default_value = 0.16
    nt.links.new(snB.outputs[0], bm.inputs[0])
    bm2 = N_("ShaderNodeMath"); bm2.operation = "MULTIPLY"; nt.links.new(bm.outputs[0], bm2.inputs[0]); nt.links.new(bam.outputs[0], bm2.inputs[1])
    vm = N_("ShaderNodeMath"); vm.operation = "MULTIPLY"; vm.inputs[1].default_value = 0.3
    nt.links.new(alley.outputs[0], vm.inputs[0])
    vm2 = N_("ShaderNodeMath"); vm2.operation = "MULTIPLY"; nt.links.new(vm.outputs[0], vm2.inputs[0]); nt.links.new(vamt.outputs[0], vm2.inputs[1])
    vgain = N_("ShaderNodeMath"); vgain.operation = "SUBTRACT"; vgain.inputs[0].default_value = 1.0
    vsum = N_("ShaderNodeMath"); vsum.operation = "ADD"; nt.links.new(vm2.outputs[0], vsum.inputs[0]); nt.links.new(bm2.outputs[0], vsum.inputs[1])
    nt.links.new(vsum.outputs[0], vgain.inputs[1])                                  # 1 - 0.55*alley*vineyard: darker alleys... vines greener below
    vor = N_("ShaderNodeTexVoronoi"); vor.feature = "F1"; vor.inputs["Scale"].default_value = 0.16
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    cfade = N_("ShaderNodeMapRange"); cfade.inputs["From Min"].default_value, cfade.inputs["From Max"].default_value = 80.0, 450.0
    cfade.inputs["To Min"].default_value, cfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], cfade.inputs["Value"])
    camt = N_("ShaderNodeMath"); camt.operation = "MULTIPLY"
    nt.links.new(gsep.outputs["Red"], camt.inputs[0]); nt.links.new(cfade.outputs["Result"], camt.inputs[1])
    vor2 = N_("ShaderNodeTexVoronoi"); vor2.feature = "F1"; vor2.inputs["Scale"].default_value = 0.045      # 20 m clumps for the mid-field woods
    nt.links.new(tc.outputs["Object"], vor2.inputs["Vector"])
    mfade = N_("ShaderNodeMapRange"); mfade.inputs["From Min"].default_value, mfade.inputs["From Max"].default_value = 150.0, 1200.0
    mfade.inputs["To Min"].default_value, mfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], mfade.inputs["Value"])
    cdark = N_("ShaderNodeMath"); cdark.operation = "MULTIPLY_ADD"; cdark.inputs[1].default_value, cdark.inputs[2].default_value = 0.0, 0.0
    cv = N_("ShaderNodeMath"); cv.operation = "MULTIPLY_ADD"; cv.inputs[1].default_value, cv.inputs[2].default_value = -0.9, 1.35     # crown centre light, gaps dark
    nt.links.new(vor.outputs["Distance"], cv.inputs[0])
    cmix = N_("ShaderNodeMix"); cmix.data_type = "FLOAT"; cmix.inputs["A"].default_value = 1.0
    nt.links.new(camt.outputs[0], cmix.inputs["Factor"]); nt.links.new(cv.outputs[0], cmix.inputs["B"])
    allm = N_("ShaderNodeMath"); allm.operation = "MULTIPLY"
    nt.links.new(vgain.outputs[0], allm.inputs[0]); nt.links.new(cmix.outputs["Result"], allm.inputs[1])
    cv2 = N_("ShaderNodeMath"); cv2.operation = "MULTIPLY_ADD"; cv2.inputs[1].default_value, cv2.inputs[2].default_value = -0.45, 1.12
    nt.links.new(vor2.outputs["Distance"], cv2.inputs[0])
    cw2 = N_("ShaderNodeMath"); cw2.operation = "MULTIPLY"; nt.links.new(gsep.outputs["Red"], cw2.inputs[0]); nt.links.new(mfade.outputs["Result"], cw2.inputs[1])
    cmix2 = N_("ShaderNodeMix"); cmix2.data_type = "FLOAT"; cmix2.inputs["A"].default_value = 1.0
    nt.links.new(cw2.outputs[0], cmix2.inputs["Factor"]); nt.links.new(cv2.outputs[0], cmix2.inputs["B"])
    allm_b = N_("ShaderNodeMath"); allm_b.operation = "MULTIPLY"
    nt.links.new(allm.outputs[0], allm_b.inputs[0]); nt.links.new(cmix2.outputs["Result"], allm_b.inputs[1])
    # world-space detail over the drape: +-15% value patches (1-5 m, 10-50 m), stubble lines + harvest tracks on fields, hedgerows on parcel edges
    def noise(scale, detail=2.0):
        n_ = N_("ShaderNodeTexNoise"); n_.inputs["Scale"].default_value, n_.inputs["Detail"].default_value = scale, detail
        nt.links.new(tc.outputs["Object"], n_.inputs["Vector"])
        return n_.outputs["Fac"]

    def mth(op, a_, b_=None, c_=None):
        m_ = N_("ShaderNodeMath"); m_.operation = op
        for i_, v_ in enumerate((a_, b_, c_)):
            if v_ is None:
                continue
            if isinstance(v_, float):
                m_.inputs[i_].default_value = v_
            else:
                nt.links.new(v_, m_.inputs[i_])
        return m_.outputs[0]
    pat = mth("ADD", mth("MULTIPLY", noise(0.35), 0.5), mth("MULTIPLY", noise(0.04), 0.5))   # 0..1
    pfade = N_("ShaderNodeMapRange"); pfade.inputs["From Min"].default_value, pfade.inputs["From Max"].default_value = 80.0, 800.0
    pfade.inputs["To Min"].default_value, pfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], pfade.inputs["Value"])
    patch = mth("MULTIPLY_ADD", mth("SUBTRACT", pat, 0.5), mth("MULTIPLY", pfade.outputs["Result"], 0.6), 1.0)   # 1 +- 0.15 near
    ang = 0.45
    sdir = N_("ShaderNodeCombineXYZ"); sdir.inputs["X"].default_value, sdir.inputs["Y"].default_value = math_.cos(ang), math_.sin(ang)
    sdot = N_("ShaderNodeVectorMath"); sdot.operation = "DOT_PRODUCT"
    nt.links.new(pxy.outputs["Vector"], sdot.inputs[0]); nt.links.new(sdir.outputs["Vector"], sdot.inputs[1])
    stub = mth("MULTIPLY_ADD", mth("SINE", mth("MULTIPLY", sdot.outputs["Value"], 2 * math.pi / 0.42)), 0.5, 0.5)
    track = mth("POWER", mth("ABSOLUTE", mth("COSINE", mth("MULTIPLY", sdot.outputs["Value"], math.pi / 5.5))), 60.0)   # narrow dark lines every 5.5 m
    sfade = N_("ShaderNodeMapRange"); sfade.inputs["From Min"].default_value, sfade.inputs["From Max"].default_value = 25.0, 260.0
    sfade.inputs["To Min"].default_value, sfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], sfade.inputs["Value"])
    fld = mth("MULTIPLY", gsep.outputs["Blue"], sfade.outputs["Result"])
    fmod = mth("SUBTRACT", 1.0, mth("MULTIPLY", fld, mth("ADD", mth("MULTIPLY", mth("SUBTRACT", 1.0, stub), 0.14), mth("MULTIPLY", track, 0.22))))
    # hedgerows on parcel boundaries: Voronoi cell edges (~110 m parcels), warped, broken into 20-80 m runs with gaps
    wv = N_("ShaderNodeTexNoise"); wv.inputs["Scale"].default_value, wv.inputs["Detail"].default_value = 0.012, 1.0
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    wsc = N_("ShaderNodeVectorMath"); wsc.operation = "SCALE"; wsc.inputs["Scale"].default_value = 60.0
    nt.links.new(wv.outputs["Color"], wsc.inputs[0])
    wadd = N_("ShaderNodeVectorMath"); wadd.operation = "ADD"
    nt.links.new(tc.outputs["Object"], wadd.inputs[0]); nt.links.new(wsc.outputs["Vector"], wadd.inputs[1])
    vr_ = N_("ShaderNodeTexVoronoi"); vr_.feature = "DISTANCE_TO_EDGE"; vr_.inputs["Scale"].default_value = 0.009
    nt.links.new(wadd.outputs["Vector"], vr_.inputs["Vector"])
    gap = mth("MAXIMUM", mth("MINIMUM", mth("MULTIPLY", mth("SUBTRACT", noise(0.02, 1.0), 0.52), 12.0), 1.0), 0.0)   # runs with gaps
    line = mth("MAXIMUM", mth("SUBTRACT", 1.0, mth("MULTIPLY", vr_.outputs["Distance"], 1.0 / 0.03)), 0.0)            # ~3.5 m wide
    edge = mth("MULTIPLY", line, gap)
    hfade = N_("ShaderNodeMapRange"); hfade.inputs["From Min"].default_value, hfade.inputs["From Max"].default_value = 200.0, 6000.0
    hfade.inputs["To Min"].default_value, hfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], hfade.inputs["Value"])
    hedge = mth("SUBTRACT", 1.0, mth("MULTIPLY", mth("MULTIPLY", edge, hfade.outputs["Result"]), mth("SUBTRACT", 1.0, gsep.outputs["Red"])))   # not inside woods
    hedge = mth("MULTIPLY_ADD", hedge, 0.0, 1.0)                    # hedgerow lines removed (they read as drawn lines); amplitude 0
    detail = mth("MULTIPLY", mth("MULTIPLY", patch, fmod), hedge)
    # hazelnut orchards: regular grid (5.2 m) aligned with the contour, round dark crowns on lighter ground; fades out with distance
    perp = N_("ShaderNodeCombineXYZ"); ngx = mth("MULTIPLY", dsep.outputs["Y"], -1.0)
    nt.links.new(ngx, perp.inputs["X"]); nt.links.new(dsep.outputs["X"], perp.inputs["Y"])
    pdot = N_("ShaderNodeVectorMath"); pdot.operation = "DOT_PRODUCT"
    nt.links.new(pxy.outputs["Vector"], pdot.inputs[0]); nt.links.new(perp.outputs["Vector"], pdot.inputs[1])
    gx_ = mth("FRACT", mth("MULTIPLY", dot.outputs["Value"], 2.0 / 5.2))        # Dir is 0.5-scaled
    gy_ = mth("FRACT", mth("MULTIPLY", pdot.outputs["Value"], 2.0 / 5.2))
    rad = mth("SQRT", mth("ADD", mth("POWER", mth("SUBTRACT", gx_, 0.5), 2.0), mth("POWER", mth("SUBTRACT", gy_, 0.5), 2.0)))   # cell units, 0..0.7
    crown = mth("SUBTRACT", 1.0, mth("MINIMUM", mth("MAXIMUM", mth("MULTIPLY", mth("SUBTRACT", rad, 0.22), 1.0 / 0.12), 0.0), 1.0))   # 1 inside the crown
    hfd = N_("ShaderNodeMapRange"); hfd.inputs["From Min"].default_value, hfd.inputs["From Max"].default_value = 600.0, 2400.0
    hfd.inputs["To Min"].default_value, hfd.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], hfd.inputs["Value"])
    hzw = mth("MULTIPLY", img_cov.outputs["Alpha"], hfd.outputs["Result"])
    hzmod = mth("ADD", mth("MULTIPLY", hzw, mth("SUBTRACT", mth("MULTIPLY", crown, -0.65), -0.1)), 1.0)    # crowns 0.6x, ground 1.1x inside orchards
    allm_c = mth("MULTIPLY", allm_b.outputs[0], hzmod)
    # crest-edge rim: a narrow darker band just under each silhouette (grazing facing -> darker), distance-ramped so it only shapes the far ridges
    lw = N_("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
    rfade = N_("ShaderNodeMapRange"); rfade.inputs["From Min"].default_value, rfade.inputs["From Max"].default_value = 1500.0, 5000.0
    rfade.inputs["To Min"].default_value, rfade.inputs["To Max"].default_value = 0.0, 1.0
    nt.links.new(cam.outputs["View Distance"], rfade.inputs["Value"])
    rimv = mth("MULTIPLY", mth("MULTIPLY", lw.outputs["Facing"], 1.0), 1.0)
    rimm = mth("SUBTRACT", 1.0, mth("MULTIPLY", rfade.outputs["Result"], mth("MULTIPLY", mth("SUBTRACT", 1.0, mth("POWER", rimv, 0.5)), 0.55)))
    allm_c = mth("MULTIPLY", allm_c, rimm)
    allm2 = mth("MULTIPLY", allm_c, detail)
    # per-band albedo multiplier: bands (crest k-1, crest k] with soft edges, exactly like aerial RIDGE_BANDS; the Value nodes "BandAlb<k>" are the tuning knobs
    lo_b = (2000.0,) + tuple(r[0] for r in RIDGES[:-1])
    acc_ = None
    for k_, (a_, b_) in enumerate(zip(lo_b, tuple(r[0] for r in RIDGES))):
        def sm_(edge):
            mr_ = N_("ShaderNodeMapRange"); mr_.interpolation_type = "SMOOTHSTEP"; mr_.clamp = True
            mr_.inputs["From Min"].default_value, mr_.inputs["From Max"].default_value = edge - BAND_W, edge + BAND_W
            mr_.inputs["To Min"].default_value, mr_.inputs["To Max"].default_value = 0.0, 1.0
            nt.links.new(cam.outputs["View Distance"], mr_.inputs["Value"])
            return mr_.outputs["Result"]
        box_ = mth("SUBTRACT", sm_(a_), sm_(b_))
        gv_ = N_("ShaderNodeValue"); gv_.name = f"BandAlb{k_ + 1}"; gv_.outputs[0].default_value = BAND_ALB[k_]
        term_ = mth("MULTIPLY", box_, mth("SUBTRACT", gv_.outputs[0], 1.0))
        acc_ = term_ if acc_ is None else mth("ADD", acc_, term_)
    band_alb = mth("ADD", acc_, 1.0)
    allm2 = mth("MULTIPLY", allm2, band_alb)
    fin = N_("ShaderNodeMix"); fin.data_type = "RGBA"; fin.blend_type = "MULTIPLY"; fin.inputs["Factor"].default_value = 1.0
    nt.links.new(tcol2.outputs["Result"], fin.inputs["A"]); nt.links.new(allm2, fin.inputs["B"])
    # July grade: near grass is sun-dried yellow-olive (CIELAB hue 100-110, chroma <= 35), fading out beyond 1.5-4.5 km; the 8-40 km plain gets large
    # pale stubble fields and dark copses by shader noise (dark patches alone do not survive the haze; the pale stubble does)
    gcol = fin.outputs["Result"]
    sun_el_v = N_("ShaderNodeValue"); sun_el_v.outputs[0].default_value = float(el)
    dfade = N_("ShaderNodeMapRange"); dfade.inputs["From Min"].default_value, dfade.inputs["From Max"].default_value = 600.0, 1500.0
    dfade.inputs["To Min"].default_value, dfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], dfade.inputs["Value"])
    tn = N_("ShaderNodeMix"); tn.data_type = "RGBA"; tn.blend_type = "MULTIPLY"; tn.inputs[7].default_value = (1.65, 1.0, 0.5, 1.0)
    nt.links.new(dfade.outputs["Result"], tn.inputs[0]); nt.links.new(gcol, tn.inputs[6])
    hsn = N_("ShaderNodeHueSaturation"); hsn.inputs["Saturation"].default_value = 0.75
    nt.links.new(tn.outputs[2], hsn.inputs["Color"])
    dry = N_("ShaderNodeMix"); dry.data_type = "RGBA"
    nt.links.new(dfade.outputs["Result"], dry.inputs[0]); nt.links.new(gcol, dry.inputs[6]); nt.links.new(hsn.outputs["Color"], dry.inputs[7])
    gcol = dry.outputs[2]
    tcp = N_("ShaderNodeTexCoord")
    def _pn(scale, off):
        mp_ = N_("ShaderNodeMapping"); mp_.inputs["Scale"].default_value = (1.0 / scale, 1.0 / scale, 0.0); mp_.inputs["Location"].default_value = (off, off * 0.7, 0.0)
        nt.links.new(tcp.outputs["Object"], mp_.inputs["Vector"])
        nz_ = N_("ShaderNodeTexNoise"); nz_.inputs["Detail"].default_value = 3.0; nz_.inputs["Roughness"].default_value = 0.55
        nt.links.new(mp_.outputs["Vector"], nz_.inputs["Vector"]); return nz_.outputs["Fac"]
    def _rp(src, lo, hi):
        r_ = N_("ShaderNodeMapRange"); r_.inputs["From Min"].default_value, r_.inputs["From Max"].default_value = lo, hi; nt.links.new(src, r_.inputs["Value"]); return r_.outputs["Result"]
    def _mu(x_, y_):
        m_ = N_("ShaderNodeMath"); m_.operation = "MULTIPLY"; nt.links.new(x_, m_.inputs[0]); nt.links.new(y_, m_.inputs[1]); return m_.outputs[0]
    plain = _mu(_rp(cam.outputs["View Distance"], 5500.0, 8500.0), _rp(cam.outputs["View Distance"], 60000.0, 45000.0))
    plain = _mu(plain, _rp(sun_el_v.outputs[0], 15.0, 35.0))   # daylight only: at dusk (20:30) the patches are off, the ridge ladder's band values were tuned without them
    for fac_, col_ in ((_mu(_rp(_pn(2800.0, 13.0), 0.5, 0.56), plain), (0.014, 0.03, 0.01, 1.0)), (_mu(_rp(_pn(2200.0, 71.0), 0.58, 0.63), plain), (0.22, 0.18, 0.07, 1.0))):
        px_ = N_("ShaderNodeMix"); px_.data_type = "RGBA"; nt.links.new(fac_, px_.inputs[0]); nt.links.new(gcol, px_.inputs[6]); px_.inputs[7].default_value = col_; gcol = px_.outputs[2]
    nt.links.new(gcol, bs.inputs["Base Color"])
    nmix = N_("ShaderNodeMix"); nmix.data_type = "RGBA"
    nt.links.new(sep.outputs["Red"], nmix.inputs["Factor"]); nt.links.new(g_["nor_gl"].outputs["Color"], nmix.inputs["A"]); nt.links.new(w_["nor_gl"].outputs["Color"], nmix.inputs["B"])
    nm = N_("ShaderNodeNormalMap")
    nt.links.new(tfade.outputs["Result"], nm.inputs["Strength"])          # scan normals fade out with distance (they alias into sparkle)
    nt.links.new(nmix.outputs["Result"], nm.inputs["Color"])
    cb = N_("ShaderNodeBump"); cb.inputs["Strength"].default_value, cb.inputs["Distance"].default_value = 0.3, 0.5
    ch = N_("ShaderNodeMath"); ch.operation = "MULTIPLY"
    nt.links.new(vor.outputs["Distance"], ch.inputs[0]); nt.links.new(camt.outputs[0], ch.inputs[1])
    nt.links.new(ch.outputs[0], cb.inputs["Height"]); nt.links.new(nm.outputs["Normal"], cb.inputs["Normal"]); nt.links.new(cb.outputs["Normal"], bs.inputs["Normal"])
    if FIN:                                                              # true displacement on the dense mesh, from the scan-independent noise
        m.displacement_method = "BOTH"
        dn = N_("ShaderNodeDisplacement"); dn.inputs["Scale"].default_value, dn.inputs["Midlevel"].default_value = 3.0, 0.5
        nt.links.new(ch.outputs[0], dn.inputs["Height"]); nt.links.new(dn.outputs["Displacement"], nt.nodes["Material Output"].inputs["Displacement"])
    o.data.materials.append(m)
    if os.environ.get("HILLS_HAZE", "1") != "0":
      B.hazify(m, float(os.environ.get("HILLS_HAZE_L", 15000.0)), gain=float(os.environ.get("HILLS_HAZE_GAIN", 1.0)), cap=0.88)
    plate = os.environ.get("HILLS_PLATE")                                # camera-projection matte test: 2-8 km band as an emission plate (linear EXR) seen through Window coords
    if plate:
        out_ = nt.nodes["Material Output"]
        base_ = out_.inputs["Surface"].links[0].from_socket
        ti = N_("ShaderNodeTexImage"); ti.image = bpy.data.images.load(plate); ti.image.colorspace_settings.name = "Linear Rec.709"; ti.extension = "EXTEND"
        wc = N_("ShaderNodeTexCoord"); nt.links.new(wc.outputs["Window"], ti.inputs["Vector"])
        em_ = N_("ShaderNodeEmission"); nt.links.new(ti.outputs["Color"], em_.inputs["Color"])
        bd = N_("ShaderNodeMath"); bd.operation = "GREATER_THAN"; bd.inputs[1].default_value = 2000.0
        bd2 = N_("ShaderNodeMath"); bd2.operation = "LESS_THAN"; bd2.inputs[1].default_value = 8000.0
        nt.links.new(cam.outputs["View Distance"], bd.inputs[0]); nt.links.new(cam.outputs["View Distance"], bd2.inputs[0])
        band = N_("ShaderNodeMath"); band.operation = "MULTIPLY"; nt.links.new(bd.outputs[0], band.inputs[0]); nt.links.new(bd2.outputs[0], band.inputs[1])
        lp_ = N_("ShaderNodeLightPath"); cm = N_("ShaderNodeMath"); cm.operation = "MULTIPLY"
        nt.links.new(band.outputs[0], cm.inputs[0]); nt.links.new(lp_.outputs["Is Camera Ray"], cm.inputs[1])
        pm = N_("ShaderNodeMixShader"); nt.links.new(cm.outputs[0], pm.inputs[0]); nt.links.new(base_, pm.inputs[1]); nt.links.new(em_.outputs[0], pm.inputs[2])
        nt.links.new(pm.outputs[0], out_.inputs["Surface"])
    # ---- HillsNear: camera-projected grid for 0.3-5 km, uniform in screen space (rows by elevation angle, columns by azimuth), ~1 vertex
    # per 2.5 px at 2880 px / 50 deg, analytic normals from the DEM gradient. The camera never moves, so the silhouettes stay clean.
    cp = [float(t) for t in os.environ["CAM_POSE"].split(",")] if os.environ.get("CAM_POSE") else list(B.CAM_POSE_DEFAULT)
    ox, oy, oz = cp[0], cp[1], cp[2]
    step = 0.043
    ths = np.radians(np.arange(-35.0, 35.0 + 1e-9, step))
    phs = np.radians(np.arange(-22.0, 0.6 + 1e-9, step))
    assert (np.degrees(np.cos(phs[0]) * np.diff(ths).mean()) / np.degrees(np.diff(phs).mean())) < 4.0 and np.degrees(np.diff(phs).mean()) / (np.degrees(np.diff(ths).mean()) * np.cos(phs[-1])) < 4.0   # screen-space cell aspect
    rs = np.arange(100.0, 5001.0, 3.0)
    TG, RG = np.meshgrid(ths, rs, indexing="ij")                        # [col, r]
    XG, YG = ox - RG * np.cos(TG), oy + RG * np.sin(TG)
    ZG = terrain_height(XG, YG)
    ang = np.arctan2(ZG - oz, RG)                                       # elevation angle of the terrain along each column
    cm = np.maximum.accumulate(ang, axis=1)
    hit_r = np.full((len(phs), len(ths)), np.nan)
    for j in range(len(ths)):
        k = np.searchsorted(cm[j], phs)                                 # first r where the terrain rises to the ray's elevation
        ok_ = (k > 0) & (k < len(rs))
        kk = np.clip(k, 1, len(rs) - 1)
        a0, a1 = cm[j, kk - 1], cm[j, kk]
        t_ = np.where(a1 > a0, (phs - a0) / np.maximum(a1 - a0, 1e-12), 0.0)
        hit_r[:, j] = np.where(ok_, rs[kk - 1] + np.clip(t_, 0, 1) * (rs[kk] - rs[kk - 1]), np.nan)
    good = ~np.isnan(hit_r)
    PH, TH2 = np.meshgrid(phs, ths, indexing="ij")
    hx, hy = ox - np.where(good, hit_r, 1.0) * np.cos(TH2), oy + np.where(good, hit_r, 1.0) * np.sin(TH2)
    hz = terrain_height(hx, hy)
    # silhouettes: quads spanning a depth jump are dropped (the underlay shows through, always behind)
    r_ = np.where(good, hit_r, 1.0)
    jump = np.maximum.reduce([np.abs(np.log(r_[:-1, :-1] / r_[1:, :-1])), np.abs(np.log(r_[:-1, :-1] / r_[:-1, 1:])), np.abs(np.log(r_[1:, 1:] / r_[1:, :-1])), np.abs(np.log(r_[1:, 1:] / r_[:-1, 1:]))])
    keep = good[:-1, :-1] & good[1:, :-1] & good[:-1, 1:] & good[1:, 1:] & (jump < 0.3)
    nr, nc = hit_r.shape
    ii = np.arange(nr * nc).reshape(nr, nc)
    qd = np.stack([ii[:-1, :-1], ii[:-1, 1:], ii[1:, 1:], ii[1:, :-1]], -1)[keep]
    print(f"hills near grid: {len(qd)} quads", flush=True)
    assert len(qd) > 37000, len(qd)   # 0.9 x 41471 measured at NEAR_SLOPE 0.04
    # analytic normals from the (micro-free) DEM gradient, step growing with distance
    hs_ = np.clip(0.004 * r_, 3.0, 40.0)
    gx = (terrain_height(hx + hs_, hy, micro=False) - terrain_height(hx - hs_, hy, micro=False)) / (2 * hs_)
    gy = (terrain_height(hx, hy + hs_, micro=False) - terrain_height(hx, hy - hs_, micro=False)) / (2 * hs_)
    nrm = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    me2 = bpy.data.meshes.new("HillsNear")
    me2.vertices.add(nr * nc)
    me2.vertices.foreach_set("co", np.stack([hx, hy, hz], -1).astype(np.float32).ravel())
    me2.loops.add(len(qd) * 4); me2.polygons.add(len(qd))
    me2.loops.foreach_set("vertex_index", qd.ravel().astype(np.int32))
    me2.polygons.foreach_set("loop_start", (np.arange(len(qd)) * 4).astype(np.int32))
    me2.polygons.foreach_set("loop_total", np.full(len(qd), 4, np.int32))
    me2.polygons.foreach_set("use_smooth", np.ones(len(qd), bool))
    me2.update(calc_edges=True)
    me2.normals_split_custom_set_from_vertices(nrm.reshape(-1, 3).astype(np.float32).tolist())
    # per-vertex Dir (contour direction) for the vineyard rows; Col/Cover come from the world-XY maps (fallback attributes stay empty)
    Eq, Nq, _ = enu(hx, hy)
    dEq = (raw_h(Eq + 15, Nq) - raw_h(Eq - 15, Nq)) / 30.0
    dNq = (raw_h(Eq, Nq + 15) - raw_h(Eq, Nq - 15)) / 30.0
    nn_ = np.hypot(dEq, dNq) + 1e-6
    lx2, ly2 = (dEq / nn_) * e_out[0] + (dNq / nn_) * e_out[1], -((dEq / nn_) * e_r[0] + (dNq / nn_) * e_r[1])
    for nm_, arr_ in (("Dir", np.stack([0.5 + 0.5 * lx2, 0.5 + 0.5 * ly2, np.zeros_like(lx2)], -1)), ("Col", np.zeros((nr, nc, 3))), ("Cover", np.zeros((nr, nc, 3)))):
        a_ = me2.color_attributes.new(nm_, "FLOAT_COLOR", "POINT")
        a_.data.foreach_set("color", np.concatenate([arr_.reshape(-1, 3), np.ones((nr * nc, 1))], -1).astype(np.float32).ravel())
    o2 = B.new_obj("HillsNear", me2, room)
    o2.data.materials.append(m)
    # ---- verify the ridge ladder from the camera: crest silhouette of each ridge must be visible (above all nearer terrain by >= 0.05 deg) over >= 30% of the window columns
    rr_ = np.arange(150.0, 45000.0, 10.0)
    ths_ = np.arange(-25.0, 25.01, 1.0)
    vis = np.zeros((len(RIDGES), len(ths_)), bool)
    crest = np.zeros((len(RIDGES), len(ths_)))
    for j, th_d in enumerate(ths_):
        tt = math.radians(th_d)
        an = np.degrees(np.arctan2(terrain_height(ox - rr_ * math.cos(tt), oy + rr_ * math.sin(tt)) - oz, rr_))
        for k, (rk, ang_k, wk) in enumerate(RIDGES):
            win = (rr_ > rk - 1.5 * wk) & (rr_ < rk + 1.5 * wk)
            crest[k, j] = an[win].max()
            vis[k, j] = crest[k, j] > an[rr_ < rk - 1.5 * wk].max() + 0.05
    frac = vis.mean(1)
    print("ridge ladder: median crest angle", np.round(np.median(crest, 1), 2).tolist(), "visible fraction of columns", np.round(frac, 2).tolist())
    assert (frac >= 0.30).all(), frac
    assert (np.diff(np.median(crest, 1)) > 0.12).all(), np.median(crest, 1)
    # ---- window aperture ray-cast from the DEFAULT room camera: which terrain distances are seen through the window, and what occludes the 8-40 km band
    cx_, cy_, cz_, cyaw_, cpitch_, chfov_ = B.CAM_POSE_DEFAULT
    wx_ = -B.RX / 2 - 0.15
    Ay, Az = np.meshgrid(np.linspace(B.WIN_Y0 + 0.03, B.WIN_Y1 - 0.03, 41), np.linspace(B.SILL + 0.03, B.WIN_TOP - 0.03, 31))
    dvec = np.stack([wx_ - cx_ + 0 * Ay, Ay - cy_, Az - cz_], -1)
    dvec /= np.linalg.norm(dvec, axis=-1, keepdims=True)
    tt_ = np.concatenate([np.arange(2.0, 200.0, 2.0), 200.0 * 1.012 ** np.arange(1, 560)])        # up to ~150 km
    tt_ = tt_[tt_ < 90000.0]
    px_ = cx_ + dvec[..., 0:1] * tt_
    py_ = cy_ + dvec[..., 1:2] * tt_
    pz_ = cz_ + dvec[..., 2:3] * tt_
    below = pz_ < terrain_height(px_, py_)
    hit = below.any(-1)
    k_ = np.where(hit, below.argmax(-1), 0)
    rng_ = np.where(hit, np.hypot(tt_[k_] * dvec[..., 0], tt_[k_] * dvec[..., 1]), np.inf)
    bins = {"<1 km": (rng_ < 1000).mean(), "1-8 km": ((rng_ >= 1000) & (rng_ < 8000)).mean(), "8-40 km": ((rng_ >= 8000) & (rng_ < 40000)).mean(), ">40 km": ((rng_ >= 40000) & np.isfinite(rng_)).mean(), "sky": (~hit).mean()}
    print("window ray-cast (default camera):", {k: round(float(v), 3) for k, v in bins.items()})
    nearest_crest = np.degrees(np.arctan2(terrain_height(cx_ + 0 * tt_[:1], cy_ + 0 * tt_[:1])[0] - cz_, 1.0))
    print(f"  top row of aperture elevation {np.degrees(np.arcsin(dvec[-1, :, 2])).mean():.2f} deg, bottom {np.degrees(np.arcsin(dvec[0, :, 2])).mean():.2f} deg")
    assert bins["8-40 km"] >= 0.03, bins
    def skyline_deg(theta_deg, obs=None, rmax=50000.0):
        """Elevation angle (deg, from the observer) of the terrain skyline at bearings theta_deg from the window normal (ladder crests included), for r <= rmax (50 km).
        alps.py raises the base of its forced-perspective shell to this so the shell does not hide the ridge ladder."""
        ox_, oy_, oz_ = (cp[0], cp[1], cp[2]) if obs is None else (obs[0], obs[1], obs[2])
        th_ = np.radians(np.atleast_1d(np.asarray(theta_deg, float)))
        rg = np.arange(150.0, rmax, 40.0)
        out_ = np.empty(len(th_))
        for i0 in range(0, len(th_), 64):
            t_ = th_[i0:i0 + 64, None]
            zz = terrain_height(ox_ - rg[None] * np.cos(t_), oy_ + rg[None] * np.sin(t_))
            out_[i0:i0 + 64] = np.degrees(np.arctan2(zz - oz_, rg[None])).max(1)
        return out_
    me_.skyline_deg = skyline_deg
    print(f"HillsNear: {nr}x{nc} = {nr * nc / 1e6:.2f} M verts, {len(qd)} quads kept of {(nr - 1) * (nc - 1)}")
    return o
