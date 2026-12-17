"""Tree geometry for exterior/trees.py (numpy only, no bpy): recursive branching skeletons, displaced bark tubes, leaf-spray cards,
lumpy foliage blobs, tiered Lebanon cedar. All meshes are quads in an Acc; tree.py turns an Acc into a Blender mesh.

Acc vertex data: Shade colour attribute (R = brightness, G = per-card random, B = card kind), Nrm colour attribute (outward shading normal*0.5+0.5), UV.
Material slots: 0 bark, 1 leaf cards (alpha), 2 foliage blobs / cores."""
import math
import numpy as np

_CUBE = {}
GOLD = 2.39996323


class Acc:
    def __init__(s):
        s.V, s.F, s.S, s.U, s.M, s.N, s.n = [], [], [], [], [], [], 0

    def add(s, v, f, shade, uv=None, mi=0, nrm=None, rnd=0.0, kind=0.0):
        v = np.asarray(v, np.float32); f = np.asarray(f, np.int64)
        assert v.ndim == 2 and f.ndim == 2 and f.shape[1] == 4, (v.shape, f.shape)
        sh = np.zeros((len(v), 3), np.float32); sh[:, 0] = shade; sh[:, 1] = rnd; sh[:, 2] = kind
        s.V.append(v); s.F.append(f + s.n); s.S.append(sh); s.n += len(v)
        s.U.append(np.asarray(uv, np.float32) if uv is not None else np.zeros((len(v), 2), np.float32))
        s.M.append(np.full(len(f), mi, np.int32))
        if nrm is None:
            nrm = np.tile([0.0, 0.0, 1.0], (len(v), 1))
        s.N.append(np.asarray(nrm, np.float32))

    def cat(s):
        assert s.n, "empty mesh"
        return (np.concatenate(s.V), np.concatenate(s.F), np.concatenate(s.S), np.concatenate(s.U), np.concatenate(s.M), np.concatenate(s.N))


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


# ------------------------------------------------------------------ bark tube with real displacement
def frames(path):
    """Rotation-minimising frames along a polyline: (tangent, s, t) each (n, 3)."""
    tan = unit(np.gradient(path, axis=0))
    ref = np.array([0.0, 0.0, 1.0]) if abs(tan[0, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    s = unit(np.cross(tan[0], ref)); S = [s]
    for i in range(1, len(path)):
        s = unit(S[-1] - np.dot(S[-1], tan[i]) * tan[i]); S.append(s)
    S = np.array(S)
    return tan, S, np.cross(tan, S)


def resample(path, radii, ds):
    seg = np.linalg.norm(np.diff(path, axis=0), axis=1); L = np.concatenate([[0], np.cumsum(seg)])
    n = max(3, int(L[-1] / ds) + 2); q = np.linspace(0, L[-1], n)
    return np.stack([np.interp(q, L, path[:, k]) for k in range(3)], -1), np.interp(q, L, radii), q


def tube(acc, path, radii, ds, seg, tile=2.0, height=None, amp=0.0, shade=0.5, mi=0, wob=None):
    """Tapered tube along a polyline. height: grayscale (h, w) float array in 0..1 tiling bark (UV in tile units); radial offset (height-0.5)*amp.
    Smooth wob(u, v) callable adds low-frequency lumps (m)."""
    path, radii, arc = resample(np.asarray(path, float), np.asarray(radii, float), ds)
    n = len(path)
    tan, S, T = frames(path)
    nrep = max(1, int(round(2 * math.pi * radii[0] / tile)))
    j = np.arange(seg + 1)
    ang = 2 * np.pi * j / seg
    uu = np.tile(nrep * j / seg, (n, 1)); vv = np.tile(arc[:, None] / tile, (1, seg + 1))
    rad = np.repeat(radii[:, None], seg + 1, 1)
    if height is not None and amp > 0:
        h, w = height.shape
        hv = height[(vv * h).astype(int) % h, (uu * w).astype(int) % w]
        rad = rad + (hv - 0.5) * amp * np.clip(radii[:, None] / max(radii[0], 1e-3), 0.25, 1.0)
    if wob is not None:
        rad = rad + wob(uu, vv)
    ring = path[:, None, :] + rad[..., None] * (np.cos(ang)[None, :, None] * S[:, None, :] + np.sin(ang)[None, :, None] * T[:, None, :])
    nrm = unit(np.cos(ang)[None, :, None] * S[:, None, :] + np.sin(ang)[None, :, None] * T[:, None, :]).reshape(-1, 3)
    ii = np.arange(n - 1)[:, None] * (seg + 1) + np.arange(seg)[None, :]
    q = np.stack([ii, ii + 1, ii + seg + 2, ii + seg + 1], -1).reshape(-1, 4)
    acc.add(ring.reshape(-1, 3), q, np.full(n * (seg + 1), shade), np.stack([uu, vv], -1).reshape(-1, 2), mi=mi, nrm=nrm)


# ------------------------------------------------------------------ foliage primitives
def cube_sphere(K):
    if K in _CUBE:
        return _CUBE[K]
    idx, pts = {}, []
    def vid(p):
        if p not in idx:
            idx[p] = len(pts); pts.append(p)
        return idx[p]
    quads = []
    for a in range(3):
        for s in (0, K):
            b, c = (a + 1) % 3, (a + 2) % 3
            for i in range(K):
                for j in range(K):
                    q = []
                    for (di, dj) in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        p = [0, 0, 0]; p[a] = s; p[b] = i + di; p[c] = j + dj
                        q.append(vid(tuple(p)))
                    quads.append(q)
    P = np.array(pts, float) / K * 2 - 1
    P /= np.linalg.norm(P, axis=1, keepdims=True)
    Q = np.array(quads)
    n = np.cross(P[Q[:, 1]] - P[Q[:, 0]], P[Q[:, 3]] - P[Q[:, 0]])
    flip = (n * P[Q].mean(1)).sum(1) < 0
    Q[flip] = Q[flip][:, ::-1]
    _CUBE[K] = (P, Q)
    return _CUBE[K]


def blob(acc, rng, c, r, K, bright, amp=0.3, squash=1.0, mi=2, rnd=0.0):
    """Lumpy foliage mass: noise-displaced cube sphere; shade by up-facing and brightness; normals are the radial directions."""
    P, Q = cube_sphere(K)
    ph = rng.uniform(0, 6.3, (6, 3)); fr = np.concatenate([rng.uniform(1.5, 3.0, 3), rng.uniform(5.0, 9.0, 3)])
    nz = sum(np.sin(P @ (np.array([1.0, 0.7, 0.4]) * fr[i] + ph[i]) + ph[i, 0]) * (1.0 if i < 3 else 0.55) for i in range(6)) / 4.5
    rad = r * (1 + amp * nz)[:, None]
    V = np.asarray(c)[None] + P * rad * np.array([1, 1, squash])
    sh = bright * (0.55 + 0.45 * np.clip(P[:, 2] * 0.5 + 0.5, 0, 1)) * (0.85 + 0.15 * nz)
    acc.add(V, Q, sh, mi=mi, nrm=P, rnd=rnd)


def card_quads(P, b, a, hl, hw, kind_tile, rng, clump=False):
    """Leaf-spray quads: base point P, length axis b (unit), width axis a (unit); spray runs from the twig (base) outwards. UV picks atlas tile."""
    n = len(P)
    base = P - b * hl[:, None] * (1.0 if clump else 0.15)
    c = [base - a * hw[:, None], base + a * hw[:, None], base + a * hw[:, None] + b * hl[:, None] * 2.0, base - a * hw[:, None] + b * hl[:, None] * 2.0]
    V = np.stack(c, 1).reshape(-1, 3)
    tx, ty = kind_tile % 2, kind_tile // 2
    u0, u1 = (0.02, 0.98) if clump else (0.15, 0.85)
    uv = np.stack([np.stack([(tx + u0) / 2, (tx + u1) / 2, (tx + u1) / 2, (tx + u0) / 2], -1),
                   np.stack([1 - (ty + 1) / 2 + 0.002, 1 - (ty + 1) / 2 + 0.002, 1 - ty / 2 - 0.002, 1 - ty / 2 - 0.002], -1)], -1).reshape(-1, 2)
    return V, np.arange(n * 4).reshape(n, 4), uv


def cards(acc, rng, P, D, ctr, size, bright, rnd_col=None, up_bias=0.5, zr=(0.0, 1.0), clear_flat=False, clump=False):
    """One spray card per row of P (twig position) pointing along D (unit growth direction), roughly outwards from the crown centre ctr.
    size = spray length (m). Shading: darker inside the crown and low, brighter on the outside / top."""
    n = len(P)
    out = unit(P - ctr[None] + np.array([0, 0, 0.4 * size]))
    b = unit(D * 0.55 + out * 0.45 + rng.normal(0, 0.35, (n, 3)))
    if clear_flat:
        b[:, 2] *= 0.15; b = unit(b)
    nr = unit(np.cross(b, rng.normal(size=(n, 3))))
    a = unit(np.cross(nr, b))
    hl = size * rng.uniform(0.6, 1.0, n) * 0.5; hw = hl * (1.0 if clump else 0.70) * rng.uniform(0.9, 1.15, n)
    V, F, uv = card_quads(P, b, a, hl, hw, rng.integers(0, 4, n), rng, clump)
    d_ctr = np.linalg.norm(P - ctr[None], axis=1)
    rr = np.clip(d_ctr / max(np.percentile(d_ctr, 95), 1e-3), 0, 1)
    zf = np.clip((P[:, 2] - zr[0]) / max(zr[1] - zr[0], 1e-3), 0, 1)
    sh = bright * (0.42 + 0.58 * rr ** 0.8) * (0.62 + 0.38 * zf) * rng.uniform(0.85, 1.12, n)
    sn = unit(nr * np.sign((nr * out).sum(1, keepdims=True) + 1e-9) * (1 - up_bias) + out * up_bias * 1.0 + np.array([0, 0, 0.25 * up_bias]))
    acc.add(V, F, np.repeat(sh, 4), uv, mi=3 if clump else 1, nrm=np.repeat(sn, 4, axis=0), rnd=np.repeat(rng.random(n), 4))


# ------------------------------------------------------------------ deciduous species
# per species: H crown height (m), W crown width / H, T clear trunk fraction, tr trunk radius / H, stems, per order 1..3:
#   (count, polar angle range deg from parent axis, length / parent length, upward bias, droop), crown envelope shape, leaf spray size (m) etc.
SP = {
    "oak":      dict(H=19.0, W=0.90, T=0.20, tr=0.032, stems=1, o=[(10, (45, 80), 0.60, 0.10, 0.10), (8, (35, 75), 0.45, 0.14, 0.18), (9, (35, 80), 0.42, 0.10, 0.22)], shape="dome",
                     leaf="oak", ls=0.50, npt=5, cl=12, sg=1.0, lead=0.50, bark="oak", tcol=(0.20, 0.16, 0.12)),
    "hornbeam": dict(H=17.0, W=0.60, T=0.24, tr=0.022, stems=1, o=[(8, (35, 65), 0.55, 0.20, 0.06), (8, (30, 65), 0.45, 0.15, 0.12), (10, (35, 75), 0.40, 0.10, 0.18)], shape="ovoid",
                     leaf="hornbeam", ls=0.45, npt=6, cl=12, sg=0.9, lead=0.62, bark="hornbeam", tcol=(0.17, 0.16, 0.14)),
    "poplar":   dict(H=26.0, W=0.20, T=0.08, tr=0.015, stems=1, o=[(16, (14, 32), 0.30, 0.30, 0.0), (7, (30, 55), 0.35, 0.25, 0.06), (7, (30, 70), 0.40, 0.15, 0.10)], shape="column",
                     leaf="poplar", ls=0.45, npt=6, cl=16, sg=0.6, lead=0.97, bark="poplar", tcol=(0.14, 0.12, 0.10)),
    "hazel":    dict(H=4.6, W=1.00, T=0.12, tr=0.014, stems=5, o=[(5, (18, 38), 0.80, 0.20, 0.02), (6, (35, 70), 0.45, 0.14, 0.10), (7, (35, 75), 0.42, 0.10, 0.12)], shape="vase",
                     leaf="hazel", ls=0.40, npt=7, cl=14, sg=0.6, lead=0.7, bark="hazel", tcol=(0.20, 0.15, 0.11)),
    "walnut":   dict(H=14.0, W=1.10, T=0.24, tr=0.036, stems=1, o=[(6, (50, 80), 0.62, 0.10, 0.12), (7, (35, 75), 0.45, 0.14, 0.18), (8, (35, 80), 0.42, 0.10, 0.22)], shape="dome",
                     leaf="walnut", ls=0.70, npt=4, cl=10, sg=1.0, lead=0.45, bark="walnut", tcol=(0.20, 0.16, 0.12)),
    "hedge":    dict(H=5.5, W=0.90, T=0.10, tr=0.020, stems=4, o=[(4, (15, 35), 0.85, 0.25, 0.0), (6, (35, 70), 0.50, 0.12, 0.05), (7, (35, 75), 0.42, 0.10, 0.08)], shape="dome",
                     leaf="hedge", ls=0.35, npt=7, cl=14, sg=0.55, lead=0.8, bark="hazel", tcol=(0.20, 0.16, 0.12)),
}


def envelope(sp, z):
    """Crown radius (m) at height z."""
    H, zt = sp["H"], sp["H"] * sp["T"]
    R = H * sp["W"] / 2
    t = np.clip((z - zt) / (H - zt), 0, 1)
    if sp["shape"] == "column":
        return R * (0.55 + 0.45 * np.sin(np.pi * np.clip(t * 0.88 + 0.06, 0, 1)) ** 0.7)
    if sp["shape"] == "ovoid":
        return R * np.sqrt(np.clip(1 - ((t - 0.42) / 0.62) ** 2, 0.02, 1))
    if sp["shape"] == "vase":
        return R * (0.35 + 0.65 * np.sqrt(np.clip(1 - ((t - 0.75) / 0.8) ** 2, 0.02, 1)))
    return R * np.sqrt(np.clip(1 - ((t - 0.50) / 0.58) ** 2, 0.02, 1))


def skeleton(sp, rng):
    """Returns (branches [(path, radii, order)], sites (P, D) at twig tips and along twigs)."""
    H = sp["H"]; zt = H * sp["T"]; tr = H * sp["tr"]
    br, sites = [], []
    step = (H * 0.07, H * 0.035, H * 0.02, H * 0.012)

    def grow(p0, d0, L, r0, order, parent_r_end):
        n = max(4, int(L / step[min(order, 3)]) + 1)
        d = unit(np.asarray(d0, float)); pts = [np.asarray(p0, float)]
        cnt, ang, lf, upb, drp = sp["o"][min(order, 3) - 1] if order > 0 else (0, 0, 0, 0.0, 0.0)
        wob = 0.10 + 0.07 * order
        for i in range(n - 1):
            t = i / (n - 1)
            d = unit(d + rng.normal(0, wob, 3) + np.array([0, 0, upb * 0.35 - drp * t * 0.6]))
            pts.append(pts[-1] + d * L / (n - 1))
        path = np.array(pts)
        h = np.hypot(path[:, 0], path[:, 1]); env = envelope(sp, path[:, 2]) * 1.02 + 0.05
        sc = np.where(h > env, env / np.maximum(h, 1e-6), 1.0)
        if order > 0:
            path = np.concatenate([path[:, :2] * sc[:, None], path[:, 2:]], 1)
        r = np.linspace(r0, max(r0 * (0.28 if order < 3 else 0.12), 0.004), n)
        br.append((path, r, order))
        if order < 3:
            nc = int(max(2, round(sp["o"][order][0] * (L / (H * 0.55)) ** 0.5 * rng.uniform(0.8, 1.2))))
            ca, cl, cu_, cd = sp["o"][order][1], sp["o"][order][2], sp["o"][order][3], sp["o"][order][4]
            for k in range(nc):
                t = 0.18 + 0.82 * (k + rng.uniform(0, 0.8)) / nc
                i = min(n - 2, int(t * (n - 1)))
                dd = unit(path[i + 1] - path[i])
                e1 = unit(np.cross(dd, rng.normal(size=3))); e2 = np.cross(dd, e1)
                az = k * GOLD + rng.normal(0, 0.4); po = math.radians(rng.uniform(*ca))
                dch = dd * math.cos(po) + math.sin(po) * (math.cos(az) * e1 + math.sin(az) * e2)
                Lc = L * cl * (1.0 - 0.55 * t) * rng.uniform(0.75, 1.25)
                grow(path[i], dch, Lc, max(r[i] * rng.uniform(0.45, 0.62), 0.004), order + 1, r[i])
        else:
            m = max(2, int(sp["npt"] * rng.uniform(0.7, 1.3)))
            for k in range(m):
                ti = rng.uniform(0.35, 1.0) if k else 1.0
                i = min(n - 1, int(ti * (n - 1)))
                sites.append((path[i], unit(path[min(n - 1, i + 1)] - path[max(0, i - 1)])))
    stems = []
    lead = sp.get("lead", 0.45)
    for i in range(sp["stems"]):
        a = rng.uniform(0, 6.28); off = 0.0 if sp["stems"] == 1 else 0.10 * H * sp["W"] * 0.5
        b0 = np.array([math.cos(a) * off, math.sin(a) * off, 0.0])
        lean = 0.0 if sp["stems"] == 1 else rng.uniform(0.10, 0.30)
        ztop = zt + lead * (H - zt) * rng.uniform(0.9, 1.05)
        top = b0 + np.array([math.cos(a) * lean * zt, math.sin(a) * lean * zt, ztop])
        t = np.linspace(0, 1, 9)[:, None]
        path = b0 * (1 - t) + top * t + np.array([rng.normal(0, 0.010 * H), rng.normal(0, 0.010 * H), 0.0]) * np.sin(np.pi * t)
        r = np.linspace(tr * (1.0 if sp["stems"] == 1 else 0.55), tr * (0.30 if sp["stems"] == 1 else 0.20), 9)
        flare = 1 + 0.45 * np.exp(-np.arange(9) / 0.8) if sp["stems"] == 1 else 1.0
        br.append((path, r * flare, 0)); stems.append((path, r))
    n1 = sp["o"][0][0]
    for j in range(n1):
        path, r = stems[j % len(stems)]
        tj = (j // len(stems) + rng.uniform(0, 0.9)) / max(1, math.ceil(n1 / len(stems)))
        lo = zt * 0.85 / path[-1, 2]
        sfrac = np.clip(lo + (1 - lo) * tj ** 0.9, 0, 1)
        k = min(len(path) - 1, int(sfrac * (len(path) - 1)))
        p0 = path[k]
        az = j * GOLD + rng.normal(0, 0.2)
        po = math.radians(rng.uniform(*sp["o"][0][1]) * (1.0 - (0.0 if sp["shape"] == "column" else 0.65) * tj))
        d0 = np.array([math.sin(po) * math.cos(az), math.sin(po) * math.sin(az), math.cos(po)])
        L1 = H * sp["o"][0][2] * rng.uniform(0.8, 1.15) * (1.0 - 0.2 * tj)
        if sp["shape"] == "column":
            L1 = H * sp["o"][0][2] * (0.45 + 0.55 * math.sin(math.pi * np.clip(0.15 + 0.8 * tj, 0, 1)))
        r_here = max(r[k] * rng.uniform(0.55, 0.72), 0.012)
        grow(p0, d0, L1, r_here, 1, r_here)
    # extra leaf sites at the crown apex so the top is never bare
    for _ in range(4):
        sites.append((np.array([rng.normal(0, 0.03 * H), rng.normal(0, 0.03 * H), H * rng.uniform(0.88, 0.99)]), unit(np.array([0.2, 0.2, 1.0]))))
    P = np.array([s[0] for s in sites]); D = np.array([s[1] for s in sites])
    return br, (P, D)


def bark_tubes(acc, br, lod, q, bark_h, bark_amp, bark_tile, tshade=0.5):
    """Add the skeleton tubes. lod 0: all orders; 1: orders <= 2, 5-6 sides; 2: orders <= 1, 5 sides. q: quality (ring spacing metres)."""
    for (path, r, order) in br:
        if lod == 1 and order > 2 or lod == 2 and order > 1:
            continue
        r0 = float(r[0])
        if lod == 0:
            seg = int(np.clip(round(2 * math.pi * r0 / q[0]), 5, 96)); ds = max(q[1], r0 * 0.5)
        elif lod == 1:
            seg = int(np.clip(round(2 * math.pi * r0 / (q[0] * 3)), 5, 12)); ds = max(q[1] * 3, r0 * 2)
        else:
            seg = 5; ds = max(q[1] * 8, r0 * 4)
        thick = r0 > 0.02 and lod == 0
        tube(acc, path, r, ds, seg, tile=bark_tile, height=bark_h if thick else None, amp=bark_amp * min(1.0, r0 / 0.25) if thick else 0.0, shade=tshade)


def build_tree(sp, rng, lod_sets, qual, bark_h, bark_tile):
    """-> {lod: Acc}. qual: dict(bark_amp, ring0, ring1, leaf_mult). All LODs share the skeleton and the leaf site list."""
    br, (P, D) = skeleton(sp, rng)
    H = sp["H"]; ctr = np.array([0, 0, H * (sp["T"] + 1) / 2 * 0.95]); zr = (H * sp["T"] * 0.6, H)
    meshes = {}
    sel_all = np.arange(len(P))
    for lod in lod_sets:
        acc = Acc()
        bark_tubes(acc, br, lod, (qual["ring0"], qual["ring1"]), bark_h, qual["bark_amp"], bark_tile, 0.5)
        if lod == 0:
            k = np.repeat(sel_all, int(sp["cl"] * qual["leaf_mult"]))
            Pp = P[k] + rng.normal(0, sp["sg"], (len(k), 3)) * np.array([1, 1, 0.7]); Dd = D[k]
            cards(acc, rng, Pp, Dd, ctr, sp["ls"], 1.0, zr=zr)
        elif lod == 1:
            m1 = int(max(2, round(sp["cl"] * 0.4 * qual["leaf_mult"])))
            k = np.repeat(sel_all, m1)
            Pp = P[k] + rng.normal(0, sp["sg"] * 1.9, (len(k), 3)) * np.array([1, 1, 0.7]); Dd = D[k]
            cards(acc, rng, Pp, Dd, ctr, sp["ls"] * 2.4, 1.0, zr=zr, clump=True)
        else:
            keep = rng.random(len(P)) < 0.10
            cl = P[keep]
            for c in cl:
                blob(acc, rng, c + rng.normal(0, 0.25 * sp["ls"], 3), sp["ls"] * 3.4, 2, rng.uniform(0.7, 1.1) * (0.5 + 0.5 * np.clip(c[2] / H, 0, 1)), 0.35, 0.8, rnd=rng.random())
        if lod == 1:        # dark inner core so the crown never turns see-through
            R = H * sp["W"] * 0.5
            blob(acc, rng, ctr, R * 0.55, 3, 0.10, 0.30, 0.65 * (H * (1 - sp["T"])) / (H * sp["W"]) if sp["shape"] != "column" else 1.0)
        meshes[lod] = acc
    return meshes


# ------------------------------------------------------------------ cedar of Lebanon
def build_cedar(rng, H, qual, bark_h, bark_tile):
    """Hero cedar: 3 stems (main + 2 co-dominant), tiers of near-horizontal limbs every ~2 m, each limb with side shoots whose flat foliage plates
    (needle-spray cards laid almost flat, two layers) form the characteristic layered crown. Returns one Acc."""
    acc = Acc()
    S_ = H / 25.0
    stems = []
    for k, (zs, lean, hf, r0) in enumerate(((0.0, (0.0, 0.0), 0.96, 1.25 * S_), (4.8 * S_, (3.0, -1.8), 0.74, 0.55 * S_), (6.4 * S_, (-2.6, 2.4), 0.66, 0.46 * S_))):
        top = H * hf
        z = np.linspace(zs, top, 14)
        t = (z - zs) / (top - zs)
        x = lean[0] * t ** 1.3 + 0.35 * np.sin(z / 4.0 + k) * (1 if k else 1)
        y = lean[1] * t ** 1.3 + 0.28 * np.cos(z / 3.4 + 2 * k)
        path = np.stack([x, y, z], -1)
        r = r0 * (1 - 0.82 * t ** 0.9) + 0.04
        if k == 0:
            r = r * (1 + 1.0 * np.exp(-z / (1.0 * S_)))
        stems.append((path, r))
        tube(acc, path, r, qual["ring1"] * 0.8, int(np.clip(2 * math.pi * r[0] / qual["ring0"], 8, 160)), tile=bark_tile, height=bark_h, amp=qual["bark_amp"] * (r0 / 1.25) ** 0.5, shade=0.5, mi=0,
             wob=None)
    cores = []
    plate_pts = []
    cnt = 0
    for si, (path, r) in enumerate(stems):
        z0 = path[0, 2] + (3.2 if si == 0 else 2.2) * S_; ztop = path[-1, 2] - 1.5 * S_
        nz = int((ztop - z0) / (1.9 * S_)) + 1
        for tier in range(nz):
            zt = z0 + tier * 1.9 * S_ + rng.uniform(-0.55, 0.55) * S_
            frac = (zt - 0) / H
            for lb in range(int(rng.choice([1, 2, 2, 3])) if si == 0 else int(rng.choice([1, 1, 2]))):
                az = (tier * 2.1 + lb * math.pi + si * 1.3) + rng.normal(0, 0.3)
                d = np.array([math.cos(az), math.sin(az)])
                k = int(np.argmin(np.abs(path[:, 2] - zt))); base = path[k]
                Lm = (10.5 * (1.0 - 0.80 * (zt / H) ** 1.1) + 1.7) * S_ * rng.uniform(0.7, 1.25) * (0.85 if si else 1.0)
                n = 12; tt = np.linspace(0, 1, n)[:, None]
                droop = -0.10 * np.sin(tt * 2.2) * (1 - frac) + 0.14 * tt ** 2 * (0.3 + frac)
                lp = np.concatenate([base[0] + d[0] * Lm * tt ** 0.95 + 0.5 * np.sin(tt * 4 + az) * S_, base[1] + d[1] * Lm * tt ** 0.95 + 0.5 * np.cos(tt * 3.3 + az) * S_,
                                     base[2] + (0.55 + 0.4 * rng.random()) * S_ + Lm * droop], 1)
                rl = max(0.09, float(r[k]) * 0.34) * (1.0 - 0.2 * frac)
                rr_ = np.linspace(rl, 0.03, n)
                tube(acc, lp, rr_, qual["ring1"], int(np.clip(2 * math.pi * rl / qual["ring0"], 5, 40)), tile=bark_tile, height=bark_h if rl > 0.1 else None, amp=qual["bark_amp"] * 0.6 if rl > 0.1 else 0.0, shade=0.5)
                # side shoots carrying plates
                ns = int(4 + 7 * (Lm / (14 * S_)))
                for q in range(ns):
                    t_ = 0.28 + 0.72 * (q + rng.uniform(0, 0.8)) / ns
                    i_ = min(n - 2, int(t_ * (n - 1)))
                    side = 1 if q % 2 == 0 else -1
                    dl = lp[i_ + 1] - lp[i_]; dl[2] = 0; dl = unit(dl)
                    perp = np.array([-dl[1], dl[0], 0.0]) * side
                    sd = unit(dl * 0.75 + perp * 0.55 + np.array([0, 0, 0.05]))
                    Ls = Lm * (0.30 - 0.12 * t_) * rng.uniform(0.7, 1.25) + 1.5 * S_
                    p0 = lp[i_]
                    m = 6; ts = np.linspace(0, 1, m)[:, None]
                    sp_ = p0 + sd * Ls * ts + np.array([0, 0, 1]) * (0.25 * S_ * np.sin(ts * 3 + q) + 0.16 * Ls * ts ** 2 * (frac - 0.3))
                    tube(acc, sp_, np.linspace(max(rl * 0.30, 0.025), 0.012, m), qual["ring1"] * 1.5, 5, tile=bark_tile, shade=0.5)
                    # plate: flat disc of foliage around the shoot's outer 80 %
                    cx = sp_[2:].mean(0); pr = (1.45 + 0.9 * (1 - frac) + 0.8 * rng.random()) * S_ * (1 + 0.4 * Ls / (6 * S_))
                    plate_pts.append((cx, pr, sd, frac, zt, Ls, lp[i_]))
    for (path, r) in stems:                                              # foliage cap on every leader: no bare pole above the top tier
        top = path[-1]
        plate_pts.append((top + np.array([0, 0, 0.1 * S_]), 1.7 * S_, np.array([1.0, 0.0, 0.0]), 0.97, top[2], 2.0 * S_, top - np.array([0, 0, 0.5 * S_])))
    # cards for each plate (two layers); cores under each plate
    csize = qual["cedar_card"]
    for (cx, pr, sd, frac, zt, Ls, p0) in plate_pts:
        area = math.pi * pr * pr * 1.25
        nc = int(np.clip(area / (csize * csize * 0.50) * qual["cedar_dens"], 8, 400))
        ang = rng.uniform(0, 2 * math.pi, nc); rad = pr * np.sqrt(rng.random(nc)) * np.array([1.0 + 0.5 * abs(math.cos(0))])
        along = sd[:2]
        ex = np.cos(ang) * rad * 1.35; ey = np.sin(ang) * rad * 0.95
        ax = unit(np.array([sd[0], sd[1], 0.0])); ay = np.array([-ax[1], ax[0], 0.0])
        Pp = cx[None] + ex[:, None] * ax[None] + ey[:, None] * ay[None]
        layer = rng.random(nc)
        ripple = 0.28 * np.sin(ex * 1.7 + cx[0]) * np.cos(ey * 1.3 + cx[1]) * (csize / 0.9) ** 0.2
        rr_ = np.clip(rad / pr, 0, 1)
        Pp[:, 2] += 0.12 * (layer - 0.5) * pr + ripple - 0.55 * pr * 0.35 * rr_ ** 2.2 + 0.25 * pr * 0.3 * (1 - rr_) * rng.random(nc)
        # cards lie nearly flat; tilt follows the plate; length axis points radially outwards from the shoot (needles spread like a fan)
        outd = unit(np.stack([Pp[:, 0] - p0[0], Pp[:, 1] - p0[1], np.zeros(nc)], -1))
        b = unit(outd + np.array([0, 0, 0.05]) + rng.normal(0, 0.35, (nc, 3)) * np.array([1, 1, 0.45]))
        nr = unit(np.array([0, 0, 1.0])[None] + rng.normal(0, 0.22, (nc, 3)) * np.array([1, 1, 0.3]) + outd * (0.55 * rr_ ** 1.5)[:, None])
        a = unit(np.cross(nr, b)); b = unit(np.cross(a, nr))
        hl = csize * rng.uniform(0.7, 1.05, nc) * 0.5; hw = hl * 0.72
        V, F, uv = card_quads(Pp, b, a, hl, hw, rng.integers(0, 4, nc), rng)
        edge = np.clip(rad / pr, 0, 1)
        sh = (0.40 + 0.60 * frac ** 0.6) * (0.52 + 0.48 * layer) * (0.78 + 0.22 * edge) * rng.uniform(0.88, 1.1, nc)
        sn = unit(np.array([0, 0, 1.0])[None] * 0.85 + outd * 0.30 + rng.normal(0, 0.10, (nc, 3)))
        acc.add(V, F, np.repeat(sh, 4), uv, mi=1, nrm=np.repeat(sn, 4, axis=0), rnd=np.repeat(rng.random(nc), 4))
        # dark under-plate core
        blob(acc, rng, cx + np.array([0, 0, -0.25 * S_]), pr * 0.62, 2, 0.34, 0.25, 0.16, mi=2)
    return acc
