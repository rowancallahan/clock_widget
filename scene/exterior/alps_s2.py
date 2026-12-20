"""Sentinel-2 L2A surface reflectance (sentinel-cogs on AWS, 10 m, July 2019-2025) sampled at lat/lon points. No bpy.

Each point is read from the clearest July scene of the MGRS tile that contains it; points hidden by cloud, cloud shadow or
cloud (SCL 8, 9) are filled from the next-clearest July scene, and stay invalid if none is clear (the shader
then falls back to procedural albedo). Reads are windowed range requests on the COGs, decimated by distance."""
import json, os, re, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import alps_geo as G

BUCKET = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/"
CA = "/root/.ccr/ca-bundle.crt"   # this dev sandbox's proxy CA only; elsewhere (GPU boxes, Fluid) the system CAs are used
for k, v in dict(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                 **(dict(GDAL_HTTP_CAINFO=CA, CURL_CA_BUNDLE=CA) if os.path.isfile(CA) else {})).items():
    os.environ.setdefault(k, v)
MONVISO = (44.667, 7.092)
CLOUD = (8, 9)   # clouds only: SCL 3 (cloud shadow) is mostly mountain shadow here, 10 (cirrus) mostly false on snow
CANDIDATES = [("32", c, r) for c in "LM" for r in "PQR"] + [("31", c, r) for c in "GH" for r in "JKLMN"]   # tiles over lon 6-8 E, lat 43.5-46 N


def _get(u):
    with urllib.request.urlopen(u, timeout=60) as r:
        return r.read()


def _list(prefix):
    return re.findall(r"<Prefix>(.*?)</Prefix>", _get(BUCKET + "?list-type=2&delimiter=/&prefix=" + prefix).decode())[1:]


def tile_table(cache):
    """{'32LQ': {bounds, crs, scenes: [[cloud %, item prefix], ...] sorted by cloud}} for tiles in the bucket"""
    f = os.path.join(cache, "s2_tiles.json")
    if not os.path.exists(f):
        import rasterio
        have = {z: {p.split("/")[-2] for p in _list(f"sentinel-s2-l2a-cogs/{z}/T/")} for z in ("31", "32")}
        tab = {}
        for z, c, r in CANDIDATES:
            if c + r not in have[z]:
                continue
            items = [p for y in range(2019, 2026) for p in _list(f"sentinel-s2-l2a-cogs/{z}/T/{c + r}/{y}/7/")]
            def cc(p):
                return json.loads(_get(BUCKET + p + p.rstrip("/").rsplit("/", 1)[1] + ".json"))["properties"]["eo:cloud_cover"]
            with ThreadPoolExecutor(4) as ex:
                sc = sorted(zip(ex.map(cc, items), items))
            with rasterio.open(BUCKET + sc[0][1] + "B04.tif") as ds:
                tab[z + c + r] = dict(bounds=list(ds.bounds), crs=ds.crs.to_string(), scenes=sc)
        json.dump(tab, open(f, "w"))
    return json.load(open(f))


def sample_scene(item, crs, lat, lon, fac):
    """reflectance (n, 3) and valid (n,) of one scene at the points; window = bbox of the points, decimated by `fac` (x 10 m)"""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import transform
    from rasterio.windows import Window
    from scipy.ndimage import map_coordinates
    x, y = transform("EPSG:4326", crs, list(lon), list(lat))
    x, y = np.array(x), np.array(y)
    with rasterio.open(BUCKET + item + "B04.tif") as ds:
        t, W, H = ds.transform, ds.width, ds.height
    m = 2 * fac
    c0, c1 = int((x.min() - t.c) // 10) - m, int((x.max() - t.c) // 10) + m
    r0, r1 = int((t.f - y.max()) // 10) - m, int((t.f - y.min()) // 10) + m
    c0, r0, c1, r1 = max(c0 // fac * fac, 0), max(r0 // fac * fac, 0), min(c1, W), min(r1, H)
    assert c1 > c0 and r1 > r0, "points outside the tile"
    win = Window(c0, r0, c1 - c0, r1 - r0)
    shape = (-(-(r1 - r0) // fac), -(-(c1 - c0) // fac))
    fx, fy = (x - t.c) / 10 - c0, (t.f - y) / 10 - r0
    px, py = fx / fac - 0.5, fy / fac - 0.5
    d0 = pd = None
    rgb, dn_ok = [], np.ones(len(x), bool)
    for b in ("B04", "B03", "B02"):
        with rasterio.open(BUCKET + item + b + ".tif") as ds:
            a = ds.read(1, window=win, out_shape=shape, resampling=Resampling.average, boundless=True, fill_value=0).astype(np.float32)
        dn_ok &= map_coordinates((a > 20).astype(np.float32), [py, px], order=1, mode="nearest") > 0.99
        rgb.append(map_coordinates(a, [py, px], order=1, mode="nearest"))
    rgb = np.stack(rgb, -1)
    rgb = np.clip(rgb * 1e-4, 0.002, 1.5)   # sentinel-cogs DNs are reflectance x 10000 with no baseline offset (checked: median B04 over the tile 0.06)
    with rasterio.open(BUCKET + item + "SCL.tif") as ds:   # 20 m, nearest
        scl = ds.read(1, window=Window(c0 // 2, r0 // 2, (c1 - c0) // 2, (r1 - r0) // 2), resampling=Resampling.nearest, boundless=True, fill_value=0)
    k = scl[np.clip((fy / 2).astype(int), 0, scl.shape[0] - 1), np.clip((fx / 2).astype(int), 0, scl.shape[1] - 1)]
    return rgb, dn_ok & ~np.isin(k, CLOUD) & (k != 0)


def colors(lat, lon, dist_km, cache):
    """reflectance (n, 3) float32, valid (n,) bool, scene date index used (n,) at lat/lon (n,) arrays"""
    tab = tile_table(cache)
    n = len(lat)
    rgb, valid = np.zeros((n, 3), np.float32), np.zeros(n, bool)
    dm = np.hypot((lat - MONVISO[0]) * 111.1, (lon - MONVISO[1]) * 79.4)
    fac = np.where(dm < 18, 1, np.where(dist_km < 90, 2, 4))      # 10 m around Monviso, 20 m out to 90 km, 40 m beyond
    from rasterio.warp import transform
    for name, tl in tab.items():
        x, y = transform("EPSG:4326", tl["crs"], list(lon), list(lat))
        b = tl["bounds"]
        inside = (np.array(x) >= b[0]) & (np.array(x) < b[2]) & (np.array(y) >= b[1]) & (np.array(y) < b[3]) & ~valid
        for fc in (1, 2, 4):
            sel = np.where(inside & (fac == fc))[0]
            if len(sel) == 0:
                continue
            scenes = sorted(tl["scenes"], key=lambda s: (int(s[0] // 5), abs(int(s[1].rstrip("/").rsplit("_", 3)[1][6:]) - 12)))   # clearest first; ties: nearest 12 July (snow state of mid-July)
            for cloud, item in scenes[:6]:
                todo = sel[~valid[sel]]
                if len(todo) == 0:
                    break
                c, ok = sample_scene(item, tl["crs"], lat[todo], lon[todo], fc)
                rgb[todo[ok]], valid[todo[ok]] = c[ok], True
            print(f"S2 {name} fac {fc}: {len(sel)} points, {valid[sel].mean():.3f} clear", flush=True)
    return rgb, valid
