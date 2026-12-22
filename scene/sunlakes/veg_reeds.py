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
Prototypes 0-12 are the near LOD (0-5 phragmites, 6-9 cattail, 10-12 broken, as wind/reedsim.kind_of_idx assumes); 13-18 are a light far
LOD (13-15 phragmites, 16-17 cattail, 18 broken) used beyond 7 m from the lawn edge: use the exported 'kind', not idx, for those.
    far int: 1 = stem more than 0.7 m beyond the lawn edge: a rigidly tilting instance (memory), near or far LOD prototype.
The geometry-nodes modifier "Wind" (node group VegReedWind) stores pivot = point position, instances the prototypes, and
  * near stems (far = 0): realizes them (every vertex carries sway, part, leafu, pivot, phase, stiff, hgt, rnd, stem_id) and bends
    each about its pivot as below; afterwards it drops all attributes but part / leafu / rnd (modifier input "Keep Attributes" = 1
    keeps them, for bake checks and rigid_closeup());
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
    def __init__(s):
        s.V, s.F, s.sw, s.pt, s.lu, s.n = [], [], [], [], [], 0

    def add(s, V, F, sw, pt, lu):
        s.V.append(np.asarray(V, float)); s.F.append(np.asarray(F) + s.n); s.sw.append(np.asarray(sw, float)); s.pt.append(np.full(len(V), pt, float))
        s.lu.append(np.asarray(lu, float)); s.n += len(V)

    def tube(s, path, r, sides, sw, pt):
        path = np.asarray(path, float); n = len(path)
        tan = np.gradient(path, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True)
        a = np.cross(tan, [0.3, 0.1, 0.9]); a /= np.linalg.norm(a, axis=1, keepdims=True); b = np.cross(tan, a)
        ang = 2 * np.pi * np.arange(sides) / sides
        V = path[:, None] + np.asarray(r)[:, None, None] * (np.cos(ang)[None, :, None] * a[:, None] + np.sin(ang)[None, :, None] * b[:, None])
        i = np.arange(n - 1)[:, None] * sides; j = np.arange(sides)[None]
        F = np.stack([i + j, i + (j + 1) % sides, i + sides + (j + 1) % sides, i + sides + j], -1).reshape(-1, 4)
        s.add(V.reshape(-1, 3), F, np.repeat(sw, sides), pt, np.repeat(sw, sides))

    def ribbon(s, path, w, side, sw, pt, fold=0.25):
        """Leaf strap with a midrib fold (V cross-section): 3 vertices per row."""
        path = np.asarray(path, float); n = len(path)
        tan = np.gradient(path, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True)
        side = np.asarray(side, float)
        sd = side - (tan @ side)[:, None] * tan; sd /= np.linalg.norm(sd, axis=1, keepdims=True)
        nr = np.cross(tan, sd)
        w = np.asarray(w)[:, None]
        V = np.stack([path + sd * w + nr * w * fold, path, path - sd * w + nr * w * fold], 1).reshape(-1, 3)
        i = np.arange(n - 1)[:, None] * 3
        F = np.concatenate([np.stack([i, i + 1, i + 4, i + 3], -1), np.stack([i + 1, i + 2, i + 5, i + 4], -1)], 1).reshape(-1, 4)
        lu = np.repeat(np.linspace(0, 1, n), 3)
        s.add(V, F, np.repeat(sw, 3), pt, lu)

    def cat(s):
        return np.concatenate(s.V), np.concatenate(s.F), np.concatenate(s.sw), np.concatenate(s.pt), np.concatenate(s.lu)


def leaf_path(rng, p0, d0, L, droop, n=9, kink=None):
    """Arching strap: starts along d0, bends down with droop; kink: (t, angle) breaks it (dry, snapped leaves)."""
    pts = [np.asarray(p0, float)]; d = np.asarray(d0, float) / np.linalg.norm(d0)
    for i in range(n - 1):
        t = i / (n - 1)
        d = d + np.array([0, 0, -droop * (0.4 + t) / n * 3]) + rng.normal(0, 0.03, 3)
        if kink is not None and abs(t - kink[0]) < 0.5 / n:
            d = d + np.array([d[0], d[1], 0]) * 0.2 + np.array([0, 0, -kink[1]])
        d /= np.linalg.norm(d)
        pts.append(pts[-1] + d * L / (n - 1))
    return np.array(pts)


def proto_phrag(rng, H, broken=False, far=False, plume=True):
    g = G()
    lean = rng.normal(0, 0.09, 2)
    z = np.linspace(0, H, 12)
    curve = np.stack([lean[0] * (z / H) ** 2 * H, lean[1] * (z / H) ** 2 * H, z], -1)
    if broken:   # snapped culm: top part folds over
        k = rng.integers(5, 9); ang = rng.uniform(0.9, 1.8); az = rng.uniform(0, 6.28)
        for i in range(k + 1, 12):                          # the snapped part bends over in an arc (old, weathered culm), some to the ground
            a_ = ang * min(1.0, 0.55 + 0.45 * (i - k) / 3); d = np.array([math.cos(az) * math.sin(a_), math.sin(az) * math.sin(a_), math.cos(a_)])
            curve[i] = curve[i - 1] + d * (z[i] - z[i - 1])
        curve[:, 2] = np.maximum(curve[:, 2], 0.03)
    sw = np.clip(curve[:, 2] / H, 0, 1) if not broken else np.linspace(0, 1, 12)
    g.tube(curve, np.linspace(0.0045, 0.002, 12), 3 if far else 4, sw, 0)
    nl = rng.integers(4, 7) if far else rng.integers(5, 9)
    for i in range(nl):
        t = 0.2 + 0.7 * i / nl + rng.uniform(-0.03, 0.03)
        k = int(t * 11); p0 = curve[k]
        az = i * 2.4 + rng.normal(0, 0.4)
        d0 = np.array([math.cos(az), math.sin(az), 1.6 + rng.normal(0, 0.3)])
        L = rng.uniform(0.30, 0.62) * (1.2 - 0.5 * t)
        kink = (rng.uniform(0.3, 0.8), rng.uniform(0.5, 1.2)) if rng.random() < 0.55 else None
        nn = 4 if far else 7
        pth = leaf_path(rng, p0, d0, L * (1.2 if far else 1.0), rng.uniform(0.3, 0.9), nn, kink)
        w = (0.0065 if far else 0.006) * np.sin(np.pi * np.clip(np.linspace(0.08, 1, nn), 0, 1)) ** 0.6 + 0.001
        g.ribbon(pth, w, [-math.sin(az), math.cos(az), 0], np.clip(sw[k] + np.linspace(0, L / H, nn) * 0.5, 0, 1), 1)
    if not broken and plume:   # plume: drooping panicle of fine branchlets at the top
        top = curve[-1]; nb = 4 if far else 14
        for i in range(nb):
            az = i * 2.4 + rng.normal(0, 0.3); t = i / nb
            p0 = top - np.array([0, 0, 0.22 * t])
            d0 = np.array([math.cos(az) * 0.5 + lean[0] * 3, math.sin(az) * 0.5 + lean[1] * 3, 1.0])
            pth = leaf_path(rng, p0, d0, rng.uniform(0.12, 0.22) * (1 - 0.4 * t), rng.uniform(0.8, 1.6), 3 if far else 5)
            g.ribbon(pth, np.linspace(0.016 if far else 0.008, 0.003, 3 if far else 5), [-math.sin(az), math.cos(az), 0], np.ones(len(pth)) * (1 - 0.1 * t), 2, fold=0.6)
    return g


def proto_cattail(rng, H, spike=True, far=False):
    g = G()
    nl = rng.integers(6, 9) if far else rng.integers(7, 12)
    for i in range(nl):
        az = rng.uniform(0, 6.28)
        d0 = np.array([math.cos(az) * 0.3, math.sin(az) * 0.3, 1.0])
        L = H * rng.uniform(0.7, 1.25)
        kink = (rng.uniform(0.35, 0.85), rng.uniform(0.9, 2.2)) if rng.random() < 0.8 else None
        nn = 5 if far else 10
        pth = leaf_path(rng, np.array([math.cos(az) * 0.02, math.sin(az) * 0.02, 0]), d0, L, rng.uniform(0.25, 0.75), nn, kink)
        w = np.linspace(0.0075 if far else 0.0065, 0.0025, nn) * rng.uniform(0.8, 1.2)
        g.ribbon(pth, w, [-math.sin(az), math.cos(az), 0], np.clip(np.clip(pth[:, 2] / H, 0, 1) * 0.5 + np.linspace(0, 0.5, nn) * L / H, 0, 1), 1, fold=0.35)
    if spike:
        lean = rng.normal(0, 0.04, 2); z = np.linspace(0, H * 1.08, 10)
        path = np.stack([lean[0] * z ** 2 / H, lean[1] * z ** 2 / H, z], -1)
        g.tube(path, np.linspace(0.005, 0.003, 10), 4, z / z[-1], 0)
        top = path[-1]; hl = rng.uniform(0.14, 0.22)
        hz = np.linspace(-hl - 0.05, -0.05, 7)
        hp = top + np.stack([lean[0] * 2 * hz / H, lean[1] * 2 * hz / H, hz], -1)
        g.tube(hp, 0.014 * np.sin(np.pi * np.linspace(0.1, 0.9, 7)) ** 0.3, 4 if far else 8, np.ones(7), 3)
        g.tube(np.stack([top, top + np.array([0, 0, 0.13])]), [0.002, 0.001], 3, [1, 1], 4)
    return g


def build_protos(coll_, july):
    rng = np.random.default_rng(31)
    objs = []
    specs = [("P", rng.uniform(1.5, 1.85), False) for _ in range(N_PROTO_PHRAG)] + [("C", rng.uniform(1.2, 1.5), False) for _ in range(N_PROTO_CAT)] + \
            [("B", rng.uniform(1.3, 1.6), False) for _ in range(N_PROTO_BROKEN)] + \
            [("P", rng.uniform(1.5, 1.85), True) for _ in range(3)] + [("C", rng.uniform(1.2, 1.5), True) for _ in range(2)] + [("B", 1.45, True)]
    for i, (kind, H, far) in enumerate(specs):
        if kind == "C":
            g = proto_cattail(rng, H, spike=(rng.random() < 0.3 or i in (N_PROTO_PHRAG, 13 + 3)) and july, far=far)
        else:
            g = proto_phrag(rng, H, broken=kind == "B", far=far, plume=july or i in (0, 13))
        V, F, sw, pt, lu = g.cat()
        me = C.mesh_from(f"VegReedProto{i:02d}{kind}", V, F, {"sway": ("POINT", sw), "part": ("POINT", pt), "leafu": ("POINT", lu)})
        o = C.obj(me.name, me, coll_)
        o.location = (0, 0, -500.0)                    # protos must not render (Reset Children ignores it)
        o["has_spike"] = int(kind == "C" and bool((pt == 3).any())); o["far"] = int(far)
        objs.append((o, kind, H))
    return objs


# ------------------------------------------------------------------ placement
def top_world(col, d):
    """World height (m above the lake) at forward distance d of the photo's reed-top line above column col (veg_common.TOP_PX)."""
    B = np.array(C.TOP_PX, float)
    row = np.interp(col, B[:, 0], B[:, 1])
    return C.CAM["pos"][2] - (row - C.CAM["row_horizon"]) * d / C.CAM["f_px"]


def stem_points(protos, density=60.0, july=False, seed=8, x_range=(-27.0, 26.0), near=7.0, bend=0.7, max_stems=60000):
    """Stems from the lawn edge (C.front_line) to the open water (C.back_line + 1 m): density 'density' / m2 at the edge falling to
    ~10 / m2 deep in the band; near-LOD prototypes within 'near' m of the edge, light far-LOD prototypes beyond. Heights follow the
    photo's reed-top line (so the band's top lands on SPEC 3.1's near-water rows), ragged, with lodged patches."""
    rng = np.random.default_rng(seed)
    F, B = C.front_line(), C.back_line()
    y0, y1 = F[:, 1].min() - 1, B[:, 1].max() + 2
    n = int((x_range[1] - x_range[0]) * (y1 - y0) * density)
    P = np.stack([rng.uniform(*x_range, n), rng.uniform(y0, y1, n)], -1)
    s = C.front_dist(P[:, 0], P[:, 1]); sb = C.back_dist(P[:, 0], P[:, 1])
    a = P[:, 0]
    edge = 0.25 + 0.6 * np.sin(a * 0.9) ** 2 + 0.6 * np.sin(a * 0.31 + 1) ** 2                       # ragged front edge
    dens = (density * np.exp(-np.clip(s, 0, None) / 8.0) + 11.0) / density
    patch = 0.55 + 0.45 * np.sin(1.3 * a + 1.9 * np.sin(0.7 * P[:, 1])) * np.sin(1.1 * P[:, 1] + 1.4 * np.sin(0.5 * a))        # thin and thick places
    dens = dens * np.clip(0.45 + patch, 0.4, 1.0)
    keep = (s > -0.25 + edge * 0.5 * rng.random(n)) & (sb < 1.0 - 2.0 * rng.random(n) ** 2) & (rng.random(n) < dens)
    P, s = P[keep], s[keep]
    col = C.project(np.stack([P[:, 0], P[:, 1], np.zeros(len(P))], -1))[:, 0]
    taper = C.smoothstep(1105, 1000, col)                                   # thins out and shortens into the right willow
    keep = (col > -120) & (rng.random(len(P)) < taper)
    P, s, col, taper = P[keep], s[keep], col[keep], taper[keep]
    assert len(P) < max_stems, len(P)
    n = len(P)
    z = C.ground_z(P[:, 0], P[:, 1])
    kinds = np.array([k for _, k, _ in protos]); Hs = np.array([h for _, _, h in protos]); far = np.array([p["far"] for p, _, _ in protos], bool)
    isfar = s > near; rigid = s > bend                                  # rigid: stays an instance that tilts about its base
    u = rng.random(n)
    def pick(mask_far):
        ids = {k: np.where((kinds == k) & (far == mask_far))[0] for k in "PCB"}
        return np.where(u < 0.45, ids["P"][rng.integers(0, len(ids["P"]), n)], np.where(u < 0.72, ids["C"][rng.integers(0, len(ids["C"]), n)], ids["B"][rng.integers(0, len(ids["B"]), n)]))
    u = np.where(rng.random(n) < 0.15, 0.80 + 0.2 * rng.random(n), u)       # more broken culms (photo: tangled, snapped)
    idx = np.where(isfar, pick(True), pick(False))
    ht = np.clip(top_world(col, P[:, 1]) - (z + C.foot()), 0.5, 2.1)                                   # height that reaches the top line
    hgt = ht * rng.uniform(0.60, 1.0, n) * (1 - 0.62 * C.smoothstep(3.2, 0.0, s)) * (0.55 + 0.45 * taper)
    # no top may rise above the photo's reed-top line (near-water rows, BACK_PX): shorten, drop the hopeless ones
    lim = np.interp(col, np.array(C.TOP_PX, float)[:, 0], np.array(C.TOP_PX, float)[:, 1]) - 2.0
    zt = C.CAM["h"] - (lim - C.CAM["row_horizon"]) * P[:, 1] / C.CAM["f_px"] - z                 # max height above the ground
    hgt = np.minimum(hgt, zt)
    ok = hgt > 0.35
    P, s, col, z, hgt, u, rigid, idx = P[ok], s[ok], col[ok], z[ok], hgt[ok], u[ok], rigid[ok], idx[ok]
    n = len(P)
    hfac = hgt / Hs[idx]
    x_, y_ = P[:, 0], P[:, 1]; wv = lambda a, b, c, k: np.sin(a * x_ + k * np.sin(b * y_ + c)) * np.sin(b * y_ + k * np.sin(a * x_ + 2 * c))
    lodge = C.smoothstep(0.10, 0.45, wv(1.15, 0.9, 1.3, 1.4)) * (rng.random(n) < 0.8)                  # patches 1-2 m wide, beaten flat by winter: each with its own direction
    laz = 2.2 * np.sin(0.8 * x_ + 1.1) + 1.7 * np.sin(0.7 * y_ + 0.6 * x_); hgt = hgt * (1 - 0.15 * lodge)
    # tangle: each culm its own way, on top of patches that were swept the same way by last winter's wind
    sweep = np.stack([0.20 * np.sin(P[:, 1] * 0.9 + 1.7 * np.sin(P[:, 0] * 0.35)), 0.34 * np.sin(P[:, 0] * 0.62 + 0.5 * P[:, 1] + 1.1 * np.sin(P[:, 1] * 0.5)) + 0.10], -1)
    lean = rng.normal(0, 0.36, (n, 2)) + sweep + lodge[:, None] * np.stack([np.cos(laz), np.sin(laz)], -1) * rng.uniform(0.6, 1.25, (n, 1))
    lean += (rng.random((n, 1)) < 0.35) * rng.normal(0, 0.75, (n, 2))                                # fallen / leaning culms
    lean *= (0.55 if july else 1.0) * np.minimum(1.0, 1.3 / np.maximum(np.hypot(*lean.T), 1e-6))[:, None]            # at most ~75 deg from upright; green reeds stand better
    rot = np.stack([lean[:, 0], lean[:, 1], rng.uniform(0, 2 * np.pi, n)], -1)
    sx = np.sqrt(hfac)
    scl = np.stack([sx * rng.uniform(0.9, 1.1, n), sx * rng.uniform(0.9, 1.1, n), hfac], -1)
    pos = np.stack([P[:, 0], P[:, 1], z - 0.03], -1)
    tone = 0.5 + 0.5 * np.sin(0.9 * P[:, 0] + 2.0 * np.sin(0.55 * P[:, 1])) * np.sin(0.8 * P[:, 1] + 1.6 * np.sin(0.7 * P[:, 0]))      # weathered dark and pale patches
    spike = np.array([p["has_spike"] for p, _, _ in protos], np.int32)
    kind = np.array([{"P": 0, "C": 1, "B": 2}[k] for k in kinds], np.int32)[idx]
    return dict(pos=pos, idx=idx.astype(np.int32), kind=kind, far=rigid.astype(np.int32), has_spike=spike[idx], rot=rot, scl=scl, phase=rng.uniform(0, 2 * np.pi, n),
                stiff=rng.uniform(0.6, 1.6, n) * (0.8 + 0.4 * (kind == 1)), hgt=hgt, rnd=np.clip(0.72 * rng.random(n) + 0.38 * tone - 0.05, 0, 1), stem_id=np.arange(n, dtype=np.int32))


# ------------------------------------------------------------------ geometry nodes: instancing + wind
WIND_INPUTS = [   # name, socket, default, min, max
    ("Source", "NodeSocketInt", 0, 0, 1), ("Wind Dir", "NodeSocketFloat", 200.0, -360.0, 360.0), ("Mean Bend", "NodeSocketFloat", 0.05, 0.0, 2.0),
    ("Gust", "NodeSocketFloat", 0.10, 0.0, 2.0), ("Gust Scale", "NodeSocketFloat", 0.18, 0.001, 10.0), ("Gust Speed", "NodeSocketFloat", 3.0, 0.0, 30.0),
    ("Flutter", "NodeSocketFloat", 0.025, 0.0, 1.0), ("Flutter Hz", "NodeSocketFloat", 0.9, 0.0, 10.0), ("Bake Frames", "NodeSocketInt", 1, 1, 100000),
    ("Stems", "NodeSocketInt", 1, 1, 10000000), ("Keep Attributes", "NodeSocketInt", 0, 0, 1)]


DROP_ATTRS = ("sway", "pivot", "idx", "kind", "rot", "scl", "phase", "stiff", "hgt", "stem_id", "has_spike", "rigid", "far")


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
def reed_mat(season):
    m, nt = C.new_mat("VegReed_" + season)
    part = nt.attr("part"); lu = nt.attr("leafu")
    ri = nt.n("ShaderNodeAttribute"); ri.attribute_name = "rnd"; ri.attribute_type = "INSTANCER"
    rnd = nt.math("ADD", nt.attr("rnd"), ri.outputs["Fac"])          # realized stems: mesh attribute; far instances: instancer attribute
    if season == "photo":     # last year's dead reeds: pale straw to warm gold, greyer old leaves, buff plumes, dark brown cattails
        straw = nt.ramp(rnd, (0.24, 0.120, 0.062), (0.98, 0.70, 0.46))          # pinkish straw: photo 176,141,112
        leaf = nt.ramp(nt.math("ADD", rnd, nt.math("MULTIPLY", lu, 0.3)), (0.20, 0.095, 0.050), (0.98, 0.70, 0.46))
        plume = (0.62, 0.55, 0.45)
    else:                     # July: green culms and leaves, drying gold from the leaf tips, gold-brown plumes
        straw = nt.ramp(rnd, (0.20, 0.34, 0.08), (0.36, 0.44, 0.12))
        g = nt.ramp(rnd, (0.16, 0.30, 0.07), (0.30, 0.40, 0.10))
        leaf = nt.mix(nt.maprange(nt.math("ADD", lu, nt.math("MULTIPLY", rnd, 0.35)), 0.7, 1.15), g, (0.66, 0.52, 0.26))
        plume = (0.48, 0.34, 0.20)
    col = nt.mix(nt.math("COMPARE", part, 1.0), straw, leaf)
    col = nt.mix(nt.math("COMPARE", part, 2.0), col, plume)
    col = nt.mix(nt.math("COMPARE", part, 3.0), col, (0.20, 0.11, 0.05) if season == "july" else (0.28, 0.18, 0.10))
    col = nt.mix(nt.math("COMPARE", part, 4.0), col, (0.45, 0.36, 0.22))
    oc = nt.n("ShaderNodeAmbientOcclusion"); oc.inputs["Distance"].default_value = 0.4; oc.samples = 8; nt.l(col, oc.inputs["Color"])
    base = nt.mix(nt.maprange(oc.outputs["AO"], 0, 1, 0.15, 1.0), (0.0, 0.0, 0.0), oc.outputs["Color"])   # dark tangled interior of the band
    C.plant_surface(nt, base, trans=0.32 if season == "photo" else 0.45, rough=0.5, spec=0.4, trans_tint=(1.35, 1.15, 0.7))   # side / back lit: sun left-front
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
