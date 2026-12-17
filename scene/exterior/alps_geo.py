"""Alps geometry helpers (no bpy): Copernicus GLO-30 mosaic, polar sampling around the observer, true skyline.
Effective-earth model: radius R/(1-k) with refraction coefficient k = 0.13 (curvature + refraction as one sphere)."""
import glob, os
import numpy as np
from scipy.ndimage import map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "cache", "alps")
OBS = (44.6416, 7.9326)        # observer lat, lon
R_E, K_REF = 6371000.0, 0.13
R_EFF = R_E / (1 - K_REF)
TILES = ["N43_00_E006", "N43_00_E007", "N44_00_E006", "N44_00_E007", "N45_00_E006", "N45_00_E007"]
URL = "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{t}_00_DEM/Copernicus_DSM_COG_10_{t}_00_DEM.tif"
LON0, LAT1, PX = 6.0, 46.0, 1 / 3600.0     # mosaic: west edge, north edge, pixel size (deg); GLO-30 is 3600 px/deg here (pixel-is-area)


def fetch_dem():
    import requests
    os.makedirs(os.path.join(CACHE, "dem"), exist_ok=True)
    for t in TILES:
        f = os.path.join(CACHE, "dem", f"{t}.tif")
        if not os.path.exists(f):
            r = requests.get(URL.format(t=t), timeout=600); assert r.status_code == 200, (t, r.status_code)
            open(f, "wb").write(r.content)


def dem():
    """float32 mosaic lon 6..8 x lat 43..46 (rows north->south), cached as .npy"""
    out = os.path.join(CACHE, "dem_mosaic.npy")
    if not os.path.exists(out):
        import rasterio
        fetch_dem()
        m = np.zeros((3 * 3600, 2 * 3600), np.float32)
        for t in TILES:
            lat, lon = int(t[1:3]), int(t[8:11])
            with rasterio.open(os.path.join(CACHE, "dem", f"{t}.tif")) as r:
                a = r.read(1)[:3600, :3600]
            i0, j0 = int(round((46 - lat - 1) * 3600)), int(round((lon - 6) * 3600))
            m[i0:i0 + 3600, j0:j0 + 3600] = a
        np.save(out, m)
    return np.load(out, mmap_mode="r")


def sample(m, lat, lon):
    """bilinear height (m) at lat/lon arrays; pixel i,j centred on lat 46-i/3600, lon 6+j/3600"""
    fi = (LAT1 - lat) / PX   # GLO-30 pixel centres lie on whole degrees (bounds are shifted by half a pixel)
    fj = (lon - LON0) / PX
    assert fi.min() >= 0 and fj.min() >= 0 and fi.max() < m.shape[0] - 1 and fj.max() < m.shape[1] - 1, "outside DEM mosaic"
    return map_coordinates(np.asarray(m), [fi, fj], order=1, mode="nearest")


def destination(lat0, lon0, az_deg, d):
    """great-circle destination on the true sphere (d = ground arc length in m, azimuth clockwise from north)"""
    la, lo, a, dl = np.radians(lat0), np.radians(lon0), np.radians(az_deg), np.asarray(d) / R_E
    la2 = np.arcsin(np.sin(la) * np.cos(dl) + np.cos(la) * np.sin(dl) * np.cos(a))
    lo2 = lo + np.arctan2(np.sin(a) * np.sin(dl) * np.cos(la), np.cos(dl) - np.sin(la) * np.sin(la2))
    return np.degrees(la2), np.degrees(lo2)


def elev_angle(h, d, h0):
    """apparent elevation (rad) of a point at height h (m asl), ground distance d (m), seen from height h0, effective earth"""
    dl = np.asarray(d) / R_E * (1 - K_REF) * 1.0   # arc on the effective sphere: d_eff/R_EFF = d/R_E
    dl = np.asarray(d) / R_EFF
    return np.arctan2((R_EFF + h) * np.cos(dl) - (R_EFF + h0), (R_EFF + h) * np.sin(dl))


def bearing_dist(lat, lon):
    """azimuth (deg) and ground distance (m) from OBS (spherical)"""
    la0, la, dlo = np.radians(OBS[0]), np.radians(lat), np.radians(lon - OBS[1])
    az = np.degrees(np.arctan2(np.sin(dlo) * np.cos(la), np.cos(la0) * np.sin(la) - np.sin(la0) * np.cos(la) * np.cos(dlo)))
    c = np.arccos(np.clip(np.sin(la0) * np.sin(la) + np.cos(la0) * np.cos(la) * np.cos(dlo), -1, 1))
    return az % 360, c * R_E


def polar_grid(m, az0, az1, d0, d1, daz, dd, h0):
    """(az, d, lat, lon, h, elev) arrays on az x d polar grid. rows=az"""
    az = np.arange(az0, az1 + 1e-9, daz)
    d = np.arange(d0, d1 + 1e-9, dd)
    A, D = np.meshgrid(az, d, indexing="ij")
    lat, lon = destination(OBS[0], OBS[1], A, D)
    h = sample(m, lat, lon)
    return az, d, lat, lon, h, elev_angle(h, D, h0)


# Published summit heights: GLO-30 (30 m DSM) is 60-100 m low on needle summits. Raise each local DEM maximum within `r` of the
# listed position to the published height with a Gaussian (sigma 100 m) so skyline angles of the great peaks match reality.
SPOT_HEIGHTS = [("Monviso", 44.6672, 7.0917, 3841.0), ("Rocciamelone", 45.2040, 7.0770, 3538.0), ("Barre des Ecrins", 44.9225, 6.3590, 4102.0)]


def corrected_dem():
    m = np.array(dem())
    for nm, la, lo, H in SPOT_HEIGHTS:
        i, j, k = int(round((LAT1 - la) / PX)), int(round((lo - LON0) / PX)), 20
        w = m[i - k:i + k + 1, j - k:j + k + 1]
        q = np.unravel_index(w.argmax(), w.shape)
        assert 0 < H - w.max() < 150, (nm, w.max())   # the DEM summit exists and is lower than published by <150 m
        ii, jj = np.mgrid[-3 * k:3 * k + 1, -3 * k:3 * k + 1]
        ci, cj = i - k + q[0], j - k + q[1]
        g = np.exp(-((ii * PX * 111132 / 100) ** 2 + (jj * PX * 111132 * np.cos(np.radians(la)) / 100) ** 2) / 2)
        m[ci - 3 * k:ci + 3 * k + 1, cj - 3 * k:cj + 3 * k + 1] += ((H - w.max()) * g).astype(np.float32)
    return m


def skyline(m, h0, az, d0=1000.0, d1=150000.0, dd=50.0):
    """true skyline: for each azimuth (deg) the max apparent elevation (deg), and the distance/height of that point"""
    el = np.full(len(az), -90.0); dist = np.zeros(len(az)); hh = np.zeros(len(az))
    d = np.arange(d0, d1, dd)
    for a0 in range(0, len(az), 200):
        A, D = np.meshgrid(az[a0:a0 + 200], d, indexing="ij")
        lat, lon = destination(OBS[0], OBS[1], A, D)
        h = sample(m, lat, lon)
        e = np.degrees(elev_angle(h, D, h0))
        k = e.argmax(1); r = np.arange(len(k))
        el[a0:a0 + 200], dist[a0:a0 + 200], hh[a0:a0 + 200] = e[r, k], d[k], h[r, k]
    return el, dist, hh


H_EYE = 4.05          # observer above the DEM surface: room eye height 1.55 + floor 2.5 above ground (build.py HOUSE_Z)
D_NEAR = 20000.0      # the Langhe agent owns everything nearer than this; the Alps shell starts at the foreground skyline of d < D_NEAR
D_FAR = 150000.0


def march(m, h0, az, dd=30.0):
    """Per azimuth (deg array): sample the DEM along the ground track. Returns d (n,), lat, lon, h (A, n), elev (rad) and its running max."""
    d = np.arange(1000.0, D_FAR + dd, dd)
    A, D = np.meshgrid(np.asarray(az, float), d, indexing="ij")
    lat, lon = destination(OBS[0], OBS[1], A, D)
    h = sample(m, lat, lon).astype(np.float64)
    e = elev_angle(h, D, h0)
    return d, lat, lon, h, e, np.maximum.accumulate(e, axis=1)


def shell(m, h0, az, rows, band_pad=np.radians(0.02), dd=30.0, chunk=256):
    """Visible shell between the foreground skyline (d < D_NEAR) and the true skyline, `rows` vertices per azimuth column.
    Each vertex lies exactly on a ray (az, eps) from the observer. Returns dict of (A, rows) arrays:
    eps (rad), rho (slant range, m), d (ground m), lat, lon, h (m asl), plus eps_lo / eps_hi per column."""
    A_ = len(az)
    out = {k: np.zeros((A_, rows)) for k in ("eps", "rho", "d", "lat", "lon", "h")}
    for a0 in range(0, A_, chunk):
        sl = slice(a0, a0 + chunk)
        d, lat, lon, h, e, M = march(m, h0, az[sl], dd)
        kn = int((D_NEAR - d[0]) / dd)
        lo = M[:, kn] - band_pad
        hi = M[:, -1]
        t = np.linspace(0, 1, rows)[None, :]
        eps = lo[:, None] + t * (hi - lo)[:, None]
        for r in range(eps.shape[0]):
            k = np.searchsorted(M[r], eps[r], side="left").clip(1, len(d) - 1)   # first sample whose running max reaches eps
            e0, e1 = e[r, k - 1], e[r, k]
            f = np.clip((eps[r] - e0) / np.where(e1 > e0, e1 - e0, 1.0), 0, 1)
            dh = d[k - 1] + f * (d[k] - d[k - 1])
            hh = h[r, k - 1] + f * (h[r, k] - h[r, k - 1])
            ii = a0 + r
            out["eps"][ii], out["d"][ii], out["h"][ii] = eps[r], dh, hh
            out["lat"][ii] = lat[r, k - 1] + f * (lat[r, k] - lat[r, k - 1])
            out["lon"][ii] = lon[r, k - 1] + f * (lon[r, k] - lon[r, k - 1])
            dl = dh / R_EFF
            out["rho"][ii] = np.hypot((R_EFF + hh) * np.sin(dl), (R_EFF + hh) * np.cos(dl) - (R_EFF + h0))
    return out


def normals(m, lat, lon, az_deg, d):
    """Unit surface normals in the observer's frame (x = towards az, y = right (az+90), z = up) from DEM gradients,
    tilted by the earth-curvature angle d/R_EFF; returns (..., 3) as (forward, right, up)."""
    e = 150.0 / 111132.0   # low-passed (+-150 m)
    c = np.cos(np.radians(lat)); ee = e / c
    gn = (sample(m, lat + e, lon) - sample(m, lat - e, lon)) / 300.0
    ge = (sample(m, lat, lon + ee) - sample(m, lat, lon - ee)) / 300.0
    n = np.stack([-ge, -gn, np.ones_like(gn)], -1)   # (E, N, U)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    a = np.radians(az_deg)
    fwd = n[..., 0] * np.sin(a) + n[..., 1] * np.cos(a)
    rgt = n[..., 0] * np.cos(a) - n[..., 1] * np.sin(a)
    up = n[..., 2]
    dl = np.asarray(d) / R_EFF   # up at the hit is tilted forward by dl relative to the observer's up
    return np.stack([fwd * np.cos(dl) + up * np.sin(dl), rgt, up * np.cos(dl) - fwd * np.sin(dl)], -1)


def normals_enu(m, lat, lon):
    """unit surface normal (E, N, U) from DEM gradients (central differences over +-30 m)"""
    e = 150.0 / 111132.0          # low-passed: the range is seen through 60-150 km of haze, so no rock-scale shading
    ee = e / np.cos(np.radians(lat))
    gn = (sample(m, lat + e, lon) - sample(m, lat - e, lon)) / 300.0
    ge = (sample(m, lat, lon + ee) - sample(m, lat, lon - ee)) / 300.0
    n = np.stack([-ge, -gn, np.ones_like(gn)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)
