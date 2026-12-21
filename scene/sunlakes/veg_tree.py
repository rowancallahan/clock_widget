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
# willows / shrub fitted to the photo boxes (SPEC regions): name -> (column left, column right, top row, base, lean deg to the right,
#   leaf albedo photo, leaf albedo july). base: ("front", column, metres beyond the lawn edge) or ("pix", column, row) on the lidar ground.
#   The tints aim at the SPEC region means (left 113,106,68 back-lit olive; centre 170,160,129 pale; right 161,158,116).
WILLOWS = {
    "WillowLeft": (62, 205, 272, ("front", 130, 1.2), 0.0, (0.30, 0.31, 0.12), (0.16, 0.25, 0.08)),
    "WillowCentre": (508, 640, 358, ("front", 572, 6.0), 4.0, (0.44, 0.43, 0.30), (0.20, 0.28, 0.12)),
    "WillowRight": (1022, 1440, 120, ("pix", 1215, 474), 12.0, (0.44, 0.47, 0.30), (0.19, 0.28, 0.11)),
    "ShrubRight": (905, 1010, 378, ("pix", 958, 425), 0.0, (0.46, 0.44, 0.26), (0.20, 0.28, 0.11)),
}


def base_point(spec):
    kind, col, v = spec
    if kind == "pix":
        return C.pix_to_ground(col, v)
    for row in np.arange(C.CAM["H"] - 1, C.CAM["row_horizon"] + 3, -0.5):     # walk up the column until the ground point is v m past the lawn edge
        P = C.pix_to_ground(col, row)
        if C.front_dist(P[0], P[1]) >= v:
            return P
    raise AssertionError(spec)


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


def tubes(acc, br, bark_h, ring0=0.05, ring1=0.10, amp=0.05, tile=1.2):
    for (path, r, order) in br:
        r0 = float(r[0])
        seg = int(np.clip(round(2 * math.pi * r0 / ring0), 3 if r0 < 0.012 else 4, 72))
        ds = max(ring1 if r0 > 0.05 else 0.05 if r0 > 0.012 else 0.11, r0 * 0.8)          # twigs: 3 sides, 11 cm rings (< 1 px at 13 m)
        thick = r0 > 0.035
        TG.tube(acc, path, r, ds, seg, tile=tile, height=bark_h if thick else None, amp=amp * min(1.0, r0 / 0.3) if thick else 0.0, shade=0.5)


# ------------------------------------------------------------------ the old cottonwood
# depth rule per traced main limb: angle (deg) of the limb's 3D direction out of the image plane, + away from the camera
MAIN_PHI = {"stub": -40.0, "hero": -8.0, "fork_up": 22.0, "fork_right": -28.0, "curl": 35.0}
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
    rr = np.linspace(0.006, 0.0025, len(path))
    br, st = [(path, rr, 3)], []
    twigs(br, st, rng, path, rr, 2, maxo, 1.0)
    return br, st


def crown_grow(rng, seeds, ctr, ax, n_att=2600, di=4.0, dk=0.75, step=0.28):
    """Space colonisation (Runions 2007) for the part of the crown the photo does not show: attractors fill the ellipsoid (ctr, ax)
    outside the photo frame; from the seed polylines [(points, radii)] nodes grow toward them, never into the frame. Radii by the pipe
    model. -> branches [(path, radii, order)], tips (P, D)."""
    from scipy.spatial import cKDTree
    u = unit(rng.normal(size=(n_att * 3, 3))) * (rng.random((n_att * 3, 1)) ** 0.42)              # denser toward the outside
    A = ctr + u * np.asarray(ax)
    voids = ctr + unit(rng.normal(size=(16, 3))) * rng.uniform(0.6, 1.0, (16, 1)) * np.asarray(ax)      # gaps between the lobes of the crown
    A = A[(np.linalg.norm(A[:, None] - voids[None], axis=2) > rng.uniform(1.2, 2.3, 16)).all(1)]
    A = A[~in_frame(A, 30.0)][:n_att]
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
        tips += [(X[j], dr[j], 1.0) for j in path[-1:]] + [(X[j], unit(dr[j] + rng.normal(0, 0.7, 3)), 0.8) for j in path[2:-1] if r[j] < 0.022 and rng.random() < 0.45]
    return br, tips


def spray_acc(rng, leafy, maxo=5):
    """One twig spray, 1 m long along +y from the origin, recursive twigs (treegen tubes); leafy: real poplar leaves at the twig tips."""
    br, st = spray_br(rng, maxo)
    acc = TG.Acc()
    tubes(acc, br, None)
    if leafy:
        P = np.array([q[0] for q in st]); D = np.array([q[1] for q in st])
        P = np.repeat(P, 2, 0); D = np.repeat(D, 2, 0)
        pos, rot, out = leaf_xform(rng, P, D, np.array([0, 0.5, -0.2]), len(P), 0.04)
        from scipy.spatial.transform import Rotation
        Rm = Rotation.from_euler("xyz", rot).as_matrix()
        for i in range(len(pos)):
            V, F = leaf_proto("poplar", rng)
            V = (Rm[i] @ np.asarray(V).T).T + pos[i]
            nz = np.tile(Rm[i][:, 2], (len(V), 1))
            acc.add(V, np.array(F), rng.uniform(0.6, 1.0), mi=1, nrm=nz, rnd=rng.random())
    return acc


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
    t0 = T[0]; P2 = np.array(t0["pts"]); W2 = np.array(t0["w"])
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
        P[0] = par[0][k] if b["name"] not in ("stub", "hero") else P[0]
        if b["kind"] == "twig":                                             # sub-pixel photo widths, kept as measured (veg_trace.ink_width)
            r = 0.5 * np.maximum(w, 0.3) * z / f
            r = np.minimum(r, 1.1 * np.minimum.accumulate(r))
        else:
            r = np.minimum.accumulate(np.minimum(0.5 * (w - 1.0) * z / f, pr))
        P3[i] = (P[npre:], r[npre:], z[npre:])                                # children index the traced points
        order = 1 if b["kind"] == "main" else 2 + int(r[0] < 0.02) + int(r[0] < 0.008)
        traced.add(len(br)); br.append((P, r, order))
        if b["kind"] == "main":
            mains[b["name"]] = (P[npre:], r[npre:])
        if b["kind"] == "twig" and season == "july":                         # july: leafy sprays on the traced twigs
            for k_ in range(1, len(P), 4):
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
    lb = path_grow(rng, B0, (-0.55, 0.22, 0.8), 3.6, 0.12, 0.0, 0.05, n=12); rb_ = np.linspace(0.62 * tr[k], 0.17, len(lb))
    br.append((lb, rb_, 1)); traced.add(len(br) - 1)
    seeds = [(ext, tr[-len(ext):]), (lb[4:], rb_[4:])]                      # views: crown_grow sets the leaders' taper in place
    c0 = np.array([trunk[-1][0] - 0.6, trunk[-1][1] + 0.4, bz + 11.0])
    cb, tips = crown_grow(rng, seeds, c0, (7.6, 7.2, 6.4))
    br += cb
    for p_, d_, s_ in tips:
        spray(sp, p_, d_ + rng.normal(0, 0.25, 3), s_ * rng.uniform(0.7, 1.15), rng); fixed.append(False)
    # side shoots off the arching limb toward and away from the camera are not added: the photo would show them
    ctr = {"crown": c0}
    return br, spray_xform(sp, rng, fixed), ctr, bz, mains


def buttress(r0):
    """wob(uu, vv) for the trunk tube: 5 root flares in the first ~0.9 m, lumpy cottonwood base."""
    def w(uu, vv):
        nrep = max(1.0, uu.max())
        a = 2 * np.pi * uu / nrep
        zt = vv * 1.2
        fl = np.exp(-np.clip(zt, 0, None) / 0.45)
        lobes = 0.5 + 0.5 * np.cos(5 * a + 0.7 * np.sin(2 * a))
        return r0 * (0.55 * fl * (0.4 + lobes)) + 0.025 * np.sin(3 * a + zt * 1.3) + 0.02 * np.sin(7 * a - zt * 2.1)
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
    tubes(acc, br[1:], fh, amp=0.06)
    stub = br[1][0]
    TG.blob(acc, rng, stub[-1] + unit(stub[-1] - stub[-2]) * 0.03, 0.11, 4, 0.5, 0.25, 1.0, mi=0)    # callus knob at the cut
    kz = float(depth_of(stub[0])[0])                                         # the broken-off knob above the stub (columns 44-62, rows 255-278)
    for (u_, v_, r_) in ((50, 264, 0.105), (44, 275, 0.12), (56, 260, 0.06), (52, 285, 0.09)):
        TG.blob(acc, rng, eye() + kz * ray(u_, v_)[0], r_, 5, 0.5, 0.35, 0.9, mi=0)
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
    col = nt.mix(nt.maprange(ia("rnd"), 0, 1, 0, 1), c3((0.85, 0.85, 0.8)), c3((1.12, 1.08, 1.1)))
    col = nt.mix(ia("yel"), col, c3((1.35, 1.2, 0.7)))
    col = nt.mix(1.0, col, nt.maprange(ia("shade"), 0, 1, 0.55, 1.1), "MULTIPLY")
    C.plant_surface(nt, col, trans=trans, rough=0.5, spec=0.35, trans_tint=(1.25, 1.2, 0.55))
    return m


def cluster_acc(kind, rng, per=14, L=0.30):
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
        V = (M @ np.asarray(V).T).T + P[k]
        acc.add(V, np.array(F), rng.uniform(0.6, 1.0), mi=1, nrm=np.tile(nz, (len(V), 1)), rnd=rng.random())
    return acc


def leaves(name, kind, sites, ctr, n, sg, coll_, parent, mats, seed, per=14):
    """n leaves as n / per instanced leafy shoots (6 prototypes) scattered round the sites; mats = (twig, leaf) materials."""
    rng = np.random.default_rng(seed)
    P, D = sites
    assert len(P), name
    pc = C.proto_coll(name + "Protos", coll_)
    for i in range(6):
        me = C.acc_mesh(f"{name}Proto{i}", cluster_acc(kind, rng, per))
        me.materials.append(mats[0]); me.materials.append(mats[1])
        o = C.obj(me.name, me, pc); o.location = (0, 0, -500.0)
    m = max(1, n // per)
    pos, rot, out = leaf_xform(rng, P, D, ctr, m, sg, droop=0.1)
    s_ = rng.uniform(0.8, 1.2, m)
    o = C.instancer(name, pc, coll_, pos, rng.integers(0, 6, m), rot, np.stack([s_, s_, s_], -1), None, parent)
    C.exclude(pc)
    return o


# ------------------------------------------------------------------ willows (treegen.skeleton)
def willow_sp(H, W, stems, shape, ls, cl):
    return dict(H=H, W=W, T=0.10, tr=0.012, stems=stems, shape=shape, ls=ls, npt=6, cl=cl, sg=0.10 * H / 3, lead=0.85,
                o=[(6, (12, 32), 0.75, 0.35, 0.0), (6, (20, 45), 0.55, 0.30, 0.05), (6, (20, 50), 0.45, 0.20, 0.12)])


def _w(H, W, stems, shape, ls, cl, n1, sg, **kw):
    sp = willow_sp(H, W, stems, shape, ls, cl); sp["o"][0] = (n1,) + sp["o"][0][1:]; sp["sg"] = sg; sp.update(kw)
    return sp


WSP = {"WillowLeft": _w(3.2, 0.9, 6, "vase", 0.30, 7, 12, 0.13, T=0.08, fill=0.2, low=0.2), "WillowCentre": _w(3.0, 0.9, 7, "vase", 0.30, 6, 12, 0.12, T=0.1, fill=0.0),
       "WillowRight": _w(7.0, 1.3, 10, "vase", 0.48, 11, 24, 0.45, T=0.0, tr=0.02, lead=0.75, fill=1.4, low=0.02),
       "ShrubRight": _w(3.0, 1.6, 7, "dome", 0.35, 9, 10, 0.25, T=0.0, fill=0.6, low=0.03)}


def willow_acc(name, season, lean_deg=0.0, seed=11):
    """treegen skeleton (multi-stem), plus 'fill' extra leaf sites spread through the crown ellipsoid so the foliage is continuous down
    to 'low' x H (a clump, not a lollipop); the whole plant is sheared lean_deg to the right."""
    C.season_ok(season)
    sp = WSP[name]
    rng = np.random.default_rng(seed + sum(map(ord, name)))
    br, (P, D) = TG.skeleton(sp, rng)
    H = sp["H"]; R_ = H * sp["W"] / 2
    nf = int(len(P) * sp.get("fill", 0.0))
    if nf:
        lo = sp.get("low", 0.15) * H
        zn = rng.beta(1.2, 1.5, nf); az = rng.uniform(0, 2 * np.pi, nf)                    # a clump: foliage from 'low' up, widest below the middle
        rr = R_ * np.sqrt(rng.random(nf)) * (0.55 + 0.45 * np.sin(np.pi * np.clip(zn * 1.1, 0, 1)))
        Q = np.stack([rr * np.cos(az), rr * np.sin(az), lo + (H - lo) * zn], -1)
        P = np.vstack([P, Q]); D = np.vstack([D, unit(np.stack([np.cos(az), np.sin(az), 0.4 + zn], -1))])
    sh = math.tan(math.radians(lean_deg))
    br = [(np.column_stack([p_[:, 0] + sh * p_[:, 2], p_[:, 1:]]), r_, o_) for p_, r_, o_ in br]
    P = P + np.column_stack([sh * P[:, 2], np.zeros((len(P), 2))])
    acc = TG.Acc()
    tubes(acc, br, None, ring0=0.03)
    ctr = np.array([sh * H * 0.5, 0, H * 0.55])
    return acc, (P, D), ctr


N_SPRAY = 10
LEAF_BASE = np.array([0.30, 0.40, 0.10])                 # leaf albedo before the per-plant tint
N_LEAVES = {"WillowLeft": 26000, "WillowCentre": 12000, "WillowRight": 300000, "ShrubRight": 40000}


def build(season, coll, parent=None):
    """All trees into coll; returns {name: object} (bark meshes and their leaf instancers, parented to them)."""
    C.season_ok(season)
    july = season == "july"
    bark_old = C.bark_mat("VegBarkCottonwood", "bark_brown_02", (0.13, 0.12, 0.11), 1.0, 1.6, sat=0.4)     # review: trunk L* ~9
    bark_w = C.bark_mat("VegBarkWillow", "bark_brown_02", (0.75, 0.62, 0.45), 3.0, 0.8, sat=0.7)
    out = {}
    acc, sprays, ctr, mains = old_tree_acc(season)
    o = C.obj("VegOldCottonwood", C.acc_mesh("VegOldCottonwood", acc), coll, parent)
    o.data.materials.append(bark_old)
    o["main_limbs"] = {k: np.asarray(v[0]).ravel().tolist() for k, v in mains.items()}
    out[o.name] = o
    # twig sprays (leafy in july): a few prototypes, instanced
    lm = leaf_mat("VegLeafCottonwood", LEAF_BASE * (0.75, 0.95, 0.8), trans=0.4, src="mesh")
    pc = C.proto_coll("VegCottonwoodSprayProtos", coll)
    rng = np.random.default_rng(77)
    for i in range(N_SPRAY):
        me = C.acc_mesh(f"VegCottonwoodSpray{i}", spray_acc(rng, july))
        me.materials.append(bark_old); me.materials.append(lm)
        po = C.obj(me.name, me, pc); po.location = (0, 0, -500.0)
    pos, rot, scl = sprays
    so = C.instancer("VegOldCottonwoodSprays", pc, coll, pos, rng.integers(0, N_SPRAY, len(pos)), rot, np.repeat(scl[:, None], 3, 1), None, o)
    C.exclude(pc)
    out[so.name] = so
    f = C.CAM["f_px"]
    for name, (cl, cr, top, base, lean, tp, tj) in WILLOWS.items():
        B = base_point(base); d = float(B[1])
        acc, ws, wc = willow_acc(name, season, lean)
        o = C.obj("Veg" + name, C.acc_mesh("Veg" + name, acc), coll, parent)
        o.data.materials.append(bark_w)
        lm = leaf_mat("VegLeaf" + name, tj if july else tp, trans=0.55, src="mesh")   # back-lit by the left-front sun
        n = int(N_LEAVES[name] * (1.0 if july else 0.8))
        lo = leaves("Veg" + name + "Leaves", "willow", ws, wc, n, WSP[name]["sg"], coll, o, (bark_w, lm), sum(map(ord, name)))
        V = np.vstack([np.array([v.co[:] for v in o.data.vertices]), np.array([v.co[:] for v in lo.data.vertices])])
        Ht = C.CAM["h"] - (top - C.CAM["row_horizon"]) * d / f - B[2]                   # photo top row at this depth
        Wt = (cr - cl) * d / f; xc = ((cl + cr) / 2 - C.CAM["cx"]) * d / f
        sxy = Wt / np.ptp(V[:, 0])
        o.scale = (sxy, sxy, Ht / V[:, 2].max())
        x0 = xc - sxy * (V[:, 0].min() + V[:, 0].max()) / 2
        o.location = (x0, d, float(C.ground_z(x0, d)) - 0.05)
        out[o.name] = o; out[lo.name] = lo
    return out
