"""Alps shell data (no bpy): DEM-derived visible shell on an (azimuth, elevation) ray grid, cached in scene/cache/alps/."""
import os
import numpy as np
import alps_geo as G

DAZ_FINE, DAZ_COARSE, ROWS = 0.01, 0.04, 200
AZ_ALL = (228.0, 338.0)


def az_columns(fine):
    lo, hi = fine
    assert AZ_ALL[0] <= lo < hi <= AZ_ALL[1]
    return np.unique(np.round(np.concatenate([np.arange(AZ_ALL[0], lo, DAZ_COARSE), np.arange(lo, hi + 1e-9, DAZ_FINE), np.arange(hi, AZ_ALL[1] + 1e-9, DAZ_COARSE)]), 4))


def shell_data(fine):
    f = os.path.join(G.CACHE, f"shell_{fine[0]:.1f}_{fine[1]:.1f}.npz")
    if not os.path.exists(f):
        m = G.corrected_dem()
        h0 = float(G.sample(m, np.array([G.OBS[0]]), np.array([G.OBS[1]]))[0]) + G.H_EYE
        az = az_columns(fine)
        s = G.shell(m, h0, az, ROWS)
        s["az"] = az; s["h0"] = np.array(h0)
        azg = np.repeat(az[:, None], ROWS, 1)
        n = G.normals(m, s["lat"], s["lon"], azg, s["d"])
        s["normal"] = n.astype(np.float32)
        s["nenu"] = G.normals_enu(m, s["lat"], s["lon"]).astype(np.float32)
        g = 30.0 / 111132.0
        h = lambda dla, dlo: G.sample(m, s["lat"] + dla, s["lon"] + dlo / np.cos(np.radians(s["lat"])))
        s["curv"] = ((h(g, 0) + h(-g, 0) + h(0, g) + h(0, -g)) / 4 - s["h"]).astype(np.float32)   # Laplacian: >0 concave (gullies), <0 ridges
        os.makedirs(G.CACHE, exist_ok=True)
        np.savez(f, **{k: v.astype(np.float32) if v.dtype == np.float64 and k not in ("az", "lat", "lon") else v for k, v in s.items()})
    return dict(np.load(f))


def colour_data(fine):
    """Sentinel-2 reflectance (A, ROWS, 3) and validity (A, ROWS) on the shell, cached"""
    import alps_s2
    f = os.path.join(G.CACHE, f"colour_{fine[0]:.1f}_{fine[1]:.1f}.npz")
    if not os.path.exists(f):
        s = shell_data(fine)
        rgb, ok = alps_s2.colors(s["lat"].ravel(), s["lon"].ravel(), s["d"].ravel() / 1e3, G.CACHE)
        np.savez(f, rgb=rgb.reshape(s["lat"].shape + (3,)).astype(np.float16), ok=ok.reshape(s["lat"].shape))
    return dict(np.load(f))
