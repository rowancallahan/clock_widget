"""Semi-procedural layered basalt cliffs (Lower Grand Coulee look): lava-flow benches, colonnade + entablature, talus, shrub-steppe.

Owner: cliffs agent. Files: scene/sunlakes/cliffs.py, out/cliffs/*.

INTERFACE (numpy part has no bpy dependency until build()):
    h       float32 array (ny, nx), elevation in metres, Z up.  h[i, j] is at  x = x0 + j*dx (east),  y = y0 + i*dx (north)
            (row 0 = SOUTH edge), as build.py samples it.  origin = (x0, y0) world metres of h[0, 0] (terrain.py world frame).

    unit, units = find_units(h, dx)
        Cliff units (walls) = connected steep (> 38 deg) areas >= 3000 m2; per unit its lava flows [(z_bottom, thickness)]
        bottom-up, from the wall's OWN ledges (local minima of mean slope vs elevation), split/merged to 10-40 m, <= 8.
        unit grid = nearest unit id within 250 m (0 = none). No global flow stack.
    hb, info = benchify(h, dx, origin, unit, units, seed=0, clamp=0.6)
        Sharpens the DEM's existing benches toward talus / riser / tread, amplitude-limited: |hb - h| <= clamp (0.6 m,
        < 1 px at 700 m) and rims (top 1.5-5 m of a unit) untouched, so the solved skyline does not move.
        info: F (flow coordinate k + fraction in flow k of the cell's wall; < 0 below the wall, -9 = no wall), tpos
        (0 talus toe .. 1 cliff foot), unit, w, slope_deg, cliff / talus / flat soft masks.
    synth_mesa(dx=2.0) -> h, dx, origin, lake_z          synthetic test mesa shaped like the photo's centre-right mesa.

    objs, hb, info = build(h, dx, origin, lod="far"|"near", region=None, season="photo"|"july", haze=None, cam="auto")
        Adds to the current bpy scene (all objects are returned in objs and linked to the active collection):
          terrain mesh(es) "<name>_<lod>[_i]" (material "Basalt", bump) and, for the far LOD, "<name>_far[_i]_rock3d": the
            steep cells as their own TRUE 3D mesh (vertices pushed horizontally off the heightfield into blocky column
            clusters, plus Cycles adaptive-subdivision displacement "BOTH": metre-scale blocks, overhanging ledge lips,
            columns, entablature hackles; faded to 0 on the seam, so no cracks). Point attributes F, tpos, cliff, talus,
            flat, road, colk (1 = the wall's one columnar flow) [+ dmask]. Every terrain mesh is tagged obj["sl_shore"] = 1;
          instancers (Geometry Nodes "Instance on Points" of low-poly meshes; no hair/particles): boulders, sagebrush,
            riprap, (near) bunchgrass.
        cam="auto": if data/camera.json exists (and no region / hole is given) the real camera is used to
          - add a 2 m grid straight from terrain.py's lidar levels over the view wedge within 1.5 km (the coarse grid
            gets a hole there), when dx > 2.5;
          - keep scatter inside the camera frustum, within 2.5 km and on land (hb > 0.3); far boulders 0.8-2.5 m;
          - add the SPEC far-shore inventory: road bench (shading strip along a polyline ray-cast from photo row y 368,
            x 212-480), guard rail, 2 utility poles (photo x 242 / 365, 10 m, crossarm, insulators, 3 sagging wires over
            3 spans), pale riprap blocks at the waterline (photo x 205-480 and 560-900), 6 leafing shore shrubs.
          Pass cam=None for synthetic tests; cull=False keeps scatter outside the photo frustum (orbit views).
          Asserts: no instance (boulder, sage, grass, riprap, shore shrub) where the final ground hb <= DRY_Z = 0.3 m
          (checked at the base and at 4 footprint points), and the process peak RSS < 3 GB at the end.
          lod="far":  bump-only shading. lod="near": `region` = (x0, y0, x1, y1) refined to NEAR_DX, true displacement with
                      adaptive subdivision (Voronoi columns, entablature hackles, strata), boulders >= 0.12 m graded by talus
                      position, sage + bunchgrass. Use with a far build that has hole=region.
        haze: None, or Lv metres: camera-ray aerial perspective toward the sky colour (synthetic previews only).
        Sun / sky / camera are the caller's.
    Shading: albedo 0.04-0.07 basalt (faintly purple-brown), lighter weathered faces 0.13-0.14, desert varnish streaks,
    lichen spots (orange / yellow-green / grey-green); ONE columnar band per wall (its lowest flow), lighter ledge treads
    that pinch out along strike (150 m noise), scree on talus, grey-tan grass on flats.

Preview / tests (writes out/cliffs/*.png; wrap in the render lock):
    flock out/.render.lock timeout 1500 <python> scene/sunlakes/cliffs.py [far|near|all]

Textures (Poly Haven, CC0, cached in data/cache/ph, logged in out/netlog.txt): dark_rock_02 (basalt face detail + height),
lichen_rock (boulder detail), rocks_ground_02 (scree), aerial_grass_rock (bench/flat ground).
"""
import math, os, sys, json, datetime, subprocess
import numpy as np
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "cache", "ph")
OUT = os.path.join(HERE, "out", "cliffs")
REF = os.path.join(HERE, "ref", "Park_Lake_5145.jpg")
NEAR_DX = 1.0
PH = {"dark_rock_02": ["Diffuse", "Rough", "nor_gl", "Displacement"], "lichen_rock": ["Diffuse", "Rough", "nor_gl"],
      "rocks_ground_02": ["Diffuse", "Rough", "nor_gl"], "aerial_grass_rock": ["Diffuse", "nor_gl"]}


# ============================================================================ noise (pure functions of world x, y: LOD-consistent)
def _hash(ix, iy, seed):
    h = (ix.astype(np.int64).astype(np.uint64) * np.uint64(374761393) + iy.astype(np.int64).astype(np.uint64) * np.uint64(668265263)
         + np.uint64(seed * 2246822519 % 2**32)) & np.uint64(0xFFFFFFFF)
    h = ((h ^ (h >> np.uint64(13))) * np.uint64(1274126177)) & np.uint64(0xFFFFFFFF)
    return ((h ^ (h >> np.uint64(16))) & np.uint64(0xFFFFFF)).astype(np.float64) / float(0xFFFFFF)


def vnoise(x, y, wl, seed):
    """Value noise in [-1, 1], wavelength wl metres."""
    x, y = np.asarray(x, np.float64) / wl, np.asarray(y, np.float64) / wl
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    ux, uy = fx * fx * fx * (fx * (fx * 6 - 15) + 10), fy * fy * fy * (fy * (fy * 6 - 15) + 10)
    a, b = _hash(ix, iy, seed), _hash(ix + 1, iy, seed)
    c, d = _hash(ix, iy + 1, seed), _hash(ix + 1, iy + 1, seed)
    return 2 * ((a + (b - a) * ux) * (1 - uy) + (c + (d - c) * ux) * uy) - 1


def fbm(x, y, wl, seed, octaves=4, gain=0.5):
    s, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        s = s + amp * vnoise(x, y, wl / 2 ** o, seed + 17 * o); norm += amp; amp *= gain
    return s / norm


def vcell(x, y, cell, seed):
    """Jittered-grid Voronoi: (random value of the nearest site in [0,1), F2-F1 distance in metres)."""
    gx, gy = np.floor(x / cell), np.floor(y / cell)
    d1 = np.full(x.shape, 1e9); d2 = np.full(x.shape, 1e9); r1 = np.zeros(x.shape)
    for oi in (-1, 0, 1):
        for oj in (-1, 0, 1):
            cx, cy = gx + oi, gy + oj
            px, py = (cx + _hash(cx, cy, seed)) * cell, (cy + _hash(cx, cy, seed + 1)) * cell
            d = np.hypot(x - px, y - py); r = _hash(cx, cy, seed + 2)
            closer = d < d1
            d2 = np.where(closer, d1, np.minimum(d2, d)); r1 = np.where(closer, r, r1); d1 = np.where(closer, d, d1)
    return r1, d2 - d1


def _sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _grid(shape, dx, origin):
    ny, nx = shape
    return np.meshgrid(origin[0] + np.arange(nx) * dx, origin[1] + np.arange(ny) * dx)


# ============================================================================ heightfield analysis
def masks(h, dx):
    gy, gx = np.gradient(h.astype(np.float64), dx)
    sl = np.degrees(np.arctan(np.hypot(gx, gy)))
    cliff = _sstep(38, 50, sl)                       # rock faces (a 2-5 m grid flattens real 70-85 deg walls to 45-65)
    talus = _sstep(22, 30, sl) * (1 - cliff)
    return {"slope_deg": sl.astype(np.float32), "cliff": cliff.astype(np.float32), "talus": talus.astype(np.float32),
            "flat": (1 - cliff - talus).astype(np.float32)}


def steep_weight(h, dx, sigma_m=14.0):
    """Where the smooth DEM is steep enough to carry cliffs (0..1). Computed on the base grid, then resampled for near LODs."""
    hs = ndimage.gaussian_filter(h.astype(np.float64), sigma_m / dx, mode="nearest")
    gy, gx = np.gradient(hs, dx)
    return _sstep(0.22, 0.42, np.hypot(gx, gy)).astype(np.float32)


def _ledges(z, s, zlo, ztop):
    """Flow contacts of one wall from its own profile: local minima of the mean slope vs elevation (treads / ledges)."""
    nb = int(ztop - zlo) + 1
    i = np.clip((z - zlo).astype(int), 0, nb - 1)
    cnt = np.bincount(i, minlength=nb); ms = np.bincount(i, s, minlength=nb) / np.maximum(cnt, 1)
    ms = ndimage.gaussian_filter1d(np.where(cnt > 0, ms, np.nan_to_num(ms.mean())), 1.5)
    lo = [k for k in range(3, nb - 3) if ms[k] == ms[k - 3:k + 4].min() and ms[k - 3:k + 4].max() - ms[k] > 3.0]
    c = [zlo] + [zlo + k for k in lo] + [ztop]
    out = [c[0]]
    for v in c[1:-1]:                                   # merge contacts closer than 10 m
        if v - out[-1] >= 10 and ztop - v >= 10: out.append(v)
    out.append(ztop)
    if len(out) > 2 and out[-1] - out[-2] < 10: out.pop(-2)
    fl = []
    for a, b in zip(out[:-1], out[1:]):                 # split thick gaps into 10-40 m flows
        n = int(np.ceil((b - a) / 40.0))
        fl += [(a + (b - a) * q / n, (b - a) / n) for q in range(n)]
    while len(fl) > 8:                                  # merge the thinnest pair
        k = int(np.argmin([fl[q][1] + fl[q + 1][1] for q in range(len(fl) - 1)]))
        fl[k:k + 2] = [(fl[k][0], fl[k][1] + fl[k + 1][1])]
    return [(float(a), float(t)) for a, t in fl]


def find_units(h, dx, min_area=3000.0, reach=250.0):
    """Cliff units (walls) of a DEM and their lava flows, from the DEM's own ledges.
    Returns (unit int32 grid: nearest unit id within `reach` m, 0 = none; {id: [(z_bottom, thickness), ...] bottom-up})."""
    sl = masks(h, dx)["slope_deg"]
    st = ndimage.binary_closing(sl > 38, iterations=max(1, int(round(6 / dx))))
    lab, n = ndimage.label(st)
    units = {}
    for u, sls in enumerate(ndimage.find_objects(lab), 1):
        m = lab[sls] == u
        if m.sum() * dx * dx < min_area: lab[sls][m] = 0; continue
        zz = h[sls][m]
        zlo, ztop = float(np.percentile(zz, 2)), float(np.percentile(zz, 99.5))
        if ztop - zlo < 10: lab[sls][m] = 0; continue
        d = ndimage.binary_dilation(m, iterations=max(1, int(round(10 / dx))))
        zd, sd = h[sls][d], sl[sls][d]
        k = (zd > zlo) & (zd < ztop)
        units[u] = _ledges(zd[k], sd[k], zlo, ztop)
    dist, (ii, jj) = ndimage.distance_transform_edt(lab == 0, return_indices=True)
    near = lab[ii, jj]
    near[dist * dx > reach] = 0
    return near.astype(np.int32), units


def benchify(h, dx, origin, unit=None, units=None, seed=0, w=None, clamp=0.6):
    """Sharpen the DEM's own lava-flow benches (amplitude-limited: |hb - h| <= clamp, rims untouched) and compute
    the flow coordinate F per cell from its wall's flows. unit / units from find_units() (computed if None)."""
    if unit is None: unit, units = find_units(h, dx)
    w = steep_weight(h, dx) if w is None else w
    X, Y = _grid(h.shape, dx, origin)
    warp = 1.0 * fbm(X, Y, 400.0, seed + 5, 3)                                     # contacts undulate +-1 m
    hb, F, tpos = h.astype(np.float64).copy(), np.full(h.shape, -9.0), np.zeros(h.shape)
    colk = np.zeros(h.shape, np.float32)
    blk = (vcell(X, Y, 9.0, seed + 11)[0] - 0.5) * 0.10 + (vcell(X, Y, 26.0, seed + 12)[0] - 0.5) * 0.12 + 0.05 * fbm(X, Y, 60, seed + 13, 2)
    objs_ = ndimage.find_objects(unit)
    for u, flows in units.items():
        if u > len(objs_) or objs_[u - 1] is None: continue
        sl_ = objs_[u - 1]
        mu = unit[sl_] == u
        hs, Xs, Ys, ws, wps, bks = h[sl_].astype(np.float64), X[sl_], Y[sl_], w[sl_], warp[sl_], blk[sl_]
        hbs, Fs, tps = hb[sl_], F[sl_], tpos[sl_]          # views: written in place
        top = flows[-1][0] + flows[-1][1]
        rimkeep = 1 - _sstep(top - 5, top - 1.5, hs)                                # never move the rim (skyline)
        for k, (zb, T) in enumerate(flows):
            z0 = zb + wps
            t = (hs - z0) / T
            inside = mu & (t >= 0) & (t < 1)
            if not inside.any(): continue
            rng = np.random.default_rng(seed + 100 + 13 * u + k)
            p0 = {len(flows) - 1: 0.12, len(flows) - 2: 0.22}.get(k, 0.6)
            amp = 0.35 if p0 < 0.5 else 1.0
            p = np.clip(p0 + rng.uniform(-0.05, 0.05) + amp * (0.22 * fbm(Xs, Ys, 180.0, seed + 30 + k, 3)
                        + 0.75 * np.clip(fbm(Xs, Ys, 70.0, seed + 40 + k, 2) - 0.35, 0, 1)), 0.08, 0.92)
            a = np.clip(p / 0.65, 0.1, 0.85)
            b = a + 0.12 * (0.97 - p) + 0.02
            talus = p * t / a
            cliff = p + (0.97 - p) * (t - a - bks) / (b - a)
            bench = 0.97 + 0.03 * (t - b) / (1 - b)
            g = np.clip(np.minimum(np.maximum(talus, cliff), bench), 0, 1)
            dh = np.clip(ws * (z0 + g * T - hs), -clamp, clamp) * rimkeep
            hbs[inside] = (hs + dh)[inside]
            tps[inside & (talus >= cliff) & (g < 0.97)] = np.clip(t / a, 0, 1)[inside & (talus >= cliff) & (g < 0.97)]
        zb0, T0 = flows[0]
        Fu = np.where(hbs < zb0 + wps, (hbs - zb0 - wps) / T0, len(flows) + (hbs - top - wps) / 20.0)
        for k, (zb, T) in enumerate(flows):
            t = (hbs - zb - wps) / T
            Fu = np.where((t >= 0) & (t < 1), k + t, Fu)
        Fs[mu] = Fu[mu]
        # the ONE columnar band of this wall: its lowest flow with a mostly steep (exposed) riser
        clu = masks(hbs, dx)["cliff"]; kf = np.floor(Fu)
        steep = [clu[mu & (kf == k)].mean() if (mu & (kf == k)).sum() > 20 else 0 for k in range(len(flows))]
        kc = next((k for k, v in enumerate(steep) if v > 0.35), int(np.argmax(steep)))
        colk[sl_][mu & (kf == kc)] = 1.0
    assert np.abs(hb - h).max() <= clamp + 1e-3
    info = masks(hb, dx)
    info.update(F=F.astype(np.float32), tpos=tpos.astype(np.float32), w=w.astype(np.float32), unit=unit, colk=colk)
    return hb.astype(np.float32), info


# ============================================================================ synthetic test mesa (shaped like the photo's mesa)
def _rrect(X, Y, cx, cy, hx, hy, r):
    qx, qy = np.abs(X - cx) - hx + r, np.abs(Y - cy) - hy + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def synth_mesa(dx=2.0, seed=3):
    """Camera looks north (+y) from about (0, -1750). Plateau front edges near y = 0; lake z = 332 for y < ~-470."""
    origin = (-900.0, -620.0)
    nx, ny = int(1800 / dx) + 1, int(1500 / dx) + 1
    X, Y = _grid((ny, nx), dx, origin)
    lake, base = 332.0, 336.0
    Xw = X + 28 * fbm(X, Y, 260, seed, 3) + 12 * fbm(X, Y, 70, seed + 20, 2)
    Yw = Y + 28 * fbm(X, Y, 260, seed + 1, 3) + 12 * fbm(X, Y, 70, seed + 21, 2)     # re-entrants and spurs along the rim
    h = np.full(X.shape, base)
    #        cx    cy   hx   hy   r    top   runout  k
    # slope profile away from a plateau edge (d metres): rim cliff zone, straight talus, concave pediment
    def drop(d):
        d1, d2, Lp = 55.0, 165.0, 170.0
        a = 3.2 * np.clip(d, 0, 9) + 1.15 * np.clip(d - 9, 0, d1 - 9) + 0.62 * np.clip(d - d1, 0, d2 - d1)   # 73 deg rim cliff first
        q = np.clip(d - d2, 0, Lp)
        return a + 0.62 * (q - q * q / (2 * Lp))
    for cx, cy, hx, hy, r, top in [(-25, 420, 125, 420, 50, 500),     # main flat-topped mesa
                                   (31, 460, 182, 440, 40, 476),      # east shoulder (first step down)
                                   (62, 500, 208, 460, 30, 446),      # east nose (second step)
                                   (-525, 500, 375, 460, 50, 478),    # west shoulder toward the big coulee wall
                                   (750, 1100, 300, 500, 80, 410)]:   # low far benches at right
        d = _rrect(Xw, Yw, cx, cy, hx, hy, r)
        prof = np.where(d <= 0, top + 1.5 * fbm(X, Y, 120, seed + 9, 3) + 22 * _sstep(0, 220, -d),    # domed grassy top rising behind the rim
                        np.maximum(top - drop(d), base))
        h = np.maximum(h, prof)
    h += 1.2 * fbm(X, Y, 40, seed + 3, 3) * _sstep(0, 1, (h - base) / 30)         # hummocky lower slopes
    h -= 14 * _sstep(-430, -500, Y + 25 * fbm(X, Y, 300, seed + 4, 2))             # the lake basin
    return h.astype(np.float32), dx, origin, lake


# ============================================================================ helpers for resampling a sub-region (near LOD)
def _crop_refine(arr, dx, origin, region, ndx, order=3):
    x0, y0, x1, y1 = region
    nx, ny = int(round((x1 - x0) / ndx)) + 1, int(round((y1 - y0) / ndx)) + 1
    jj = (x0 + np.arange(nx) * ndx - origin[0]) / dx; ii = (y0 + np.arange(ny) * ndx - origin[1]) / dx
    I, J = np.meshgrid(ii, jj, indexing="ij")
    return ndimage.map_coordinates(arr.astype(np.float64), [I, J], order=order, mode="nearest").astype(np.float32)


def _sample(h, dx, origin, x, y):
    return ndimage.map_coordinates(h.astype(np.float64), [(y - origin[1]) / dx, (x - origin[0]) / dx], order=1, mode="nearest")


# ============================================================================ textures
def fetch_textures():
    os.makedirs(CACHE, exist_ok=True)
    log = open(os.path.join(HERE, "out", "netlog.txt"), "a")
    paths = {}
    for a, maps in PH.items():
        js = os.path.join(CACHE, a + ".json")
        if not os.path.exists(js):
            u = "https://api.polyhaven.com/files/" + a
            log.write(f"{datetime.datetime.now().isoformat()} {u} (cliffs)\n"); subprocess.check_call(["curl", "-sf", u, "-o", js])
        d = json.load(open(js))
        for m in maps:
            e = d[m]["2k"]; u = (e.get("jpg") or e.get("png"))["url"]
            p = os.path.join(CACHE, f"{a}_{m}_2k." + u.rsplit(".", 1)[1])
            if not os.path.exists(p):
                log.write(f"{datetime.datetime.now().isoformat()} {u} (cliffs)\n"); subprocess.check_call(["curl", "-sf", u, "-o", p])
            paths[(a, m)] = p
    return paths


# ============================================================================ Blender part
SEASON = {   # linear RGB
    "photo": dict(grass=(0.10, 0.095, 0.068), grass_mix=0.8, sage=(0.085, 0.092, 0.072), bunch=(0.17, 0.17, 0.07), bunch_tip=(0.30, 0.25, 0.12)),
    "july": dict(grass=(0.34, 0.26, 0.12), grass_mix=0.78, sage=(0.13, 0.14, 0.11), bunch=(0.36, 0.28, 0.13), bunch_tip=(0.48, 0.38, 0.20)),
}


class _N:
    """Tiny node-tree builder."""
    def __init__(s, nt): s.nt = nt
    def node(s, t, **kw):
        n = s.nt.nodes.new(t)
        for k, v in kw.items():
            setattr(n, k, v)
        return n
    def link(s, a, b): s.nt.links.new(a, b)
    def _in(s, n, i, v):
        if hasattr(v, "is_output"): s.link(v, n.inputs[i])
        elif v is not None: n.inputs[i].default_value = v
    def math(s, op, a, b=None, clamp=False):
        n = s.node("ShaderNodeMath", operation=op, use_clamp=clamp); s._in(n, 0, a); s._in(n, 1, b); return n.outputs[0]
    def vmath(s, op, a, b=None):
        n = s.node("ShaderNodeVectorMath", operation=op); s._in(n, 0, a); s._in(n, "Scale" if op == "SCALE" else 1, b)
        return n.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else "Vector"]
    def mix(s, fac, a, b, blend="MIX"):
        n = s.node("ShaderNodeMix", data_type="RGBA", blend_type=blend); s._in(n, 0, fac); s._in(n, 6, a); s._in(n, 7, b); return n.outputs[2]
    def ss(s, x, a, b):   # smoothstep (Map Range)
        n = s.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP"); s._in(n, 0, x); n.inputs[1].default_value = a; n.inputs[2].default_value = b
        n.inputs[3].default_value = 0; n.inputs[4].default_value = 1; return n.outputs[0]
    def attr(s, name):
        return s.node("ShaderNodeAttribute", attribute_name=name).outputs["Fac"]
    def sep(s, v):
        n = s.node("ShaderNodeSeparateXYZ"); s.link(v, n.inputs[0]); return n.outputs
    def comb(s, x, y, z):
        n = s.node("ShaderNodeCombineXYZ"); s._in(n, 0, x); s._in(n, 1, y); s._in(n, 2, z); return n.outputs[0]
    def noise(s, v, scale, detail=4.0, rough=0.55, dim="3D"):
        n = s.node("ShaderNodeTexNoise", noise_dimensions=dim); s._in(n, "Vector", v); n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail; n.inputs["Roughness"].default_value = rough; return n.outputs
    def voronoi(s, v, scale, feature="F1", dim="3D", rand=1.0):
        n = s.node("ShaderNodeTexVoronoi", feature=feature, voronoi_dimensions=dim); s._in(n, "Vector", v)
        n.inputs["Scale"].default_value = scale; n.inputs["Randomness"].default_value = rand; return n.outputs
    def img(s, path, v, colour=True):
        import bpy
        im = bpy.data.images.load(path, check_existing=True)
        if not colour: im.colorspace_settings.name = "Non-Color"
        n = s.node("ShaderNodeTexImage", projection="BOX", projection_blend=0.25); n.image = im; s.link(v, n.inputs[0]); return n.outputs


def _haze(N, shader, sky_kw, Lv):
    """Aerial perspective for camera rays only: mix toward the sky radiance in the view direction."""
    lp = N.node("ShaderNodeLightPath")
    fac = N.math("MULTIPLY", N.math("SUBTRACT", 1.0, N.math("EXPONENT", N.math("DIVIDE", lp.outputs["Ray Length"], -Lv))), lp.outputs["Is Camera Ray"])
    geo = N.node("ShaderNodeNewGeometry")
    v = N.vmath("MULTIPLY", geo.outputs["Incoming"], (-1, -1, 0.15))      # near-horizon direction behind the object
    v = N.vmath("ADD", v, (0, 0, 0.02))
    sky = N.node("ShaderNodeTexSky", **sky_kw); N.link(N.vmath("NORMALIZE", v), sky.inputs["Vector"])
    em = N.node("ShaderNodeEmission"); N.link(sky.outputs[0], em.inputs[0]); em.inputs[1].default_value = SKY_K
    m = N.node("ShaderNodeMixShader"); N.link(fac, m.inputs[0]); N.link(shader, m.inputs[1]); N.link(em.outputs[0], m.inputs[2])
    return m.outputs[0]


def _lichen(N, P, Nrm, cover):
    """Crustose lichen: lobed, irregular colonies 2-25 cm (distorted Voronoi with noisy radius) plus fine speckle;
    orange (Xanthoria), yellow-green (Rhizocarpon / Acarospora), pale grey-green."""
    Pd = N.vmath("ADD", P, N.vmath("SCALE", N.noise(P, 9.0, 3)["Color"], 0.07))
    sp = N.voronoi(Pd, 7.0)
    lobes = N.math("ADD", 0.35, N.math("MULTIPLY", N.noise(P, 38.0, 4, 0.7)["Fac"], 0.9))          # ragged edge
    size = N.math("MULTIPLY", N.ss(N.noise(P, 1.6)["Fac"], 0.35, 0.75), 0.42)                      # some cells empty, some big
    rad = N.math("MULTIPLY", size, lobes)
    spot = N.ss(N.math("SUBTRACT", rad, sp["Distance"]), 0.0, 0.05)
    speck = N.math("MULTIPLY", N.ss(N.noise(P, 70.0, 2)["Fac"], 0.68, 0.74), 0.7)
    up = N.math("MAXIMUM", N.sep(Nrm)[2], 0.0)
    cov = N.ss(N.noise(P, 0.35, 3)["Fac"], 0.42, 0.62)
    cov = N.math("MULTIPLY", cov, N.math("ADD", cover, N.math("MULTIPLY", up, 0.6)))
    m = N.math("MULTIPLY", N.math("MAXIMUM", spot, speck), cov, clamp=True)
    m = N.math("MULTIPLY", m, N.math("ADD", 0.55, N.math("MULTIPLY", N.noise(P, 25.0, 3)["Fac"], 0.6)))   # patchy density inside a colony
    pick = sp["Color"]
    c1 = N.mix(N.ss(N.sep(pick)[0], 0.45, 0.55), (0.30, 0.33, 0.05, 1), (0.50, 0.17, 0.02, 1))
    c = N.mix(N.ss(N.sep(pick)[1], 0.72, 0.80), c1, (0.24, 0.26, 0.21, 1))
    return m, c


def _basalt_color(N, P, Nrm, T, zone_col, zone_ent, colcell, varn_w, lich_w):
    """Dark purple-brown basalt + weathered lighter faces + desert varnish + lichen. Returns (colour, roughness)."""
    det = N.img(T[("dark_rock_02", "Diffuse")], N.vmath("SCALE", P, 0.45))[0]
    detl = N.math("MULTIPLY", N.vmath("DOT_PRODUCT", det, (0.33, 0.33, 0.33)), 1 / 0.075)     # luminance / its mean
    base = N.mix(N.ss(colcell, 0.0, 1.0), (0.042, 0.038, 0.040, 1), (0.066, 0.058, 0.058, 1))      # per-column, faintly purple-brown basalt (albedo 0.04-0.07)
    base = N.mix(N.math("MULTIPLY", zone_ent, 0.4), base, (0.050, 0.048, 0.048, 1))                # entablature: greyer, finer
    # weathered lighter faces: noise patches + per-column fresh breaks + dust on up-facing ledges
    wn = N.ss(N.noise(P, 0.08, 5)["Fac"], 0.5, 0.68)
    fresh = N.math("MULTIPLY", N.ss(colcell, 0.82, 0.9), zone_col)
    up = N.ss(N.sep(Nrm)[2], 0.35, 0.8)
    wfac = N.math("MAXIMUM", N.math("MAXIMUM", N.math("MULTIPLY", wn, 0.55), fresh), N.math("MULTIPLY", up, 0.8))
    c = N.mix(wfac, base, (0.14, 0.13, 0.115, 1))
    c = N.mix(1.0, c, N.mix(0.55, (1, 1, 1, 1), N.comb(detl, detl, detl)), "MULTIPLY")
    # desert varnish: vertical streaks hanging under ledges, darker and glossier
    sv = N.noise(N.vmath("MULTIPLY", P, (1.0, 1.0, 0.07)), 0.9, 4)["Fac"]
    varn = N.math("MULTIPLY", N.ss(sv, 0.5, 0.62), varn_w)
    c = N.mix(varn, c, (0.022, 0.016, 0.014, 1))
    lm, lc = _lichen(N, P, Nrm, lich_w)
    c = N.mix(lm, c, lc)
    rough = N.math("SUBTRACT", 0.88, N.math("MULTIPLY", varn, 0.35))
    rough = N.math("ADD", rough, N.math("MULTIPLY", lm, 0.05))
    return c, rough


def _terrain_material(T, season, near, haze, sky_kw, rock3d=False):
    import bpy
    m = bpy.data.materials.new("BasaltRock3D" if rock3d else "Basalt"); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = _N(nt)
    S = SEASON[season]
    tc = N.node("ShaderNodeTexCoord"); P = tc.outputs["Object"]
    Ng = N.node("ShaderNodeNewGeometry").outputs["True Normal"]
    X = N.sep(P)
    F = N.attr("F"); cliffA = N.attr("cliff"); talusA = N.attr("talus")
    fr = N.math("FRACT", F)
    inwall = N.math("GREATER_THAN", F, -0.5)
    zone_col = N.math("MULTIPLY", N.math("MULTIPLY", N.ss(fr, 0.43, 0.36), N.ss(fr, 0.0, 0.04)),
                      N.attr("colk"))   # ONE colonnade per wall: its lowest flow with an exposed riser (cliffs.benchify colk)
    pinch = N.ss(N.noise(N.vmath("MULTIPLY", P, (1.0, 1.0, 0.0)), 1 / 140.0, 3)["Fac"], 0.50, 0.62)        # treads pinch out along strike
    zone_top = N.math("MULTIPLY", N.math("MULTIPLY", N.ss(fr, 0.86, 0.94), pinch), inwall)                 # flow top / ledge tread
    zone_ent = N.math("SUBTRACT", N.math("SUBTRACT", 1.0, zone_col), zone_top, clamp=True)
    steepN = N.ss(N.sep(Ng)[2], 0.72, 0.5)
    rock = N.math("MAXIMUM", cliffA, steepN)
    # ---- columns (2D Voronoi in plan: vertical prisms ~1.4 m), cross joints, entablature hackles (3D, distorted, ~0.5 m)
    PH2 = N.comb(X[0], X[1], 0.0)
    col = N.voronoi(PH2, 0.72, "F1", "2D", 0.9); cole = N.voronoi(PH2, 0.72, "DISTANCE_TO_EDGE", "2D", 0.9)["Distance"]
    colcell = N.sep(col["Color"])[0]
    crack_v = N.ss(cole, 0.07, 0.0)
    xj = N.math("FRACT", N.math("DIVIDE", N.math("ADD", X[2], N.math("MULTIPLY", colcell, 7.0)), N.math("ADD", 0.7, N.math("MULTIPLY", N.sep(col["Color"])[1], 0.8))))
    crack_h = N.math("MULTIPLY", N.ss(N.math("ABSOLUTE", N.math("SUBTRACT", xj, 0.5)), 0.47, 0.5), 0.7)
    h_col = N.math("SUBTRACT", N.math("MULTIPLY", colcell, 0.32), N.math("ADD", N.math("MULTIPLY", crack_v, 0.22), N.math("MULTIPLY", crack_h, 0.12)))
    Pd = N.vmath("ADD", P, N.vmath("SCALE", N.noise(P, 0.6, 2)["Color"], 0.6))
    ent = N.voronoi(Pd, 2.2, "F1"); ente = N.voronoi(Pd, 2.2, "DISTANCE_TO_EDGE")["Distance"]
    h_ent = N.math("SUBTRACT", N.math("MULTIPLY", N.sep(ent["Color"])[0], 0.22), N.math("MULTIPLY", N.ss(ente, 0.06, 0.0), 0.12))
    h_top = N.math("MULTIPLY", N.noise(P, 1.8, 6, 0.7)["Fac"], 0.25)
    h_rock = N.math("ADD", N.math("ADD", N.math("MULTIPLY", h_col, zone_col), N.math("MULTIPLY", h_ent, zone_ent)), N.math("MULTIPLY", h_top, zone_top))
    strata = N.math("MULTIPLY", N.noise(N.vmath("MULTIPLY", P, (0.08, 0.08, 1.0)), 1.2, 3)["Fac"], 0.25)   # thin horizontal banding
    h_rock = N.math("ADD", h_rock, strata)
    if rock3d:   # metre-scale true relief for the far rock mesh: column-cluster blocks and an overhanging lip at each ledge
        blkc = N.sep(N.voronoi(PH2, 1 / 6.0, "F1", "2D", 1.0)["Color"])[0]
        lip = N.math("MULTIPLY", N.math("MULTIPLY", N.ss(fr, 0.80, 0.90), N.ss(fr, 1.0, 0.96)), pinch)
        h_rock = N.math("ADD", h_rock, N.math("ADD", N.math("MULTIPLY", N.math("SUBTRACT", blkc, 0.5), 1.6), N.math("MULTIPLY", lip, 0.6)))
    # ---- ground: scree on talus, grass / soil on flats
    scree = N.img(T[("rocks_ground_02", "Diffuse")], N.vmath("SCALE", P, 0.3))[0]
    scree = N.mix(0.65, N.mix(1.0, scree, (0.30, 0.29, 0.30, 1), "MULTIPLY"), (0.034, 0.031, 0.033, 1))
    grass = N.img(T[("aerial_grass_rock", "Diffuse")], N.vmath("SCALE", P, 0.12))[0]
    grass = N.mix(S["grass_mix"], grass, (*S["grass"], 1))
    soil = (0.12, 0.105, 0.085, 1)
    grass = N.mix(N.ss(N.noise(P, 0.035, 3)["Fac"], 0.55, 0.7), grass, soil)
    g = N.mix(N.math("MULTIPLY", talusA, N.math("ADD", 0.7, N.math("MULTIPLY", N.noise(P, 0.05, 3)["Fac"], 0.6))), grass, scree)   # talus: scree with grassy patches
    big = N.math("ADD", 0.82, N.math("MULTIPLY", N.noise(P, 0.012, 3)["Fac"], 0.4))           # 50-100 m patchiness
    g = N.mix(1.0, g, N.comb(big, big, big), "MULTIPLY")
    rc, rr = _basalt_color(N, P, Ng, T, zone_col, zone_ent, colcell, N.math("MULTIPLY", rock, 0.9), N.math("MULTIPLY", rock, 0.6))
    top_c = N.mix(N.math("MULTIPLY", zone_top, 0.6), rc, (0.085, 0.08, 0.072, 1))                                                 # lighter, dusty ledge treads
    colr = N.mix(rock, g, N.mix(zone_top, rc, top_c))
    colr = N.mix(N.attr("road"), colr, (0.11, 0.105, 0.10, 1))                                          # gravel road bench
    rough = N.math("ADD", N.math("MULTIPLY", rr, rock), N.math("MULTIPLY", 0.92, N.math("SUBTRACT", 1.0, rock)))
    h_g = N.math("MULTIPLY", N.noise(P, 2.5, 4)["Fac"], N.math("ADD", 0.04, N.math("MULTIPLY", talusA, 0.12)))
    height = N.math("ADD", N.math("MULTIPLY", h_rock, rock), N.math("MULTIPLY", h_g, N.math("SUBTRACT", 1.0, rock)))
    if rock3d: height = N.math("MULTIPLY", height, N.attr("dmask"))          # 0 on the seam with the ground mesh: no cracks
    bsdf = N.node("ShaderNodeBsdfPrincipled"); N.link(colr, bsdf.inputs["Base Color"]); N.link(rough, bsdf.inputs["Roughness"])
    out = N.node("ShaderNodeOutputMaterial")
    if near:
        d = N.node("ShaderNodeDisplacement", space="OBJECT"); N.link(height, d.inputs["Height"]); d.inputs["Midlevel"].default_value = 0.0
        d.inputs["Scale"].default_value = 1.0; N.link(d.outputs[0], out.inputs["Displacement"])
        m.displacement_method = "BOTH"
        nb = N.node("ShaderNodeBump"); nb.inputs["Strength"].default_value = 0.6
        N.link(N.img(T[("dark_rock_02", "Displacement")], N.vmath("SCALE", P, 0.45), False)[0], nb.inputs["Height"]); N.link(nb.outputs[0], bsdf.inputs["Normal"])
    else:
        nb = N.node("ShaderNodeBump"); nb.inputs["Strength"].default_value = 0.7; nb.inputs["Distance"].default_value = 1.0
        N.link(height, nb.inputs["Height"]); N.link(nb.outputs[0], bsdf.inputs["Normal"])
        m.displacement_method = "BUMP"
    sh = bsdf.outputs[0]
    if haze: sh = _haze(N, sh, sky_kw, haze)
    N.link(sh, out.inputs["Surface"])
    return m


def _boulder_material(T, haze, sky_kw):
    import bpy
    m = bpy.data.materials.new("BasaltBoulder"); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = _N(nt)
    P = N.node("ShaderNodeNewGeometry").outputs["Position"]             # world: lichen / grain do not scale with the instance
    oi = N.node("ShaderNodeObjectInfo")
    Pw = N.vmath("ADD", P, N.vmath("SCALE", oi.outputs["Random"], 97.0))     # decorrelate instances
    Ng = N.node("ShaderNodeNewGeometry").outputs["Normal"]
    det = N.img(T[("lichen_rock", "Diffuse")], N.vmath("SCALE", Pw, 0.8))[0]
    rc, rr = _basalt_color(N, Pw, Ng, T, 0.0, 1.0, oi.outputs["Random"], 0.35, 0.9)
    rc = N.mix(0.25, rc, N.mix(1.0, det, (0.9, 0.8, 0.8, 1), "MULTIPLY"))
    bsdf = N.node("ShaderNodeBsdfPrincipled"); N.link(rc, bsdf.inputs["Base Color"]); N.link(rr, bsdf.inputs["Roughness"])
    nm = N.node("ShaderNodeNormalMap"); N.link(N.img(T[("lichen_rock", "nor_gl")], N.vmath("SCALE", Pw, 0.8), False)[0], nm.inputs["Color"])
    N.link(nm.outputs[0], bsdf.inputs["Normal"])
    out = N.node("ShaderNodeOutputMaterial"); sh = bsdf.outputs[0]
    if haze: sh = _haze(N, sh, sky_kw, haze)
    N.link(sh, out.inputs["Surface"])
    return m


def _plant_material(name, c0, c1, translucent, haze, sky_kw):
    import bpy
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = _N(nt)
    oi = N.node("ShaderNodeObjectInfo"); P = N.node("ShaderNodeTexCoord").outputs["Object"]
    t = N.math("ADD", N.math("MULTIPLY", oi.outputs["Random"], 0.6), N.math("MULTIPLY", N.sep(P)[2], 0.6))
    c = N.mix(N.math("ADD", t, N.math("MULTIPLY", N.noise(P, 4.0)["Fac"], 0.3)), (*c0, 1), (*c1, 1))
    bsdf = N.node("ShaderNodeBsdfPrincipled"); N.link(c, bsdf.inputs["Base Color"]); bsdf.inputs["Roughness"].default_value = 0.8
    tr = N.node("ShaderNodeBsdfTranslucent"); N.link(c, tr.inputs[0])
    mx = N.node("ShaderNodeMixShader"); mx.inputs[0].default_value = translucent; N.link(bsdf.outputs[0], mx.inputs[1]); N.link(tr.outputs[0], mx.inputs[2])
    out = N.node("ShaderNodeOutputMaterial"); sh = mx.outputs[0]
    if haze: sh = _haze(N, sh, sky_kw, haze)
    N.link(sh, out.inputs["Surface"])
    return m


def _mesh(name, V, Fc, mat=None):
    import bpy
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V)); me.vertices.foreach_set("co", np.asarray(V, np.float32).ravel())
    Fc = np.asarray(Fc, np.int32)
    n = Fc.shape[1]
    me.loops.add(Fc.size); me.loops.foreach_set("vertex_index", Fc.ravel())
    me.polygons.add(len(Fc)); me.polygons.foreach_set("loop_start", np.arange(0, Fc.size, n, dtype=np.int32))
    me.update(); me.validate()
    if mat: me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    return o


def _grid_mesh(name, h, dx, origin, attrs, holes=(), mat=None, faces=None, offset=None):
    """Quad grid mesh; faces = optional bool mask per cell; offset = optional (ny, nx, 2) xy vertex displacement. Unused vertices dropped."""
    ny, nx = h.shape
    X, Y = _grid(h.shape, dx, origin)
    V = np.stack([X, Y, h], -1).reshape(-1, 3)
    if offset is not None: V[:, :2] += offset.reshape(-1, 2)
    idx = np.arange(ny * nx).reshape(ny, nx)
    Q = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    cx, cy = X[:-1, :-1].ravel() + dx / 2, Y[:-1, :-1].ravel() + dx / 2
    if faces is not None:
        k = faces.ravel(); Q, cx, cy = Q[k], cx[k], cy[k]
    for hl in holes:
        k = ~((cx > hl[0]) & (cx < hl[2]) & (cy > hl[1]) & (cy < hl[3])); Q, cx, cy = Q[k], cx[k], cy[k]
    used, Q = np.unique(Q, return_inverse=True); Q = Q.reshape(-1, 4)
    o = _mesh(name, V[used], Q, mat)
    for k, a in attrs.items():
        at = o.data.attributes.new(k, "FLOAT", "POINT"); at.data.foreach_set("value", a.astype(np.float32).ravel()[used])
    o.data.polygons.foreach_set("use_smooth", np.ones(len(Q), bool))
    return o


def _simple_mat(name, col, rough, haze, sky_kw):
    import bpy
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N = _N(nt)
    b = N.node("ShaderNodeBsdfPrincipled"); b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    out = N.node("ShaderNodeOutputMaterial"); sh = b.outputs[0]
    if haze: sh = _haze(N, sh, sky_kw, haze)
    N.link(sh, out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- low-poly prototypes
def _hull(name, pts, mat):
    import bpy, bmesh
    bm = bmesh.new()
    for p in pts: bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=bm.verts)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    return bpy.data.objects.new(name, me)


def _boulder_protos(mat, rng):
    """Unit-size angular blocks (convex hulls) and hexagonal column fragments; z=0 is the base."""
    out = []
    for k in range(6):
        p = rng.normal(0, 1, (22, 3)); p /= np.linalg.norm(p, axis=1)[:, None]
        p *= rng.uniform(0.75, 1.0, (22, 1)); p *= (0.55, 0.45 * rng.uniform(0.7, 1.1), 0.32 * rng.uniform(0.7, 1.2))
        p[:, 2] = np.maximum(p[:, 2], -0.12)
        out.append(_hull(f"boulder_{k}", p, mat))
    for k in range(3):   # column fragments, lying or tilted (diameter 1)
        n = rng.integers(5, 7); a = np.arange(n) * 2 * np.pi / n + rng.uniform(0, 1)
        r = 0.5 * rng.uniform(0.85, 1.0, n)
        L = rng.uniform(1.2, 2.5)
        ring = np.stack([r * np.cos(a), r * np.sin(a)], -1)
        p = np.concatenate([np.c_[np.full(n, -L / 2 + rng.uniform(0, 0.2)), ring], np.c_[np.full(n, L / 2 - rng.uniform(0, 0.4)), ring]])
        p[:, 2] += 0.35
        out.append(_hull(f"boulder_c{k}", p * 0.55, mat))
    return out


def _sage_protos(mat, rng):
    """Sagebrush: 3-5 lumpy low-poly lobes on a short trunk, ~1 unit wide, 0.8 high."""
    import bpy, bmesh
    out = []
    for k in range(4):
        bm = bmesh.new()
        for j in range(rng.integers(3, 6)):
            c = (rng.normal(0, 0.18), rng.normal(0, 0.18), rng.uniform(0.35, 0.6))
            s = rng.uniform(0.22, 0.38)
            r = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=s)
            for v in r["verts"]:
                v.co.x = v.co.x * rng.uniform(0.8, 1.2) + c[0]; v.co.y = v.co.y * rng.uniform(0.8, 1.2) + c[1]
                v.co.z = v.co.z * 0.75 * rng.uniform(0.8, 1.2) + c[2]
        bmesh.ops.create_cone(bm, cap_ends=False, segments=4, radius1=0.04, radius2=0.03, depth=0.4, matrix=__import__("mathutils").Matrix.Translation((0, 0, 0.2)))
        me = bpy.data.meshes.new(f"sage_{k}"); bm.to_mesh(me); bm.free(); me.materials.append(mat)
        for p in me.polygons: p.use_smooth = True
        out.append(bpy.data.objects.new(f"sage_{k}", me))
    return out


def _bunch_protos(mat, rng):
    """Bunchgrass tuft (bluebunch wheatgrass / cheatgrass): ~16 tapered blades from one base, height 1 unit."""
    out = []
    for k in range(3):
        V, Fc = [], []
        for b in range(16):
            az = rng.uniform(0, 2 * np.pi); lean = rng.uniform(0.15, 0.6); hgt = rng.uniform(0.6, 1.0); w = 0.025
            d = np.array([math.cos(az), math.sin(az)]); pp = np.array([-d[1], d[0]])
            base = len(V)
            for s, t in enumerate((0.0, 0.5, 1.0)):
                ctr = np.array([*(d * lean * hgt * t ** 1.6 + rng.normal(0, 0.02, 2)), hgt * t])
                ww = w * (1 - t) + 0.003
                V += [ctr + [*(pp * ww), 0], ctr - [*(pp * ww), 0]]
            Fc += [[base, base + 1, base + 3, base + 2], [base + 2, base + 3, base + 5, base + 4]]
        out.append(_mesh(f"bunch_{k}", np.array(V), Fc, mat))
    return out


def _instancer(name, protos, P, idx, rot, scl):
    """Points mesh + Geometry Nodes 'Instance on Points' (pick instance by attribute 'inst')."""
    import bpy
    col = bpy.data.collections.new(name + "_protos")   # not linked to the scene: prototypes are never rendered themselves
    for o in protos: col.objects.link(o)
    me = bpy.data.meshes.new(name); me.vertices.add(len(P)); me.vertices.foreach_set("co", P.astype(np.float32).ravel())
    a = me.attributes.new("inst", "INT", "POINT"); a.data.foreach_set("value", idx.astype(np.int32))
    a = me.attributes.new("rot", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", rot.astype(np.float32).ravel())
    a = me.attributes.new("scl", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", scl.astype(np.float32).ravel())
    o = bpy.data.objects.new(name, me)
    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    ci = ng.nodes.new("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = col
    ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    io = ng.nodes.new("GeometryNodeInstanceOnPoints"); io.inputs["Pick Instance"].default_value = True
    def na(n, t):
        x = ng.nodes.new("GeometryNodeInputNamedAttribute"); x.data_type = t; x.inputs["Name"].default_value = n; return x.outputs["Attribute"]
    L = ng.links
    L.new(gi.outputs[0], io.inputs["Points"]); L.new(ci.outputs[0], io.inputs["Instance"])
    L.new(na("inst", "INT"), io.inputs["Instance Index"]); L.new(na("rot", "FLOAT_VECTOR"), io.inputs["Rotation"])
    L.new(na("scl", "FLOAT_VECTOR"), io.inputs["Scale"]); L.new(io.outputs[0], go.inputs[0])
    mod = o.modifiers.new("inst", "NODES"); mod.node_group = ng
    return o


def _scatter(rng, dens, cell, origin, block=24):
    """Lattice-free Poisson points of density dens (per m^2, given on a grid): per 24x24-cell block, Poisson count at the
    block's max density, uniform positions over the block, then thinning by the bilinearly interpolated density."""
    ny, nx = dens.shape
    by, bx = -(-ny // block), -(-nx // block)
    d = np.zeros((by * block, bx * block)); d[:ny, :nx] = np.clip(dens, 0, None)
    dmax = d.reshape(by, block, bx, block).max(axis=(1, 3))
    n = rng.poisson(dmax * (block * cell) ** 2)
    k = np.repeat(np.arange(n.size), n.ravel())
    x = origin[0] + ((k % bx) + rng.uniform(0, 1, k.size)) * block * cell
    y = origin[1] + ((k // bx) + rng.uniform(0, 1, k.size)) * block * cell
    ok = (x <= origin[0] + (nx - 1) * cell) & (y <= origin[1] + (ny - 1) * cell)
    x, y, k = x[ok], y[ok], k[ok]
    acc = rng.uniform(0, 1, x.size) * dmax.ravel()[k] < _sample(dens, cell, origin, x, y)
    return x[acc], y[acc]


CAMJSON = os.path.join(HERE, "data", "camera.json")
LAKE_BED = -0.4          # build.py pushes water cells to this z
DRY_Z = 0.3              # no rock, shrub or any scatter where the ground is at or below lake + 0.3 m (asserted)


class Cam:
    """data/camera.json pinhole (roll ignored: |roll| < 0.5 deg). Pixel (u, v) in the 1280x853 photo frame."""
    def __init__(s, path=CAMJSON):
        j = json.load(open(path))
        s.p = np.array(j["position"], float); s.f = j["f_px"]; s.cx, s.cy = j["principal_point"]; s.W, s.H = j["image_size"]
        s.heading, s.pitch = j["heading_deg"], j["pitch_deg"]; s.sun = (j.get("sun_az_deg"), j.get("sun_el_deg"))
        hd, pt = math.radians(s.heading), math.radians(s.pitch)
        s.fwd = np.array([math.sin(hd) * math.cos(pt), math.cos(hd) * math.cos(pt), math.sin(pt)])
        s.right = np.array([math.cos(hd), -math.sin(hd), 0.0]); s.up = np.cross(s.right, s.fwd)
    def ray(s, u, v):
        d = s.f * s.fwd + (u - s.cx) * s.right - (v - s.cy) * s.up
        return d / np.linalg.norm(d)
    def project(s, x, y, z):
        r = np.stack([x - s.p[0], y - s.p[1], z - s.p[2]], -1)
        zc = r @ s.fwd
        return s.cx + s.f * (r @ s.right) / zc, s.cy - s.f * (r @ s.up) / zc, zc
    def visible(s, x, y, z, rmax=2500.0, margin=30.0):
        u, v, zc = s.project(x, y, z)
        return (zc > 1) & (u > -margin) & (u < s.W + margin) & (v > -margin) & (v < s.H + margin) & (np.hypot(x - s.p[0], y - s.p[1]) < rmax)
    def cast(s, zfun, u, v, rmax=4000.0):
        """First hit of the pixel's ray on the heightfield zfun(x, y) -> (x, y, z)."""
        d = s.ray(u, v); r = np.arange(20.0, rmax, 1.0)
        P = s.p[None] + r[:, None] * d[None]
        i = np.argmax(P[:, 2] < zfun(P[:, 0], P[:, 1]))
        assert i > 0, ("no hit", u, v)
        return P[i] - [0, 0, P[i, 2] - zfun(P[i:i + 1, 0], P[i:i + 1, 1])[0]]      # on the ground


def _sampler(patches):
    """zfun(x, y) over [(h, dx, origin), ...], first patch that contains the point wins; -1e9 outside all of them."""
    def zf(x, y):
        z = np.full(np.shape(x), np.nan)
        for h, dx, o in patches:
            ny, nx = h.shape
            m = np.isnan(z) & (x >= o[0]) & (x <= o[0] + (nx - 1) * dx) & (y >= o[1]) & (y <= o[1] + (ny - 1) * dx)
            z[m] = _sample(h, dx, o, x[m], y[m])
        return np.where(np.isnan(z), -1e9, z)             # outside the grids: nothing to hit
    return zf


def _fine_patch(cam, rect, fdx, fr):
    """2 m DEM grid over the camera wedge within fr metres (bbox, clipped to rect), straight from terrain.py's lidar levels."""
    import terrain
    hs = np.radians(cam.heading + np.linspace(-1, 1, 9) * (math.degrees(math.atan(cam.W / 2 / cam.f)) + 4))
    xs = np.r_[cam.p[0], cam.p[0] + fr * np.sin(hs)]; ys = np.r_[cam.p[1], cam.p[1] + fr * np.cos(hs)]
    x0, y0 = max(rect[0], np.floor(xs.min() / fdx) * fdx), max(rect[1], np.floor(ys.min() / fdx) * fdx)
    x1, y1 = min(rect[2], xs.max()), min(rect[3], ys.max())
    if x1 - x0 < 50 or y1 - y0 < 50: return None
    X, Y = _grid((int((y1 - y0) / fdx) + 1, int((x1 - x0) / fdx) + 1), fdx, (x0, y0))
    lv, _ = terrain.load()
    z = terrain.sample(lv, X.ravel(), Y.ravel()).reshape(X.shape)
    h = np.where(z <= terrain.WATER_EPS, LAKE_BED, z).astype(np.float32)
    del lv
    return h, (float(x0), float(y0), float(X[0, -1]), float(Y[-1, 0]))


def _polyline_dist(px, py, x, y):
    from scipy.spatial import cKDTree
    L = np.concatenate([np.linspace([px[i], py[i]], [px[i + 1], py[i + 1]], max(2, int(np.hypot(px[i + 1] - px[i], py[i + 1] - py[i]))) + 1)
                        for i in range(len(px) - 1)])
    return cKDTree(L).query(np.stack([x.ravel(), y.ravel()], -1), distance_upper_bound=60.0)[0].reshape(x.shape)


# SPEC section 4 far-shore inventory, photo pixels (1280x853)
ROAD_PX = [(u, 368.0) for u in range(212, 486, 6)]          # road bench line at y 362-372, x 215-480
POLES_PX = [(242.0, 376.0), (365.0, 376.0)]                   # utility pole bases
RIPRAP_U = [(205, 480), (560, 900)]                           # pale riprap at the waterline under the left wall / the mesa
SHRUB_U = [640, 703, 718, 988, 1008, 1036]                    # leafing shore shrubs at the waterline


def _far_shore(cam, zf, mats, rng):
    """Road polyline (world), utility poles + crossarms + wires, guard rail. Returns (road xy polyline, [objects])."""
    import bpy
    hits = np.array([cam.cast(zf, u, v) for u, v in ROAD_PX])
    hits = hits[np.hypot(hits[:, 0] - cam.p[0], hits[:, 1] - cam.p[1]) < 2500]
    assert len(hits) > 10
    zr = float(np.median(hits[:, 2]))
    objs = []
    V, Fc = [], []
    tops = []
    for u, v in POLES_PX:
        b = cam.cast(zf, u, v)
        H = 10.0; tops.append(b + [0, 0, H - 0.6])
        n0 = len(V)
        for z in (b[2] - 0.5, b[2] + H):
            r = 0.16 if z < b[2] else 0.11
            V += [b[:2] + [r * math.cos(a), r * math.sin(a)] for a in np.arange(6) * math.pi / 3]
            V[-6:] = [list(q) + [z] for q in V[-6:]]
        Fc += [[n0 + i, n0 + (i + 1) % 6, n0 + 6 + (i + 1) % 6, n0 + 6 + i] for i in range(6)]
        dirn = np.array([cam.right[0], cam.right[1]])          # crossarm across the line of sight, 2.4 m
        n0 = len(V); c = b + [0, 0, H - 0.6]
        for dz in (0.0, 0.12):
            V += [list(c + [*(dirn * -1.2), dz]), list(c + [*(dirn * 1.2), dz])]
        Fc += [[n0, n0 + 1, n0 + 3, n0 + 2]]
    objs.append(_mesh("SL_UtilityPoles", np.array(V), Fc, mats["pole"]))
    # insulators: small bright blocks on the crossarm ends of the left pole (SPEC: "the left one with a small bright insulator")
    V, Fc = [], []
    for t in tops:
        for s0 in (-1.0, 1.0):
            c = t + [*(np.array(cam.right[:2]) * s0), 0.3]
            n0 = len(V); V += [list(c + [dx_, dy_, dz_]) for dz_ in (-0.25, 0.25) for dx_, dy_ in ((-0.18, -0.18), (0.18, -0.18), (0.18, 0.18), (-0.18, 0.18))]
            Fc += [[n0 + i, n0 + (i + 1) % 4, n0 + 4 + (i + 1) % 4, n0 + 4 + i] for i in range(4)] + [[n0 + 4, n0 + 5, n0 + 6, n0 + 7]]
    objs.append(_mesh("SL_Insulators", np.array(V), Fc, mats["insul"]))
    # wires: catenary spans through the two pole tops, one more span beyond each side, 3 conductors (ribbons 6 cm)
    a, b_ = tops[0], tops[1]; dv = b_ - a
    V, Fc = [], []
    for s0 in (-0.9, 0.0, 0.9):
        off = np.array([*(np.array(cam.right[:2]) * s0), 0.3 if s0 == 0 else 0.0])
        pts = []
        for span in (-1, 0, 1):
            p0, p1 = a + dv * span, a + dv * (span + 1)
            for q in np.linspace(0, 1, 16)[:-1]:
                pts.append(p0 + (p1 - p0) * q + off - [0, 0, 4 * 1.2 * q * (1 - q)])
        n0 = len(V)
        for p in pts: V += [list(p + [0, 0, -0.03]), list(p + [0, 0, 0.03])]
        Fc += [[n0 + 2 * i, n0 + 2 * i + 2, n0 + 2 * i + 3, n0 + 2 * i + 1] for i in range(len(pts) - 1)]
    objs.append(_mesh("SL_Wires", np.array(V), Fc, mats["wire"]))
    # guard rail: a 0.35 m ribbon 0.75 m above the road, on the lake side of the road line
    side = -np.array([cam.fwd[0], cam.fwd[1]]); side /= np.linalg.norm(side)
    V, Fc = [], []
    for i, p in enumerate(hits):
        q = p[:2] + side * 3.5
        z = float(zf(np.array([q[0]]), np.array([q[1]]))[0])
        V += [[q[0], q[1], z + 0.55], [q[0], q[1], z + 0.9]]
        if i: Fc.append([2 * i - 2, 2 * i, 2 * i + 1, 2 * i - 1])
    objs.append(_mesh("SL_GuardRail", np.array(V), Fc, mats["rail"]))
    print(f"cliffs far shore: road z {zr:.1f} m over {len(hits)} hits, poles at {[tuple(np.round(t[:2])) for t in tops]}")
    return hits[:, :2], objs


def build(h, dx, origin, lod="far", region=None, season="photo", haze=None, sky_kw=None, name="Cliffs", hole=None, seed=0,
          cam="auto", fine_dx=2.0, fine_r=1500.0, rmax=2500.0, details=True, cull=True):
    import bpy, resource
    assert lod in ("far", "near") and season in SEASON, (lod, season)
    T = fetch_textures()
    S = SEASON[season]
    if cam == "auto": cam = Cam() if (os.path.exists(CAMJSON) and region is None and hole is None) else None
    rng = np.random.default_rng(seed + (7 if lod == "near" else 0))
    unit, units = find_units(h, dx)
    rect = (origin[0], origin[1], origin[0] + (h.shape[1] - 1) * dx, origin[1] + (h.shape[0] - 1) * dx)
    def unit_at(o, sh, d):
        X, Y = _grid(sh, d, o)
        return ndimage.map_coordinates(unit, [(Y - origin[1]) / dx, (X - origin[0]) / dx], order=0, mode="nearest").astype(np.int32)
    patches = []           # (h, dx, origin, holes, w, unit, near?)
    if lod == "near":
        assert region, "near LOD needs region=(x0, y0, x1, y1)"
        w = steep_weight(h, dx)
        hn = _crop_refine(h, dx, origin, region, NEAR_DX); wn = _crop_refine(w, dx, origin, region, NEAR_DX, 1)
        X, Y = _grid(hn.shape, NEAR_DX, region[:2])
        hn = hn + 0.6 * fbm(X, Y, 6.0, seed + 70, 3) * _sstep(0.0, 0.3, wn)        # sub-grid relief the DEM cannot hold
        patches.append((hn, NEAR_DX, region[:2], [], wn, unit_at(region[:2], hn.shape, NEAR_DX), True))
    else:
        holes = [hole] if hole else []
        if cam is not None and dx > 1.25 * fine_dx:
            fp = _fine_patch(cam, rect, fine_dx, fine_r)
            if fp:
                hf, fr_ = fp
                patches.append((hf, fine_dx, fr_[:2], [], steep_weight(hf, fine_dx), unit_at(fr_[:2], hf.shape, fine_dx), False))
                holes.append(fr_)
        patches.append((h, dx, origin, holes, steep_weight(h, dx), unit, False))
    zf = _sampler([(p[0], p[1], p[2]) for p in patches])
    mats = {"pole": _simple_mat("SL_PoleWood", (0.10, 0.08, 0.06), 0.8, haze, sky_kw), "insul": _simple_mat("SL_Insulator", (0.75, 0.75, 0.72), 0.3, haze, sky_kw),
            "wire": _simple_mat("SL_Wire", (0.05, 0.05, 0.05), 0.5, haze, sky_kw), "rail": _simple_mat("SL_Rail", (0.12, 0.12, 0.12), 0.5, haze, sky_kw),
            "riprap": _simple_mat("SL_Riprap", (0.30, 0.29, 0.27), 0.85, haze, sky_kw)}
    objs, road = {}, None
    if cam is not None and details and lod == "far":
        road, extra = _far_shore(cam, zf, mats, rng)
        for o in extra: objs[o.name] = o
    terr_mat = _terrain_material(T, season, lod == "near", haze, sky_kw)
    bmat = _boulder_material(T, haze, sky_kw)
    bprotos = _boulder_protos(bmat, np.random.default_rng(11))
    smat = _plant_material("Sagebrush", S["sage"], tuple(c * 1.5 for c in S["sage"]), 0.15, haze, sky_kw)
    sprotos = _sage_protos(smat, np.random.default_rng(12))
    B, SG, BG, RR = [], [], [], []                       # boulder / sage / bunchgrass / riprap points
    first, HB = None, []
    for pi, (hp, dp, op, holes, wp, up, near) in enumerate(patches):
        hb, info = benchify(hp, dp, op, up, units, seed, w=wp)
        HB.append((hb, dp, op))
        X, Y = _grid(hb.shape, dp, op)
        info["road"] = (_sstep(5.0, 3.0, _polyline_dist(road[:, 0], road[:, 1], X, Y)) if road is not None else np.zeros(hb.shape)).astype(np.float32)
        attrs = {k: info[k] for k in ("F", "tpos", "cliff", "talus", "flat", "road", "colk")}
        nm = f"{name}_{lod}" + (f"_{pi}" if len(patches) > 1 else "")
        if near:
            terr = _grid_mesh(nm, hb, dp, op, attrs, holes=holes, mat=terr_mat)
            sm = terr.modifiers.new("adaptive", "SUBSURF"); sm.subdivision_type = "SIMPLE"; sm.use_adaptive_subdivision = True
            sm.adaptive_pixel_size = 2.5
            meshes = [terr]
        else:   # TRUE 3D rock: steep cells -> own mesh, vertices pushed off the heightfield + render-time displaced geometry
            mv = ndimage.binary_dilation(info["cliff"] > 0.15, iterations=2)
            dm = np.clip((ndimage.distance_transform_edt(mv) - 1.5) / 2.0, 0, 1).astype(np.float32)
            fr_ = mv[:-1, :-1] & mv[:-1, 1:] & mv[1:, :-1] & mv[1:, 1:]
            gy, gx = np.gradient(hb.astype(np.float64), dp)
            gl = np.maximum(np.hypot(gx, gy), 1e-6)
            push = dm * (vcell(X, Y, 7.0, seed + 61)[0] - 0.5) * 1.6                   # blocky column clusters standing proud / recessed
            off = np.stack([-gx / gl * push, -gy / gl * push], -1)                       # horizontally, along the outward face normal
            terr = _grid_mesh(nm, hb, dp, op, attrs, holes=holes, mat=terr_mat, faces=~fr_)
            rock = _grid_mesh(nm + "_rock3d", hb, dp, op, {**attrs, "dmask": dm}, holes=holes, faces=fr_, offset=off,
                              mat=_terrain_material(T, season, True, haze, sky_kw, rock3d=True))
            sm = rock.modifiers.new("adaptive", "SUBSURF"); sm.subdivision_type = "SIMPLE"; sm.use_adaptive_subdivision = True
            sm.adaptive_pixel_size = 2.0
            meshes = [terr, rock]
        for o in meshes:
            o["sl_shore"] = 1                                                           # water.py wets the waterline of tagged meshes
            objs[o.name] = o
        if first is None: first = (hb, info)
        def keep(x, y, z):
            k = np.ones(x.shape, bool)
            for hl in holes: k &= ~((x > hl[0]) & (x < hl[2]) & (y > hl[1]) & (y < hl[3]))
            if cam is not None: k &= cam.visible(x, y, z, rmax) if cull else np.hypot(x - cam.p[0], y - cam.p[1]) < rmax
            return k
        def take(dens):
            x, y = _scatter(rng, dens, dp, op)
            z = _sample(hb, dp, op, x, y); k = keep(x, y, z) & (z > DRY_Z)
            return x[k], y[k], z[k]
        cl, ta, fl, tp, F = info["cliff"], info["talus"], info["flat"], info["tpos"], info["F"]
        land = (hb > 0.3) & (info["road"] < 0.5)
        below = (F < 0) & (F > -3)                      # the bench / pediment within ~3 flow thicknesses under a wall
        if near:
            dens = (2.2 * ta * (1 - cl) + 0.05 * fl * below) * land
            x, y, z = take(dens); s = np.minimum(0.12 * (1 - rng.uniform(0, 1, x.size)) ** (-1 / 1.9), 4.0)
        else:
            dens = (0.020 * ta * (1 - cl) * (1.6 - tp) + 0.03 * fl * below * (hb < 60)) * land
            x, y, z = take(dens); s = np.minimum(0.7 * (1 - rng.uniform(0, 1, x.size)) ** (-1 / 2.3), 2.5)
        s = np.minimum(s * (1.6 - 0.8 * _sample(tp, dp, op, x, y)), 2.5 if not near else 4.0)
        B.append((x, y, z - 0.18 * s, s))
        patch = np.clip(0.5 + 0.8 * fbm(X, Y, 35.0, seed + 90, 3), 0, 1)
        dens = (0.10 if near else 0.012) * (fl + 0.35 * ta) * (1 - cl) * patch * land
        x, y, z = take(dens); SG.append((x, y, z - 0.05, rng.uniform(0.45, 1.25, x.size)))
        if near:
            x, y, z = take(0.9 * (fl + 0.3 * ta) * (1 - cl) * (0.3 + patch) * land); BG.append((x, y, z - 0.03, rng.uniform(0.25, 0.55, x.size)))
        if cam is not None and lod == "far":                                          # riprap: pale blocks at the waterline
            x, y, z = take(0.6 * ((hb > DRY_Z) & (hb < 1.8) & (info["slope_deg"] > 4)).astype(float))
            u = cam.project(x, y, z)[0]
            k = np.zeros(x.shape, bool)
            for a, b in RIPRAP_U: k |= (u > a) & (u < b)
            RR.append((x[k], y[k], z[k] - 0.1, rng.uniform(0.35, 1.1, k.sum())))
        del X, Y
    zfb = _sampler(HB)                                         # the final (benchified) ground
    cat = lambda L: tuple(np.concatenate(c) for c in zip(*L))
    def inst(nm, protos, L, tilt, flat=False):
        x, y, z, s = cat(L)
        r = 0.6 * s                                          # footprint: the ground under the whole instance must be dry
        dry = np.ones(x.size, bool)
        for ox, oy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            dry &= zfb(x + ox * r, y + oy * r) > DRY_Z
        x, y, z, s = x[dry], y[dry], z[dry], s[dry]
        assert (zfb(x, y) > DRY_Z).all() and np.isfinite(z).all(), f"{nm}: instance base at or below the water line + {DRY_Z} m"
        rot = np.stack([rng.normal(0, tilt, x.size), rng.normal(0, tilt, x.size), rng.uniform(0, 2 * np.pi, x.size)], -1)
        scl = s[:, None] * (np.ones((1, 3)) if flat else rng.uniform(0.75, 1.25, (x.size, 3)))
        objs[nm] = _instancer(nm, protos, np.stack([x, y, z], -1), rng.integers(0, len(protos), x.size), rot, scl)
        return x.size
    nb = inst(f"{name}_{lod}_boulders", bprotos, B, 0.25)
    ns = inst(f"{name}_{lod}_sage", sprotos, SG, 0.08)
    msg = f"boulders {nb}  sage {ns}"
    if BG:
        gmat = _plant_material("Bunchgrass", S["bunch"], S["bunch_tip"], 0.3, haze, sky_kw)
        msg += f"  bunch {inst(f'{name}_{lod}_bunch', _bunch_protos(gmat, np.random.default_rng(13)), BG, 0.1, True)}"
    if RR:
        rmat_protos = _boulder_protos(mats["riprap"], np.random.default_rng(14))
        msg += f"  riprap {inst(f'{name}_{lod}_riprap', rmat_protos, RR, 0.3)}"
    if cam is not None and details and lod == "far":                                 # shore shrubs (leafing willows / wild rose)
        shm = _plant_material("SL_ShoreShrub", (0.20, 0.24, 0.05), (0.36, 0.40, 0.10), 0.35, haze, sky_kw)
        P = []
        for u in SHRUB_U:
            for v in np.arange(398.0, 370.0, -0.5):
                p = cam.cast(zf, u, v)
                if p[2] > DRY_Z + 0.7: P.append(p); break
        P = np.array(P); s = rng.uniform(2.5, 4.0, len(P))
        assert (zfb(P[:, 0], P[:, 1]) > DRY_Z).all(), "shore shrub in the lake"
        objs["SL_ShoreShrubs"] = _instancer("SL_ShoreShrubs", _sage_protos(shm, np.random.default_rng(15)), P - [0, 0, 0.2],
                                            rng.integers(0, 4, len(P)), np.stack([np.zeros(len(P)), np.zeros(len(P)), rng.uniform(0, 6.3, len(P))], -1),
                                            s[:, None] * np.array([[1.2, 1.2, 0.9]]))
        msg += f"  shore shrubs {len(P)}"
    for o in objs.values(): bpy.context.collection.objects.link(o)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    print(f"cliffs.build {lod}: {len(patches)} grid(s) {[p[0].shape for p in patches]} dx {[p[1] for p in patches]}, units {len(units)}, {msg}; peak RSS {peak:.2f} GB", flush=True)
    assert peak < 3.0, f"cliffs.build: process peak RSS {peak:.2f} GB >= 3 GB"
    return objs, first[0], first[1]


# ============================================================================ previews (synthetic mesa)
SUN_AZ, SUN_EL = 290.0, 30.0          # bearing from north, elevation (deg): per the lead, sun left of a north-looking camera and slightly in front, so camera-facing faces are in shade
CAM = (-60.0, -1550.0, 337.0)         # camera ~1.5 km from the mesa's front edge, on the lake shore
CAM_PITCH = -2.6                       # deg; puts the horizon at y ~380 of the 853 px photo (the lake's far shore is at 383)
CROP = (470, 255, 910, 385)            # the photo's mesa region (x0, y0, x1, y1) in the 1280x853 frame
HAZE_LV = 30000.0                     # aerial-perspective length (m), clear desert air
SKY_K, SUN_E = 0.06, 6.0             # Nishita sky radiance scale and sun irradiance (preview calibration)
PHOTO_HFOV = 64.0                     # assumed (18 mm on APS-C); the photo has no EXIF. The mesa crop spans 440 of 1280 px


def _scene(res, spp, sky_kw):
    import bpy
    from mathutils import Vector
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = spp; sc.cycles.use_denoising = True
    sc.cycles.dicing_rate = 1.0; sc.cycles.offscreen_dicing_scale = 16.0; sc.cycles.max_subdivisions = 7; sc.cycles.max_bounces = 4; sc.render.threads_mode = "FIXED"; sc.render.threads = 3
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    nt = w.node_tree; nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    for k, v in sky_kw.items(): setattr(sky, k, v)
    bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs[1].default_value = SKY_K
    out = nt.nodes.new("ShaderNodeOutputWorld"); nt.links.new(sky.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], out.inputs[0])
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sc.collection.objects.link(sun)
    sv = Vector(_sun_vec(math.degrees(sky_kw["sun_elevation"]), math.degrees(sky_kw["sun_rotation"])))   # lamp: its own vector
    sun.rotation_euler = (-sv).to_track_quat("-Z", "Y").to_euler()
    sun.data.energy = SUN_E; sun.data.angle = math.radians(0.53); sun.data.color = (1.0, 0.94, 0.86)
    return sc


def _cam(sc, loc, look, hfov, name="Cam"):
    import bpy
    from mathutils import Vector
    c = bpy.data.objects.new(name, bpy.data.cameras.new(name)); sc.collection.objects.link(c)
    c.location = loc; c.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    c.data.sensor_fit = "HORIZONTAL"; c.data.angle = math.radians(hfov); c.data.clip_start = 0.05; c.data.clip_end = 20000
    sc.camera = c
    return c


def _lake(sc, z, haze, sky_kw):
    import bpy
    o = _mesh("Lake", [(-6000, -6000, z), (6000, -6000, z), (6000, -470, z), (-6000, -470, z)], [[0, 1, 2, 3]])
    m = bpy.data.materials.new("Lake"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N = _N(nt)
    b = N.node("ShaderNodeBsdfPrincipled"); b.inputs["Base Color"].default_value = (0.02, 0.035, 0.045, 1); b.inputs["Roughness"].default_value = 0.06
    bp = N.node("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.08
    N.link(N.noise(N.vmath("MULTIPLY", N.node("ShaderNodeTexCoord").outputs["Object"], (0.3, 1.0, 1.0)), 0.8, 4)["Fac"], bp.inputs["Height"]); N.link(bp.outputs[0], b.inputs["Normal"])
    out = N.node("ShaderNodeOutputMaterial"); sh = b.outputs[0]
    if haze: sh = _haze(N, sh, sky_kw, haze)
    N.link(sh, out.inputs["Surface"]); o.data.materials.append(m); sc.collection.objects.link(o)


def _render(sc, path):
    import bpy
    sc.render.filepath = path; sc.render.image_settings.file_format = "PNG"
    import time; t = time.time(); bpy.ops.render.render(write_still=True); print("rendered", path, f"{time.time() - t:.0f}s")


def _sky_kw():
    return sky_kw_for(SUN_EL, SUN_AZ)


def _sun_vec(el, az):
    el, az = math.radians(el), math.radians(az)
    return (math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))


def sky_kw_for(el, az, aerosol=0.3):
    """Sky node settings. Blender 5.3 scattering skies read sun_elevation / sun_rotation (azimuth clockwise from north,
    radians), as sky_tod.aim(); the node's direction-vector property is ignored by them, so it is never set here."""
    return dict(sky_type="MULTIPLE_SCATTERING", sun_disc=False, sun_elevation=math.radians(el), sun_rotation=math.radians(az % 360.0),
                altitude=340.0, air_density=1.0, aerosol_density=aerosol)


def _reset():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)


def preview_far():
    from PIL import Image
    _reset()
    h, dx, origin, lake = synth_mesa(2.0)
    kw = _sky_kw()
    sc = _scene((960, 284), 48, kw)
    build(h, dx, origin, "far", season="photo", haze=HAZE_LV, sky_kw=kw, cam=None)
    _lake(sc, lake, HAZE_LV, kw)
    # the photo camera (assumed 64 deg HFOV), rendered only inside the mesa crop via a render border
    k = 960 / (CROP[2] - CROP[0])
    sc.render.resolution_x, sc.render.resolution_y = round(1280 * k), round(853 * k)
    sc.render.use_border = sc.render.use_crop_to_border = True
    sc.render.border_min_x, sc.render.border_max_x = CROP[0] / 1280, CROP[2] / 1280
    sc.render.border_min_y, sc.render.border_max_y = 1 - CROP[3] / 853, 1 - CROP[1] / 853
    look = (CAM[0], CAM[1] + 1000, CAM[2] + 1000 * math.tan(math.radians(CAM_PITCH)))
    _cam(sc, CAM, look, PHOTO_HFOV)
    p = os.path.join(OUT, "mesa_far.png"); _render(sc, p)
    ren = Image.open(p).convert("RGB")
    ref = Image.open(REF).crop(CROP).resize(ren.size, Image.LANCZOS)
    sbs = Image.new("RGB", (ren.size[0], ren.size[1] * 2 + 6), "white"); sbs.paste(ref, (0, 0)); sbs.paste(ren, (0, ren.size[1] + 6))
    sbs.save(os.path.join(OUT, "mesa_vs_photo.png"))
    # the whole photo frame, for context
    sc.render.use_border = False; sc.render.resolution_x, sc.render.resolution_y = 960, 640
    _render(sc, os.path.join(OUT, "mesa_wide.png"))


NEAR_SHOTS = {   # name: (region (x0,y0,x1,y1), camera, look-at, hfov) -- found on the synthetic mesa by _find_spots()
}


def _find_spots(h, dx, origin):
    """A sunlit cliff face whose lowest flow (the columnar one) is exposed. Returns spot xyz, outward face normal n (xy), hb, info."""
    hb, info = benchify(h, dx, origin)
    X, Y = _grid(h.shape, dx, origin)
    gy, gx = np.gradient(hb.astype(np.float64), dx)
    g = np.hypot(gx, gy) + 1e-9
    s = np.array([math.sin(math.radians(SUN_AZ)), math.cos(math.radians(SUN_AZ))])
    lit = (-gx / g) * s[0] + (-gy / g) * s[1]
    F = info["F"]
    inner = (X > X.min() + 150) & (X < X.max() - 150) & (Y > Y.min() + 150) & (Y < Y.max() - 150)
    fr = F - np.floor(F)
    score = np.where((info["cliff"] > 0.6) & (hb > 390) & (info["colk"] > 0.5) & (fr > 0.1) & (fr < 0.4) & inner, np.clip(lit, 0, 1) * (ndimage.maximum_filter(hb, 15) - ndimage.minimum_filter(hb, 15)), 0)   # tall, sunlit
    score = ndimage.uniform_filter(score, 9)
    i, j = np.unravel_index(np.argmax(score), score.shape)
    n = np.array([-gx[i, j], -gy[i, j]]) / g[i, j]
    return np.array([X[i, j], Y[i, j], hb[i, j]]), n, hb, info


NEAR_SUN = (215.0, 24.0)   # detail crops only: a raking SW sun so column / talus relief reads (the mesa tests use SUN_AZ/SUN_EL)


def preview_near():
    global SUN_AZ, SUN_EL
    SUN_AZ, SUN_EL = NEAR_SUN
    h, dx, origin, lake = synth_mesa(2.0)
    c, n, hb, info = _find_spots(h, dx, origin)
    t = np.array([-n[1], n[0]])                      # along the face
    print("colonnade spot", c, "normal", n)
    pts = np.array([c[:2], c[:2] + n * 80 + t * 45, c[:2] + n * 80 - t * 45, c[:2] - n * 15 + t * 45, c[:2] - n * 15 - t * 45])
    region = (pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max())
    kw = _sky_kw()
    shots = [  # name, camera = spot + n*a + t*b (+ eye height), look = spot + n*a' + t*b' + z
        ("near_colonnade", (45, 8, 0), (0, 0, 6), 50),
        ("near_talus", (65, -16, 4), (22, 4, -10), 55),
        ("near_lichen", (6, 1.5, 0), (0, 0, 3.0), 40),
    ]
    only = [a for a in sys.argv if a.startswith("near_")]
    for nm, co, lo, fov in shots:
        if only and nm not in only: continue
        _reset()
        sc = _scene((960, 640), 48, kw)
        build(h, dx, origin, "far", season="photo", haze=HAZE_LV, sky_kw=kw, hole=region, cam=None)
        objs, hbn, infn = build(h, dx, origin, "near", region=region, season="photo", haze=HAZE_LV, sky_kw=kw, cam=None)
        _lake(sc, lake, HAZE_LV, kw)
        sm = lambda q: float(_sample(hbn, NEAR_DX, region[:2], np.array([q[0]]), np.array([q[1]]))[0])
        cxy = c[:2] + n * co[0] + t * co[1]
        cam = (*cxy, sm(cxy) + 1.7 + co[2])
        lxy = c[:2] + n * lo[0] + t * lo[1]
        look = (*lxy, (sm(c[:2] + n * 3) if nm == "near_lichen" else c[2]) + lo[2])
        _cam(sc, cam, look, fov)
        _render(sc, os.path.join(OUT, nm + ".png"))
    if only: return
    montage()


def montage():
    from PIL import Image
    ims = [Image.open(os.path.join(OUT, n + ".png")).convert("RGB").resize((480, 320), Image.LANCZOS) for n in ("near_colonnade", "near_talus", "near_lichen")]
    m = Image.new("RGB", (480 * 3 + 12, 320), "white")
    for k, im in enumerate(ims): m.paste(im, (k * 486, 0))
    m.save(os.path.join(OUT, "near_details.png"))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    what = next((a for a in sys.argv[1:] if a in ("far", "near", "all", "montage")), "all")
    if what == "montage": montage()
    if what in ("far", "all"): preview_far()
    if what in ("near", "all"): preview_near()
