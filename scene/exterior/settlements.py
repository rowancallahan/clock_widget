"""Human structures in the window view (--ext settlements).

Adds: a hilltop village ~2.1 km out on a ridge (brick bell tower, church facade, 3-4 storey ochre/cream/pink houses with
coppi roofs, castle block, lit windows at dusk), 6 isolated cascine (L plan, loggia arches, hay barn, cypress pairs), white
gravel + asphalt ridge roads, a pilone votivo at a crossroads, sparse power poles, scattered ciabot huts.
Textures (CC0, Poly Haven): plastered_wall_02 walls, roof_tiles coppi, red_brick tower/barn; roads, windows, the ridge mound stay procedural (README).
Geometry is never a perfect box: every vertex is displaced by a smooth position noise (walls out of plumb, wavy eaves),
roof ridges sag and coppi rows are separate bumped strips.
EXT_QUALITY=final: coppi rows at 0.4 m (not 1.5), ridges in 18 segments, every cascina at full detail, 4k textures + displacement
maps, true displacement on the ridge mound with a 2x finer grid, 40 ciabot instead of 14, 3x the cypresses.
Detail is cut by distance: windows/arches/pillars only inside LOD_HI metres, cascine and cypresses are instanced meshes.

Removes nothing built-in. It only adds objects named "Settle_*" (and a "Settle_Ridge" mound beyond the built-in terrain
edge at u=1600, u = distance out from the window wall). Ground under cascine/roads comes from a ray cast on the existing
"Terrain" object (analytic B.terrain_h beyond it). Runs last: it needs the terrain.
Geometry is built in a (X=v, Y=u, Z) frame and mapped to room-local (x0-Y, X, Z).
"""
import math, os
import bpy
import numpy as np
from mathutils import Vector

QUALITY = os.environ.get("EXT_QUALITY", "preview")   # "final": see the docstring
assert QUALITY in ("preview", "final")
FINAL = QUALITY == "final"
LOD_HI = 1e9 if FINAL else 1500.0
STRIP = 0.4 if FINAL else 1.5       # coppi row pitch (m) in the roof geometry
RIDGE_SEG = 18 if FINAL else 6
UC0, VC = 2100.0, -240.0           # ridge crest distance and lateral position of the village
C = {}


def UC(v):
    return UC0 + 80 * np.sin(np.asarray(v, float) / 260 + 0.5)


def jit(base, rnd, j=0.12):
    return tuple(np.clip(np.array(base) * (1 + j * (rnd.random() * 2 - 1)), 0, 1))


class M:
    """Face soup with a colour per vertex and a material index per face."""
    def __init__(s):
        s.v, s.f, s.c, s.m = [], [], [], []

    def face(s, pts, col, mat=0):
        n = len(s.v)
        s.v += [tuple(p) for p in pts]; s.f.append(tuple(range(n, n + len(pts)))); s.c += [col] * len(pts); s.m.append(mat)

    def mesh(s, name, x0=0.0):
        B = C["B"]
        v = np.array(s.v)
        X, Y, Z = v[:, 0] + x0 * 0.31, v[:, 1], v[:, 2]   # smooth displacement as a function of position keeps shared corners welded
        zr = np.clip(Z, 0, None)
        dX = 0.018 * zr * np.sin(0.21 * X + 0.13 * Y) + 0.10 * np.sin(0.9 * X + 0.4 * Y + 1.3)   # out of plumb + wavy walls
        dY = 0.018 * zr * np.sin(0.17 * Y - 0.11 * X + 2.0) + 0.10 * np.sin(0.7 * Y - 0.5 * X)
        dZ = 0.07 * np.sin(1.3 * X + 0.5 * Y) * (Z > 1.0) + 0.04 * np.sin(2.1 * Y + 0.7 * X)         # irregular eaves and sills
        v = np.stack([v[:, 0] + dX, v[:, 1] + dY, v[:, 2] + dZ], 1)
        me = B.mesh_from(name, np.stack([x0 - v[:, 1], v[:, 0], v[:, 2]], 1).tolist(), s.f)
        me.color_attributes.new("Col", "FLOAT_COLOR", "POINT").data.foreach_set("color", np.concatenate([np.array(s.c), np.ones((len(s.c), 1))], 1).ravel())
        me.polygons.foreach_set("material_index", s.m)
        for mt in C["mats"]:
            me.materials.append(mt)
        return me


def T(cx, cy, z0, rot):
    c, s = math.cos(rot), math.sin(rot)
    return lambda a, b, z: (cx + a * c - b * s, cy + a * s + b * c, z0 + z)


def Q(m, t, pts, col, mat=0):
    m.face([t(*p) for p in pts], col, mat)


def block(m, t, w, d, z0, z1, col, top=False, a0=0.0, b0=0.0, mat=0):
    x0, x1, y0, y1 = a0 - w / 2, a0 + w / 2, b0 - d / 2, b0 + d / 2
    Q(m, t, [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], col, mat)
    Q(m, t, [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], col, mat)
    Q(m, t, [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], col, mat)
    Q(m, t, [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], col, mat)
    if top:
        Q(m, t, [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], col, mat)


def gable(m, t, w, d, z1, rh, rc, wc, ov=0.5, a0=0.0, b0=0.0):
    """Gable roof: two slopes cut into coppi-row strips along the ridge; the ridge sags and the rows are bumped alternately."""
    x0, x1, y0, y1 = a0 - w / 2 - ov, a0 + w / 2 + ov, b0 - d / 2 - ov, b0 + d / 2 + ov
    n = max(RIDGE_SEG, int((x1 - x0) / STRIP))
    xs = np.linspace(x0, x1, n + 1)
    sag = lambda x: -0.012 * (x1 - x0) * math.sin(math.pi * (x - x0) / (x1 - x0))
    rr = np.random.default_rng(int(abs(a0 * 7 + b0 * 13 + z1 * 31)) % 9973)
    for i in range(n):
        k = 1.0 + 0.12 * (rr.random() - 0.5) * 2 + (0.06 if i % 2 else -0.06)
        c = tuple(np.array(rc) * k); bp = 0.05 * (i % 2)
        for fr, ya, sgn in ((0, y0, 1), (1, y1, -1)):
            p = [(xs[i], ya, z1 + bp), (xs[i + 1], ya, z1 + bp), (xs[i + 1], b0, z1 + rh + sag(xs[i + 1]) + bp), (xs[i], b0, z1 + rh + sag(xs[i]) + bp)]
            if fr:
                p = p[::-1]
            Q(m, t, p, tuple(np.array(c) * (1 if fr == 0 else 0.9)), 3)
    xl, xr, yy0, yy1 = a0 - w / 2, a0 + w / 2, b0 - d / 2, b0 + d / 2
    m.face([t(xl, yy1, z1), t(xl, yy0, z1), t(xl, b0, z1 + rh + sag(xl))], wc)
    m.face([t(xr, yy0, z1), t(xr, yy1, z1), t(xr, b0, z1 + rh + sag(xr))], wc)


def pyramid(m, t, w, d, z1, h, rc, ov=0.5, a0=0.0, b0=0.0):
    x0, x1, y0, y1 = a0 - w / 2 - ov, a0 + w / 2 + ov, b0 - d / 2 - ov, b0 + d / 2 + ov
    ap = (a0, b0, z1 + h)
    cs = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        p, q = cs[i], cs[(i + 1) % 4]
        m.face([t(p[0], p[1], z1), t(q[0], q[1], z1), t(*ap)], tuple(np.array(rc) * (1.0, 0.92, 0.85, 0.95)[i]), 3)


def wins(m, t, t0, t1, z0, floors, fh, pos, rnd, lit, door=False, ww=1.1, wh=1.7, pitch=3.0):
    """Windows on one wall: pos(tc, z) -> (a, b, z) point on the wall plane (pushed 8 cm out)."""
    n = max(1, int((t1 - t0) / pitch))
    for i in range(n):
        tc = t0 + (i + 0.5) * (t1 - t0) / n
        for f in range(floors):
            if door and f == 0 and i == n // 2:
                zz, hh, w_, mat = z0, 2.4, 1.3, 1
            else:
                zz, hh, w_ = z0 + f * fh + 0.8, wh, ww
                mat = 2 if rnd.random() < lit else 1
                if mat == 2:
                    w_, hh = w_ * 1.5, hh * 1.2   # glow bleeds past the frame
            m.face([t(*pos(tc - w_ / 2, zz)), t(*pos(tc + w_ / 2, zz)), t(*pos(tc + w_ / 2, zz + hh)), t(*pos(tc - w_ / 2, zz + hh))], (0.02, 0.02, 0.025), mat)


def house(m, t, w, d, fl, wc, rc, rnd, hi, lit, fh=3.1, a0=0.0, b0=0.0, door=True):
    h = fl * fh
    block(m, t, w, d, -6.0, h, wc, a0=a0, b0=b0)
    gable(m, t, w, d, h, d * 0.19, rc, wc, a0=a0, b0=b0)
    if hi:
        yf, ys = b0 - d / 2 - 0.08, 0.08
        wins(m, t, a0 - w / 2 + 0.8, a0 + w / 2 - 0.8, 0.0, fl, fh, lambda tc, z: (tc, yf, z), rnd, lit, door)
        for sg in (-1, 1):
            if d > 8:
                wins(m, t, b0 - d / 2 + 1.5, b0 + d / 2 - 1.5, 0.0, fl, fh, lambda tc, z, sg=sg: (a0 + sg * (w / 2 + ys), tc, z), rnd, lit * 0.5)


def arch(m, t, ac, z0, w, h, col=(0.02, 0.02, 0.025), yy=0.0):
    r = w / 2
    pts = [(ac - r, yy, z0), (ac + r, yy, z0)] + [(ac + r * math.cos(k * math.pi / 6), yy, z0 + h + r * math.sin(k * math.pi / 6)) for k in range(0, 7)]
    m.face([t(*p) for p in pts], col, 1)


def cypress(rnd, hgt=13.0):
    m = M(); col = (0.018, 0.04, 0.018)
    zs = np.linspace(0, hgt, 7)
    rr = [1.4, 1.75, 1.7, 1.45, 1.05, 0.55, 0.0]
    for i in range(6):
        for k in range(6):
            a0, a1 = k * math.pi / 3, (k + 1) * math.pi / 3
            p = [(rr[i] * math.cos(a0), rr[i] * math.sin(a0), zs[i]), (rr[i] * math.cos(a1), rr[i] * math.sin(a1), zs[i]),
                 (rr[i + 1] * math.cos(a1), rr[i + 1] * math.sin(a1), zs[i + 1]), (rr[i + 1] * math.cos(a0), rr[i + 1] * math.sin(a0), zs[i + 1])]
            m.face(p[:3] if i == 5 else p, col)
    return m


# ------------------------------------------------------------------ ground
def bumps(u, v):
    u, v = np.asarray(u, float), np.asarray(v, float)
    r = 135 * np.exp(-((u - UC(v)) / 200) ** 2) * np.exp(-((v - VC) / 700) ** 2)
    r = r + 55 * np.exp(-(((u - 2450) / 180) ** 2 + ((v - 480) / 220) ** 2)) + 45 * np.exp(-(((u - 2500) / 200) ** 2 + ((v + 900) / 250) ** 2))
    th = np.degrees(np.arctan2(v - 0.45, u + 3.15))
    return r * (1 - 0.7 * np.exp(-(((th - 15.0) / 10.0) ** 2)))   # keep the sunset notch open


def ground(u, v):
    B = C["B"]
    if u < 1550:
        hit, loc, _, _ = C["terrain"].ray_cast((C["x0"] - u, v, 900.0), (0, 0, -1))
        assert hit, (u, v)
        return loc.z
    return float(B.terrain_h(u, v) + bumps(u, v) + 0.6)


def visible(u, v, z):
    """Roof-height point (z + 12) seen from both the default camera and the window close-up camera, i.e. not behind the near hills."""
    for c in ((1.62, -0.5, 1.4), (-1.45, -0.33, 1.3)):
        d = Vector((C["x0"] - u, v, z + 12.0)) - Vector(c)
        if C["terrain"].ray_cast(Vector(c), d.normalized(), distance=d.length - 1.0)[0]:
            return False
    return True


def ridge_mound(room):
    B = C["B"]
    us = np.concatenate([np.arange(1590, 2500, 9.0 if FINAL else 18.0), np.arange(2500, 3401, 22.0 if FINAL else 45.0)])
    vs = np.concatenate([np.arange(-1700, -560, 40.0), np.arange(-560, 100, 7.0 if FINAL else 14.0), np.arange(100, 1401, 40.0)])
    U, V = np.meshgrid(us, vs, indexing="ij")
    Z = B.terrain_h(U, V) + bumps(U, V) + 0.6
    rng = np.random.default_rng(5)
    pal = np.array([(0.16, 0.15, 0.04), (0.34, 0.26, 0.08), (0.09, 0.1, 0.03), (0.05, 0.065, 0.025), (0.22, 0.14, 0.07), (0.15, 0.16, 0.04), (0.3, 0.25, 0.1)])
    cid = (np.floor(U / 90 + 0.4 * np.sin(V / 170)).astype(int) * 7919 + np.floor(V / 70).astype(int) * 104729) % len(pal)
    col = pal[cid] * (1 + 0.12 * rng.standard_normal(U.shape)[..., None])
    col = np.concatenate([col, 1.0 - np.isin(cid, (0, 5))[..., None]], -1)   # alpha = 1 - vineyard mask (stripes in the shader)
    verts = np.stack([C["x0"] - U, V, Z], -1).reshape(-1, 3)
    W = len(vs)
    idx = np.arange(len(us) * W).reshape(len(us), W)
    quad = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    me = B.mesh_from("Settle_Ridge", verts.tolist(), quad.tolist(), smooth=True)
    me.color_attributes.new("Col", "FLOAT_COLOR", "POINT").data.foreach_set("color", col.reshape(-1, 4).ravel())
    me.materials.append(C["mound"])
    if FINAL:   # true displacement: terraces + furrows, centimetre-scale at the village
        nt = C["mound"].node_tree; C["mound"].displacement_method = "BOTH"
        ns = nt.nodes.new("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 0.08; ns.inputs["Detail"].default_value = 8
        dp = nt.nodes.new("ShaderNodeDisplacement"); dp.inputs["Scale"].default_value = 1.2; dp.inputs["Midlevel"].default_value = 0.5
        nt.links.new(ns.outputs["Fac"], dp.inputs["Height"]); nt.links.new(dp.outputs[0], nt.nodes["Material Output"].inputs["Displacement"])
    B.new_obj("Settle_Ridge", me, room)


# ------------------------------------------------------------------ roads, poles
def ribbon(room, name, pts, width, col, amp=0.0, seed=0, step=10.0):
    """Winding road over the ground: control points (u, v) -> strip lying 15+ cm above it."""
    B = C["B"]
    pts = np.array(pts, float)
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    s = np.arange(0, L[-1], step)
    s = np.r_[s, L[-1]]
    u, v = np.interp(s, L, pts[:, 0]), np.interp(s, L, pts[:, 1])
    tan = np.gradient(np.stack([u, v], 1), axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    nrm = np.stack([-tan[:, 1], tan[:, 0]], 1)
    r = np.random.default_rng(seed); p1, p2 = r.uniform(0, 6.3, 2)
    off = amp * (np.sin(s / 140 + p1) + 0.5 * np.sin(s / 53 + p2)) * np.abs(np.sin(np.pi * s / s[-1])) ** 0.5
    u, v = u + off * nrm[:, 0], v + off * nrm[:, 1]
    w = np.maximum(width, 0.0026 * u)[:, None]
    L_, R_ = np.stack([u, v], 1) - nrm * w / 2, np.stack([u, v], 1) + nrm * w / 2
    V = []
    for P in (L_, R_):
        V.append([(C["x0"] - a, b, ground(a, b) + 0.15 + 0.0003 * a) for a, b in P])
    n = len(s)
    q = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
    me = B.mesh_from(name, V[0] + V[1], q)
    me.materials.append(col)
    B.new_obj(name, me, room)
    return np.stack([u, v], 1)


def poles(room, route, rnd):
    B = C["B"]
    m = M(); wood = (0.09, 0.065, 0.045)
    block(m, T(0, 0, 0, 0), 0.26, 0.26, 0, 9.5, wood, top=True)
    block(m, T(0, 0, 0, 0), 2.4, 0.14, 8.6, 8.8, wood, top=True)
    me = m.mesh("Settle_PoleProto")
    tops = []
    for (u, v) in route:
        z = ground(u, v)
        o = B.new_obj("Settle_Pole", me, room, (C["x0"] - u, v, z))
        o.rotation_euler = (0, 0, 0.3)
        tops.append((u, v, z + 8.7))
    mw = M(); wc = (0.02, 0.02, 0.02)
    for (a, b) in zip(tops[:-1], tops[1:]):
        for dy in (-0.9, 0.0, 0.9):
            ts = np.linspace(0, 1, 12)
            P = [(a[1] + dy + (b[1] - a[1]) * k, a[0] + (b[0] - a[0]) * k, a[2] + (b[2] - a[2]) * k - 1.2 * 4 * k * (1 - k)) for k in ts]
            for p0, p1 in zip(P[:-1], P[1:]):
                mw.face([(p0[0], p0[1], p0[2]), (p1[0], p1[1], p1[2]), (p1[0], p1[1], p1[2] + 0.12), (p0[0], p0[1], p0[2] + 0.12)], wc)
                mw.face([(p0[0] - 0.07, p0[1], p0[2] + 0.06), (p1[0] - 0.07, p1[1], p1[2] + 0.06), (p1[0] + 0.07, p1[1], p1[2] + 0.06), (p0[0] + 0.07, p0[1], p0[2] + 0.06)], wc)
    # wires are built in absolute (v, u, z) frame: map u -> x0 - u
    me2 = mw.mesh("Settle_Wires", C["x0"])
    B.new_obj("Settle_Wires", me2, room)


# ------------------------------------------------------------------ buildings
def pilone(rnd):
    m = M(); t = T(0, 0, 0, 0); wh = (0.55, 0.5, 0.42); roof = (0.3, 0.1, 0.055)
    block(m, t, 2.0, 2.0, -0.5, 0.5, (0.35, 0.33, 0.3), top=True)
    block(m, t, 1.4, 1.4, 0.5, 3.4, wh)
    block(m, t, 1.7, 1.7, 3.4, 5.2, wh, top=False)       # the aedicule with the niche
    Q(m, t, [(-0.5, -0.86, 3.7), (0.5, -0.86, 3.7), (0.5, -0.86, 4.8), (-0.5, -0.86, 4.8)], (0.03, 0.025, 0.03), 1)
    gable(m, t, 1.7, 1.7, 5.2, 0.8, roof, wh, ov=0.2)
    block(m, t, 0.08, 0.08, 6.0, 6.9, (0.02, 0.02, 0.02), top=True)
    block(m, t, 0.5, 0.08, 6.5, 6.6, (0.02, 0.02, 0.02), top=True)
    return m


def ciabot(rnd):
    m = M(); t = T(0, 0, 0, 0)
    house(m, t, 4.5, 4.0, 1, jit((0.5, 0.42, 0.28), rnd), (0.3, 0.1, 0.06), rnd, False, 0, fh=3.0)
    return m


def cascina(kind, hi, rnd):
    """L-shaped farm: two-storey house with a loggia, a perpendicular wing, an open hay barn with brick pillars."""
    mw, md, fl, sg, wc = [(15, 9, 2, 1, (0.52, 0.34, 0.15)), (13, 9, 3, -1, (0.55, 0.45, 0.3)), (16, 10, 2, 1, (0.5, 0.3, 0.22)),
                          (14, 9, 2, -1, (0.55, 0.4, 0.2)), (12, 9, 3, 1, (0.5, 0.36, 0.2)), (15, 10, 2, -1, (0.58, 0.5, 0.34))][kind % 6]
    wc = jit(wc, rnd, 0.1); rc = jit((0.3, 0.1, 0.055), rnd, 0.15); lit = C["lit"] * 1.5 if hi else 0.0
    m = M(); t = T(0, 0, 0, 0); fh = 3.3
    house(m, t, mw, md, fl, wc, rc, rnd, hi, lit, fh=fh, door=False)
    ww, wd = 9.0, 16.0
    tw = T(sg * (mw / 2 - ww / 2), md / 2 + wd / 2 - 1.5, 0, sg * math.pi / 2)
    house(m, tw, wd, ww, 2, wc, rc, rnd, hi, lit, fh=fh, door=False)
    if hi:   # loggia on the upper (and lower) floor of the main front: arches in a recessed dark band
        for k in range(4):
            ac = (-mw / 2 + 3.0 + k * 2.7) if sg > 0 else (mw / 2 - 3.0 - k * 2.7)
            arch(m, t, ac, fh + 0.1, 2.0, 1.9, yy=-md / 2 - 0.1)
            arch(m, t, ac, 0.1, 2.0, 1.9, (0.03, 0.03, 0.03), yy=-md / 2 - 0.1)
        block(m, t, 0.5, 0.5, 0.0, 2 * fh, jit((0.45, 0.28, 0.16), rnd), a0=(-mw / 2 + 1.55 if sg > 0 else mw / 2 - 1.55) + 0, b0=-md / 2 - 0.3)
    # barn on the other side, open towards the front
    bw, bd, bh = 16.0, 10.0, 7.5
    ba, bb = -sg * (mw / 2 + bw / 2 + 4.0), -2.0
    brick, hay = jit((0.36, 0.14, 0.08), rnd), (0.42, 0.32, 0.1)
    block(m, t, bw, 0.4, -6.0, bh, brick, a0=ba, b0=bb + bd / 2, mat=4)          # back wall
    block(m, t, 0.4, bd, -6.0, bh, brick, a0=ba - bw / 2, b0=bb, mat=4); block(m, t, 0.4, bd, -6.0, bh, brick, a0=ba + bw / 2, b0=bb, mat=4)
    Q(m, t, [(ba - bw / 2 + 0.2, bb + bd / 2 - 0.3, 0.0), (ba + bw / 2 - 0.2, bb + bd / 2 - 0.3, 0.0), (ba + bw / 2 - 0.2, bb + bd / 2 - 0.3, bh), (ba - bw / 2 + 0.2, bb + bd / 2 - 0.3, bh)], hay if hi else brick)
    for k in range(4):
        block(m, t, 1.0, 1.0, -6.0, bh, brick, a0=ba - bw / 2 + 0.5 + k * (bw - 1.0) / 3, b0=bb - bd / 2 + 0.5, top=True, mat=4)
    gable(m, t, bw, bd, bh, 1.9, jit((0.3, 0.1, 0.06), rnd), brick, ov=0.7, a0=ba, b0=bb)
    return m


def tower(m, t, hgt, rnd):
    """Brick campanile: shaft, clock, belfry with four arched openings, cornice, pyramidal coppi cap."""
    br = (0.34, 0.12, 0.065); w = 7.4
    block(m, t, w, w, -8.0, hgt, br, mat=4)
    zb = hgt
    block(m, t, w - 0.6, w - 0.6, zb, zb + 8.0, br, mat=4)
    for sgn in (-1, 1):   # belfry openings on all four faces (front/back and sides)
        for ac in (-1.4, 1.4):
            arch(m, t, ac, zb + 1.8, 1.6, 2.8, yy=sgn * (w / 2 - 0.3 + 0.05))
            m.face([t(sgn * (w / 2 - 0.25), ac - 0.8, zb + 1.8), t(sgn * (w / 2 - 0.25), ac + 0.8, zb + 1.8), t(sgn * (w / 2 - 0.25), ac + 0.8, zb + 5.4), t(sgn * (w / 2 - 0.25), ac - 0.8, zb + 5.4)], (0.02, 0.02, 0.025), 1)
    block(m, t, w + 1.0, w + 1.0, zb + 8.0, zb + 9.0, (0.45, 0.33, 0.2), top=True)
    pyramid(m, t, w, w, zb + 9.0, 9.0, (0.28, 0.09, 0.05), ov=0.3)
    Q(m, t, [(-1.5, -w / 2 - 0.1, zb - 7.0), (1.5, -w / 2 - 0.1, zb - 7.0), (1.5, -w / 2 - 0.1, zb - 4.0), (-1.5, -w / 2 - 0.1, zb - 4.0)], (0.75, 0.7, 0.6))   # clock face
    for k in range(3):   # slit windows up the shaft
        Q(m, t, [(-0.3, -w / 2 - 0.08, 4.0 + k * 9), (0.3, -w / 2 - 0.08, 4.0 + k * 9), (0.3, -w / 2 - 0.08, 6.5 + k * 9), (-0.3, -w / 2 - 0.08, 6.5 + k * 9)], (0.02, 0.02, 0.025), 1)


def church(m, t, rnd):
    w, d, hw = 17.0, 34.0, 14.0
    pl = (0.62, 0.55, 0.4)
    block(m, t, w, d, -8.0, hw, pl)
    gable(m, t, w, d, hw, 5.5, (0.32, 0.11, 0.06), pl, ov=0.5)
    Q(m, t, [(-1.3, -d / 2 - 0.1, 0.0), (1.3, -d / 2 - 0.1, 0.0), (1.3, -d / 2 - 0.1, 4.4), (-1.3, -d / 2 - 0.1, 4.4)], (0.03, 0.025, 0.02), 1)
    r = 1.3; Z = 9.5
    m.face([t(r * math.cos(k * math.pi / 5), -d / 2 - 0.1, Z + r * math.sin(k * math.pi / 5)) for k in range(10)], (0.03, 0.03, 0.04), 1)
    for ac in (-5.0, 5.0):
        Q(m, t, [(ac - 0.7, -d / 2 - 0.1, 3.5), (ac + 0.7, -d / 2 - 0.1, 3.5), (ac + 0.7, -d / 2 - 0.1, 6.5), (ac - 0.7, -d / 2 - 0.1, 6.5)], (0.03, 0.03, 0.035), 1)
    # pediment: facade rises above the roof as a triangle with a cornice
    m.face([t(-w / 2 - 0.3, -d / 2 - 0.1, hw), t(w / 2 + 0.3, -d / 2 - 0.1, hw), t(0, -d / 2 - 0.1, hw + 4.5)], (0.66, 0.6, 0.45))
    block(m, t, w + 0.8, 0.5, hw - 0.5, hw + 0.2, (0.7, 0.64, 0.5), top=True, b0=-d / 2 - 0.15)


def castle(m, t, rnd):
    st = (0.4, 0.3, 0.19); w, d, h = 36.0, 26.0, 21.0
    block(m, t, w, d, -10.0, h, st)
    for (a0, b0, ww, dd, along) in [(0, -d / 2, w, 0, 0), (0, d / 2, w, 0, 0), (-w / 2, 0, 0, d, 1), (w / 2, 0, 0, d, 1)]:
        ln = w if along == 0 else d
        n = int(ln / 3.4)
        for k in range(n):
            s_ = -ln / 2 + (k + 0.5) * ln / n
            if along == 0:
                block(m, t, 1.8, 1.0, h, h + 1.6, st, top=True, a0=s_, b0=b0)
            else:
                block(m, t, 1.0, 1.8, h, h + 1.6, st, top=True, a0=a0, b0=s_)
    for sx in (-1, 1):   # two round corner towers with conical coppi caps
        cx, cy, r, ht = sx * (w / 2 - 1.0), -d / 2 + 1.0, 5.2, 29.0
        N = 12
        for k in range(N):
            a0_, a1_ = 2 * math.pi * k / N, 2 * math.pi * (k + 1) / N
            m.face([t(cx + r * math.cos(a0_), cy + r * math.sin(a0_), -10), t(cx + r * math.cos(a1_), cy + r * math.sin(a1_), -10), t(cx + r * math.cos(a1_), cy + r * math.sin(a1_), ht), t(cx + r * math.cos(a0_), cy + r * math.sin(a0_), ht)], st)
            m.face([t(cx + (r + 0.6) * math.cos(a0_), cy + (r + 0.6) * math.sin(a0_), ht), t(cx + (r + 0.6) * math.cos(a1_), cy + (r + 0.6) * math.sin(a1_), ht), t(cx, cy, ht + 8.0)], (0.28, 0.09, 0.05), 3)
    for k in range(3):
        for ac in (-9, -3, 3, 9):
            Q(m, t, [(ac - 0.5, -d / 2 - 0.08, 5 + k * 5), (ac + 0.5, -d / 2 - 0.08, 5 + k * 5), (ac + 0.5, -d / 2 - 0.08, 7 + k * 5), (ac - 0.5, -d / 2 - 0.08, 7 + k * 5)], (0.02, 0.02, 0.025), 1)
    block(m, t, 9.0, 9.0, h, h + 7.0, st, top=False, a0=8.0, b0=3.0)
    gable(m, t, 9.0, 9.0, h + 7.0, 3.0, (0.3, 0.1, 0.06), st, a0=8.0, b0=3.0)


def village(room, rnd):
    B = C["B"]
    m = M(); lit = C["lit"]
    pal = [(0.42, 0.25, 0.09), (0.5, 0.4, 0.25), (0.4, 0.22, 0.17), (0.46, 0.35, 0.15), (0.52, 0.45, 0.32), (0.37, 0.23, 0.15)]   # ochre, cream, faded pink...
    spec = {"church": (-32, 17.5), "tower": (-12, 8.5), "castle": (150, 38)}   # s -> reserved interval (centre, width)
    rows = [(-4.0, 1.0, 190, 4), (14.0, 0.9, 170, 4), (-23.0, 0.9, 150, 4), (-42.0, 0.8, 110, 3)]
    for (tr, p, half, maxfl) in rows:
        s = -half
        while s < half:
            w = rnd.uniform(7.5, 12.5); d = rnd.uniform(8.0, 11.0)
            sc = s + w / 2
            if tr == -4.0 and any(abs(sc - c0) < w0 / 2 + w / 2 for c0, w0 in spec.values()):
                s += 3.0; continue
            if rnd.random() < 0.05 + 0.5 * (abs(sc) / half) ** 3 + (0.1 if tr < -30 else 0):   # gap / garden, sparser towards the ends
                s += w; continue
            v = VC + sc; uc = float(UC(v)) + tr + rnd.uniform(-1.5, 1.5)
            th = math.atan(float(UC(v + 1) - UC(v - 1)) / 2.0)
            hh = min(ground(uc + dy, v + dx) for dx in (-w / 2, w / 2) for dy in (-d / 2, d / 2))
            fl = rnd.choice([3, 3, 4, 4]) if tr > -30 else rnd.choice([3, 3, 4])
            if abs(sc) > 110: fl = rnd.choice([2, 3])
            wc = jit(pal[rnd.randrange(6)], rnd, 0.08)
            t = T(v, uc, hh, th + (math.pi / 2 if rnd.random() < 0.12 else 0.0))
            house(m, t, w, d, fl, wc, jit((0.33, 0.11, 0.06), rnd, 0.18), rnd, True, lit)
            s += w + rnd.uniform(0.0, 1.2)
    # specials sit on the crest row
    def at(sc, tr=-4.0):
        v = VC + sc; uc = float(UC(v)) + tr
        return T(v, uc, ground(uc, v) - 0.5, math.atan(float(UC(v + 1) - UC(v - 1)) / 2.0))
    church(m, at(spec["church"][0]), rnd)
    tower(m, at(spec["tower"][0], -2.0), 38.0, rnd)
    castle(m, at(spec["castle"][0], 0.0), rnd)
    me = m.mesh("Settle_Village", C["x0"])
    B.new_obj("Settle_Village", me, room)
    print("village faces", len(m.f))


# ------------------------------------------------------------------ driver
def mats_(B):
    from_ = lambda n: B.plain(n, (0.5, 0.5, 0.5), 0.85)
    main = from_("Settle_Main")
    nt = main.node_tree; b = nt.nodes["Principled BSDF"]
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "Col"
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 0.85, 1.15
    wv = nt.nodes.new("ShaderNodeTexWave"); wv.wave_type, wv.bands_direction = "BANDS", "Y"; wv.inputs["Scale"].default_value = 0.11; wv.inputs["Distortion"].default_value = 0.6
    tcx = nt.nodes.new("ShaderNodeTexCoord"); nt.links.new(tcx.outputs["Object"], wv.inputs["Vector"])
    one = nt.nodes.new("ShaderNodeMath"); one.operation = "SUBTRACT"; one.inputs[0].default_value = 1.0; nt.links.new(at.outputs["Alpha"], one.inputs[1])
    g = nt.nodes.new("ShaderNodeMath"); g.operation = "MULTIPLY"; nt.links.new(one.outputs[0], g.inputs[0]); nt.links.new(wv.outputs["Fac"], g.inputs[1])
    g2 = nt.nodes.new("ShaderNodeMath"); g2.operation = "MULTIPLY_ADD"; g2.inputs[1].default_value = -0.55; g2.inputs[2].default_value = 1.0; nt.links.new(g.outputs[0], g2.inputs[0])
    rr = nt.nodes.new("ShaderNodeMath"); rr.operation = "MULTIPLY"; nt.links.new(g2.outputs[0], rr.inputs[1])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"; mx.inputs[0].default_value = 1.0
    nt.links.new(oi.outputs["Random"], mr.inputs[0]); nt.links.new(mr.outputs[0], rr.inputs[0])
    sep = nt.nodes.new("ShaderNodeCombineColor")
    for k in ("Red", "Green", "Blue"):
        nt.links.new(rr.outputs[0], sep.inputs[k])
    nt.links.new(at.outputs["Color"], mx.inputs[6]); nt.links.new(sep.outputs[0], mx.inputs[7])
    nt.links.new(mx.outputs[2], b.inputs["Base Color"])
    def tex(mt, tid, scale, gain=2.0, nrm=0.6):
        """Multiply the vertex colour by a Poly Haven photo texture (object-space box projection); roughness + normal map from it."""
        import fetch
        mp = fetch.fetch_texture(tid, "final" if FINAL else "draft")
        n_ = mt.node_tree; N_ = n_.nodes.new; b_ = n_.nodes["Principled BSDF"]
        tc = N_("ShaderNodeTexCoord"); mpn = N_("ShaderNodeMapping"); mpn.inputs["Scale"].default_value = (scale,) * 3
        n_.links.new(tc.outputs["Object"], mpn.inputs[0])
        def img(path, nc):
            i = N_("ShaderNodeTexImage"); i.image = bpy.data.images.load(path); i.projection = "BOX"; i.projection_blend = 0.2
            i.image.colorspace_settings.name = "Non-Color" if nc else "sRGB"
            n_.links.new(mpn.outputs[0], i.inputs[0]); return i
        d = img(mp["Diffuse"], False)
        old = b_.inputs["Base Color"].links[0].from_socket
        mx = N_("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"; mx.inputs[0].default_value = 1.0
        n_.links.new(old, mx.inputs[6]); n_.links.new(d.outputs["Color"], mx.inputs[7])
        gm = N_("ShaderNodeVectorMath"); gm.operation = "SCALE"; gm.inputs["Scale"].default_value = gain
        n_.links.new(mx.outputs[2], gm.inputs[0]); n_.links.new(gm.outputs[0], b_.inputs["Base Color"])
        r = img(mp["Rough"], True); n_.links.new(r.outputs["Color"], b_.inputs["Roughness"])
        nm = N_("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = nrm
        n_.links.new(img(mp["nor_gl"], True).outputs["Color"], nm.inputs["Color"]); n_.links.new(nm.outputs[0], b_.inputs["Normal"])
        return mt
    mound = main.copy(); mound.name = "Settle_Mound"
    roof, brick = main.copy(), main.copy(); roof.name, brick.name = "Settle_Roof", "Settle_Brick"
    tex(main, "plastered_wall_02", 0.35); tex(roof, "roof_tiles", 0.8, 2.2); tex(brick, "red_brick", 0.5, 2.0)
    dark = B.plain("Settle_Win", (0.02, 0.02, 0.025), 0.2)
    litm = B.plain("Settle_Lit", (1.0, 0.5, 0.15), 0.5, emit=14.0)
    ro = B.plain("Settle_Gravel", (0.4, 0.37, 0.31), 0.9)
    asp = B.plain("Settle_Asphalt", (0.05, 0.05, 0.055), 0.8)
    B.hazify(mound, 60000.0)
    C["mound"] = mound
    for mt in (main, mound, dark, litm, ro, asp, roof, brick):   # no Fresnel sheen at grazing view angles (the built-in terrain does the same)
        mt.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.0
    for mt, L in ((main, 10000.0), (roof, 10000.0), (brick, 10000.0), (dark, 10000.0), (litm, 12000.0), (ro, 8000.0), (asp, 8000.0)):
        B.hazify(mt, L)
    return [main, dark, litm, roof, brick], ro, asp


def apply(B, room, el, az):
    rnd = __import__("random").Random(7)
    C.update(B=B, x0=-B.RX / 2 - B.WALL_T, lit=0.2 if el < 9 else 0.0)
    assert "Terrain" in bpy.data.objects
    C["terrain"] = bpy.data.objects["Terrain"]
    B.EXTERIOR_OBJS = tuple(B.EXTERIOR_OBJS) + ("Settle",)   # keep the --quality final grunge pass off these
    mats, gravel, asphalt = mats_(B)
    C["mats"] = mats
    bpy.context.view_layer.update()
    ridge_mound(room)
    village(room, rnd)
    # roads: a radial strada bianca from the crossroads up to the village, a lateral one through it, the asphalt ridge road
    X = (420.0, -110.0)
    ra = ribbon(room, "Settle_RoadA", [(300, -230), X, (700, -150), (1050, -80), (1400, -180), (1750, -230), (2000, -250), (2060, -250)], 4.0, gravel, amp=40, seed=1)
    ribbon(room, "Settle_RoadB", [X, (520, 0), (650, 90), (800, 150), (1000, 270), (1150, 350)], 4.0, gravel, amp=45, seed=2)
    ribbon(room, "Settle_RoadC", [X, (520, -200), (650, -250), (850, -380), (1050, -450)], 4.0, gravel, amp=45, seed=5)
    ribbon(room, "Settle_RoadRidge", [(2105, -900), (2130, -650), (2090, -430), (2130, -240), (2170, -50), (2120, 250), (2180, 500)], 5.0, asphalt, amp=6, seed=3)
    ribbon(room, "Settle_RoadMound", [(2450, 480), (2300, 600), (2180, 500)], 4.0, asphalt, amp=5, seed=4)
    # pilone votivo at the crossroads (instanced mesh)
    me = pilone(rnd).mesh("Settle_PiloneProto"); o = B.new_obj("Settle_Pilone", me, room, (C["x0"] - X[0] + 6.0, X[1] - 5.0, ground(X[0] - 6.0, X[1] - 5.0)))
    # cascine on hilltops of the built-in hills (instanced prototypes, LOD by distance) and on the far ridge
    cyp = cypress(rnd).mesh("Settle_CypressProto")
    cs = []
    for k, (tb, r0) in enumerate([(-19.0, 1050.0), (-12.0, 650.0), (3.0, 1050.0), (10.0, 650.0)]):   # highest ground in each bearing window that both the default and the close-up camera see
        best = None
        for R in np.arange(r0, r0 + 151.0, 50.0):
            for th in np.arange(tb - 2.0, tb + 2.1, 0.5):
                u, v = R * math.cos(math.radians(th)), R * math.sin(math.radians(th))
                z = ground(u, v)
                if visible(u, v, z) and (best is None or z > best[0]):
                    best = (z, u, v)
        assert best, tb
        cs.append((best[1], best[2], k))
    assert all(math.hypot(a[0] - b[0], a[1] - b[1]) > 200 for i_, a in enumerate(cs) for b in cs[:i_])
    cs += [(2330.0, -930.0, 4), (2440.0, 470.0, 5)]
    for (u, v, k) in cs:
        hi = math.hypot(u, v) < LOD_HI
        me = cascina(k, hi, rnd).mesh(f"Settle_CascinaProto{k}")
        rz = rnd.uniform(-0.6, 0.6); z = ground(u, v)
        print(f"cascina{k} u={u:.0f} v={v:.0f} bearing={math.degrees(math.atan2(v, u)):.1f} elev={math.degrees(math.atan2(z - 1.4, math.hypot(u, v))):.2f} hi={hi}")
        o = B.new_obj(f"Settle_Cascina{k}", me, room, (C["x0"] - u, v, z), (0, 0, rz))
        for sgn in (-1, 1):
            B.new_obj("Settle_Cypress", cyp, room, (C["x0"] - (u - 22.0), v + sgn * 4.5 + 14.0 * math.sin(rz), ground(u - 22.0, v + sgn * 4.5)), (0, 0, 0)).scale = (1.0, 1.0, rnd.uniform(0.85, 1.15))
        # gravel drive from the front of the farm to road B / A
        if u < 1600:
            sd = 1 if k % 2 else -1
            ribbon(room, f"Settle_Drive{k}", [(u - 12, v), (u - 90, v + 40 * sd), (max(u - 220, 260), v + 90 * sd)], 3.0, gravel, amp=6, seed=10 + k, step=12.0)
    # ciabot huts + cypress along the village approach (instanced)
    cb = ciabot(rnd).mesh("Settle_CiabotProto")
    for k in range(40 if FINAL else 14):
        R = rnd.uniform(300, 1500); thd = rnd.uniform(-22, 28); u, v = R * math.cos(math.radians(thd)), R * math.sin(math.radians(thd))
        B.new_obj("Settle_Ciabot", cb, room, (C["x0"] - u, v, ground(u, v)), (0, 0, rnd.uniform(-0.8, 0.8))).scale = (1, 1, 1) if R < 1000 else (1.8, 1.8, 1.8)
    for k in range(21 if FINAL else 7):
        u = 1800 + (40 / (3 if FINAL else 1)) * k; v = -240 - 0.1 * (u - 1800) + 6
        B.new_obj("Settle_Cypress", cyp, room, (C["x0"] - u, v, ground(u, v)))
    # sparse power poles along road A
    route = [(r[0], r[1] + 12.0) for r in ra[(ra[:, 0] > 480) & (ra[:, 0] < 1250)][::8]]
    poles(room, route[:7], rnd)
    print(f"settlements: {len(cs)} cascine, {len(route[:7])} poles")
