"""Basalt cliffs of Park Lake: real 1 m lidar walls, columnar jointing, talus with debris streaks, shrub-steppe scatter, far-shore road line.

INTERFACE   objs, h, info = build(h, dx, origin, lod="far", season="photo"|"july", close=None)      (called by build.py)
    h[i, j] at x = origin[0] + j dx (east), y = origin[1] + i dx (north), metres above the lake (terrain.py's world frame).
    Ground: raw lidar from cliffs_lidar.py (1 m over the walls and the mesa, 3 m over the far benches), the caller's grid h around it.
    The heights are not edited, except at the mesa's right rim (_photo_rim), so the lidar's skyline is the skyline. What is drawn where follows from the lidar's own shape:
      rock     slope > 45 deg, or a knob that stands out of its 7 m surroundings     -> basalt; risers are dark
      ledges   gentler ground between risers                                           -> grey-tan grass and dust; this is the layering
      talus    over 30 deg                                                               -> dark scree with streaks that follow the fall line
    Steep cells are their own mesh ("*_rock3d"): true geometry by adaptive subdivision, displaced along the face normal; 0 on the seam with the ground mesh, so no cracks.
    The rock is drawn in wall coordinates (metres along the cliff, height): buttresses and gullies ~7 m apart, lava tiers of 3-9 m that pinch out, in each tier its own columns
    2-4 m wide with broken tops and fallen gaps, dusty ledges, undercut feet; weak tiers are rubble. No cell pattern is cut by the leaning face, so no net can appear.
    In the colonnade (photo y 296-312: z 49-63 m on the left wall) the columns run through the tiers.
    Boulders, sagebrush, riprap, bunchgrass and shore shrubs are instanced meshes.
    close=(x, y, r): small stones, bunchgrass and displaced ground within r metres of a point, for close-up cameras.
Asserted: no instance stands where the ground is <= DRY_Z (0.3 m) at its base or at 4 footprint points; process peak RSS < 3 GB.
Point attributes on the ground meshes: rock, ledge, talus, streak, clump, colk, relief, road, and the photo-derived tint, pale, wallL, dip. Every ground mesh has obj["sl_shore"] = 1.
Sun, sky, haze, camera and render settings are the caller's. Test renders: cliffs_test.py.
Textures (Poly Haven, CC0, cached in data/cache/ph, logged in out/netlog.txt): dark_rock_02 (basalt grain), lichen_rock (boulders)."""
import math, os, json, datetime, subprocess
import numpy as np
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "cache", "ph")
OUT = os.path.join(HERE, "out", "cliffs")
REF = os.path.join(HERE, "ref", "Park_Lake_5145.jpg")
PH = {"dark_rock_02": ["Diffuse", "Displacement"], "lichen_rock": ["Diffuse", "nor_gl"]}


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

# ============================================================================ what the lidar says about each cell
def _along(h, dx, X, Y):
    """Metres along the cliff: position on the horizontal direction of the wall, taken as the nearest of 8 compass sectors of the 25 m-smoothed slope. Everything drawn on the rock is a
    function of this and of the height, so no pattern can cut a leaning face into cells."""
    gy, gx = np.gradient(ndimage.gaussian_filter(h.astype(np.float64), 25.0 / dx), dx); k = np.round(np.arctan2(gy, gx) / (np.pi / 4)).astype(int) % 8
    k = np.argmax([ndimage.uniform_filter((k == q).astype(np.float32), max(3, int(21 / dx))) for q in range(8)], 0); a = k * np.pi / 4 + 0.13
    # each patch of one direction gets the offset that makes the coordinate run on across its borders, fitted where the borders cross steep ground
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import lsqr
    lab = np.zeros(h.shape, int); n = 0
    for q in range(8):
        l, m = ndimage.label(k == q); lab += np.where(l, l + n, 0); n += m
    s = -np.sin(a) * X + np.cos(a) * Y; w = np.clip(np.hypot(*np.gradient(ndimage.gaussian_filter(h.astype(np.float64), 3.0 / dx), dx)) - 0.5, 0, 1) + 1e-3; E = []
    for p, q in ((np.s_[:, :-1], np.s_[:, 1:]), (np.s_[:-1], np.s_[1:])):
        b = lab[p] != lab[q]; E.append((lab[p][b] - 1, lab[q][b] - 1, (s[q] - s[p])[b], np.minimum(w[p], w[q])[b]))
    p, q, d, w = (np.concatenate(v) for v in zip(*E)); e = np.arange(p.size)
    off = lsqr(coo_matrix((np.r_[w, -w], (np.r_[e, e], np.r_[p, q])), (p.size, n)).tocsr(), w * d, damp=1e-6)[0]
    edge = ndimage.maximum_filter(lab, 3) != ndimage.minimum_filter(lab, 3)
    return (s + off[lab - 1]).astype(np.float32), np.clip(0.5 + ndimage.distance_transform_edt(~edge) * dx / 5, 0, 1).astype(np.float32)


def _fall_streaks(h, dx, seed, wl, length, mask):
    """Noise of wavelength wl smeared `length` metres along the fall line (line integral convolution): debris streaks, uniform in 0..1."""
    gy, gx = np.gradient(ndimage.gaussian_filter(h, 5.0 / dx), dx)
    g = np.maximum(np.hypot(gx, gy), 1e-4); gx, gy = gx / g, gy / g
    n = ndimage.gaussian_filter(np.random.default_rng(seed).normal(size=h.shape), wl / dx / 2.5)
    i0, j0 = np.nonzero(mask); acc = np.zeros(len(i0)); step = max(1.0, wl / 2) / dx
    for sgn in (-1, 1):
        i, j = i0.astype(float), j0.astype(float)
        for _ in range(int(length / 2 / step / dx)):
            c = [i, j]
            i = i + sgn * step * ndimage.map_coordinates(gy, c, order=1, mode="nearest"); j = j + sgn * step * ndimage.map_coordinates(gx, c, order=1, mode="nearest")
            acc += ndimage.map_coordinates(n, [i, j], order=1, mode="nearest")
    out = np.full(h.shape, 0.5, np.float32); out[i0, j0] = (np.argsort(np.argsort(acc)) + 0.5) / len(acc)
    return out


def analyse(h, dx, origin, seed=0, riser=45.0):
    """Per-cell attributes from the heights alone (see the module docstring)."""
    h = h.astype(np.float64)
    gy, gx = np.gradient(h, dx); sl = np.degrees(np.arctan(np.hypot(gx, gy)))
    k = max(1.0, dx)
    relief = h - ndimage.gaussian_filter(h, 3.5 * k / dx)                              # + knob / edge, - slot / hollow (metres)
    land = h > 0.3
    knob = _sstep(0.18, 0.45, relief) * _sstep(12, 24, sl)
    rock = np.maximum(_sstep(riser - 5, riser + 5, sl), knob) * land
    near_rock = ndimage.gaussian_filter((sl > 48).astype(float), 9.0 / dx)
    ledge = (1 - rock) * _sstep(0.02, 0.10, near_rock)
    talus = _sstep(28, 34, sl) * (1 - rock)
    X, Y = _grid(h.shape, dx, origin)
    m = land & (sl > 12)
    a = dict(rock=rock, ledge=ledge, talus=talus, relief=relief, slope=sl, near_rock=near_rock, flat=1 - _sstep(20, 27, sl),
             streak=_fall_streaks(h, dx, seed + 1, 5.0 * k, 90, m), clump=_fall_streaks(h, dx, seed + 2, 16.0 * k, 110, m))
    return {q: v.astype(np.float32) for q, v in a.items()}


def _grid(shape, dx, origin):
    ny, nx = shape
    return np.meshgrid(origin[0] + np.arange(nx) * dx, origin[1] + np.arange(ny) * dx)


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

# ============================================================================ materials
SEASON = {   # linear albedo
    "photo": dict(grass=(0.150, 0.123, 0.074), green=(0.066, 0.067, 0.044), sage=(0.050, 0.058, 0.040), bunch=(0.17, 0.17, 0.07), bunch_tip=(0.30, 0.25, 0.12)),
    "july": dict(grass=(0.215, 0.180, 0.118), green=(0.098, 0.096, 0.062), sage=(0.10, 0.11, 0.085), bunch=(0.36, 0.28, 0.13), bunch_tip=(0.48, 0.38, 0.20)),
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
        n = s.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP"); s._in(n, 0, x); s._in(n, 1, a); s._in(n, 2, b)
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
    def vor1(s, w, feature="F1"):   # 1D cells along w: (distance or distance to the edge, colour)
        n = s.node("ShaderNodeTexVoronoi", feature=feature, voronoi_dimensions="1D"); s._in(n, "W", w); n.inputs["Scale"].default_value = 1.0; return n.outputs
    def img(s, path, v, colour=True):
        import bpy
        im = bpy.data.images.load(path, check_existing=True)
        if not colour: im.colorspace_settings.name = "Non-Color"
        n = s.node("ShaderNodeTexImage", projection="BOX", projection_blend=0.25); n.image = im; s.link(v, n.inputs[0]); return n.outputs

def _lichen(N, P, Nrm, cover):
    """Crustose lichen: ragged crusts of 3-30 cm, mostly pale grey-green, some dull yellow-green, few orange. Returns (mask, colour)."""
    Pd = N.vmath("ADD", P, N.vmath("SCALE", N.noise(P, 6.0, 5, 0.7)["Color"], 0.16))
    v = N.voronoi(Pd, 5.0); pick = N.sep(v["Color"])
    group = N.math("MULTIPLY", N.ss(N.noise(P, 0.33, 3)["Fac"], 0.50, 0.64), N.ss(N.noise(P, 1.6, 4)["Fac"], 0.42, 0.62))      # colonies sit together, most faces are bare
    size = N.math("MULTIPLY", group, N.math("MULTIPLY", N.math("POWER", pick[2], 2.2), 0.85))
    crust = N.ss(N.math("SUBTRACT", size, v["Distance"]), 0.0, 0.10)
    speck = N.ss(N.noise(P, 42.0, 4, 0.7)["Fac"], 0.60, 0.68)
    grain = N.math("ADD", 0.45, N.math("MULTIPLY", N.noise(P, 90.0, 3, 0.7)["Fac"], 0.8))
    m = N.math("MULTIPLY", N.math("MULTIPLY", N.math("MAXIMUM", crust, N.math("MULTIPLY", N.math("MULTIPLY", speck, 0.55), group)), grain), cover, clamp=True)
    c = N.mix(N.ss(pick[0], 0.70, 0.74), (0.155, 0.165, 0.135, 1), (0.18, 0.18, 0.05, 1))
    return m, N.mix(N.ss(pick[1], 0.93, 0.95), c, (0.36, 0.13, 0.03, 1))


def _basalt(N, P, Nrm, T, tone, joint, lich, dust=0.7, varnish=0.6):
    """Basalt colour: near-black, faintly purple; `tone` (0..1, per block) sets how fresh the face is, `joint` (0..1) darkens cracks."""
    det = N.vmath("DOT_PRODUCT", N.img(T[("dark_rock_02", "Diffuse")], N.vmath("SCALE", P, 0.45))[0], (0.33, 0.33, 0.33))
    det = N.math("ADD", 0.35, N.math("MULTIPLY", det, 0.65 / 0.075))                                  # grain around 1
    c = N.mix(tone, (0.014, 0.012, 0.013, 1), (0.082, 0.071, 0.066, 1))
    c = N.mix(N.math("MULTIPLY", N.ss(N.noise(P, 0.11, 4)["Fac"], 0.50, 0.68), 0.65), c, (0.110, 0.064, 0.045, 1))   # oxidised red-brown patches
    c = N.mix(N.math("MULTIPLY", N.ss(N.sep(Nrm)[2], 0.45, 0.85), dust), c, (0.125, 0.112, 0.090, 1))               # dust on up-facing breaks
    c = N.mix(1.0, c, N.comb(det, det, det), "MULTIPLY")
    wash = N.ss(N.noise(N.vmath("MULTIPLY", P, (1.0, 1.0, 0.06)), 0.8, 4)["Fac"], 0.52, 0.66)
    c = N.mix(N.math("MULTIPLY", wash, varnish), c, (0.018, 0.014, 0.013, 1))                                           # desert varnish, hanging streaks
    lm, lc = _lichen(N, P, Nrm, lich)
    c = N.mix(N.math("MULTIPLY", joint, 0.85), N.mix(lm, c, lc), (0.008, 0.007, 0.007, 1))
    return c, N.math("SUBTRACT", 0.88, N.math("MULTIPLY", wash, 0.3))


def _ground_material(T, season, displaced, wall):
    """One material for every ground mesh. displaced=True: true displacement (rock3d, and the ground of a close-up).
    wall: unit xy direction out of the columnar wall."""
    import bpy
    m = bpy.data.materials.new("Basalt" + ("3D" if displaced else "")); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = _N(nt); S = SEASON[season]
    mul, add, sub = (lambda a, b, o=o: N.math(o, a, b) for o in ("MULTIPLY", "ADD", "SUBTRACT"))
    P = N.node("ShaderNodeTexCoord").outputs["Object"]; X = N.sep(P); Ng = N.node("ShaderNodeNewGeometry").outputs["True Normal"]
    rock, ledge, talus, streak, clump, colk, relief = (N.attr(k) for k in ("rock", "ledge", "talus", "streak", "clump", "colk", "relief"))
    # ---- rock relief (m), in wall coordinates: metres along the cliff and height. Lava flows make tiers of 3-9 m that pinch out; each tier has its own columns (blocky, 1-4 m
    # wide, split by thinner ones), broken off at uneven heights, with fallen gaps, a ledge on top and an undercut foot. Weak tiers are rubbly instead of columnar
    n01 = lambda v: sub(v, 0.5)
    arc = N.attr("arc"); zt = add(sub(X[2], N.attr("dip")), add(mul(n01(N.noise(P, 0.022, 4, 0.6)["Fac"]), 19.0), mul(n01(N.noise(P, 0.30, 3, 0.6)["Fac"]), 1.6)))
    ok = N.attr("arcok"); lean0 = add(arc, mul(n01(N.noise(N.vmath("MULTIPLY", P, (1.0, 1.0, 0.5)), 0.07, 4, 0.6)["Fac"]), 13.0))
    w0 = add(mul(lean0, 1 / 9.0), mul(n01(N.noise(N.comb(mul(arc, 1 / 38.0), mul(X[2], 1 / 90.0), 0.0), 1.0, 2)["Fac"]), 3.2)); r0 = N.sep(N.vor1(w0)["Color"]); e0 = N.vor1(w0, "DISTANCE_TO_EDGE")["Distance"]; deep = N.ss(N.noise(N.vmath("MULTIPLY", P, (1.0, 1.0, 1.4)), 0.055, 3, 0.6)["Fac"], 0.40, 0.60); g0 = add(mul(N.ss(e0, 0.0, 0.10), deep), sub(1.0, deep))      # buttresses 4-12 m wide with gullies between them, through all tiers
    zt = add(zt, mul(n01(r0[1]), 4.6))                                                                # each buttress has its ledges at its own height
    tc = N.comb(mul(arc, 1 / 85.0), mul(zt, 1 / TIER), 0.0); tv = N.voronoi(tc, 1.0, "F1", "2D", 0.85); tr = N.sep(tv["Color"]); v = sub(mul(zt, 1 / TIER), N.sep(tv["Position"])[1]); some = N.ss(N.noise(P, 0.075, 4, 0.6)["Fac"], 0.36, 0.60)   # v: -0.5 foot .. 0.5 top of the tier
    tfade = N.ss(N.voronoi(tc, 1.0, "DISTANCE_TO_EDGE", "2D", 0.85)["Distance"], 0.0, 0.07)
    colm = N.math("MAXIMUM", colk, mul(N.ss(add(tr[0], mul(n01(N.noise(P, 0.05, 2)["Fac"]), 0.5)), 0.30, 0.50), 0.95)); colm = mul(colm, ok); rub = sub(1.0, colm)      # how columnar
    lean = add(arc, add(mul(n01(N.noise(N.vmath("MULTIPLY", P, (1.0, 1.0, 0.35)), 0.16, 3)["Fac"]), 1.8), mul(mul(zt, n01(tr[2])), 0.10)))      # columns lean and wander a little
    re = sub(1.0, N.math("GREATER_THAN", colk, 0.5))                                                      # in the colonnade the columns run through
    w1, w2 = add(mul(lean, N.math("DIVIDE", 1.0, add(1.9, mul(mul(tr[1], 2.0), re)))), mul(mul(tr[2], 57.0), re)), add(mul(lean, 1 / 0.8), mul(mul(tr[1], 91.0), re))
    c1, c2 = N.vor1(w1), N.vor1(w2); r1, r2 = N.sep(c1["Color"]), N.sep(c2["Color"]); e1, e2 = N.vor1(w1, "DISTANCE_TO_EDGE")["Distance"], N.vor1(w2, "DISTANCE_TO_EDGE")["Distance"]
    crumb = N.noise(P, 0.9, 5, 0.62)["Fac"]; broken = N.ss(add(v, add(mul(n01(crumb), 0.22), mul(r2[1], 0.10))), add(0.02, mul(r1[0], 0.42)), add(0.10, mul(r1[0], 0.42)))      # above its own height a column is gone
    gap = mul(mul(N.ss(r1[1], 0.80, 0.84), N.ss(add(v, mul(n01(crumb), 0.2)), sub(mul(r1[2], 0.5), 0.35), sub(mul(r1[2], 0.5), 0.25))), sub(1.0, broken))                      # and some fell out altogether
    foot_ = N.ss(add(v, mul(n01(crumb), 0.15)), -0.24, -0.40)
    cut = N.math("FRACT", N.math("DIVIDE", add(zt, mul(r1[0], 5.0)), add(1.1, mul(r1[2], 1.6)))); j_h = mul(N.ss(N.math("ABSOLUTE", n01(cut)), 0.46, 0.495), colm)   # cross joints, each column at its own heights
    g1, g2 = N.ss(e1, 0.0, 0.05), N.ss(e2, 0.0, 0.10)
    h_col = sub(sub(add(mul(add(0.35, mul(r1[2], 1.0)), g1), mul(mul(add(0.3, mul(r2[0], 0.7)), g2), 0.28)), mul(broken, 1.15)), add(mul(gap, 1.0), mul(j_h, 0.05)))
    h_rub = add(mul(N.noise(N.vmath("MULTIPLY", P, (1.0, 1.0, 1.7)), 0.45, 6, 0.6)["Fac"], 1.7), sub(mul(r1[2], 0.35), mul(broken, 0.5)))
    h_rock = add(add(mul(h_col, colm), mul(h_rub, rub)), sub(add(mul(mul(mul(tr[1], tfade), 1.2), sub(1.0, mul(colk, 0.75))), mul(mul(r0[0], g0), 2.0)), mul(mul(mul(foot_, some), 0.8), sub(1.0, mul(colk, 0.8)))))
    h_rock = add(mul(h_rock, add(0.3, mul(ok, 0.7))), add(mul(N.noise(P, 2.3, 6, 0.65)["Fac"], 0.20), mul(N.noise(P, 14.0, 5, 0.6)["Fac"], 0.025)))
    fresh = N.ss(N.noise(P, 0.35, 3)["Fac"], 0.35, 0.60)                                                  # cracks show here and close up there
    joint = N.math("MAXIMUM", mul(mul(add(mul(N.ss(e1, 0.05, 0.0), 0.8), mul(N.ss(e2, 0.06, 0.0), 0.35)), colm), fresh), N.math("MAXIMUM", mul(gap, 0.6), add(mul(mul(foot_, some), 0.22), mul(mul(mul(N.ss(e0, 0.07, 0.0), deep), ok), 0.40))))
    tread = mul(N.ss(add(v, mul(n01(crumb), 0.25)), 0.24, 0.40), mul(some, sub(0.75, mul(colk, 0.45))))                 # ledge on top of the tier: dust, dry grass, sky light
    tone = add(add(add(0.0, mul(r0[2], 0.25)), mul(tr[1], 0.28)), add(mul(mul(r1[0], colm), 0.34), add(mul(mul(r2[2], colm), 0.10), mul(N.ss(crumb, 0.35, 0.65), 0.18))))
    tint, wallL = N.attr("tint"), N.attr("wallL"); red, dark = N.math("MAXIMUM", tint, 0.0), N.math("MAXIMUM", mul(tint, -1.0), 0.0)
    zs = add(sub(X[2], N.attr("dip")), mul(sub(N.noise(P, 0.045, 4, 0.6)["Fac"], 0.5), 6.0)); seam = lip = 0.0
    for z0 in BEDS_Z:                                                                                          # dark recessed seam, pale ledge on top of the next bed
        seam = N.math("MAXIMUM", seam, N.ss(N.math("ABSOLUTE", sub(zs, z0)), 2.0, 0.3)); lip = N.math("MAXIMUM", lip, N.ss(N.math("ABSOLUTE", sub(zs, z0 - 2.6)), 1.3, 0.5))
    brk = mul(N.ss(N.noise(P, 0.06, 4)["Fac"], 0.38, 0.54), wallL); off = add(0.55, mul(rock, 0.45)); seam, lip = mul(mul(seam, brk), off), mul(mul(lip, brk), off)      # broken along the wall, faint where grass and scree cover them
    rimL = mul(N.ss(zs, 101.0, 108.0), wallL); tone = add(mul(mul(tone, sub(1.0, mul(dark, 0.6))), sub(1.0, mul(sub(wallL, rimL), 0.45))), mul(rimL, 0.22))
    rc, rr = _basalt(N, P, Ng, T, tone, joint, 0.35, 0.7, 0.35)
    rc = N.mix(mul(mul(rimL, sub(1.0, mul(joint, 0.8))), add(0.30, mul(N.ss(N.noise(P, 0.14, 5, 0.65)["Fac"], 0.38, 0.60), 0.50))), rc, (0.120, 0.116, 0.098, 1))      # the left wall's rim is pale, weathered
    rc = N.mix(mul(red, N.ss(N.noise(P, 0.16, 4)["Fac"], 0.26, 0.50)), rc, N.mix(tone, (0.058, 0.032, 0.023, 1), (0.200, 0.115, 0.076, 1)))
    rc = N.mix(mul(mul(tread, sub(1.0, dark)), N.ss(N.noise(P, 0.35, 4)["Fac"], 0.28, 0.50)), rc, (*[0.5 * (p + q) for p, q in zip(S["grass"], S["green"])], 1))
    # ---- ground: stones, grass, green patches
    Pr = N.vmath("ADD", P, N.vmath("SCALE", N.noise(P, 1.7, 5, 0.7)["Color"], 0.7))                  # ragged, not tiled
    st, ste = N.voronoi(Pr, 1 / 0.45, "F1"), N.voronoi(Pr, 1 / 0.45, "DISTANCE_TO_EDGE")["Distance"]
    big = N.voronoi(P, 1 / 1.9, "F1"); str_, bigr = N.sep(st["Color"]), N.sep(big["Color"])
    mid = N.noise(P, 0.42, 3, 0.6)["Fac"]                                                                         # 1-3 m: the finest thing a photo pixel resolves
    stone = mul(add(0.10, add(mul(str_[0], 0.6), mul(bigr[0], 0.9))), N.ss(mid, 0.28, 0.66)); stone = add(mul(stone, 1.45), 0.18)
    stone = N.math("ADD", mul(stone, sub(1.0, mul(talus, 0.35))), mul(talus, 0.27))                         # a slide of small stones reads as one tone from here
    scree = N.mix(1.0, (0.037, 0.034, 0.037, 1), N.comb(stone, stone, stone), "MULTIPLY")
    scree = N.mix(mul(N.ss(ste, 0.05, 0.0), 0.3), scree, (0.012, 0.011, 0.012, 1))
    tuft = N.noise(P, 0.55, 5, 0.7)["Fac"]; patch = N.noise(P, 0.045, 4, 0.6)["Fac"]
    gr = N.mix(1.0, (*S["grass"], 1), N.mix(N.ss(tuft, 0.30, 0.70), (0.35, 0.36, 0.37, 1), (1.62, 1.58, 1.48, 1)), "MULTIPLY")
    gr = N.mix(mul(N.ss(patch, 0.48, 0.64), 0.75), gr, (*S["green"], 1))
    gr = N.mix(N.ss(N.math("ADD", tuft, mul(bigr[1], 0.18)), 0.70, 0.76), gr, scree)                          # stones showing through
    mott = N.noise(P, 0.16, 4, 0.6)["Fac"]                                                                       # 3-8 m patches
    fan = add(add(mul(clump, 0.55), mul(streak, 0.20)), add(mul(patch, 0.35), mul(N.ss(X[2], 12.0, 60.0), 0.30)))   # broad fans down the slope: bare purple-dark scree low down, more grass between them higher up
    veg = mul(N.ss(add(fan, mul(n01(mott), 0.5)), 0.66, 0.98), 0.85)
    dot = N.voronoi(N.vmath("ADD", P, N.vmath("SCALE", N.noise(P, 0.8, 3)["Color"], 0.8)), 1 / 4.5, "F1", "3D"); dotr = N.sep(dot["Color"])
    scrub = mul(N.ss(dot["Distance"], add(0.08, mul(dotr[0], 0.17)), add(0.02, mul(dotr[0], 0.12))), N.ss(add(dotr[1], mul(veg, 0.4)), 0.50, 0.55))   # scattered dark bushes
    ta = N.mix(mul(N.ss(streak, 0.80, 1.0), 0.18), scree, N.mix(1.0, (0.095, 0.088, 0.078, 1), N.comb(stone, stone, stone), "MULTIPLY"))
    ta = N.mix(1.0, ta, N.mix(N.ss(mott, 0.30, 0.70), (0.84, 0.84, 0.86, 1), (1.20, 1.18, 1.14, 1)), "MULTIPLY")
    slope = S["green"] if season == "photo" else [0.35 * p + 0.45 * q for p, q in zip(S["green"], S["grass"])]      # July: dry
    ta = N.mix(veg, ta, N.mix(N.ss(tuft, 0.35, 0.65), (*[c * 0.75 for c in slope], 1), (*[c * 1.25 for c in slope], 1))); ta = N.mix(mul(scrub, 0.75), ta, (*[c * 0.32 for c in S["green"]], 1))
    g = N.mix(talus, gr, ta)
    g = N.mix(mul(mul(N.ss(relief, -0.10, -0.60), 0.6), sub(1.0, talus)), g, (*[c * 0.5 for c in S["green"]], 1))                      # hollows are greener and darker
    g = N.mix(N.attr("pale"), g, N.mix(1.0, g, (2.3, 2.25, 2.2, 1), "MULTIPLY"))                          # far treads: bare dry grass
    c = N.mix(rock, g, rc); c = N.mix(mul(seam, 0.5), N.mix(mul(lip, 0.4), c, (0.105, 0.095, 0.072, 1)), (0.012, 0.011, 0.012, 1)); c = N.mix(N.attr("road"), c, (0.085, 0.082, 0.080, 1))
    h_g = add(mul(sub(mul(str_[0], 0.22), mul(N.ss(ste, 0.08, 0.0), 0.12)), add(0.15, mul(talus, 0.50))), mul(N.noise(P, 1.1, 5, 0.65)["Fac"], sub(0.22, mul(talus, 0.08))))
    if displaced: h_g = add(mul(sub(N.noise(P, 0.9, 6, 0.6)["Fac"], 0.5), 0.25), add(mul(sub(N.noise(P, 9.0, 5, 0.6)["Fac"], 0.5), 0.05), mul(N.ss(N.voronoi(Pr, 40.0)["Distance"], 0.75, 0.15), 0.008)))     # close up the stones are real meshes
    height = add(mul(h_rock, rock), mul(h_g, sub(1.0, rock)))
    bsdf = N.node("ShaderNodeBsdfPrincipled"); N.link(c, bsdf.inputs["Base Color"]); N.link(add(mul(rr, rock), mul(0.92, sub(1.0, rock))), bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.3
    out = N.node("ShaderNodeOutputMaterial"); N.link(bsdf.outputs[0], out.inputs["Surface"])
    b = N.node("ShaderNodeBump")
    if displaced:
        d = N.node("ShaderNodeVectorDisplacement", space="OBJECT"); d.inputs["Midlevel"].default_value = 0.0; d.inputs["Scale"].default_value = 1.0
        ns = N.node("ShaderNodeNewGeometry").outputs["Normal"]; hor = N.vmath("MULTIPLY", ns, (1.0, 1.0, 0.0))
        side = N.vmath("SCALE", hor, N.math("DIVIDE", 1.0, N.math("MAXIMUM", N.vmath("LENGTH", hor), 0.35)))         # rock moves straight out of the wall, full depth up to the brink: sharp tops, and the skyline stays
        flat = N.vmath("SCALE", N.vmath("ADD", N.vmath("SCALE", side, rock), N.vmath("SCALE", ns, sub(1.0, rock))), mul(height, N.attr("dmask")))
        N.link(flat, d.inputs["Vector"]); N.link(d.outputs[0], out.inputs["Displacement"]); m.displacement_method = "BOTH"
        b.inputs["Strength"].default_value = 0.6; b.inputs["Distance"].default_value = 0.05
        N.link(N.img(T[("dark_rock_02", "Displacement")], N.vmath("SCALE", P, 0.45), False)[0], b.inputs["Height"])
    else:
        b.inputs["Strength"].default_value = 0.9; b.inputs["Distance"].default_value = 1.0; N.link(height, b.inputs["Height"]); m.displacement_method = "BUMP"
    N.link(b.outputs[0], bsdf.inputs["Normal"])
    return m


def _boulder_material(T, tone=(0.15, 0.75), dust=0.35):
    import bpy
    m = bpy.data.materials.new("BasaltBoulder"); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = _N(nt)
    oi = N.node("ShaderNodeObjectInfo").outputs["Random"]; g = N.node("ShaderNodeNewGeometry")
    scl = N.node("ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="scl").outputs["Vector"]
    P = N.vmath("ADD", N.vmath("MULTIPLY", N.node("ShaderNodeTexCoord").outputs["Object"], scl), N.vmath("SCALE", (1.0, 0.7, 0.4), N.math("MULTIPLY", oi, 97.0)))   # the stone's own frame, in metres
    c, r = _basalt(N, P, g.outputs["Normal"], T, N.math("ADD", tone[0], N.math("MULTIPLY", oi, tone[1])), 0.0, 0.9, dust, 0.0)
    det = N.img(T[("lichen_rock", "Diffuse")], N.vmath("SCALE", P, 0.8))[0]
    b = N.node("ShaderNodeBsdfPrincipled"); N.link(N.mix(0.2, c, N.mix(1.0, det, (0.7, 0.62, 0.6, 1), "MULTIPLY")), b.inputs["Base Color"]); N.link(r, b.inputs["Roughness"])
    n = N.node("ShaderNodeNormalMap"); N.link(N.img(T[("lichen_rock", "nor_gl")], N.vmath("SCALE", P, 0.8), False)[0], n.inputs["Color"]); N.link(n.outputs[0], b.inputs["Normal"])
    bp = N.node("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.8; bp.inputs["Distance"].default_value = 0.04; N.link(n.outputs[0], bp.inputs["Normal"])
    N.link(N.noise(P, 5.0, 8, 0.65)["Fac"], bp.inputs["Height"]); N.link(bp.outputs[0], b.inputs["Normal"])
    N.link(b.outputs[0], N.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


def _plant_material(name, c0, c1, translucent):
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
    N.link(sh, out.inputs["Surface"])
    return m

def _simple_mat(name, col, rough):
    import bpy
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N = _N(nt)
    b = N.node("ShaderNodeBsdfPrincipled"); b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    out = N.node("ShaderNodeOutputMaterial"); sh = b.outputs[0]
    N.link(sh, out.inputs["Surface"])
    return m

# ============================================================================ meshes and instancing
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
        k = ~((cx - dx / 2 > hl[0]) & (cx + dx / 2 < hl[2]) & (cy - dx / 2 > hl[1]) & (cy + dx / 2 < hl[3])); Q, cx, cy = Q[k], cx[k], cy[k]
    used, Q = np.unique(Q, return_inverse=True); Q = Q.reshape(-1, 4)
    o = _mesh(name, V[used], Q, mat)
    for k, a in attrs.items():
        at = o.data.attributes.new(k, "FLOAT", "POINT"); at.data.foreach_set("value", a.astype(np.float32).ravel()[used])
    o.data.polygons.foreach_set("use_smooth", np.ones(len(Q), bool))
    return o

def _hull(name, pts, mat):
    import bpy, bmesh
    bm = bmesh.new()
    for p in pts: bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=bm.verts)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")         # points inside the hull
    bmesh.ops.dissolve_limit(bm, angle_limit=0.12, verts=bm.verts, edges=bm.edges); bmesh.ops.triangulate(bm, faces=bm.faces)
    for _ in range(3): bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if e.calc_length() > 0.10], cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    v = np.array([q.co for q in bm.verts]); d = sum(np.sin(v @ (np.random.default_rng(q).normal(0, 9.0 + 5 * q, (3, 3))) + q) / (1 + q) for q in range(3))
    for q, o in zip(bm.verts, d): q.co += q.normal * float(o[0]) * 0.012 - q.normal * (0.03 if max(e.calc_face_angle(0.0) for e in q.link_edges) > 0.45 else 0.0)   # worn edges, uneven faces
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    return bpy.data.objects.new(name, me)

def _boulder_protos(mat, rng, tall=1.0):
    """Unit-size angular blocks (convex hulls) and hexagonal column fragments; z=0 is the base."""
    out = []
    for k in range(6):
        p = rng.normal(0, 1, (22, 3)); p /= np.linalg.norm(p, axis=1)[:, None]
        p *= rng.uniform(0.75, 1.0, (22, 1)); p *= (0.55, 0.45 * rng.uniform(0.7, 1.1), 0.32 * tall * rng.uniform(0.7, 1.2))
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
    """Sagebrush, 1 unit wide and ~0.8 high: 60 twigs fanning out of the base into a lumpy crown, each ending in a tuft of small grey leaves."""
    out = []
    for k in range(4):
        lob = np.c_[rng.normal(0, 0.20, (5, 2)), rng.uniform(0.35, 0.60, 5)]; V, Fc = [], []
        for t in range(60):
            d = rng.normal(size=3); d[2] = abs(d[2]) * 0.9 - 0.1; tip = lob[rng.integers(5)] + d / np.linalg.norm(d) * rng.uniform(0.12, 0.24); foot = np.r_[rng.normal(0, 0.03, 2), 0.0]
            w = np.array([0.008, 0, 0]); V += [foot - w, foot + w, tip + w / 3, tip - w / 3]
            L = tip + rng.normal(0, 0.045, (26, 3)); a = rng.normal(size=(26, 3)); a /= np.linalg.norm(a, axis=1)[:, None]; b = np.cross(a, rng.normal(size=(26, 3))); b /= np.linalg.norm(b, axis=1)[:, None]
            for c, p, q in zip(L, a * 0.034, b * 0.011): V += [c - p, c + q, c + p, c - q]
        V = np.array(V); V[:, 2] = np.maximum(V[:, 2], 0.0)
        out.append(_mesh(f"sage_{k}", V, np.arange(len(V)).reshape(-1, 4), mat))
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

# ============================================================================ the photo camera and the far shore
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

POLES_PX = [(242.0, 376.0), (365.0, 376.0)]                   # utility pole bases, photo pixels (1280x853)
RIPRAP_U = [(205, 480), (560, 900)]                           # pale stones on the road's lake edge under the left wall / the mesa
SHRUB_U = [640, 703, 718, 988, 1008, 1036]                    # leafing shore shrubs at the waterline
TIER = 6.5               # m, mean height of a tier of columns
BEDS_Z = (105.5, 95.5, 80.0, 75.8, 71.8, 65.0)               # dark seams in the left wall, m: photo rows 231, 245, 266, 273, 278, 288 at x 215-300 ray-cast on the lidar
COLONNADE = ((265, 440), (49.0, 63.0))                        # photo columns u, elevations z (m) of the one columnar band (photo y 296-312)


def _far_shore(cam, zf, mats):
    """Utility poles with crossarms, insulators and wires, ray-cast from the photo. The line at photo y 365 is the wire."""
    import bpy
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
    for t in tops[:1]:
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
    return objs


RIM = [(783, 281.3), (789.8, 282.2), (790.3, 286.8), (793.8, 290.8), (795, 291.2), (800, 289.6), (805, 288.3), (819.3, 288.0), (819.6, 293.6), (822.8, 295.6), (824.1, 301.8), (830, 305.0), (838.5, 310.6)]


def _photo_rim(h, rect, cam):
    """The one place where the lidar is edited: the mesa's right end, whose crisp corners (notch, flat block, vertical end) the 1 m grid rounds off. Cells above the photo's outline RIM are
    lowered to it, the crest is raised to it. Photo pixels -> metres at each cell's own distance."""
    h = h.copy(); X, Y = _grid(h.shape, 1.0, rect[:2]); u, v, zc = cam.project(X, Y, h); U, V = np.array(RIM).T
    m = (h > 60) & (zc > 700) & (u > U[0]) & (u < U[-1]); i, j = np.nonzero(m); assert i.size > 500, i.size
    vt = np.interp(u[i, j], U, V); d0 = (v[i, j] - vt) * zc[i, j] / cam.f; z = h[i, j] + np.minimum(d0, 0.0); vv = np.maximum(v[i, j], vt)
    b = np.floor((u[i, j] - U[0]) / 0.5).astype(int); top = np.full(b.max() + 1, 1e9); np.minimum.at(top, b, vv)
    up = np.clip((top[b] - vt) * zc[i, j] / cam.f, 0, 4.0) * (vv < top[b] + 1.2); h[i, j] = z + up
    print(f"photo rim: {i.size} cells, lowered by up to {-d0.min():.1f} m, raised by up to {up.max():.1f} m"); assert -d0.min() < 14 and up.max() < 4
    return h


def build(h, dx, origin, lod="far", season="photo", close=None, seed=0, rmax=2500.0, cull=True):
    import bpy, resource
    import cliffs_lidar
    assert lod == "far" and season in SEASON, (lod, season)
    T, S, cam, rng = fetch_textures(), SEASON[season], Cam(), np.random.default_rng(seed)
    hf, rect = cliffs_lidar.load(); hf = _photo_rim(np.where(hf <= 0.03, LAKE_BED, hf).astype(np.float32), rect, cam)
    hb, rb = cliffs_lidar.load("cliffs_far_3m"); hb = np.where(hb <= 0.03, LAKE_BED, hb).astype(np.float32)
    patches = [(hf, 1.0, rect[:2], []), (hb, 3.0, rb[:2], []), (h, dx, origin, [rect, rb])]                 # (heights, spacing, origin, holes)
    zf = _sampler([p[:3] for p in patches])
    mats = {"pole": _simple_mat("SL_PoleWood", (0.30, 0.27, 0.23), 0.8), "insul": _simple_mat("SL_Insulator", (0.75, 0.75, 0.72), 0.3),
            "wire": _simple_mat("SL_Wire", (0.18, 0.18, 0.18), 0.5), "riprap": _simple_mat("SL_Riprap", (0.33, 0.32, 0.30), 0.85)}
    iw, jw = np.nonzero((hf > COLONNADE[1][0]) & (hf < COLONNADE[1][1])); uw = cam.project(rect[0] + jw, rect[1] + iw, hf[iw, jw])[0]; k = (uw > COLONNADE[0][0]) & (uw < COLONNADE[0][1]) & (rect[1] + iw < cam.p[1])
    gy, gx = np.gradient(ndimage.gaussian_filter(hf, 4.0)); g = np.hypot(gx, gy)[iw[k], jw[k]] > 1.0; assert g.sum() > 200
    wall = -np.array([gx[iw[k], jw[k]][g].mean(), gy[iw[k], jw[k]][g].mean()]); wall = tuple(float(v) for v in wall / np.linalg.norm(wall))
    print("columnar wall faces azimuth %.0f deg" % (math.degrees(math.atan2(wall[0], wall[1])) % 360))
    gmat, rmat = _ground_material(T, season, False, wall), _ground_material(T, season, True, wall)
    objs = {o.name: o for o in _far_shore(cam, zf, mats)}
    L = {k: [] for k in ("boulders", "rubble", "sage", "riprap", "bunch")}
    infos = []
    for pi, (hp, dp, op, holes) in enumerate(patches):
        far = dp == 3.0; a = analyse(hp, dp, op, seed, 27.0 if far else 45.0); infos.append(a)            # low risers are smeared to ~30 deg on the 3 m grid
        X, Y = _grid(hp.shape, dp, op); u = cam.project(X, Y, hp)[0]; lakeside = (Y - cam.p[1] < 0)
        (u0, u1), (z0, z1) = COLONNADE
        a["colk"] = (_sstep(u0 - 25, u0 + 10, u) * _sstep(u1 + 25, u1 - 10, u) * _sstep(z0 - 1.5, z0, hp) * _sstep(z1 + 1.5, z1, hp) * lakeside * (dp == 1.0)).astype(np.float32)
        # painted from the photo: dark band under the mesa rim (-), its red-brown lit left end (+), pale far treads, the left wall's bed level
        near = lakeside * (dp == 1.0) * (hp > 66)
        a["tint"] = ((_sstep(505, 525, u) * _sstep(625, 590, u) - 0.9 * _sstep(585, 620, u) * _sstep(880, 850, u)) * near).astype(np.float32)
        a["pale"] = (np.ones(hp.shape) if far else 0.7 * _sstep(850, 880, u) * lakeside).astype(np.float32)
        a["wallL"] = (_sstep(20, 60, u) * _sstep(440, 330, u) * lakeside * (dp == 1.0) * (a["slope"] > 20)).astype(np.float32)
        a["dip"] = (0.065 * (np.clip(u, 0, 480) - 258)).astype(np.float32)
        wat = ndimage.distance_transform_edt(hp > 0.3) * dp if (hp <= 0.3).any() else np.full(hp.shape, 1e3)
        a["road"] = (_sstep(9, 6, a["slope"]) * _sstep(4, 6, wat) * _sstep(19, 16, wat) * (hp > 1.2) * (hp < 6)).astype(np.float32)   # the lidar's own road bench
        mv = ndimage.binary_dilation((a["slope"] > 45) & (hp > 0.5), iterations=2)
        if cull: mv &= cam.visible(X, Y, hp, 1e4, 60.0)                          # steep ground outside the photo's view keeps the lidar shape with bump only
        dm = np.clip((ndimage.distance_transform_edt(mv) - 1.0) / 1.5, 0, 1).astype(np.float32)
        fr = mv[:-1, :-1] & mv[:-1, 1:] & mv[1:, :-1] & mv[1:, 1:]
        bed = ndimage.binary_erosion(hp <= 0.03, iterations=max(2, int(6 / dp))); bed = bed[:-1, :-1] & bed[1:, 1:]      # lake bed > 6 m from the shore: under the opaque water, not built
        a["arc"], a["arcok"] = _along(hp, dp, X, Y)
        at = {k: a[k] for k in ("arc", "arcok", "rock", "ledge", "talus", "streak", "clump", "colk", "relief", "road", "tint", "pale", "wallL", "dip")}
        nm = f"Cliffs_far_{pi}"
        rk = _grid_mesh(nm + "_rock3d", hp, dp, op, {**at, "rock": np.maximum(a["rock"], dm * 0.6), "dmask": dm}, holes=holes, faces=fr, mat=rmat)
        meshes = [(rk, 2.0 if dp == 1.0 else 4.0)]
        if close and pi == 0:                                                    # the ground around a close-up is displaced too
            nr = np.hypot(X - close[0], Y - close[1]) < close[2]; nf = (nr[:-1, :-1] & nr[1:, 1:]) & ~fr
            dn = np.clip(ndimage.distance_transform_edt(nr & ~mv) - 1, 0, 1).astype(np.float32)
            meshes += [(_grid_mesh(nm + "_close", hp, dp, op, {**at, "dmask": dn}, holes=holes, faces=nf, mat=rmat), 2.0), (_grid_mesh(nm, hp, dp, op, at, holes=holes, faces=~fr & ~nf & ~bed, mat=gmat), 0)]
        else: meshes += [(_grid_mesh(nm, hp, dp, op, at, holes=holes, faces=~fr & ~bed, mat=gmat), 0)]
        for o, px in meshes:
            o["sl_shore"] = 1; objs[o.name] = o                                     # water.py wets the waterline of tagged meshes
            if px:
                sm = o.modifiers.new("adaptive", "SUBSURF"); sm.subdivision_type = "SIMPLE"; sm.use_adaptive_subdivision = True; sm.adaptive_pixel_size = px
        def take(dens, size, sink):
            x, y = _scatter(rng, dens * (hp > DRY_Z) * (a["road"] < 0.3), dp, op); z = _sample(hp, dp, op, x, y)
            k = cam.visible(x, y, z, rmax) if cull else np.hypot(x - cam.p[0], y - cam.p[1]) < rmax
            for q in holes: k &= ~((x > q[0]) & (x < q[2]) & (y > q[1]) & (y < q[3]))
            x, y, z = x[k], y[k], z[k]; s = size(x.size)
            return x, y, z - sink * s, s
        pareto = lambda lo, al, hi: (lambda n: np.minimum(lo * (1 - rng.uniform(0, 1, n)) ** (-1 / al), hi))
        ta, fl, rk_, cp, st = a["talus"], a["flat"], a["rock"], a["clump"], a["streak"]
        knobs = ndimage.gaussian_filter(((a["relief"] > 0.2) & (a["slope"] < 60)).astype(np.float32), 5.0 / dp)
        foot = np.clip(ndimage.gaussian_filter(((a["slope"] > 26) & (hp > 6)).astype(np.float32), 25.0 / dp) * 2, 0, 1)     # flats within ~40 m of a slope
        L["boulders"].append(take((1 - rk_) * (0.010 * ta * (st > 0.6) + 0.006 * fl * foot + 0.55 * np.clip(knobs, 0, 0.6) * (hp < 60)), pareto(0.8, 1.5, 3.5), 0.15))
        if dp == 1.0:                                                            # the slide bench under the mesa: big dark blocks in clusters
            ub = cam.project(X, Y, hp)[0]; bench = (ub > 555) * (ub < 890) * lakeside * _sstep(32, 25, a["slope"]) * (hp > 5) * _sstep(44, 32, hp) * _sstep(0.30, 0.55, fbm(X, Y, 45.0, seed + 90, 3) + 0.45)
            L["rubble"].append(take(0.24 * bench, pareto(1.4, 1.7, 6.0), 0.12))
        L["sage"].append(take((1 if dp == 1.0 else 0.3) * (1 - rk_) * (0.030 * fl * (0.3 + cp + 2 * foot * (hp < 60)) + 0.02 * ta + 0.03 * a["ledge"]), lambda n: rng.uniform(0.35, 1.0, n), 0.05))
        L["sage"].append(take((1 - rk_) * 0.07 * ta * _sstep(0.40, 0.85, cp), lambda n: rng.uniform(0.8, 2.6, n), 0.05))          # bigger bushes on the talus only: none stick out of the rim
        if dp == 1.0:                                                            # a block on each knob the lidar shows, as wide as the knob
            rl = np.where((a["slope"] < 60) & (hp < 60) & (a["near_rock"] < 0.12) & (a["road"] < 0.3), a["relief"], 0)
            i, j = np.nonzero((rl > 0.12) & (rl == ndimage.maximum_filter(rl, 5)))
            x, y = op[0] + j + rng.uniform(-0.4, 0.4, i.size), op[1] + i + rng.uniform(-0.4, 0.4, i.size); s = np.clip(1.8 + 4.0 * rl[i, j], 2.0, 4.2) * rng.uniform(0.8, 1.2, i.size)
            k = cam.visible(x, y, hp[i, j], rmax) if cull else np.ones(i.size, bool)
            L["boulders"].append((x[k], y[k], hp[i, j][k] - 0.22 * s[k], s[k]))
        x, y, z, s = take(1.2 * ((wat > 2) & (wat < 6.5) & (hp > 1.0) & (hp < 4)).astype(float), lambda n: rng.uniform(0.3, 1.1, n), 0.1)
        ur = cam.project(x, y, z)[0]; k = np.zeros(x.size, bool)
        for p, q in RIPRAP_U: k |= (ur > p) & (ur < q)
        k &= (ur < 285) | (rng.uniform(0, 1, x.size) < 0.4)                      # a continuous pale strip at the far left, scattered stones elsewhere
        L["riprap"].append((x[k], y[k], z[k], s[k]))
        if close and pi == 0:
            nr = np.hypot(X - close[0], Y - close[1]) < close[2]
            L["boulders"].append(take(nr * (1 - rk_) * (22 * ta * (0.35 + st) + 3 * fl + 4 * a["ledge"]), pareto(0.14, 1.75, 1.2), 0.10))
            L["boulders"].append(take(nr * (a["slope"] < 52) * np.where(a["slope"] > 26, 45, 8), pareto(0.035, 1.6, 0.14), 0.0))        # gravel
            L["bunch"].append(take(6.0 * nr * (1 - rk_) * (fl + 0.8 * ta * cp ** 2 + a["ledge"]), lambda n: rng.uniform(0.15, 0.5, n), 0.03))
        del X, Y, u
    n = {}
    def inst(nm, protos, Q, tilt, flat=False):
        x, y, z, s = (np.concatenate(c) for c in zip(*Q)); r = 0.6 * s
        dry = np.all([zf(x + ox * r, y + oy * r) > DRY_Z for ox, oy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))], 0)     # dry under the whole footprint
        x, y, z, s = x[dry], y[dry], z[dry], s[dry]
        assert (zf(x, y) > DRY_Z).all() and np.isfinite(z).all(), f"{nm}: instance in the lake"
        rot = np.stack([rng.normal(0, tilt, x.size), rng.normal(0, tilt, x.size), rng.uniform(0, 2 * np.pi, x.size)], -1)
        objs[nm] = _instancer(nm, protos, np.stack([x, y, z], -1), rng.integers(0, len(protos), x.size), rot, s[:, None] * (np.ones((1, 3)) if flat else rng.uniform(0.75, 1.25, (x.size, 3))))
        n[nm] = x.size
    sm = _plant_material("Sagebrush", S["sage"], tuple(c * 1.6 for c in S["sage"]), 0.15)
    inst("Cliffs_far_boulders", _boulder_protos(_boulder_material(T), np.random.default_rng(11)), L["boulders"], 0.25)
    inst("Cliffs_far_sage", _sage_protos(sm, np.random.default_rng(12)), L["sage"], 0.08)
    inst("Cliffs_far_rubble", _boulder_protos(_boulder_material(T, (0.10, 0.55), 0.30), np.random.default_rng(16), 1.7), L["rubble"], 0.35)
    inst("Cliffs_far_riprap", _boulder_protos(mats["riprap"], np.random.default_rng(14)), L["riprap"], 0.3)
    if close: inst("Cliffs_close_bunch", _bunch_protos(_plant_material("Bunchgrass", S["bunch"], S["bunch_tip"], 0.3), np.random.default_rng(13)), L["bunch"], 0.1, True)
    P = np.array([next(p for p in (cam.cast(zf, u, v) for v in np.arange(398.0, 370.0, -0.5)) if p[2] > DRY_Z + 1.4) for u in SHRUB_U])
    shm = _plant_material("SL_ShoreShrub", (0.20, 0.24, 0.05), (0.36, 0.40, 0.10), 0.35)
    inst("SL_ShoreShrubs", _sage_protos(shm, np.random.default_rng(15)), [(P[:, 0], P[:, 1], P[:, 2] - 0.2, rng.uniform(2.5, 4.0, len(P)))], 0.0)
    for o in objs.values(): bpy.context.collection.objects.link(o)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    print(f"cliffs.build: grids {[p[0].shape for p in patches]} at {[p[1] for p in patches]} m, {n}, peak RSS {peak:.2f} GB", flush=True)
    assert peak < 3.0, f"cliffs.build: process peak RSS {peak:.2f} GB >= 3 GB"
    return objs, hf, infos[0]
