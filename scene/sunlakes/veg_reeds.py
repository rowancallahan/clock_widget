"""Reed band (dry phragmites + cattail) between the lawn and the lake, rigged for wind.  CGF coordinates (veg_common).

STEMS. Every stem (a phragmites culm with its leaves and plume, or one cattail plant: strap leaves + optional spike) is ONE instance of a
prototype mesh, placed on one point of the mesh "VegReedPoints". Prototypes (collection "VegReedProtos") are built upright at the origin,
base (pivot) at (0, 0, 0), and carry per-vertex attributes:
    sway  float  0 at the root .. 1 at the tip (normalised height along the stem; leaves take the height of their attachment + their own rise)
    part  float  0 stem, 1 leaf, 2 phragmites plume, 3 cattail head, 4 cattail spike tip
    leafu float  0 at a leaf's base .. 1 at its tip (stems: = sway)            (used by the shader: July leaves dry from the tip)
Per-stem point attributes on VegReedPoints (one point = one stem, index = stem_id):
    idx int (prototype), rot vec (Euler: lean x, lean y, yaw), scl vec, phase float (0..2pi), stiff float (~0.6..1.6, larger = stiffer),
    hgt float (stem height m after scale), rnd float (0..1 colour), stem_id int (= point index), has_spike int (cattail with a flower spike),
    rigid int (optional, 1 = stem removed here because rigid_closeup() plays it from a point cache).
    kind int: 0 phragmites, 1 cattail, 2 broken culm (wind/reedsim KIND_NAMES order; exported, so the simulation need not decode idx).
Prototypes: 0-5, 13-15 phragmites, 6-9, 16-17 cattail, 10-12, 18 broken culms; all are used across the whole band (resort.py plants 13-18 along
the rest of the shore). Use the exported 'kind', not idx: wind/reedsim.kind_of_idx only knows 0-12.
    far int: 1 = stem more than 0.7 m beyond the lawn edge: a rigidly tilting instance (memory).
    lrnd  float  one random number per leaf / culm (shader); UV "UV": u along the fibre (m), v across the blade (anisotropic highlight, streaks).
Leaves and bow sweep towards the prototype's +x, and stem_points turns +x to the way the stem leans, so a clump is combed one way.
Two objects do not sway (build_understorey): VegReedThatch, the mat of fallen old leaves inside the band, and VegReedFoot, the rank grass at its foot.
The geometry-nodes modifier "Wind" (node group VegReedWind) stores pivot = point position, instances the prototypes, and
  * near stems (far = 0): realizes them (every vertex carries sway, part, leafu, pivot, phase, stiff, hgt, rnd, stem_id) and bends
    each about its pivot as below; afterwards it drops all attributes but sway / part / leafu / lrnd / rnd (modifier input "Keep Attributes" = 1
    keeps the rest, for bake checks and rigid_closeup());
  * far stems (far = 1): stay instances (memory) and tilt rigidly about the base so the tip moves by the same D.
Bending of the near stems:
    D(stem, t)  horizontal tip displacement (m)
    offset = (D.x * sway^2, D.y * sway^2, -0.5 * |D|^2 * sway^3 / hgt)       (cantilever shape, approximately length preserving)

ANALYTIC WIND (modifier input "Source" = 0, default): D = dir * (mean + gust * (2 * noise(pivot - dir * speed * t) - 1)
    + flutter * sin(2 pi f t + phase)) / stiff  +  perp * 0.4 * flutter * sin(2 pi 1.37 f t + 1.7 phase) / stiff,
    noise = Blender 3D noise at scale "Gust Scale" (1/m): gust fronts travel downwind at "Gust Speed". t = scene time (s).
BAKED WIND (Source = 1): the simulation (scene/sunlakes/wind, README there) writes per frame and per stem the tip displacement D
(m, CGF x/y) and the tip height change dz:   npz with  tip (F, N, 2), dz (F, N) [optional], fps   (stem order = stem_id).
    bake_to_exr(npz, exr) packs it into a Non-Color float image (width N, height F; R = D.x, G = D.y, B = dz) that the node group samples
    with "Closest" filtering at ((stem_id + 0.5) / N, (frame % F + 0.5) / F); set_baked(obj, exr, F) switches the modifier to it.
    Baked: offset = (D.x sway^2, D.y sway^2, dz sway^3)   (dz replaces the analytic height formula, which ignores the stem's lean).
    export_stems(obj, npz) writes the rest state for the simulation (pivot, idx, kind, far, rot, scl, phase, stiff, hgt, rnd, stem_id,
    has_spike). The band runs from the lawn edge (veg_common.front_line) to the open water (back_line), denser at the front.
    rigid_closeup(obj, full_npz, pc2, stem_ids): for close-ups, exact rod motion with leaves / plumes turning rigidly (wind/apply.deform),
    as a point-cached object; those stems are removed from the GN band.
"""
import math, os
import numpy as np
import bpy
import veg_common as C

N_PROTO_PHRAG, N_PROTO_CAT, N_PROTO_BROKEN = 6, 4, 3


# ------------------------------------------------------------------ prototype geometry (numpy)
class G:
    """Mesh accumulator: vertices, quads, sway, part, leafu, lrnd (one random number per leaf / culm) and UV (u along the fibre, v across: anisotropy + streaks)."""
    def __init__(s, rng):
        s.rng, s.V, s.F, s.at, s.uv, s.n = rng, [], [], [], [], 0

    def add(s, V, F, sw, pt, lu, uv):
        k = len(V); s.V.append(V); s.F.append(F + s.n); s.uv.append(uv); s.n += k
        s.at.append(np.stack([sw, np.full(k, float(pt)), lu, np.full(k, s.rng.random())], -1))

    def tube(s, path, r, sides, sw, pt):
        path = np.asarray(path, float); n = len(path)
        tan = np.gradient(path, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True)
        a = np.cross(tan, [0.3, 0.1, 0.9]); a /= np.linalg.norm(a, axis=1, keepdims=True); b = np.cross(tan, a)
        ang = 2 * np.pi * np.arange(sides) / sides
        V = path[:, None] + np.asarray(r)[:, None, None] * (np.cos(ang)[None, :, None] * a[:, None] + np.sin(ang)[None, :, None] * b[:, None])
        i = np.arange(n - 1)[:, None] * sides; j = np.arange(sides)[None]
        F = np.stack([i + j, i + (j + 1) % sides, i + sides + (j + 1) % sides, i + sides + j], -1).reshape(-1, 4)
        s.add(V.reshape(-1, 3), F, np.repeat(sw, sides), pt, np.repeat(sw, sides), np.stack([np.repeat(np.linspace(0, 3, n), sides), np.tile(np.arange(sides) / sides, n)], -1))

    def strap(s, p0, az, tilt, L, w, n, sw, pt, arch=0.5, kinks=(), swirl=0.0, twist=0.0, fold=0.3):
        """One leaf: leaves p0 at azimuth az, tilt rad from the vertical, arches over by 'arch', breaks at kinks [(t, rad)] (old leaves snap and
        hang), its azimuth swirls and the blade twists about its own axis. w: half widths (n). sw = (sway at the foot, at the tip)."""
        t = np.linspace(0, 1, n)
        th = tilt + arch * t ** 1.5 + sum(a * C.smoothstep(k - 0.05, k + 0.05, t) for k, a in kinks) + s.rng.normal(0, 0.05, n)
        ph = az + swirl * t ** 2; th = np.clip(th, -3.0, 3.0)
        d = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1)
        P = np.asarray(p0, float) + np.concatenate([np.zeros((1, 3)), np.cumsum(0.5 * (d[1:] + d[:-1]), 0)]) * L / (n - 1)
        P[:, 2] = np.maximum(P[:, 2], 0.015)
        sd = np.stack([-np.sin(ph), np.cos(ph), 0 * ph], -1); nr = np.cross(d, sd); c, q = np.cos(twist * t)[:, None], np.sin(twist * t)[:, None]
        sd, nr = sd * c + nr * q, nr * c - sd * q; w = np.asarray(w)[:, None]
        V = np.stack([P + sd * w + nr * w * fold, P, P - sd * w + nr * w * fold], 1).reshape(-1, 3)      # V section: midrib fold
        i = np.arange(n - 1)[:, None] * 3
        F = np.concatenate([np.stack([i, i + 1, i + 4, i + 3], -1), np.stack([i + 1, i + 2, i + 5, i + 4], -1)], 1).reshape(-1, 4)
        s.add(V, F, np.repeat(np.clip(sw[0] + (sw[1] - sw[0]) * t, 0, 1), 3), pt, np.repeat(t, 3), np.stack([np.repeat(t * L, 3), np.tile([0.0, 0.5, 1.0], n)], -1))

    def mesh(s, name):
        A = np.concatenate(s.at)
        return C.mesh_from(name, np.concatenate(s.V), np.concatenate(s.F), {k: ("POINT", A[:, i]) for i, k in enumerate(("sway", "part", "leafu", "lrnd"))}, uv=np.concatenate(s.uv))


def blade_w(n, w):
    """Half widths of a strap leaf: narrow foot, full to the middle, long taper."""
    t = np.linspace(0, 1, n); return w * np.minimum(1.0, 0.55 + 3 * t) * np.clip(1.02 - t ** 2.2, 0.06, 1)


def proto_phrag(rng, H, july, broken=False, far=False, plume=True):
    """Phragmites: a bowed culm (or a snapped one), thin leaves that curl and hang when dead, a feathery one-sided plume."""
    g = G(rng); n = 14; t = np.linspace(0, 1, n); az = rng.normal(0, 0.5); bow = rng.uniform(0.1, 0.35) if july else rng.uniform(0.2, 0.9)
    th = bow * t ** 1.3 + rng.normal(0, 0.03, n)
    if broken:                                          # the top part folds over, some to the ground
        k = rng.uniform(0.35, 0.7); th = th + rng.uniform(1.0, 2.1) * C.smoothstep(k - 0.05, k + 0.08, t)
    ph = az + rng.normal(0, 0.5) * t; d = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1)
    cv = np.concatenate([np.zeros((1, 3)), np.cumsum(d[1:], 0)]) * H / (n - 1); cv[:, 2] = np.maximum(cv[:, 2], 0.03)
    g.tube(cv, np.linspace(0.0048, 0.0018, n), 4, t, 0)
    nl = rng.integers(8, 12) if july else rng.integers(12, 18)
    for i in range(nl):
        u = 0.15 + 0.8 * (i + rng.random()) / nl; k = int(u * (n - 1)); a = i * 2.4 + rng.normal(0, 0.6); L = rng.uniform(0.28, 0.6) * (1.2 - 0.5 * u)
        if july:
            kw = dict(arch=rng.uniform(0.5, 1.5), kinks=[(rng.uniform(0.4, 0.8), rng.uniform(0.3, 1.0))] * (rng.random() < 0.25), swirl=rng.normal(0, 0.3), twist=rng.normal(0, 0.8))
        else:
            kw = dict(arch=rng.uniform(0.8, 2.4), kinks=[(rng.uniform(0.15, 0.7), rng.uniform(0.6, 1.8))] * (rng.random() < 0.6), swirl=rng.normal(0, 1.6), twist=rng.normal(0, 4.0))
        g.strap(cv[k], a, rng.uniform(0.3, 0.8), L, blade_w(11, rng.uniform(0.005, 0.0085) if july else rng.uniform(0.004, 0.0075)), 11, (t[k], t[k] + 0.4 * L / H), 1, **kw)
    if plume and not broken:                            # panicle: many hair-fine branchlets, all nodding to one side
        for i in range(46):
            v = i / 46; p = cv[-1] - d[-1] * 0.24 * v; a = az + rng.normal(0, 1.1)
            g.strap(p, a, rng.uniform(0.1, 0.6), rng.uniform(0.07, 0.17) * (0.5 + 0.9 * v), np.linspace(0.0035, 0.0012, 5), 5, (1.0 - 0.1 * v, 1.0), 2, arch=rng.uniform(0.6, 1.9), fold=0.6)
    return g


def proto_cattail(rng, H, july, spike=True, far=False):
    """Cattail: a fan of long straps. Dead ones are snapped at different heights, hang, curl and lie across each other; july's stand and arch."""
    g = G(rng)
    for i in range(rng.integers(12, 17) if july else rng.integers(15, 21)):
        az = rng.normal(0, 1.2); L = H * (rng.uniform(0.75, 1.2) if july else rng.uniform(0.45, 1.1)); n = 13; w = rng.uniform(0.006, 0.0105) if july else rng.uniform(0.0052, 0.0110)
        if july:
            kw = dict(arch=rng.uniform(0.1, 0.9), kinks=[(rng.uniform(0.5, 0.85), rng.uniform(0.8, 2.0))] * (rng.random() < 0.25), swirl=rng.normal(0, 0.3), twist=rng.normal(0, 1.2)); tilt = abs(rng.normal(0.08, 0.10))
        else:
            r = rng.random(); tilt = abs(rng.normal(0.12, 0.16)); base = dict(swirl=rng.normal(0, 1.0), twist=rng.normal(0, 3.0))
            kw = dict(arch=rng.uniform(0.5, 1.9), **base) if r < 0.4 else dict(arch=rng.uniform(0.1, 0.8), kinks=[(rng.uniform(0.35, 0.88), rng.uniform(1.3, 2.8))], **base) if r < 0.8 else \
                dict(arch=rng.uniform(0.1, 0.6), kinks=[(rng.uniform(0.2, 0.45), rng.uniform(0.6, 1.3)), (rng.uniform(0.55, 0.9), rng.uniform(-1.8, 1.4))], **base)
        g.strap([math.cos(az) * 0.025, math.sin(az) * 0.025, 0], az, tilt, L, blade_w(n, w), n, (0.0, min(1.0, 0.95 * L / H)), 1, **kw)
    if spike:
        ln = rng.normal(0, 0.10, 2); z = np.linspace(0, H * 1.05, 10); path = np.stack([ln[0] * z ** 2 / H, ln[1] * z ** 2 / H, z], -1); sw = z / z[-1]
        g.tube(path, np.linspace(0.005, 0.003, 10), 4, sw, 0); top = path[-1]; hl = rng.uniform(0.13, 0.2); hz = np.linspace(-hl - 0.04, -0.04, 7)
        hp = top + np.stack([ln[0] * 2 * hz / H, ln[1] * 2 * hz / H, hz], -1)
        g.tube(hp, 0.0135 * np.sin(np.pi * np.linspace(0.1, 0.9, 7)) ** 0.3, 8, np.ones(7), 3)
        g.tube(np.stack([top, top + np.array([0, 0, 0.12])]), [0.002, 0.001], 3, [1, 1], 4)
    return g


def build_protos(coll_, july):
    rng = np.random.default_rng(31)
    objs = []
    specs = [("P", rng.uniform(1.5, 1.85), False) for _ in range(N_PROTO_PHRAG)] + [("C", rng.uniform(1.2, 1.5), False) for _ in range(N_PROTO_CAT)] + \
            [("B", rng.uniform(1.3, 1.6), False) for _ in range(N_PROTO_BROKEN)] + \
            [("P", rng.uniform(1.5, 1.85), True) for _ in range(3)] + [("C", rng.uniform(1.2, 1.5), True) for _ in range(2)] + [("B", 1.45, True)]
    for i, (kind, H, far) in enumerate(specs):
        g = proto_cattail(rng, H, july, spike=july and i == 8) if kind == "C" else proto_phrag(rng, H, july, broken=kind == "B", plume=july or i in (0, 3, 13))
        o = C.obj(f"VegReedProto{i:02d}{kind}", g.mesh(f"VegReedProto{i:02d}{kind}"), coll_)
        o.location = (0, 0, -500.0)                    # protos must not render (Reset Children ignores it)
        o["has_spike"] = int(july and i == 8); o["far"] = int(far)
        objs.append((o, kind, H))
    return objs


def build_understorey(season, coll_, parent, mat, seed=5):
    """What does not sway: VegReedThatch, the knee-deep mat of fallen, crossing old leaves between the clumps (it closes the band and makes its
    dark inside), and VegReedFoot, the rank un-mown grass at the reeds' foot (photo columns 280-700; dry litter to the right of it)."""
    rng = np.random.default_rng(seed); july = season == "july"
    tc = C.proto_coll("VegReedThatchProtos", coll_)
    for k in range(5):
        g = G(rng)
        for i in range(130):
            r = 0.55 * math.sqrt(rng.random()); a = rng.uniform(0, 6.28); L = rng.uniform(0.35, 1.0)
            g.strap([r * math.cos(a), r * math.sin(a), rng.uniform(0, 0.35)], rng.uniform(0, 6.28), rng.uniform(0.2, 1.4), L, blade_w(9, rng.uniform(0.0035, 0.008)), 9, (0.0, 0.25), 1,
                    arch=rng.uniform(0.3, 1.8), kinks=[(rng.uniform(0.2, 0.8), rng.uniform(-0.8, 1.6))], swirl=rng.normal(0, 1.2), twist=rng.normal(0, 3))
        me = g.mesh(f"VegReedThatch{k}"); me.materials.append(mat); C.obj(me.name, me, tc).location = (0, 0, -500)
    n = 9000; P = np.stack([rng.uniform(-24, 24, n), rng.uniform(14, 56, n)], -1); s = C.front_dist(*P.T); u = C.project(np.stack([P[:, 0], P[:, 1], 0 * P[:, 0]], -1))[:, 0]
    k = (s > np.interp(u, [600, 720], [0.35, 0.0]) + 0.3 * rng.random(n)) & (C.back_dist(*P.T) < -0.5) & (u > -100) & (u < 1060); P, s, u = P[k], s[k], u[k]; n = len(P)
    h = np.interp(s, [0.3, 1.5, 5], [0.2, 0.42, 0.8]) * rng.uniform(0.7, 1.15, n) * (0.75 if july else 1.0); pale = np.interp(u, [450, 750], [0.0, 0.35]) * C.smoothstep(4, 1, s)
    C.instancer("VegReedThatch", tc, coll_, np.stack([*P.T, C.ground_z(*P.T) - 0.04], -1), rng.integers(0, 5, n), np.stack([rng.normal(0, 0.12, (n)), rng.normal(0, 0.12, n), rng.uniform(0, 6.28, n)], -1),
                np.stack([rng.uniform(0.8, 1.1, n), rng.uniform(0.8, 1.1, n), h], -1), {"rnd": 0.4 * rng.random(n) + pale, "old": np.ones(n)}, parent)
    fc = C.proto_coll("VegReedFootProtos", coll_); gm = foot_mat(season)
    for k in range(6):
        g = G(rng)
        for i in range(46):
            r = 0.09 * math.sqrt(rng.random()); a = rng.uniform(0, 6.28); L = rng.uniform(0.10, 0.36)
            g.strap([r * math.cos(a), r * math.sin(a), 0], a + rng.normal(0, 0.7), abs(rng.normal(0.2, 0.2)), L, blade_w(7, rng.uniform(0.0022, 0.0045)), 7, (0, 0.3), 1, arch=rng.uniform(0.3, 1.7), swirl=rng.normal(0, 0.5), twist=rng.normal(0, 1))
        me = g.mesh(f"VegReedFoot{k}"); me.materials.append(gm); C.obj(me.name, me, fc).location = (0, 0, -500)
    F = C.front_line(); n = 9000; x = rng.uniform(-9.0, 14.0, n); y = np.interp(x, F[:, 0], F[:, 1]) + 0.12 + np.abs(rng.normal(0, 0.28, n)); z = C.ground_z(x, y)
    u = C.project(np.stack([x, y, z], -1))[:, 0]; tuft = np.clip(0.55 + 0.6 * np.sin(2.9 * x + 1.3 * np.sin(7.1 * x)), 0, 1)
    w = np.interp(u, [120, 270, 360, 470, 640, 690, 760], [0.15, 0.2, 0.3, 0.8, 0.8, 0.3, 0.05]) * (0.35 + 0.65 * tuft); k = rng.random(n) < w; x, y, z, w = x[k], y[k], z[k], w[k]; n = len(x); q = rng.uniform(0.5, 1.0, n) * (0.5 + 0.5 * w)
    C.instancer("VegReedFoot", fc, coll_, np.stack([x, y, z - 0.01], -1), rng.integers(0, 6, n), np.stack([rng.normal(0, 0.15, n), rng.normal(0, 0.15, n), rng.uniform(0, 6.28, n)], -1), np.stack([q, q, q], -1), {"rnd": rng.random(n)}, parent)
    C.exclude(tc); C.exclude(fc)


# ------------------------------------------------------------------ placement
def stem_points(protos, density=60.0, july=False, seed=8, x_range=(-27.0, 26.0), bend=0.7, max_stems=60000):
    """Stems from the lawn edge (C.front_line) to the open water (C.back_line + 1 m), in CLUMPS (about 2.4 / m2, 0.2 m wide): the stems of a clump
    share height, tone and lean and spread outwards like a fountain, with thin places between clumps. 'density' / m2 at the edge falling to a
    third deep in the band. Heights follow the photo's reed-top line (SPEC 3.1's near-water rows), each clump stopping at its own height, so
    the top is uneven; a few plumes stand clear of it. Winter-beaten patches are lodged, each in its own direction."""
    rng = np.random.default_rng(seed)
    F, B = C.front_line(), C.back_line(); y0, y1 = F[:, 1].min() - 1, B[:, 1].max() + 2
    fd, bd = lambda p: C.front_dist(*p.T), lambda p: C.back_dist(*p.T)
    m = int((x_range[1] - x_range[0]) * (y1 - y0) * 2.4); K = np.stack([rng.uniform(*x_range, m), rng.uniform(y0, y1, m)], -1)          # clump centres
    K = K[(fd(K) > 0.05) & (bd(K) < 0.7)]; m = len(K); kx, ky = K.T
    patch = 0.5 + 0.5 * np.sin(1.3 * kx + 1.9 * np.sin(0.7 * ky)) * np.sin(1.1 * ky + 1.4 * np.sin(0.5 * kx))                               # thick and thin places
    crest = C.smoothstep(-10.0, -4.0, bd(K))                                    # the last rows stand close and even enough to hide the marsh behind
    cnt = rng.poisson(density / 2.4 * (0.36 + 0.64 * np.exp(-np.clip(fd(K), 0, None) / 8.0)) * (0.55 + 0.6 * patch) * rng.uniform(0.3, 1.7, m) ** (1 - 0.7 * crest) * (1 + 0.6 * crest))
    khgt = np.clip(1.04 + rng.normal(0, 0.10, m) - 0.12 * (1 - patch), 0.7, 1.16) * np.where(rng.random(m) < 0.14, rng.uniform(0.5, 0.75, m), 1.0); khgt += crest * (np.interp(kx / ky, [-0.12, -0.06, 0.09, 0.16], [1.30, 1.42, 1.42, 1.14]) - khgt) * 0.8; pocket = C.smoothstep(0.45, 0.7, np.sin(2.3 * kx + 2.0 * np.sin(1.1 * ky)) * np.sin(1.9 * ky + 2.0 * np.sin(1.3 * kx + 1))); khgt *= 1 - 0.25 * pocket * (1 - crest)          # sunk, dark places
    klean = rng.normal(0, 0.16, (m, 2)); ktone = rng.beta(0.8, 0.8, m); krow = rng.exponential(1.8, m) - 1.0
    c = np.repeat(np.arange(m), cnt); off = rng.normal(0, 0.17, (len(c), 2)); P = K[c] + off
    s = fd(P); col = C.project(np.stack([P[:, 0], P[:, 1], np.zeros(len(P))], -1))[:, 0]
    taper = C.smoothstep(1105, 1000, col)                                   # thins out and shortens into the right willow
    edge = 0.45 * np.sin(P[:, 0] * 0.9) ** 2 + 0.4 * np.sin(P[:, 0] * 2.3 + 1) ** 2                                                        # ragged front edge
    k = (s > -0.1 + edge * rng.random(len(P))) & (bd(P) < 1.0) & (col > -120) & (rng.random(len(P)) < taper)
    P, s, col, taper, c, off = P[k], s[k], col[k], taper[k], c[k], off[k]; n = len(P); assert n < max_stems, n
    x, y = P.T; z = C.ground_z(x, y)
    kinds = np.array([k for _, k, _ in protos]); Hs = np.array([h for _, _, h in protos])
    wet = 0.5 + 0.5 * np.sin(0.45 * x + 2.2 * np.sin(0.3 * y))              # stands of cattail and of phragmites
    u = rng.random(n); pick = lambda k_: np.where(kinds == k_)[0][rng.integers(0, (kinds == k_).sum(), n)]
    pc = np.maximum(0.50 + 0.3 * wet, 0.85 * (s < 2.5)); idx = np.where(u < pc, pick("C"), np.where(u < pc + (0.08 if july else 0.2), pick("B"), pick("P")))
    idx = np.where(np.isin(idx, (0, 3, 13)) & (rng.random(n) < 0.6) & (not july), 2, idx)        # April: few heads are left
    plume = np.isin(idx, (0, 3, 13)); stray = plume & (rng.random(n) < np.interp(col, [600, 700], [0.09, 0.02]))
    B_ = np.array(C.TOP_PX, float); row = np.interp(col, B_[:, 0], B_[:, 1]) + np.where(stray, -rng.uniform(0, 9, n), krow[c])               # the row this stem's top may reach
    zt = C.CAM["h"] - (row - C.CAM["row_horizon"]) * y / C.CAM["f_px"] - z
    hgt = np.clip(zt, 0.4, 2.3) * np.where(stray, 1.0, khgt[c] * rng.uniform(0.72 + 0.12 * crest[c], 1.06)) * (1 - 0.40 * C.smoothstep(3.0, 0.0, s)) * (0.55 + 0.45 * taper)
    wv = lambda a, b, c_, q: np.sin(a * x + q * np.sin(b * y + c_)) * np.sin(b * y + q * np.sin(a * x + 2 * c_))
    lodge = C.smoothstep(0.15, 0.5, wv(1.15, 0.9, 1.3, 1.4)) * (rng.random(n) < 0.8) * ~stray * C.smoothstep(0.5, 2.5, s)                                               # patches 1-2 m wide beaten over
    laz = 2.2 * np.sin(0.8 * x + 1.1) + 1.7 * np.sin(0.7 * y + 0.6 * x)
    sweep = np.stack([0.16 * np.sin(y * 0.9 + 1.7 * np.sin(x * 0.35)), 0.20 * np.sin(x * 0.62 + 0.5 * y + 1.1 * np.sin(y * 0.5))], -1)      # last winter's wind
    lean = sweep + klean[c] + off * 1.0 + rng.normal(0, 0.15, (n, 2)) + lodge[:, None] * np.stack([np.cos(laz), np.sin(laz)], -1) * rng.uniform(0.4, 1.05, (n, 1))
    lean += (rng.random((n, 1)) < 0.12) * rng.normal(0, 0.6, (n, 2))                                                                       # single fallen stems
    lean *= np.where(stray, 0.3, 0.5 if july else 1.0)[:, None] * np.minimum(1.0, 1.25 / np.maximum(np.hypot(*lean.T), 1e-6))[:, None]       # at most ~72 deg from upright
    yaw = np.arctan2(lean[:, 1], lean[:, 0]) + rng.normal(0, 0.8, n); ca, sa = np.cos(yaw), np.sin(yaw); lx, ly = lean[:, 0] * ca + lean[:, 1] * sa, lean[:, 1] * ca - lean[:, 0] * sa
    rot = np.stack([-ly, lx, yaw], -1)                                      # Euler XYZ turns by yaw last, so the lean is given in the yawed frame; leaves sweep to the prototype's +x = the way the stem leans
    hf = hgt / Hs[idx]; scl = np.stack([np.sqrt(hf) * rng.uniform(0.9, 1.1, n), np.sqrt(hf) * rng.uniform(0.9, 1.1, n), hf], -1)
    tone = 0.5 + 0.5 * np.sin(0.9 * x + 2.0 * np.sin(0.55 * y)) * np.sin(0.8 * y + 1.6 * np.sin(0.7 * x))                                  # weathered dark and pale patches
    spike = np.array([p["has_spike"] for p, _, _ in protos], np.int32); kind = np.array([{"P": 0, "C": 1, "B": 2}[k] for k in kinds], np.int32)[idx]
    return dict(pos=np.stack([x, y, z - 0.03], -1), idx=idx.astype(np.int32), kind=kind, far=(s > bend).astype(np.int32), has_spike=spike[idx], rot=rot, scl=scl, phase=rng.uniform(0, 2 * np.pi, n),
                stiff=rng.uniform(0.6, 1.6, n) * (0.8 + 0.4 * (kind == 1)), hgt=hgt, rnd=np.clip(0.22 * rng.random(n) + 0.45 * ktone[c] + 0.33 * tone + np.interp(col, [450, 750], [-0.02, 0.12]) - 0.36 * pocket[c] - np.interp(col, [600, 700], [0.05, 0.34]) * crest[c], 0, 1), stem_id=np.arange(n, dtype=np.int32))


# ------------------------------------------------------------------ geometry nodes: instancing + wind
WIND_INPUTS = [   # name, socket, default, min, max
    ("Source", "NodeSocketInt", 0, 0, 1), ("Wind Dir", "NodeSocketFloat", 200.0, -360.0, 360.0), ("Mean Bend", "NodeSocketFloat", 0.05, 0.0, 2.0),
    ("Gust", "NodeSocketFloat", 0.10, 0.0, 2.0), ("Gust Scale", "NodeSocketFloat", 0.18, 0.001, 10.0), ("Gust Speed", "NodeSocketFloat", 3.0, 0.0, 30.0),
    ("Flutter", "NodeSocketFloat", 0.025, 0.0, 1.0), ("Flutter Hz", "NodeSocketFloat", 0.9, 0.0, 10.0), ("Bake Frames", "NodeSocketInt", 1, 1, 100000),
    ("Stems", "NodeSocketInt", 1, 1, 10000000), ("Keep Attributes", "NodeSocketInt", 0, 0, 1)]


DROP_ATTRS = ("pivot", "idx", "kind", "rot", "scl", "phase", "stiff", "hgt", "stem_id", "has_spike", "rigid", "far")


def wind_group(coll_):
    ng = bpy.data.node_groups.new("VegReedWind", "GeometryNodeTree")
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for nm, st, dv, lo, hi in WIND_INPUTS:
        s = io.new_socket(nm, in_out="INPUT", socket_type=st); s.default_value = dv; s.min_value = lo; s.max_value = hi
    io.new_socket("Bake Image", in_out="INPUT", socket_type="NodeSocketImage")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")

    def attr(nm, dt="FLOAT"):
        a = N("GeometryNodeInputNamedAttribute"); a.data_type = dt; a.inputs["Name"].default_value = nm; return a.outputs["Attribute"]

    def m(op, a, b=None, c=None):
        n = N("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    def vm(op, a, b=None, sc=None):
        n = N("ShaderNodeVectorMath"); n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, tuple):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        if sc is not None:
            (n.inputs["Scale"].__setattr__("default_value", sc) if isinstance(sc, (int, float)) else L(sc, n.inputs["Scale"]))
        return n.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else "Vector"]

    def xyz(x, y, z):
        n = N("ShaderNodeCombineXYZ")
        for k, v in zip("XYZ", (x, y, z)):
            if isinstance(v, (int, float)):
                n.inputs[k].default_value = v
            else:
                L(v, n.inputs[k])
        return n.outputs[0]

    # pivot = point position, stored before instancing (instance attributes propagate to the realized vertices)
    pos = N("GeometryNodeInputPosition")
    st = N("GeometryNodeStoreNamedAttribute"); st.data_type = "FLOAT_VECTOR"; st.domain = "POINT"; st.inputs["Name"].default_value = "pivot"
    L(gi.outputs["Geometry"], st.inputs["Geometry"]); L(pos.outputs[0], st.inputs["Value"])
    ci = N("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = coll_
    ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    ip = N("GeometryNodeInstanceOnPoints"); ip.inputs["Pick Instance"].default_value = True
    e2r = N("FunctionNodeEulerToRotation"); L(attr("rot", "FLOAT_VECTOR"), e2r.inputs[0])
    dl = N("GeometryNodeDeleteGeometry"); dl.domain = "POINT"; L(st.outputs[0], dl.inputs["Geometry"])
    L(m("GREATER_THAN", attr("rigid", "INT"), 0.5), dl.inputs["Selection"])          # stems handed to a rigid point-cache object
    sg = N("GeometryNodeSeparateGeometry"); sg.domain = "POINT"; L(dl.outputs[0], sg.inputs["Geometry"])
    L(m("GREATER_THAN", attr("far", "INT"), 0.5), sg.inputs["Selection"])        # far stems stay instances (memory), near ones realize
    L(sg.outputs["Inverted"], ip.inputs["Points"]); L(ci.outputs[0], ip.inputs["Instance"]); L(attr("idx", "INT"), ip.inputs["Instance Index"])
    L(e2r.outputs[0], ip.inputs["Rotation"]); L(attr("scl", "FLOAT_VECTOR"), ip.inputs["Scale"])
    rz = N("GeometryNodeRealizeInstances"); L(ip.outputs[0], rz.inputs[0])
    ipf = N("GeometryNodeInstanceOnPoints"); ipf.inputs["Pick Instance"].default_value = True
    L(sg.outputs["Selection"], ipf.inputs["Points"]); L(ci.outputs[0], ipf.inputs["Instance"]); L(attr("idx", "INT"), ipf.inputs["Instance Index"])
    L(attr("scl", "FLOAT_VECTOR"), ipf.inputs["Scale"])

    tm = N("GeometryNodeInputSceneTime")
    t = tm.outputs["Seconds"]
    a = m("RADIANS", gi.outputs["Wind Dir"])
    dx, dy = m("COSINE", a), m("SINE", a)
    dirv = xyz(dx, dy, 0.0); perp = xyz(m("MULTIPLY", dy, -1.0), dx, 0.0)
    piv = attr("pivot", "FLOAT_VECTOR")
    q = vm("SUBTRACT", piv, vm("SCALE", dirv, None, m("MULTIPLY", t, gi.outputs["Gust Speed"])))
    nz = N("ShaderNodeTexNoise"); nz.noise_dimensions = "3D"; nz.inputs["Detail"].default_value = 2.0
    L(q, nz.inputs["Vector"]); L(gi.outputs["Gust Scale"], nz.inputs["Scale"])
    g = m("MULTIPLY", m("MULTIPLY_ADD", nz.outputs["Fac"], 2.0, -1.0), gi.outputs["Gust"])
    ph = attr("phase")
    w1 = m("MULTIPLY", m("MULTIPLY", t, gi.outputs["Flutter Hz"]), 2 * math.pi)
    fl = m("MULTIPLY", m("SINE", m("ADD", w1, ph)), gi.outputs["Flutter"])
    fl2 = m("MULTIPLY", m("SINE", m("ADD", m("MULTIPLY", w1, 1.37), m("MULTIPLY", ph, 1.7))), m("MULTIPLY", gi.outputs["Flutter"], 0.4))
    stiff = attr("stiff")
    along = m("DIVIDE", m("ADD", m("ADD", gi.outputs["Mean Bend"], g), fl), stiff)
    Dana = vm("ADD", vm("SCALE", dirv, None, along), vm("SCALE", perp, None, m("DIVIDE", fl2, stiff)))
    # baked: image (N x F), R,G = tip displacement
    fr = m("FLOORED_MODULO", tm.outputs["Frame"], gi.outputs["Bake Frames"])
    u = m("DIVIDE", m("ADD", attr("stem_id", "INT"), 0.5), gi.outputs["Stems"])
    v = m("DIVIDE", m("ADD", fr, 0.5), gi.outputs["Bake Frames"])
    it = N("GeometryNodeImageTexture"); it.interpolation = "Closest"; it.extension = "EXTEND"
    L(gi.outputs["Bake Image"], it.inputs["Image"]); L(xyz(u, v, 0.0), it.inputs["Vector"])
    sep = N("FunctionNodeSeparateColor"); L(it.outputs["Color"], sep.inputs[0])
    Dbak = xyz(sep.outputs["Red"], sep.outputs["Green"], 0.0)          # B = dz (tip height change, m): applied as dz * sway^3
    sw = N("GeometryNodeSwitch"); sw.input_type = "VECTOR"
    L(m("GREATER_THAN", gi.outputs["Source"], 0.5), sw.inputs["Switch"]); L(Dana, sw.inputs["False"]); L(Dbak, sw.inputs["True"])
    D = sw.outputs[0]
    s_ = attr("sway")
    s2 = m("MULTIPLY", s_, s_); s3 = m("MULTIPLY", s2, s_)
    dz_ana = m("DIVIDE", m("MULTIPLY", m("MULTIPLY", vm("DOT_PRODUCT", D, D), s3), -0.5), m("MAXIMUM", attr("hgt"), 0.3))
    swz = N("GeometryNodeSwitch"); swz.input_type = "FLOAT"
    L(m("GREATER_THAN", gi.outputs["Source"], 0.5), swz.inputs["Switch"]); L(dz_ana, swz.inputs["False"]); L(m("MULTIPLY", sep.outputs["Blue"], s3), swz.inputs["True"])
    dz = swz.outputs[0]
    off = vm("ADD", vm("SCALE", D, None, s2), xyz(0.0, 0.0, dz))
    sp = N("GeometryNodeSetPosition"); L(rz.outputs[0], sp.inputs["Geometry"]); L(off, sp.inputs["Offset"])
    g = sp.outputs[0]
    for nm in DROP_ATTRS:                       # render needs only part / leafu / rnd: drop the rest (saves ~0.5 GB at full density)
        ra = N("GeometryNodeRemoveAttribute"); L(g, ra.inputs["Geometry"]); ra.inputs["Name"].default_value = nm; g = ra.outputs[0]
    swk = N("GeometryNodeSwitch"); swk.input_type = "GEOMETRY"
    L(m("GREATER_THAN", gi.outputs["Keep Attributes"], 0.5), swk.inputs["Switch"]); L(g, swk.inputs["False"]); L(sp.outputs[0], swk.inputs["True"])
    smat = N("GeometryNodeSetShadeSmooth"); L(swk.outputs[0], smat.inputs["Geometry"])
    # far stems: the same wind field, applied as a rigid tilt about the stem base (tip displacement D over height hgt)
    ax = vm("NORMALIZE", vm("CROSS_PRODUCT", (0.0, 0.0, 1.0), vm("ADD", D, (1e-6, 0.0, 0.0))))
    ang = m("ARCTAN2", vm("LENGTH", D), m("MAXIMUM", attr("hgt"), 0.3))
    aa = N("FunctionNodeAxisAngleToRotation"); L(ax, aa.inputs["Axis"]); L(ang, aa.inputs["Angle"])
    rr_ = N("FunctionNodeRotateRotation"); rr_.rotation_space = "GLOBAL"; L(e2r.outputs[0], rr_.inputs["Rotation"]); L(aa.outputs[0], rr_.inputs["Rotate By"])
    L(rr_.outputs[0], ipf.inputs["Rotation"])                                # tilt about the stem base (instance origin)
    jn = N("GeometryNodeJoinGeometry"); L(ipf.outputs[0], jn.inputs[0]); L(smat.outputs[0], jn.inputs[0])
    L(jn.outputs[0], go.inputs[0])
    return ng


def set_input(o, name, value):
    md = o.modifiers["Wind"]
    ident = _ident(o, name)
    getattr(md.properties.inputs, ident).value = value          # bpy 5.x modifier input API


# ------------------------------------------------------------------ material
def fibre_surface(nt, col, trans, rough, tint, aniso=0.7, spec=0.5):
    """Plant-fibre shader: Principled with a highlight stretched across the fibres (anisotropic, tangent = UV u, along the blade) + light through the blade."""
    b = nt.n("ShaderNodeBsdfPrincipled", Roughness=rough, Anisotropic=aniso); b.inputs["Specular IOR Level"].default_value = spec
    tg = nt.n("ShaderNodeTangent"); tg.direction_type = "UV_MAP"; tg.uv_map = "UV"; nt.l(tg.outputs[0], b.inputs["Tangent"]); nt.l(col, b.inputs["Base Color"])
    tl = nt.n("ShaderNodeBsdfTranslucent"); nt.l(nt.mix(1.0, col, tint, "MULTIPLY"), tl.inputs["Color"])
    mx = nt.n("ShaderNodeMixShader"); mx.inputs[0].default_value = trans; nt.l(b.outputs[0], mx.inputs[1]); nt.l(tl.outputs[0], mx.inputs[2]); nt.l(mx.outputs[0], nt.out.inputs["Surface"])


def grey(nt, f, lo, hi):
    return nt.ramp(f, (lo,) * 3, (hi,) * 3)


def reed_mat(season):
    """Colour per clump and stem (rnd) and per leaf (lrnd), fibre streaks and stains along the blade (UV), rotten dark foot, bleached upper part."""
    m, nt = C.new_mat("VegReed_" + season)
    part, lu, sway, lr = nt.attr("part"), nt.attr("leafu"), nt.attr("sway"), nt.attr("lrnd"); rnd = nt.attr_any("rnd")
    uv = nt.n("ShaderNodeUVMap"); uv.uv_map = "UV"; mp = nt.n("ShaderNodeMapping"); nt.l(uv.outputs[0], mp.inputs[0]); sh = nt.n("ShaderNodeCombineXYZ")
    nt.l(nt.math("MULTIPLY", lr, 37.0), sh.inputs[0]); nt.l(nt.math("MULTIPLY", rnd, 91.0), sh.inputs[1]); nt.l(sh.outputs[0], mp.inputs["Location"])
    mp.inputs["Scale"].default_value = (2.0, 9.0, 1.0); streak = nt.noise(mp.outputs[0], 1.0, 2.0).outputs["Fac"]                       # long streaks along the fibres
    m2 = nt.n("ShaderNodeMapping"); nt.l(uv.outputs[0], m2.inputs[0]); nt.l(sh.outputs[0], m2.inputs["Location"]); m2.inputs["Scale"].default_value = (9.0, 1.2, 1.0)
    stain = nt.noise(m2.outputs[0], 1.0, 3.0).outputs["Fac"]
    v = nt.math("ADD", nt.math("MULTIPLY", rnd, 0.5), nt.math("MULTIPLY", lr, 0.5))
    def dead(k=1.0):
        r = nt.n("ShaderNodeValToRGB"); e = r.color_ramp.elements; e[0].position, e[1].position = 0.20, 0.88
        e[0].color, e[1].color = (0.13 * k, 0.062 * k, 0.030 * k, 1), (0.94 * k, 0.78 * k, 0.56 * k, 1)
        for p, c in ((0.42, (0.41, 0.235, 0.120)), (0.66, (0.80, 0.57, 0.35))):
            e.new(p).color = (*[q * k for q in c], 1)
        nt.l(v, r.inputs[0]); return r.outputs[0]
    if season == "photo":     # last year's dead reeds: brown to orange tan to bleached straw
        blade = dead(); plume = (0.72, 0.58, 0.45); head = (0.42, 0.28, 0.17)
    else:                     # mid-July: mature, slightly bluish green, only the leaf tips dry; every fifth leaf and the mat below ('old' = 1) are last year's straw
        g = nt.ramp(v, (0.050, 0.098, 0.034), (0.135, 0.200, 0.072), 0.1, 0.9)
        blade = nt.mix(nt.maprange(nt.math("ADD", lu, nt.math("MULTIPLY", v, 0.45)), 1.12, 1.60), g, (0.46, 0.36, 0.19)); blade = nt.mix(nt.math("GREATER_THAN", lr, 0.80), blade, dead(0.62)); plume = (0.40, 0.31, 0.21); head = (0.20, 0.10, 0.045)
        ob = nt.n("ShaderNodeAttribute"); ob.attribute_name = "old"; ob.attribute_type = "INSTANCER"; blade = nt.mix(ob.outputs["Fac"], blade, dead(0.75))
    col = nt.mix(1.0, blade, grey(nt, streak, 0.66, 1.22), "MULTIPLY"); col = nt.mix(1.0, col, nt.ramp(stain, (0.62, 0.52, 0.46), (1.06, 1.05, 1.04), 0.30, 0.52), "MULTIPLY")
    col = nt.mix(1.0, col, nt.mix(1.0, nt.ramp(sway, (0.36, 0.31, 0.29), (1.0, 1.0, 1.0), 0.0, 0.5), nt.ramp(sway, (1.0, 1.0, 1.0), (0.70, 0.66, 0.62), 0.5, 1.0) if season == "photo" else (1.0, 1.0, 1.0), "MULTIPLY"), "MULTIPLY")                                    # damp, rotten foot; weathered tips
    for k, c in ((2.0, plume), (3.0, head), (4.0, (0.45, 0.33, 0.20))):
        col = nt.mix(nt.math("COMPARE", part, k), col, c)
    fibre_surface(nt, col, 0.28 if season == "photo" else 0.45, 0.42, (1.2, 1.05, 0.8) if season == "photo" else (1.1, 1.15, 0.6))
    return m


def foot_mat(season):
    m, nt = C.new_mat("VegReedFoot_" + season); v = nt.math("ADD", nt.math("MULTIPLY", nt.attr_any("rnd"), 0.5), nt.math("MULTIPLY", nt.attr("lrnd"), 0.5))
    col = nt.ramp(v, (0.035, 0.080, 0.012), (0.30, 0.40, 0.085), 0.1, 0.85); col = nt.mix(nt.math("GREATER_THAN", nt.attr("lrnd"), 0.93), col, (0.55, 0.42, 0.24))      # a few dead blades
    fibre_surface(nt, nt.mix(1.0, col, grey(nt, nt.attr("leafu"), 0.55, 1.1), "MULTIPLY"), 0.4, 0.45, (1.3, 1.15, 0.5))
    return m


# ------------------------------------------------------------------ build / bake interface
def build(season, coll_, parent=None, density=60.0):
    C.season_ok(season)
    pc = bpy.data.collections.new("VegReedProtos"); coll_.children.link(pc)
    pc.hide_render = False
    protos = build_protos(pc, season == "july")
    d = stem_points(protos, density, season == "july")
    n = len(d["pos"])
    me = bpy.data.meshes.new("VegReedPoints"); me.vertices.add(n); me.vertices.foreach_set("co", d["pos"].astype(np.float32).ravel())
    for an, ty in (("idx", "INT"), ("rot", "FLOAT_VECTOR"), ("scl", "FLOAT_VECTOR"), ("phase", "FLOAT"), ("stiff", "FLOAT"), ("hgt", "FLOAT"), ("rnd", "FLOAT"), ("stem_id", "INT"), ("has_spike", "INT"), ("kind", "INT"), ("far", "INT")):
        a = me.attributes.new(an, ty, "POINT"); a.data.foreach_set("vector" if ty == "FLOAT_VECTOR" else "value", np.asarray(d[an]).ravel())
    me.materials.append(reed_mat(season))
    o = C.obj("VegReeds", me, coll_, parent)
    md = o.modifiers.new("Wind", "NODES"); md.node_group = wind_group(pc)
    set_input(o, "Stems", n)
    for p, _, _ in protos:
        p.data.materials.append(me.materials[0])
    build_understorey(season, coll_, parent, me.materials[0])
    C.exclude(pc)                              # instanced through Collection Info; the protos themselves never render
    return o


def export_stems(o, path):
    me = o.data
    out = {"pivot": np.array([v.co[:] for v in me.vertices], np.float32)}
    for an in ("idx", "kind", "far", "rot", "scl", "phase", "stiff", "hgt", "rnd", "stem_id", "has_spike"):
        a = me.attributes[an]; k = 3 if a.data_type == "FLOAT_VECTOR" else 1
        arr = np.empty(len(me.vertices) * k, np.float32 if a.data_type != "INT" else np.int32)
        a.data.foreach_get("vector" if k == 3 else "value", arr); out[an] = arr.reshape(-1, k) if k == 3 else arr
    np.savez_compressed(path, **out)
    return path


def bake_to_exr(npz, exr):
    d = np.load(npz); tip = np.asarray(d["tip"], np.float32)
    F, N, two = tip.shape
    assert two == 2 and F >= 1 and N >= 1, tip.shape
    im = bpy.data.images.new(os.path.basename(exr), N, F, alpha=True, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"            # raw data: no colour transform when saving / sampling
    px = np.zeros((F, N, 4), np.float32); px[..., :2] = tip; px[..., 3] = 1.0
    if "dz" in d.files:                                   # wind/ bake: tip height change, B channel
        px[..., 2] = np.asarray(d["dz"], np.float32)
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw = exr; im.file_format = "OPEN_EXR"; im.save()
    bpy.data.images.remove(im)
    return exr


def set_baked(o, exr, frames):
    im = bpy.data.images.load(exr, check_existing=False); im.colorspace_settings.name = "Non-Color"
    assert im.is_float, exr
    set_input(o, "Bake Image", im); set_input(o, "Bake Frames", int(frames)); set_input(o, "Source", 1)


def synthetic_bake(o, npz, frames=48, fps=24.0, amp=0.25):
    """Test bake in the documented format: a travelling sine gust, so the baked path can be checked without the GPU sim."""
    piv = np.array([v.co[:] for v in o.data.vertices], np.float32)
    t = np.arange(frames)[:, None] / fps
    ph = piv[None, :, 0] * 0.8 + piv[None, :, 1] * 0.3 - 2 * np.pi * 0.5 * t
    tip = np.stack([amp * (0.5 + 0.5 * np.sin(ph)), 0.05 * np.cos(ph * 1.3)], -1).astype(np.float32)
    dz = (-0.1 * np.sin(ph) ** 2).astype(np.float32)
    np.savez_compressed(npz, tip=tip, dz=dz, fps=fps)
    return npz


def rigid_closeup(o, full_npz, pc2, stem_ids):
    """Close-ups: exact rod motion with leaves / plumes turning rigidly with the stem (wind/apply.deform), for the stems stem_ids.
    full_npz: wind's data/cache/wind/<name>_full.npz (its stem_id order must match this band). Writes a .pc2 point cache and returns a new
    object "VegReedsRigid" (realized rest geometry of those stems + Mesh Cache modifier, no Python at render time); the same stems are
    removed from the GN object via the point attribute 'rigid'. Frame 1 = loop frame 0."""
    import sys
    sys.path.insert(0, os.path.join(C.HERE, "wind"))
    import apply as WA
    sc = bpy.context.scene
    keep = {nm: getattr(o.modifiers["Wind"].properties.inputs, _ident(o, nm)).value for nm in ("Source", "Mean Bend", "Gust", "Flutter", "Keep Attributes")}
    for nm, val in (("Source", 0), ("Mean Bend", 0.0), ("Gust", 0.0), ("Flutter", 0.0), ("Keep Attributes", 1)):
        set_input(o, nm, val)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    for nm, val in keep.items():
        set_input(o, nm, val)
    n = len(me.vertices)
    def get(name, k=1, dt=np.float32):
        arr = np.empty(n * k, dt); me.attributes[name].data.foreach_get("vector" if k == 3 else "value", arr); return arr.reshape(n, k) if k > 1 else arr
    rest = get("position", 3); sid = get("stem_id", 1, np.int32); sw = get("sway"); piv = get("pivot", 3)
    sel = np.isin(sid, np.asarray(stem_ids))
    assert sel.any(), "no vertices for these stems"
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v, s_ in zip(bm.verts, sel) if not s_], context="VERTS"); bm.to_mesh(me); bm.free()
    d = np.load(full_npz)
    col = {int(k): i for i, k in enumerate(d["stem_id"])}
    q, qr, sl, sg = d["q"], d["q_rest"], d["seg_len"], d["sgn"]
    F = q.shape[0]
    rs, ss, ps, ids = rest[sel], sw[sel], piv[sel], sid[sel]
    out = np.empty((F, len(rs), 3), np.float32)
    for s_ in np.unique(ids):
        k = ids == s_; c = col[int(s_)]
        P = rs[k] - ps[k]
        for f in range(F):
            out[f, k] = ps[k] + WA.deform(P, ss[k], qr[c], q[f, c].astype(np.float64), sl[c], sg[c])
    WA.write_pc2(pc2, out)
    r = C.obj("VegReedsRigid", me, o.users_collection[0], o.parent)
    mc = r.modifiers.new("Wind", "MESH_CACHE"); mc.cache_format = "PC2"; mc.filepath = pc2; mc.frame_start = 1.0
    ra = o.data.attributes.get("rigid") or o.data.attributes.new("rigid", "INT", "POINT")
    flag = np.zeros(len(o.data.vertices), np.int32); flag[np.isin(np.arange(len(flag)), stem_ids)] = 1
    ra.data.foreach_set("value", flag)
    return r


def _ident(o, name):
    return next(it.identifier for it in o.modifiers["Wind"].node_group.interface.items_tree if getattr(it, "in_out", "") == "INPUT" and it.name == name)
