"""Trees for the Sun Lakes lawn (CGF, see veg_common): the big old cottonwood at far left with its long low branch arching right,
the young willows (left, centre), the big leafy willow and the shrub at right. Everything is real 3D geometry (no cards).

Cottonwood: traced from the photo (veg_trace.py -> data/tree_trace.json): every traced branch point lies on its pixel's camera ray,
the depth along the ray set by growth rules (old_tree_skeleton), so the photo camera sees the trace while the tree is round in 3D.
Bark: exterior/treegen.py tubes with real furrow displacement. Willows: treegen.skeleton multi-stem clumps fitted to the photo boxes.
Leaves: real folded leaf meshes (poplar / willow) instanced by Geometry Nodes around the twig tips, random orientations.
Seasons: photo = cottonwood bare, willows in young yellow-green leaf; july = cottonwood in leaf, willows deeper green.
Bark meshes have one material (bark); leaf instancers (children of their tree) carry the leaf material."""
import math, os, sys
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "exterior"))
import treegen as TG                     # noqa: E402
import veg_common as C                   # noqa: E402

unit = TG.unit

# photo positions (pixel column, base row, forward distance m) -> CGF; see veg_common.CAM
OLD_TREE = C.pix_to_ground(40, 512)[:2]                  # trunk centre (photo column 40, base row 512) on the lidar ground
DS = float(OLD_TREE[1]) / 13.4                            # the hand-fitted depths below were measured for a trunk 13.4 m away
# willows / shrub, grown to the photo outlines. base: ("front", column, metres beyond the lawn edge) or ("pix", column, row); line: photo
# outline (px; beyond the right frame edge the plant goes on by its own envelope); photo / july: leaf albedos (dark, light); stems:
# [(count, base offset x range m, base spread y m, direction mean, direction sd, length range as a share of H)];
# nb, lb: branches per stem and length share; nw, lw: wands per branch and length m; trop: pull on the wands; gap: shoot spacing m;
# skirt: low arching branches; bare: height share under which only every third wand carries leaves; leaf: shape and scale.
WILLOWS = {
    "WillowLeft": dict(base=("front", 102, 0.9), line=[(60, 268), (80, 266), (104, 278), (120, 296), (142, 290), (166, 298), (186, 316), (197, 326), (190, 350), (182, 362), (200, 384), (208, 408), (196, 428), (168, 446), (150, 520), (80, 520), (55, 460), (40, 360)],
                       photo=((0.27, 0.29, 0.045), (0.70, 0.62, 0.13)), july=((0.10, 0.18, 0.05), (0.20, 0.30, 0.09)), bark=(0.20, 0.16, 0.12), stems=[(11, (-0.12, 0.12), 0.12, (0.10, 0.0, 1.0), 0.42, (0.7, 1.15))],
                       nb=9, lb=0.42, nw=9, lw=(0.35, 0.75), trop=(0.10, 0.0, 0.10), droop=0.35, gap=0.075, skirt=0, bare=0.42, leaf=("willow", 0.62), per=12),
    "WillowCentre": dict(base=("front", 571, 5.0), line=[(534, 366), (552, 358), (568, 355), (580, 364), (588, 376), (590, 388), (600, 380), (612, 392), (630, 398), (640, 420), (634, 440), (612, 490), (540, 490), (500, 436), (490, 418), (500, 402), (520, 402), (534, 388), (542, 376)],
                         photo=((0.38, 0.39, 0.19), (0.76, 0.73, 0.48)), july=((0.11, 0.18, 0.06), (0.22, 0.30, 0.11)), bark=(0.42, 0.34, 0.26),
                         stems=[(4, (-0.06, 0.06), 0.08, (-0.03, 0.0, 1.0), 0.11, (1.0, 1.15)), (6, (-0.15, 0.1), 0.2, (-0.85, 0.0, 0.8), 0.22, (0.6, 0.95)), (6, (0.5, 0.9), 0.2, (0.15, 0.0, 1.0), 0.28, (0.5, 0.8))],
                         nb=9, lb=0.32, nw=7, lw=(0.25, 0.55), trop=(0.0, 0.0, 0.25), droop=0.10, gap=0.10, skirt=0, bare=0.25, leaf=("willow", 0.46), per=11),
    "WillowRight": dict(base=("front", 1235, 1.6), line=[(1016, 322), (1032, 306), (1052, 292), (1046, 268), (1062, 240), (1052, 208), (1064, 190), (1076, 180), (1090, 162), (1112, 168), (1130, 156), (1148, 140), (1160, 122), (1176, 114), (1196, 118), (1208, 128), (1212, 156), (1232, 150), (1258, 152), (1290, 156), (1300, 470), (1100, 466), (1080, 452), (1040, 432), (1004, 424), (998, 402), (1020, 384), (1030, 352), (1040, 334)],
                        photo=((0.10, 0.14, 0.03), (0.86, 0.87, 0.60)), july=((0.07, 0.14, 0.04), (0.34, 0.40, 0.22)), bark=(2.4, 1.95, 1.6),
                        fan=0.10, stems=[(17, (-1.4, 4.2), 1.3, (-0.44, 0.0, 1.0), 0.12, (0.80, 1.25)), (8, (5.0, 10.0), 1.6, (-0.40, 0.0, 1.0), 0.12, (0.7, 1.1)), (16, (-4.4, -0.4), 1.4, (-0.55, 0.0, 1.0), 0.18, (0.35, 0.9))],
                        nb=17, lb=0.15, nw=7, lw=(0.7, 1.5), trop=(-0.34, 0.0, 0.50), droop=0.0, gap=0.30, skirt=210, bare=0.0, leaf=("poplar", 0.70), per=28),
    "ShrubRight": dict(base=("front", 962, 4.5), line=[(898, 392), (906, 372), (930, 364), (948, 372), (962, 368), (976, 378), (992, 358), (1008, 356), (1016, 372), (1010, 400), (1004, 475), (915, 475), (900, 410)],
                       photo=((0.26, 0.28, 0.08), (0.58, 0.55, 0.22)), july=((0.10, 0.18, 0.05), (0.20, 0.28, 0.09)), bark=(0.45, 0.36, 0.28), stems=[(26, (-1.1, 1.3), 0.5, (0.0, 0.0, 1.0), 0.28, (0.7, 1.15))],
                       nb=8, lb=0.32, nw=5, lw=(0.3, 0.6), trop=(0.0, 0.0, 0.25), droop=0.10, gap=0.15, skirt=0, bare=0.2, leaf=("willow", 0.7), per=12),
}


def base_point(spec):
    kind, col, v = spec
    if kind == "pix":
        return C.pix_to_ground(col, v)
    lo, hi = C.CAM["H"] - 1.0, C.CAM["row_horizon"] + 3.0                    # near row, far row: bisect to the ground point v m past the lawn edge
    for _ in range(18):
        m = 0.5 * (lo + hi); P = C.pix_to_ground(col, m)
        lo, hi = (lo, m) if C.front_dist(P[0], P[1]) >= v else (m, hi)
    P = C.pix_to_ground(col, hi); assert abs(C.front_dist(P[0], P[1]) - v) < 0.3, spec
    return P


# ------------------------------------------------------------------ recursive twigs
TWIG = [   # per child order: count, polar angle range (deg), length ratio, up tropism, droop, wobble
    (8, (30, 60), 0.55, 0.15, 0.05, 0.16),
    (9, (35, 65), 0.50, 0.10, 0.08, 0.22),
    (8, (35, 70), 0.48, 0.06, 0.10, 0.28),
    (7, (35, 75), 0.45, 0.03, 0.10, 0.32),
    (6, (35, 80), 0.45, 0.02, 0.10, 0.35),
]


def path_grow(rng, p0, d0, L, upb, drp, wob, n=None, target=None):
    n = n or max(4, int(L / 0.12) + 1)
    d = unit(np.asarray(d0, float)); pts = [np.asarray(p0, float)]
    for i in range(n - 1):
        t = i / (n - 1)
        if target is not None:
            d = unit(d * 0.7 + unit(target - pts[-1]) * 0.3)
        d = unit(d + rng.normal(0, wob, 3) + np.array([0, 0, upb * 0.35 - drp * t * 0.6]))
        pts.append(pts[-1] + d * L / (n - 1))
    return np.array(pts)


def twigs(br, sites, rng, path, r, order, maxo, L, boost=1.0):
    """Recursive children along path (radii r) down to order maxo; terminal twig sites (pos, dir) collected for leaves."""
    if order >= maxo:
        n = len(path)
        for k in range(max(2, int(4 * rng.uniform(0.7, 1.3)))):
            i = min(n - 1, int((rng.uniform(0.3, 1.0) if k else 1.0) * (n - 1)))
            sites.append((path[i], unit(path[min(n - 1, i + 1)] - path[max(0, i - 1)])))
        return
    cnt, ang, lr, upb, drp, wob = TWIG[min(order, len(TWIG) - 1)]
    nc = max(2, int(round(cnt * boost * (L / 1.5) ** 0.35 * rng.uniform(0.75, 1.25))))
    n = len(path)
    for k in range(nc):
        t = 0.15 + 0.85 * (k + rng.uniform(0, 0.9)) / nc
        i = min(n - 2, int(t * (n - 1)))
        dd = unit(path[i + 1] - path[i])
        e1 = unit(np.cross(dd, rng.normal(size=3))); e2 = np.cross(dd, e1)
        az = k * TG.GOLD + rng.normal(0, 0.5); po = math.radians(rng.uniform(*ang))
        dch = dd * math.cos(po) + math.sin(po) * (math.cos(az) * e1 + math.sin(az) * e2)
        Lc = max(0.12, L * lr * (1.0 - 0.5 * t) * rng.uniform(0.7, 1.3))
        rc = max(r[i] * rng.uniform(0.45, 0.65), 0.003)
        p = path_grow(rng, path[i], dch, Lc, upb, drp, wob)
        rr = np.linspace(rc, max(0.0022, rc * 0.3), len(p))
        br.append((p, rr, order + 1))
        twigs(br, sites, rng, p, rr, order + 1, maxo, Lc, boost)


def tubes(acc, br, bark_h, ring0=0.05, ring1=0.10, amp=0.05, tile=1.2, thin=0.11, twig_mi=0):
    for (path, r, order) in br:
        r0 = float(r[0])
        seg = int(np.clip(round(2 * math.pi * r0 / ring0), 3 if r0 < 0.012 else 4, 72))
        ds = max(ring1 if r0 > 0.05 else 0.05 if r0 > 0.012 else thin, r0 * 0.8)          # twigs: 3 sides, 11 cm rings (< 1 px at 13 m)
        thick = r0 > 0.035
        TG.tube(acc, path, r, ds, seg, tile=tile, height=bark_h if thick else None, amp=amp * min(1.0, r0 / 0.3) if thick else 0.0, shade=0.5, mi=twig_mi if r0 < 0.02 else 0)


# ------------------------------------------------------------------ the old cottonwood
# depth rule per traced main limb: angle (deg) of the limb's 3D direction out of the image plane, + away from the camera
MAIN_PHI = {"stub": -40.0, "hero": -8.0, "fork_up": 22.0, "fork_right": -28.0, "curl": 35.0, "cross": 12.0, "upright": 30.0}
TRACE = os.path.join(C.HERE, "data", "tree_trace.json")


def eye():
    return np.array([0.0, 0.0, C.CAM["h"]])


def ray(u, v):
    """Camera rays (n, 3) for pixels, unit forward component: P = eye + z * ray is at camera depth z."""
    r, f, up = C._axes()
    u, v = np.atleast_1d(u).astype(float), np.atleast_1d(v).astype(float)
    return r[None] * ((u - C.CAM["cx"]) / C.CAM["f_px"])[:, None] + f[None] - up[None] * ((v - C.CAM["cy"]) / C.CAM["f_px"])[:, None]


def depth_of(P):
    return (np.atleast_2d(P) - eye()[None]) @ C._axes()[1]


def lift(pts, z0, phi_deg, rng, wob=8.0, zlim=None):
    """Back-project a traced 2D polyline: every point stays on its pixel's ray; the camera depth starts at z0 and changes along the
    branch as tan(phi) x the lateral 3D step, phi wandering a little (3D curvature hidden from the camera)."""
    pts = np.asarray(pts, float)
    R = ray(pts[:, 0], pts[:, 1])
    z = [z0]
    ph = math.radians(phi_deg) + np.cumsum(rng.normal(0, math.radians(wob) / 3, len(pts)))
    for i in range(1, len(pts)):
        lat = np.hypot(*(pts[i] - pts[i - 1])) * z[-1] / C.CAM["f_px"]
        zi = z[-1] + lat * math.tan(float(np.clip(ph[i], -1.25, 1.25)))
        if zlim is not None:
            zi = float(np.clip(zi, *zlim))
        z.append(zi)
    z = np.array(z)
    return eye()[None] + z[:, None] * R, z


def in_frame(P, m=6.0):
    """True where a CGF point projects inside the photo frame grown by m px (points are always in front of the camera here)."""
    uv = C.project(P)
    return (uv[:, 0] > -m) & (uv[:, 0] < C.CAM["W"] + m) & (uv[:, 1] > -m) & (uv[:, 1] < C.CAM["H"] + m)


def spray(sp, p, d, scl, rng):
    sp.append((np.asarray(p, float), unit(np.asarray(d, float)), float(scl)))


def spray_xform(sp, rng, keep_all):
    """Spray instances -> positions, XYZ eulers (local +y = spray axis), scales. Sprays of the procedural crown must lie outside the photo
    frame (their whole hull); keep_all marks the ones on traced twigs (july leaves), which are always kept."""
    from scipy.spatial.transform import Rotation
    P = np.array([q[0] for q in sp]); D = np.array([q[1] for q in sp]); S = np.array([q[2] for q in sp])
    up = unit(np.array([0, 0, 1.0])[None] + rng.normal(0, 0.7, (len(P), 3)))
    Z = unit(up - (up * D).sum(1, keepdims=True) * D); X = np.cross(D, Z)
    keep = np.ones(len(P), bool)
    for a, b, c in ((0, 0, 0), (0.6, 0.35, 0), (0.6, -0.35, 0), (0.6, 0, 0.35), (0.6, 0, -0.35), (1.1, 0.0, 0), (0.9, 0.4, 0), (0.9, -0.4, 0)):
        keep &= ~in_frame(P + S[:, None] * (D * a + X * b + Z * c))
    keep |= np.asarray(keep_all, bool)
    M = np.stack([X, D, Z], -1)
    return P[keep], Rotation.from_matrix(M[keep]).as_euler("xyz"), S[keep]


def spray_br(rng, maxo=5):
    """Twig skeleton of one spray, 1 m long along +y from the origin: -> branches, terminal sites."""
    path = path_grow(rng, np.zeros(3), (rng.normal(0, 0.3), 1.0, rng.normal(0.15, 0.3)), 1.0, 0.05, 0.05, 0.16, n=7)
    rr = np.linspace(0.0045, 0.0018, len(path))
    br, st = [(path, rr, 3)], []
    twigs(br, st, rng, path, rr, 2, maxo, 1.0)
    return br, st


SUN = C.SUN                                                 # photo sun (data/camera.json)


def shades_lit_strip(A, soft):
    """True where a crown point would shade the lawn in front of the photo's dapple band (rows > 626 are sunlit: y < ~7.5 m)."""
    q = A - SUN[None] * (A[:, 2:3] / SUN[2])
    return q[:, 1] < 7.6 + soft


def crown_grow(rng, seeds, lobes, n_att=7000, di=4.0, dk=0.55, step=0.28):
    """Space colonisation (Runions 2007) for the part of the crown the photo does not show: attractors fill the lobes [(centre, semi-axes)]
    outside the photo frame and out of the sun of the lit strip; from the seed polylines [(points, radii)] nodes grow toward them, never into the frame. Radii by the pipe
    model. -> branches [(path, radii, order)], tips (P, D)."""
    from scipy.spatial import cKDTree
    vol = np.array([np.prod(a) for _, a in lobes]); pick = rng.choice(len(lobes), n_att * 6, p=vol / vol.sum())
    ctr, ax = np.array([c for c, _ in lobes]), np.array([a for _, a in lobes])
    A = ctr[pick] + unit(rng.normal(size=(n_att * 6, 3))) * (rng.random((n_att * 6, 1)) ** 0.42) * ax[pick]                   # denser toward the outside
    voids = A[rng.integers(0, len(A), 14)]                                  # gaps between the lobes of the crown
    A = A[(np.linalg.norm(A[:, None] - voids[None], axis=2) > rng.uniform(0.9, 1.7, 14)).all(1)]
    A = A[~in_frame(A, 30.0)]; A = A[~shades_lit_strip(A, rng.uniform(-0.8, 0.8, len(A)))]
    w = base_point(WILLOWS["WillowLeft"]["base"]) + [0.3, 0, 2.6]; q = A - w; q = q - (q @ SUN)[:, None] * SUN        # the photo's left willow stands in the sun
    A = A[(np.linalg.norm(q, axis=1) > 2.1) | (rng.random(len(A)) < 0.12)]
    g = A - SUN * ((A[:, 2:] + 0.4) / SUN[2])                                # the photo's reeds and the strip of lawn before them are in the sun: thin what would shade them
    A = A[(C.front_dist(g[:, 0], g[:, 1]) < np.interp(g[:, 0], [-2, 3, 9], [0.3, -2.0, -5.0])) | (g[:, 0] > 22.0) | (rng.random(len(A)) < 0.05)]
    assert len(A) > 0.7 * n_att, len(A); A = A[:n_att]
    X, par, dr = [], [], []
    nseed = 0
    for P, _ in seeds:
        for j, p in enumerate(P):
            X.append(p); par.append(len(X) - 2 if j else -1); dr.append(unit(P[min(j + 1, len(P) - 1)] - P[max(j - 1, 0)]))
    nseed = len(X)
    for _ in range(140):
        T = cKDTree(np.array(X)); d, k = T.query(A)
        A, d, k = A[d > dk], d[d > dk], k[d > dk]
        act = d < di
        if not act.any():
            break
        Xa = np.array(X); pull = np.zeros_like(Xa)
        np.add.at(pull, k[act], unit(A[act] - Xa[k[act]]))
        new = 0
        for i in np.nonzero(np.abs(pull).sum(1) > 0)[0]:
            g = unit(unit(pull[i]) + 0.55 * dr[i] + np.array([0, 0, 0.12]) + rng.normal(0, 0.36, 3))       # inertia, lift, zig-zag
            q = X[i] + step * rng.uniform(0.8, 1.2) * g
            if in_frame(q[None], 12.0)[0] or T.query(q)[0] < step * 0.45:
                continue
            X.append(q); par.append(int(i)); dr.append(g); new += 1
        if not new:
            break
    X, par, dr = np.array(X), np.array(par), np.array(dr)
    n = len(X); kids = [[] for _ in range(n)]
    for i in range(nseed, n):
        kids[par[i]].append(i)
    a = np.zeros(n); ex = 2.05                                             # pipe model: r^ex adds up at the forks
    for i in range(n - 1, nseed - 1, -1):
        a[i] = max(a[i], 0.0065 ** ex); a[par[i]] += a[i]
    r = a ** (1 / ex)
    seed_r = np.concatenate([q for _, q in seeds]); o = 0
    for _, q in seeds:                                                     # leaders taper from their given base to the pipe radius at the end
        t = np.linspace(0, 1, len(q)); e = max(r[o + len(q) - 1], 0.03)
        q[:] = np.maximum((1 - t) * q[0] + t * min(e, q[0]), 0.02); r[o:o + len(q)] = q; o += len(q)
    br, tips = [], []
    todo = [(i, c) for i in range(nseed) for c in kids[i]]
    while todo:
        p, c = todo.pop()
        path = [p, c]
        while kids[path[-1]]:
            ch = sorted(kids[path[-1]], key=lambda j: -r[j]); todo += [(path[-1], j) for j in ch[1:]]; path.append(ch[0])
        P = X[path].copy(); P[1:-1] = 0.25 * P[:-2] + 0.5 * P[1:-1] + 0.25 * P[2:]
        rr = r[path].copy(); rr[0] = min(rr[1] * 1.1, rr[0]); rr = np.minimum.accumulate(np.minimum(rr, seed_r.max() * 0.8))
        br.append((P, rr, 1 if rr[0] > 0.05 else 2))
        tips += [(X[j], dr[j], 1.0) for j in path[-1:]] + [(X[j], unit(dr[j] + rng.normal(0, 0.7, 3)), 0.8) for j in path[2:-1] if r[j] < 0.03 and rng.random() < 0.95]
    return br, tips


def spray_acc(rng, leafy, maxo=5):
    """One twig spray, 1 m long along +y from the origin, recursive twigs (treegen tubes); leafy: real pinnate locust leaves at the twig tips."""
    br, st = spray_br(rng, maxo)
    acc = TG.Acc()
    tubes(acc, br, None)
    if leafy:
        P = np.array([q[0] for q in st]); D = np.array([q[1] for q in st])
        k_ = rng.permutation(len(P))[:150]; P, D = P[k_], D[k_]
        pos, rot, out = leaf_xform(rng, P, D, np.array([0, 0.5, -0.2]), len(P), 0.04)
        from scipy.spatial.transform import Rotation
        Rm = Rotation.from_euler("xyz", rot).as_matrix()
        for i in range(len(pos)):
            V, F = locust_leaf(rng)
            V = (Rm[i] @ np.asarray(V).T).T + pos[i]
            nz = np.tile(Rm[i][:, 2], (len(V), 1))
            acc.add(V, np.array(F), rng.uniform(0.6, 1.0), mi=1, nrm=nz, rnd=rng.random())
    return acc


def SCAFFOLD(ext, re, lb, rl):
    """Unseen big limbs: (leader (points, radii), index on it, direction, length m, radius share)."""
    A, B = (ext, re), (lb, rl)
    return [(A, 1, (0.85, 0.25, 0.75), 4.2, 0.62), (A, 3, (-0.2, 0.95, 0.75), 4.4, 0.62), (A, 5, (0.25, -0.7, 0.9), 3.6, 0.6), (A, 6, (-0.8, 0.1, 0.8), 3.6, 0.6),
            (B, 6, (-0.95, 0.30, 0.35), 4.6, 0.66), (B, 9, (-0.6, 0.75, 0.55), 4.6, 0.62), (B, 12, (-0.75, -0.55, 0.6), 3.6, 0.6),
            (B, 4, (-0.55, -0.95, 0.40), 5.0, 0.62), (B, 3, (-0.98, -0.25, 0.25), 5.0, 0.62)]


def old_tree_skeleton(season, seed=7):
    """Traced cottonwood (data/tree_trace.json, see veg_trace.py). Every traced point lies on its photo pixel's camera ray; depth along
    the ray follows growth rules (MAIN_PHI for the main limbs; twigs leave their parent at random angles out of the image plane, biased
    outward from the trunk axis, so the crown spreads toward and away from the camera). Radii from the traced widths. Procedural, and
    strictly outside the photo frame: the crown (crown_grow, space colonisation from the trunk top and a second leader) with its twig
    sprays, and the continuations of twigs cut by the frame top. Inside the frame only 1-5 cm spurs are added (july: leafy sprays).
    -> branches [(path, radii, order)], twig sprays (pos, euler, scale), crown centres, ground z, traced 3D main limbs {name: (P, r)}."""
    import json
    rng = np.random.default_rng(seed)
    T = json.load(open(TRACE))["branches"]
    fixed = []
    sp = []                                                                # twig-spray instances: (position, direction, scale)
    f = C.CAM["f_px"]
    br = []
    # trunk: the axis at the depth of its base contact (+ radius), slight lean away with height
    t0 = T[0]; P2 = np.array(t0["pts"]); W2 = np.array(t0["w"]); P2[:, 0] -= 3.8          # furrow ridges and lumps stand ~3 px proud of the tube (trunk_edge)
    G = C.pix_to_ground(P2[0, 0], P2[0, 1] + W2[0] * 0.05)
    zb = float(depth_of(G)[0]); rb = W2[0] / 2 * zb / f; z0 = zb + rb
    Rr = ray(P2[:, 0], P2[:, 1])
    hgt = np.arange(len(P2)) / max(len(P2) - 1, 1)
    zt = z0 + 0.25 * hgt
    trunk = eye()[None] + zt[:, None] * Rr
    bz = float(C.ground_z(trunk[0, 0], trunk[0, 1]))
    trunk = np.vstack([trunk[:1] - np.array([0, 0, 0.25]), trunk])                        # into the ground
    tr = np.r_[W2[0], W2] / 2 * np.r_[zt[0], zt] / f
    # above the frame: carry on up and a little left for 3.5 m (photo: the trunk leaves the frame top leaning left)
    d = unit(trunk[-1] - trunk[-4]); top = trunk[-1]
    ext = np.array([top + unit(d + np.array([-0.15, 0.05, 0.3])) * s_ for s_ in np.linspace(0.3, 3.5, 8)])
    trunk = np.vstack([trunk, ext]); tr = np.r_[tr, np.linspace(tr[-1], tr[-1] * 0.7, 8)]        # the tail is re-tapered by crown_grow
    trunk_axis_z = float(depth_of(trunk[1])[0])
    br.append((trunk, tr, 0))
    P3 = {0: (trunk[1:-8], tr[1:-8], zt)}
    traced = {0}                                     # traced index -> (3D points, radii, depths)
    zlim = (trunk_axis_z - 7.0, trunk_axis_z + 7.0)
    mains = {}
    for i, b in enumerate(T[1:], 1):
        par = P3[b["parent"]]; k = min(b["at"], len(par[0]) - 1)
        zp = float(par[2][k]); pr = float(par[1][k])
        if b["kind"] == "main":
            phi = MAIN_PHI[b["name"]]; wob = 4.0
        else:
            off = zp - trunk_axis_z
            bias = 25.0 * np.sign(off) if abs(off) > 0.3 else rng.choice([-25.0, 25.0])
            phi = float(np.clip(rng.normal(bias, 30.0), -70, 70)); wob = 10.0
        pts = np.array(b["pts"]); w = np.array(b["w"])
        if b["name"] == "stub":
            zp = trunk_axis_z - 0.5 * float(tr[1 + k])                      # the stub leaves the trunk's front face
        npre = 0
        if b["name"] == "hero":                                             # photo: the limb leaves the trunk low (column 26, row 270) and hugs its front
            pre = np.array([(24, 274), (31, 257), (40, 240), (49, 227)], float); npre = len(pre)
            pts = np.vstack([pre, pts]); w = np.r_[17.0, 19.0, 20.0, 20.0, np.maximum(w, 1)]
            zp = trunk_axis_z - 0.55 * float(tr[1 + k])
        P, z = lift(pts, zp, phi, rng, wob, zlim)
        if b["name"] == "hero":                                             # sink the limb's start into the trunk (along the pixels' rays)
            z[:3] += np.array([0.9, 0.55, 0.2]) * float(tr[1 + k]); P = eye()[None] + z[:, None] * ray(pts[:, 0], pts[:, 1])
        P[0] = par[0][k] if b["name"] not in ("stub", "hero") else P[0]
        if b["kind"] == "twig":                                             # sub-pixel photo widths, kept as measured (veg_trace.ink_width)
            r = 0.5 * np.maximum(w, 0.75) * z / f                          # a 0.75 px floor: thinner twigs dissolve into the sky
            r = np.minimum(r, 1.1 * np.minimum.accumulate(r))
        else:
            r = np.minimum.accumulate(np.minimum(0.5 * w * z / f, pr))
        P3[i] = (P[npre:], r[npre:], z[npre:])                                # children index the traced points
        order = 1 if b["kind"] == "main" else 2 + int(r[0] < 0.02) + int(r[0] < 0.008)
        traced.add(len(br)); br.append((P, r, order))
        if b["kind"] == "main":
            mains[b["name"]] = (P[npre:], r[npre:])
        if b["kind"] == "twig" and season == "july":                         # july: leafy sprays on the traced twigs
            for k_ in range(1 + i % 3, len(P), 7):
                spray(sp, P[k_], unit(P[k_] - P[k_ - 1]) + rng.normal(0, 0.5, 3), rng.uniform(0.18, 0.34), rng); fixed.append(True)
        if b["kind"] == "twig" and season == "photo":                         # spurs and buds, 1-4 px: finer than the photo resolves
            for k_ in range(1, len(P)):
                if rng.random() < 0.45:
                    dd = unit(unit(P[k_] - P[k_ - 1]) + rng.normal(0, 0.9, 3))
                    q = P[k_] + dd * np.array([0, 0.5, 1.0])[:, None] * rng.uniform(0.01, 0.05)
                    br.append((q, np.array([0.0022, 0.0024, 0.0012]), 4)); traced.add(len(br) - 1)
        if pts[-1, 1] < 3:                                                    # cut by the frame top: grow on
            dd = unit(P[-1] - P[-2] + np.array([0, 0, 0.3]) * np.linalg.norm(P[-1] - P[-2]))
            q = path_grow(rng, P[-1], dd, rng.uniform(0.5, 1.2), 0.12, 0.02, 0.10)
            q = q[:1 + int(np.argmin(np.r_[~in_frame(q[1:], 0.0), False]))]
            if len(q) > 1:
                br.append((q, np.linspace(r[-1], 0.0035, len(q)), 3))
    # The rest of the crown, all of it outside the photo frame: leader A = the traced trunk carried on; leader B forks off to the left at
    # ~3 m (the photo shows its dark edge at columns 0-10, rows 180-300). The crown's shadow is the photo's dapple band (rows 480-625).
    k = int(np.argmin(np.abs(trunk[:, 2] - bz - 2.7)))
    B0 = trunk[k] + np.array([-0.25 * tr[k], 0.1, 0])
    lb = path_grow(rng, B0, (-0.55, 0.22, 0.8), 5.0, 0.12, 0.0, 0.05, n=16); rb_ = np.linspace(0.66 * tr[k], 0.17, len(lb))
    br.append((lb, rb_, 1)); traced.add(len(br) - 1)
    seeds = [(ext, tr[-len(ext):]), (lb[4:], rb_[4:])]                      # views: crown_grow sets the leaders' taper in place
    for (Q, R_), i_, d_, L_, f_ in SCAFFOLD(ext, tr[-len(ext):], lb, rb_):    # big limbs, so the crown sits on a spreading frame, not on a pole
        p_ = path_grow(rng, Q[i_], d_, L_, 0.10, 0.02, 0.09, n=int(L_ / 0.35))
        assert not in_frame(p_[2:], 0.0).any(), ("scaffold limb in the photo frame", d_)
        r_ = np.linspace(f_ * R_[i_], 0.05, len(p_)); br.append((p_, r_, 1)); seeds.append((p_[1:], r_[1:]))
    c = np.array([trunk[-1][0], trunk[-1][1], bz])
    # the sun is low (2 m of shadow per metre of height), so the lawn band is cast by the crown's low left and front parts
    lobes = [(c + q, a) for q, a in (((-0.5, 1.0, 12.2), (5.8, 5.2, 4.6)), ((4.2, 1.8, 10.6), (3.8, 4.0, 3.2)), ((-5.8, 1.0, 8.4), (4.6, 5.0, 4.2)), ((-1.5, 5.4, 9.8), (4.6, 3.6, 3.4)),
                                     ((-8.0, 0.5, 5.4), (4.4, 5.0, 2.8)), ((-1.5, -4.6, 10.0), (4.6, 4.4, 3.8)), ((-5.4, -4.6, 6.2), (4.6, 4.0, 3.2)), ((-1.6, -6.0, 5.6), (2.6, 3.4, 2.0)))]
    c0 = np.average([q for q, _ in lobes], axis=0, weights=[np.prod(a) for _, a in lobes])
    cb, tips = crown_grow(rng, seeds, lobes)
    br += cb
    for p_, d_, s_ in tips:
        spray(sp, p_, d_ + rng.normal(0, 0.25, 3), s_ * rng.uniform(1.0, 1.7), rng); fixed.append(False)
    # side shoots off the arching limb toward and away from the camera are not added: the photo would show them
    ctr = {"crown": c0}
    return br, spray_xform(sp, rng, fixed), ctr, bz, mains


def crown_shadow(seed=7, cell=0.5):
    """No render: share of sunlight that reaches the lawn under the cottonwood, exp(-projected twig area / cell area) on a cell grid, averaged
    over the photo's dapple band (px 120-1280 x 500-620) and over the sunlit strip in front of it (rows 630-650)."""
    br, (pos, _, scl), *_ = old_tree_skeleton("photo", seed)
    rng = np.random.default_rng(77); area = 0.0
    for _ in range(N_SPRAY):
        area += sum(np.linalg.norm(np.diff(p, axis=0), axis=1) @ (r[1:] + r[:-1]) for p, r, _o in spray_br(rng)[0]) / N_SPRAY
    Q, A = [pos + scl[:, None] * 0.0], [area * scl ** 2 * 0.8]                # 0.8: mean foreshortening of a random segment
    for p, r, _o in br:
        d = np.diff(p, axis=0); q = d - (d @ SUN)[:, None] * SUN; Q.append(0.5 * (p[1:] + p[:-1])); A.append(np.linalg.norm(q, axis=1) * (r[1:] + r[:-1]))
    Q, A = np.concatenate(Q), np.concatenate(A); g = Q - SUN * (Q[:, 2:] / SUN[2])
    out = {}
    for name, (u0, u1, v0, v1) in (("dapple", (120, 1280, 500, 620)), ("lit strip", (0, 1280, 630, 650))):
        U, V = np.meshgrid(np.linspace(u0, u1, 24), np.linspace(v0, v1, 6)); P = np.array([C.pix_to_ground(u, v) for u, v in zip(U.ravel(), V.ravel())])
        H_, *_ = np.histogram2d(g[:, 0], g[:, 1], bins=(np.arange(-15, 25, cell), np.arange(-5, 30, cell)), weights=A * SUN[2] ** 0)
        t = np.exp(-H_ / (cell ** 2 * SUN[2])); T_ = t[((P[:, 0] + 15) / cell).astype(int), ((P[:, 1] + 5) / cell).astype(int)]
        out[name] = (round(float(T_.mean()), 2), round(float((T_ < 0.45).mean()), 2))
    return out, len(pos), round(area, 4)


def buttress(r0):
    """wob(uu, vv) for the trunk tube: 5 root flares in the first ~0.9 m, lumpy cottonwood base."""
    def w(uu, vv):
        nrep = max(1.0, uu.max())
        a = 2 * np.pi * uu / nrep
        zt = vv * 1.2
        fl = np.exp(-np.clip(zt, 0, None) / 0.45)
        lobes = 0.5 + 0.5 * np.cos(5 * a + 0.7 * np.sin(2 * a))
        return r0 * (0.20 * fl * (0.4 + lobes)) + 0.025 * np.sin(3 * a + zt * 1.3) + 0.02 * np.sin(7 * a - zt * 2.1)
    return w


def trunk_tube(acc, trunk, tr, fh):
    TG.tube(acc, trunk, tr * 0.93, 0.06, 64, tile=1.2, height=fh, amp=0.07, shade=0.5, wob=buttress(float(tr[1])))   # furrow relief ~ +-7%


def trunk_edge(seed=7):
    """Rendered outline of the trunk alone (its mesh with furrows and root flare, no limbs or twigs): right-edge column per photo row 0-515."""
    br = old_tree_skeleton("photo", seed)[0]
    acc = TG.Acc(); trunk_tube(acc, br[0][0], br[0][1], C.furrow_height())
    V, F = acc.cat()[:2]
    uv = C.project(V)
    im = Image.new("L", (C.CAM["W"] * 2 + 400, C.CAM["H"] * 2)); d = ImageDraw.Draw(im)      # 2 x supersampled, 200 px left margin
    for f in F:
        d.polygon([(2 * uv[k, 0] + 400, 2 * uv[k, 1]) for k in f], fill=255)
    M = np.asarray(im) > 0
    rows = np.arange(0, 516)
    return rows, np.array([(np.nonzero(M[2 * r])[0].max() - 400 + 0.5) / 2 for r in rows])


def old_tree_acc(season, seed=7):
    """-> (bark Acc of the unique limbs, spray instances (pos, euler, scale), crown centres, traced 3D main limbs)."""
    C.season_ok(season)
    rng = np.random.default_rng(seed + 100)
    br, sprays, ctr, bz, mains = old_tree_skeleton(season, seed)
    acc = TG.Acc()
    fh = C.furrow_height()
    trunk, tr, _ = br[0]
    trunk_tube(acc, trunk, tr, fh)
    stub, rs = br[1][0], br[1][1]
    TG.tube(acc, stub, rs * 0.95, 0.025, 40, tile=0.5, height=fh, amp=0.07, shade=0.5, mi=2,
            wob=lambda uu, vv: 0.018 * np.sin(5 * np.pi * uu + 9 * vv) + 0.014 * np.sin(11 * np.pi * uu - 14 * vv) + 0.010 * np.sin(23 * vv + 4 * np.pi * uu))    # cracked, lifting bark
    tubes(acc, br[2:], fh, amp=0.06, twig_mi=1)
    e = unit(stub[-1] - stub[-2])
    for a_, r_ in ((-0.02, 0.105), (-0.10, 0.125), (0.0, 0.08), (-0.05, 0.09)):      # torn, rounded end: callus lumps
        TG.blob(acc, rng, stub[-1] + e * a_ + rng.normal(0, 0.025, 3), r_, 10, 0.5, 0.45, 1.0, mi=2)
    for _ in range(9):                                                      # broken splinters
        d_ = unit(e + rng.normal(0, 0.55, 3)); p_ = stub[-1] + rng.normal(0, 0.05, 3); TG.tube(acc, np.array([p_, p_ + d_ * 0.07, p_ + d_ * rng.uniform(0.11, 0.17)]), np.array([0.018, 0.012, 0.003]), 0.03, 5, mi=2)
    kz = float(depth_of(stub[0])[0])                                         # the broken-off knob above the stub (columns 44-62, rows 255-278)
    for (u_, v_, r_) in ((50, 264, 0.105), (44, 275, 0.12), (56, 260, 0.06), (52, 285, 0.09)):
        TG.blob(acc, rng, eye() + kz * ray(u_, v_)[0], r_, 10, 0.5, 0.45, 0.9, mi=2)
    return acc, sprays, ctr, mains


# ------------------------------------------------------------------ leaves: real geometry, instanced (no cards)
def leaf_proto(kind, rng):
    """One leaf mesh in local frame: x across, y along (petiole at the origin), z normal. Folded along the midrib, curved, with a
    petiole. kind 'poplar' (deltoid, ~7 cm) or 'willow' (lanceolate, ~9 cm)."""
    if kind == "poplar":
        L, W, n = rng.uniform(0.06, 0.08), rng.uniform(0.055, 0.075), 7
        t = np.linspace(0, 1, n); half = W / 2 * np.sin(np.pi * np.clip(t * 1.15, 0, 1)) ** 0.7 * (1.15 - 0.55 * t)
        pet = 0.035
    else:
        L, W, n = rng.uniform(0.075, 0.11), rng.uniform(0.012, 0.018), 7
        t = np.linspace(0, 1, n); half = W / 2 * np.sin(np.pi * t) ** 0.8
        pet = 0.006
    y = pet + t * L
    bend = rng.uniform(0.1, 0.35) * L * t ** 2                            # leaf blade droops toward the tip
    fold = rng.uniform(0.1, 0.3) * half                                  # V fold along the midrib
    mid = np.stack([np.zeros(n), y, -bend], -1)
    left = np.stack([-half, y, -bend + fold], -1); right = np.stack([half, y, -bend + fold], -1)
    V = np.vstack([[[-0.0008, 0, 0], [0.0008, 0, 0], [0.0008, pet, 0], [-0.0008, pet, 0]], left, mid, right])
    o = 4
    F = [(0, 1, 2, 3)]                                                   # petiole
    for i in range(n - 1):
        F.append((o + i, o + i + 1, o + n + i + 1, o + n + i)); F.append((o + n + i, o + n + i + 1, o + 2 * n + i + 1, o + 2 * n + i))
    return V, F


def locust_leaf(rng):
    """Pinnate leaf of a black locust, ~18-24 cm: 6-8 pairs of oval 3-4.5 cm leaflets and an end leaflet on a drooping rachis. Local +y = rachis."""
    n = int(rng.integers(6, 9)); L = rng.uniform(0.17, 0.23); V, F = [], []
    def oval(p, a, l, w, roll):
        d = np.array([math.cos(a), math.sin(a), -0.12]); s_ = np.array([-math.sin(a), math.cos(a), roll]); o = len(V)
        V.extend([p, p + d * l * 0.38 + s_ * w, p + d * l * 0.38 - s_ * w, p + d * l * 0.8 + s_ * w * 0.8, p + d * l * 0.8 - s_ * w * 0.8, p + d * l])
        F.extend([(o, o + 2, o + 1, o), (o + 1, o + 2, o + 4, o + 3), (o + 3, o + 4, o + 5, o + 3)])
    P = lambda t: np.array([0.0, 0.03 + t * L, -0.045 * t * t])
    for k in range(n):
        for sd in (-1, 1):
            oval(P((k + 0.3) / n) + rng.normal(0, 0.002, 3), math.pi / 2 - sd * rng.uniform(1.15, 1.45), rng.uniform(0.032, 0.045), rng.uniform(0.0085, 0.011), rng.normal(0, 0.3))
    oval(P(1.0), math.pi / 2, 0.04, 0.010, 0.0); o = len(V)
    V.extend([np.array([-0.0008, 0, 0]), np.array([0.0008, 0, 0]), P(1.0) + [0.0005, 0, 0], P(1.0) - [0.0005, 0, 0]]); F.append((o, o + 1, o + 2, o + 3))
    return np.array(V), F


def leaf_xform(rng, P, D, ctr, n, sg, droop=0.3):
    """n leaves scattered round the sites (P, D): positions, XYZ eulers (local y = blade direction, z = face normal), random."""
    from scipy.spatial.transform import Rotation
    k = rng.integers(0, len(P), n)
    pos = P[k] + rng.normal(0, sg, (n, 3)) * np.array([1, 1, 0.7])
    out = unit(pos - ctr[None])
    ax = unit(D[k] * 0.45 + out * 0.35 + rng.normal(0, 0.45, (n, 3)) + np.array([0, 0, -droop]))
    up = unit(np.array([0, 0, 1.0])[None] + rng.normal(0, 0.6, (n, 3)) + out * 0.3)
    nz = unit(up - (up * ax).sum(1, keepdims=True) * ax)
    nx = np.cross(ax, nz)
    M = np.stack([nx, ax, nz], -1)
    return pos, Rotation.from_matrix(M).as_euler("xyz"), out


def leaf_mat(name, albedo, trans=0.45, src="inst"):
    """Solid leaf (no alpha): albedo x per-leaf variation, translucent for the back-lit sun. src 'inst': instance attributes 'rnd',
    'shade', 'yel'; 'mesh': treegen's Shade colour attribute (R shade, G random)."""
    m, nt = C.new_mat(name)
    if src == "mesh":
        sh = nt.n("ShaderNodeSeparateColor"); nt.l(nt.attr("Shade", "Color"), sh.inputs[0])
        ch = {"shade": sh.outputs["Red"], "rnd": sh.outputs["Green"], "yel": nt.math("GREATER_THAN", sh.outputs["Green"], 0.85)}
    def ia(nm):
        if src == "mesh":
            return ch[nm]
        a = nt.n("ShaderNodeAttribute"); a.attribute_name = nm; a.attribute_type = "INSTANCER"; return a.outputs["Fac"]
    al = np.asarray(albedo, float)
    c3 = lambda k: tuple(float(x) for x in al * np.array(k))
    if al.ndim == 2:                                                        # (dark, light): upper and pale lower leaf sides
        col = nt.mix(nt.maprange(ia("rnd"), 0.1, 0.9, 0, 1), tuple(al[0]), tuple(al[1]))
    else:
        col = nt.mix(nt.maprange(ia("rnd"), 0, 1, 0, 1), c3((0.85, 0.85, 0.8)), c3((1.12, 1.08, 1.1)))
        col = nt.mix(ia("yel"), col, c3((1.35, 1.2, 0.7)))
    col = nt.mix(1.0, col, nt.maprange(ia("shade"), 0, 1, 0.55, 1.1), "MULTIPLY")
    C.plant_surface(nt, col, trans=trans, rough=0.5, spec=0.35, trans_tint=(1.25, 1.2, 0.55))
    return m


def cluster_acc(kind, rng, per=14, L=0.30, scale=1.0):
    """A leafy shoot: thin twig L m along +y with 'per' real leaves alternating along it (treegen Acc; leaves material slot 1)."""
    from scipy.spatial.transform import Rotation
    path = path_grow(rng, np.zeros(3), (0.0, 1.0, 0.1), L, 0.05, 0.1, 0.1, n=5)
    acc = TG.Acc()
    tubes(acc, [(path, np.linspace(0.003, 0.0015, len(path)), 4)], None)
    t = np.sort(rng.uniform(0.15, 1.0, per)); i = np.minimum((t * (len(path) - 1)).astype(int), len(path) - 2)
    P = path[i] + (path[i + 1] - path[i]) * ((t * (len(path) - 1)) % 1)[:, None]
    for k in range(per):
        az = k * 2.4 + rng.normal(0, 0.3)
        ax = unit(np.array([math.cos(az), 0.9, math.sin(az)]) + rng.normal(0, 0.25, 3) + np.array([0, 0, -0.3]))
        nz = unit(np.array([0, 0, 1.0]) + rng.normal(0, 0.5, 3)); nz = unit(nz - (nz @ ax) * ax); nx = np.cross(ax, nz)
        M = np.stack([nx, ax, nz], -1)
        V, F = leaf_proto(kind, rng)
        V = (M @ (np.asarray(V) * scale).T).T + P[k]
        acc.add(V, np.array(F), rng.uniform(0.6, 1.0), mi=1, nrm=np.tile(nz, (len(V), 1)), rnd=rng.random())
    return acc


# ------------------------------------------------------------------ willows: stems -> branches -> wands -> leafy shoots
def willow_grow(name, season="photo", seed=11):
    """Branches [(path, radii, order)] and shoot sites (P, D) of one plant, in CGF metres. Whatever leaves the photo outline (with a per-part
    random slack of ~5 px, so the edge stays feathery) is cut; to the right of the frame the envelope is a half ellipse."""
    q = WILLOWS[name]; rng = np.random.default_rng(seed + sum(map(ord, name)))
    B = base_point(q["base"]); f = C.CAM["f_px"]; d0 = float(depth_of(B)[0])
    W0 = 400                                                                # outline mask with a 400 px margin
    im = Image.new("L", (C.CAM["W"] + 2 * W0, C.CAM["H"] + 2 * W0)); ImageDraw.Draw(im).polygon([(u + W0, v + W0) for u, v in q["line"]], fill=255)
    M = np.asarray(im) > 0
    top = min(v for _, v in q["line"]); H = float((eye() + d0 * ray(q["base"][1], top)[0])[2] - B[2])
    big = name == "WillowRight"

    def inside(P, off):
        uv = C.project(P) + off
        k = np.clip((uv + W0).astype(int), 0, [M.shape[1] - 1, M.shape[0] - 1])
        ok = M[k[:, 1], k[:, 0]]
        if big:                                                             # right of the frame
            zt = H * np.sqrt(np.clip(1 - ((P[:, 0] - B[0] - 2.0) / 9.0) ** 2, 0, 1))
            ok = np.where(uv[:, 0] > C.CAM["W"], (P[:, 2] - B[2] < zt) & (zt > 0), ok)
        return ok & (np.abs(P[:, 1] - B[1]) < (4.6 if big else 0.75 * H)) | (P[:, 2] - B[2] < 0.12 * H)

    slack = [np.zeros(2)]                                                   # per stem: how far its foliage stays inside or pokes out of the outline

    def cut(p, r):
        ok = inside(p, slack[0] + rng.normal(0, 6.0 if big else 4.0, 2)); n = len(p) if ok.all() else int(np.argmin(ok))
        return (p[:n], np.maximum(r[:n] * np.linspace(1, 0.55 if n < len(p) else 1, n), 0.0012)) if n > 2 else (None, None)
    br, SP, SD = [], [], []

    def wand(p0, d0_, L, r0):
        d = unit(np.asarray(d0_, float)); n = max(4, int(L / 0.09)); p = [np.asarray(p0, float)]
        for i in range(n - 1):
            t = i / (n - 1); d = unit(d + rng.normal(0, 0.07, 3) + (np.array(q["trop"]) + [0, 0, -2.4 * q["droop"] * t]) * 0.45); p.append(p[-1] + d * L / (n - 1))
        p, r = cut(np.array(p), np.linspace(r0, 0.0014, n))
        if p is None:
            return
        if p[-1, 2] - B[2] < q["bare"] * H and rng.random() < 0.67:
            br.append((p, r, 3)); return
        if not big:                                                         # the right willow's shoots overlap along the wand and carry its twig themselves
            br.append((p, r, 3))
        s_ = np.arange(0.06, L * len(p) / n, q["gap"] * (1.0 if season == "photo" or big else 0.5)) + rng.uniform(0, 0.05); k = np.minimum((s_ / (L / (n - 1))).astype(int), len(p) - 2)
        SP.extend(p[k]); SD.extend(unit(p[k + 1] - p[k]))

    def branch(p0, d0_, L, r0, upb=0.12):
        p = path_grow(rng, p0, d0_, L, upb, q["droop"] * 0.3, 0.09, n=max(5, int(L / 0.12)))
        p, r = cut(p, np.linspace(r0, max(0.003, r0 * 0.25), len(p)))
        if p is None:
            return
        br.append((p, r, 2)); nw = max(2, int(q["nw"] * L * len(p) / max(5, int(L / 0.12)) / (q["lb"] * H * 0.7) * rng.uniform(0.8, 1.25)))
        for k in range(nw):
            i = min(len(p) - 2, int((0.15 + 0.85 * (k + rng.random()) / nw) * (len(p) - 1))); dd = unit(p[i + 1] - p[i])
            wand(p[i], unit(dd + rng.normal(0, 0.42, 3)), rng.uniform(*q["lw"]), min(0.006, r[i] * 0.7))
        wand(p[-1], unit(p[-1] - p[-2]), rng.uniform(*q["lw"]), min(0.005, r[-1]))
    for cnt, xr, sy, dm, sd, lr in q["stems"]:
        for _ in range(cnt):
            x = rng.uniform(*xr); b = np.array([B[0] + x, B[1] + rng.normal(0, sy), 0.0]); b[2] = float(C.ground_z(b[0], b[1])) - 0.08
            L = H * rng.uniform(*lr); slack[0] = rng.normal(0, 11.0, 2) if big else slack[0]; r0 = (0.0055 if big else 0.010) * L * rng.uniform(0.7, 1.2)
            p = path_grow(rng, b, np.array(dm) + [q.get("fan", 0.0) * (x - np.mean(xr)), 0, 0] + rng.normal(0, sd, 3) * [1, 1, 0.3], L, 0.06, 0.0, 0.045, n=max(8, int(L / 0.18)))
            p, r = cut(p, np.linspace(r0, 0.006, len(p)))
            if p is None:
                continue
            br.append((p, r, 1)); nb = max(3, int(q["nb"] * len(p) * 0.18 / (0.9 * H) * rng.uniform(0.85, 1.2)))
            for k in range(nb):
                t = 0.10 + 0.88 * (k + rng.random()) / nb; i = min(len(p) - 2, int(t * (len(p) - 1))); dd = unit(p[i + 1] - p[i])
                e = unit(np.cross(dd, rng.normal(size=3))); po = math.radians(rng.uniform(28, 58))
                branch(p[i], dd * math.cos(po) + e * math.sin(po), q["lb"] * H * (1 - 0.5 * t) * rng.uniform(0.7, 1.2), r[i] * rng.uniform(0.4, 0.6))
            wand(p[-1], unit(p[-1] - p[-2]), q["lw"][1], 0.005)
            for i in range(2, len(p) - 1, 2 if big else 5):                 # short shoots straight off the stem
                wand(p[i], unit(p[i + 1] - p[i]) * 0.5 + rng.normal(0, 0.6, 3), q["lw"][0], 0.003)
    for _ in range(q["skirt"]):                                             # foliage down to the ground
        x = rng.uniform(-6.0 if big else q["stems"][0][1][0], 8.0 if big else q["stems"][0][1][1]); b = np.array([B[0] + x, B[1] + rng.normal(-0.9, q["stems"][0][2] * 0.8), 0.0]); b[2] = float(C.ground_z(b[0], b[1])) - 0.05
        az = rng.uniform(0, 2 * np.pi)
        branch(b, (math.cos(az) - 0.45, math.sin(az) - 0.2, rng.uniform(0.35, 1.1)), rng.uniform(1.3, 3.2), 0.014, upb=0.05)
    assert len(SP) > 200, (name, len(SP))
    return br, np.array(SP), np.array(SD), B, H


def shoots(name, q, P, D, coll_, parent, mats, seed, season):
    """Leafy shoots (8 prototypes of q["per"] real leaves) along the wands: local +y = wand direction, random roll."""
    from scipy.spatial.transform import Rotation
    rng = np.random.default_rng(seed); pc = C.proto_coll(name + "Protos", coll_)
    for i in range(8):
        me = C.acc_mesh(f"{name}Proto{i}", cluster_acc(q["leaf"][0], rng, q["per"], 0.36 if name == "VegWillowRightLeaves" else 0.20, q["leaf"][1] * (1.0 if season == "photo" else 1.2))); me.materials.append(mats[0]); me.materials.append(mats[1])
        o = C.obj(me.name, me, pc); o.location = (0, 0, -500.0)
    n = len(P); Y = unit(D + rng.normal(0, 0.28, (n, 3))); Z = unit(np.array([0, 0, 1.0]) + rng.normal(0, 0.6, (n, 3))); Z = unit(Z - (Z * Y).sum(1, keepdims=True) * Y); X = np.cross(Y, Z)
    s_ = rng.uniform(0.75, 1.25, n)
    o = C.instancer(name, pc, coll_, P, rng.integers(0, 8, n), Rotation.from_matrix(np.stack([X, Y, Z], -1)).as_euler("xyz"), np.stack([s_] * 3, -1), None, parent)
    C.exclude(pc)
    return o


N_SPRAY = 10


def build(season, coll, parent=None):
    """All trees into coll; returns {name: object} (bark meshes and their leaf instancers, parented to them)."""
    C.season_ok(season)
    july = season == "july"
    bark_old = C.bark_mat("VegBarkCottonwood", "bark_brown_02", (0.125, 0.105, 0.088), 1.0, 1.6, sat=0.5)   # review: trunk L* ~9; brown, not blue-grey, in the photo's limb
    out = {}
    acc, sprays, ctr, mains = old_tree_acc(season)
    o = C.obj("VegOldCottonwood", C.acc_mesh("VegOldCottonwood", acc), coll, parent)
    twig = C.bark_mat("VegBarkTwig", "bark_brown_02", (0.035, 0.028, 0.022), 1.0, 0.5, sat=0.3); twig.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.0      # no sky sheen
    for m_ in (bark_old, twig, C.bark_mat("VegBarkStub", "bark_brown_02", (0.055, 0.045, 0.036), 2.0, 2.0, sat=0.4)):
        o.data.materials.append(m_)
    o["main_limbs"] = {k: np.asarray(v[0]).ravel().tolist() for k, v in mains.items()}
    out[o.name] = o
    # twig sprays (leafy in july): a few prototypes, instanced
    lm = leaf_mat("VegLeafCottonwood", ((0.055, 0.105, 0.028), (0.16, 0.225, 0.065)), trans=0.4, src="mesh")      # black locust (inferred: bare in late April while the willows are in leaf, furrowed dark bark, zigzag twigs)
    pc = C.proto_coll("VegCottonwoodSprayProtos", coll)
    rng = np.random.default_rng(77)
    for i in range(N_SPRAY):
        me = C.acc_mesh(f"VegCottonwoodSpray{i}", spray_acc(rng, july))
        me.materials.append(twig); me.materials.append(lm)
        po = C.obj(me.name, me, pc); po.location = (0, 0, -500.0)
    pos, rot, scl = sprays
    so = C.instancer("VegOldCottonwoodSprays", pc, coll, pos, rng.integers(0, N_SPRAY, len(pos)), rot, np.repeat(scl[:, None], 3, 1), None, o)
    C.exclude(pc)
    out[so.name] = so
    for name, q in WILLOWS.items():
        br, P, D, B, H = willow_grow(name, season)
        acc = TG.Acc(); tubes(acc, [(p - B, r, o_) for p, r, o_ in br], None, ring0=0.05 if name == "WillowRight" else 0.03, thin=0.3 if name == "WillowRight" else 0.15)
        bark_w = C.bark_mat("VegBark" + name, "bark_brown_02", q["bark"], 3.0, 0.8, sat=0.7)
        o = C.obj("Veg" + name, C.acc_mesh("Veg" + name, acc), coll, parent); o.location = B
        o.data.materials.append(bark_w)
        lm = leaf_mat("VegLeaf" + name, q[season], trans=0.44, src="mesh")
        lo = shoots("Veg" + name + "Leaves", q, P - B, D, coll, o, (bark_w, lm), sum(map(ord, name)), season)
        print(f"{name}: H {H:.1f} m at {B[1]:.1f} m, {len(br)} branches, {len(P)} shoots, {len(P) * q['per']} leaves", flush=True)
        out[o.name] = o; out[lo.name] = lo
    return out
