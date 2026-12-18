"""Human structures in the window view (--ext settlements).

Adds: a hilltop village ~1.6 km out on a knoll it adds to the real ridge (hills.terrain_height is the ground for everything) (brick bell tower, church facade, 3-4 storey ochre/cream/pink houses with
coppi roofs, castle block, lit windows at dusk), 6 isolated cascine (L plan, loggia arches, hay barn, cypress pairs), white
gravel + asphalt ridge roads, a pilone votivo at a crossroads, sparse power poles, scattered ciabot huts.
Textures (CC0, Poly Haven): plastered_wall_02 walls, roof_tiles coppi, red_brick tower/barn; roads, windows, the village knoll stay procedural (README).
Geometry is never a perfect box: every vertex is displaced by a smooth position noise (walls out of plumb, wavy eaves),
roof ridges sag and coppi rows are separate bumped strips.
EXT_QUALITY=final: coppi rows at 0.5 m (not 1.5), ridges in 18 segments, every cascina at full detail, 1k textures (4k ran out of memory), a 2x finer village knoll grid, 40 ciabot instead of 14.
Detail is cut by distance: windows/arches/pillars only inside LOD_HI metres, cascine and cypresses are instanced meshes.

Removes nothing built-in. Needs --ext hills first (ground = hills.terrain_height); it only adds objects named "Settle_*".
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
STRIP = 0.5 if FINAL else 1.5       # coppi row pitch (m) in the roof geometry
RIDGE_SEG = 18 if FINAL else 6
UC0, VC = 1300.0, 91.0           # current village crest distance and lateral position (set per village in apply)
C = {}
# Footprints of everything built as geometry: (name, u, v, radius_m); u = distance out from the window wall, v = room-local y (the same frame as
# hills.terrain_height(x0 - u, v)). The village is fixed; apply() appends each cascina (radius 45 m) once its site is chosen.
# Two hilltop villages whose roofs sit about 2.5 deg below the eye line (rows ~525 at 1440 px: just above the terrace edge, which hides everything below 3 deg),
# (u, v, knoll height m): knolls are tall because the real ground is 100-130 m lower there (hills NEAR_SLOPE 0.04); bearings 4 and 8.5 deg from the camera.
VILL = ((1300.0, 91.0, 38.0), (1600.0, 238.0, 50.0))
SETTLEMENTS = [(f"village{int(u_)}", u_, v_, 260.0) for u_, v_, _ in VILL]


def UC(v):
    return UC0 + 35 * np.sin(np.asarray(v, float) / 220 + 0.5)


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
        k = 1.0 + 0.3 * (rr.random() - 0.5) * 2 + (0.06 if i % 2 else -0.06)
        c = tuple(np.array(rc) * k * ((0.8, 0.9, 0.75) if rr.random() < 0.12 else (0.55, 0.5, 0.5) if rr.random() < 0.1 else (1.35, 0.95, 0.8) if rr.random() < 0.1 else (1, 1, 1)))   # lichen rows, dark old tiles, bright new replacement tiles
        bp = 0.05 * (i % 2)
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


def lit_emission(el):
    """Glow of the chosen lit windows: dusk and night only (sun below 9 deg). Also set per frame by gpurender/timeofday via retime()."""
    return 5.0 if el < 9 else 0.0


def retime(el):
    for m in bpy.data.materials:
        if m.name == "Settle_Lit" or m.name.startswith("Settle_Lit."):
            m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = lit_emission(el)


def wins(m, t, t0, t1, z0, floors, fh, pos, rnd, lit, door=False, ww=1.1, wh=1.7, pitch=3.0, hi_shutters=True):
    """Windows on one wall: pos(tc, z) -> (a, b, z) point on the wall plane (pushed 8 cm out). Dark glass in a pale frame with a
    stained sill streak; shutters closed over the glass, or open beside it (green/brown). At most C['lit_left'] windows glow warm."""
    n = max(1, int((t1 - t0) / pitch))
    P = lambda a, z, dy=0.0: t(*pos(a, z))
    for i in range(n):
        tc = t0 + (i + 0.5) * (t1 - t0) / n
        for f in range(floors):
            if door and f == 0 and i == n // 2:
                zz, hh, w_ = z0, 2.4, 1.3
                m.face([P(tc - w_ / 2, zz), P(tc + w_ / 2, zz), P(tc + w_ / 2, zz + hh), P(tc - w_ / 2, zz + hh)], (0.08, 0.05, 0.03), 1)   # dark wooden door
                continue
            zz, hh, w_ = z0 + f * fh + 0.8, wh, ww
            glow = C["lit_left"] > 0 and rnd.random() < lit
            if glow:
                C["lit_left"] -= 1
            if hi_shutters:
                fw = 0.14   # plaster frame (a little proud of the wall, drawn first), then the glass
                m.face([P(tc - w_ / 2 - fw, zz - fw), P(tc + w_ / 2 + fw, zz - fw), P(tc + w_ / 2 + fw, zz + hh + fw), P(tc - w_ / 2 - fw, zz + hh + fw)], (0.62, 0.57, 0.47))
                m.face([P(tc - 0.25, zz - 1.3), P(tc + 0.25, zz - 1.3), P(tc + 0.35, zz - fw), P(tc - 0.35, zz - fw)], (0.2, 0.16, 0.12))   # damp stain under the sill
            m.face([P(tc - w_ / 2, zz), P(tc + w_ / 2, zz), P(tc + w_ / 2, zz + hh), P(tc - w_ / 2, zz + hh)], (0.02, 0.02, 0.025), 2 if glow else 1)
            if hi_shutters and not glow:
                sc_ = (0.05, 0.12, 0.06) if rnd.random() < 0.6 else (0.12, 0.06, 0.03)
                if rnd.random() < 0.4:   # closed persiane: slatted panel over the glass
                    m.face([P(tc - w_ / 2 - fw, zz - fw), P(tc + w_ / 2 + fw, zz - fw), P(tc + w_ / 2 + fw, zz + hh + fw), P(tc - w_ / 2 - fw, zz + hh + fw)], sc_)
                else:                    # open, folded against the wall on both sides
                    for sg_ in (-1, 1):
                        c0_, c1_ = (tc + sg_ * (ww / 2 + fw), tc + sg_ * (ww / 2 + fw + 0.5))
                        m.face([P(c0_, zz), P(c1_, zz), P(c1_, zz + hh), P(c0_, zz + hh)], sc_)


def house(m, t, w, d, fl, wc, rc, rnd, hi, lit, fh=3.1, a0=0.0, b0=0.0, door=True, extras=True, laundry=False):
    h = fl * fh
    block(m, t, w, d, -6.0, h, wc, a0=a0, b0=b0)
    rh = d * rnd.uniform(0.15, 0.27)               # varied pitches
    gable(m, t, w, d, h, rh, rc, wc, ov=rnd.uniform(0.5, 0.9), a0=a0, b0=b0)
    if hi and extras:
        iron = (0.04, 0.04, 0.04)
        for k in range(int(w / 0.55)):             # rafter ends under the front eave
            xa = a0 - w / 2 + 0.3 + k * 0.55
            block(m, t, 0.1, 0.35, h - 0.12, h + 0.05, (0.12, 0.07, 0.04), top=True, a0=xa, b0=b0 - d / 2 - 0.2)
        Q(m, t, [(a0 - w / 2, b0 - d / 2 - 0.03, 0.0), (a0 + w / 2, b0 - d / 2 - 0.03, 0.0), (a0 + w / 2, b0 - d / 2 - 0.03, 1.3), (a0 - w / 2, b0 - d / 2 - 0.03, 1.2)], tuple(np.array(wc) * 0.55))   # dirt at the base
        for k in range(int(w / 3.0)):               # streaks under the eave
            xs = a0 - w / 2 + 1.0 + k * 3.0 + rnd.uniform(-0.5, 0.5)
            Q(m, t, [(xs - 0.15, b0 - d / 2 - 0.03, h - 2.0 * rnd.random() - 0.5), (xs + 0.15, b0 - d / 2 - 0.03, h - 2.0 * rnd.random() - 0.5), (xs + 0.15, b0 - d / 2 - 0.03, h), (xs - 0.15, b0 - d / 2 - 0.03, h)], tuple(np.array(wc) * 0.6))
        gx = a0 + rnd.choice((-1, 1)) * (w / 2 + 0.06)   # drainpipe at a corner
        block(m, t, 0.12, 0.12, -0.5, h, iron, top=True, a0=gx, b0=b0 - d / 2 - 0.06)
        if rnd.random() < 0.5:                      # lower annex: irregular footprint
            sg = rnd.choice((-1, 1)); aw = rnd.uniform(3.5, 6.0)
            block(m, t, aw, d * 0.6, -6.0, fh * 1.3, wc, a0=a0 + sg * (w / 2 + aw / 2), b0=b0 - d * 0.1)
            gable(m, t, aw, d * 0.6, fh * 1.3, d * 0.1, rc, wc, ov=0.4, a0=a0 + sg * (w / 2 + aw / 2), b0=b0 - d * 0.1)
        for _ in range(rnd.randint(0, 2)):          # plaster fallen away: exposed brick or stone
            pa = a0 + rnd.uniform(-w / 2 + 1.5, w / 2 - 1.5); pz = rnd.uniform(0.3, max(0.5, h - 2.5))
            br_ = rnd.random() < 0.6
            Q(m, t, [(pa - 0.9, b0 - d / 2 - 0.05, pz), (pa + 0.9, b0 - d / 2 - 0.05, pz), (pa + 0.8, b0 - d / 2 - 0.05, pz + 1.3), (pa - 0.7, b0 - d / 2 - 0.05, pz + 1.2)], (0.4, 0.18, 0.1) if br_ else (0.34, 0.3, 0.24), 4 if br_ else 0)
    if hi:
        yf, ys = b0 - d / 2 - 0.08, 0.08
        wins(m, t, a0 - w / 2 + 0.8, a0 + w / 2 - 0.8, 0.0, fl, fh, lambda tc, z: (tc, yf, z), rnd, lit, door)
        for sg in (-1, 1):
            if d > 8:
                wins(m, t, b0 - d / 2 + 1.5, b0 + d / 2 - 1.5, 0.0, fl, fh, lambda tc, z, sg=sg: (a0 + sg * (w / 2 + ys), tc, z), rnd, lit * 0.5, hi_shutters=False)
    if hi and extras:
        iron = (0.03, 0.03, 0.03)
        if fl >= 2 and (laundry or rnd.random() < 0.3):   # balcony on the first floor: slab, railing, optionally washing on the line
            ba = a0 + rnd.uniform(-w / 4, w / 4); bb = b0 - d / 2 - 0.5
            block(m, t, 2.6, 1.0, fh - 0.05, fh + 0.12, (0.4, 0.36, 0.3), top=True, a0=ba, b0=bb)
            block(m, t, 2.6, 0.05, fh + 0.12, fh + 1.05, iron, top=True, a0=ba, b0=bb - 0.5)
            for sg in (-1, 1):
                block(m, t, 0.05, 1.0, fh + 0.12, fh + 1.05, iron, top=True, a0=ba + sg * 1.3, b0=bb)
            if laundry:
                for k in range(7):
                    c = [(0.9, 0.9, 0.88), (0.15, 0.25, 0.6), (0.7, 0.12, 0.1), (0.85, 0.8, 0.3)][k % 4]
                    x0_ = ba - 1.2 + k * 0.4
                    Q(m, t, [(x0_, bb - 0.6, fh + 0.2), (x0_ + 0.3, bb - 0.6, fh + 0.2), (x0_ + 0.3, bb - 0.6, fh + 1.0), (x0_, bb - 0.6, fh + 1.0)], c)
        if rnd.random() < 0.8:   # chimney with a cap, brick
            ca = a0 + rnd.uniform(-w / 3, w / 3)
            block(m, t, 0.7, 0.7, h + d * 0.1, h + d * 0.19 + 1.3, (0.3, 0.12, 0.07), top=True, a0=ca, b0=b0 + d * 0.12, mat=4)
            block(m, t, 1.0, 1.0, h + d * 0.19 + 1.3, h + d * 0.19 + 1.5, (0.25, 0.22, 0.2), top=True, a0=ca, b0=b0 + d * 0.12)
        if rnd.random() < 0.1:   # faded painted sign (ghost lettering) on the ground-floor front
            sa = a0 + rnd.uniform(-w / 4, w / 4); sc2 = tuple(np.clip(np.array(wc) * 1.35 + 0.05, 0, 1))
            Q(m, t, [(sa - 1.4, b0 - d / 2 - 0.04, 3.0), (sa + 1.4, b0 - d / 2 - 0.04, 3.0), (sa + 1.4, b0 - d / 2 - 0.04, 3.9), (sa - 1.4, b0 - d / 2 - 0.04, 3.9)], tuple(np.array(wc) * 0.7))
            for k in range(3):
                Q(m, t, [(sa - 1.1, b0 - d / 2 - 0.05, 3.15 + k * 0.22), (sa + 1.1 - 0.3 * k, b0 - d / 2 - 0.05, 3.15 + k * 0.22), (sa + 1.1 - 0.3 * k, b0 - d / 2 - 0.05, 3.28 + k * 0.22), (sa - 1.1, b0 - d / 2 - 0.05, 3.28 + k * 0.22)], sc2)
        if rnd.random() < 0.2:   # TV aerial
            aa = a0 + rnd.uniform(-w / 3, w / 3)
            block(m, t, 0.05, 0.05, h + d * 0.19 - 0.3, h + d * 0.19 + 2.6, iron, top=True, a0=aa, b0=b0)
            block(m, t, 1.2, 0.04, h + d * 0.19 + 2.3, h + d * 0.19 + 2.35, iron, top=True, a0=aa, b0=b0)


def arch(m, t, ac, z0, w, h, col=(0.02, 0.02, 0.025), yy=0.0):
    r = w / 2
    pts = [(ac - r, yy, z0), (ac + r, yy, z0)] + [(ac + r * math.cos(k * math.pi / 6), yy, z0 + h + r * math.sin(k * math.pi / 6)) for k in range(0, 7)]
    m.face([t(*p) for p in pts], col, 1)


def car(rnd):
    m = M(); t = T(0, 0, 0, 0); col = rnd.choice([(0.5, 0.5, 0.5), (0.45, 0.05, 0.04), (0.02, 0.03, 0.2), (0.6, 0.6, 0.58)])
    block(m, t, 1.8, 4.2, 0.3, 1.0, col, top=True); block(m, t, 1.6, 2.2, 1.0, 1.5, (0.04, 0.05, 0.06), top=True, b0=-0.2)
    for ax in (-0.9, 0.9):
        for by in (-1.4, 1.4):
            block(m, t, 0.2, 0.6, 0.0, 0.6, (0.02, 0.02, 0.02), top=True, a0=ax, b0=by)
    return m


def tractor(rnd):
    m = M(); t = T(0, 0, 0, 0)
    block(m, t, 1.2, 2.6, 0.7, 1.6, (0.4, 0.04, 0.03), top=True, b0=0.8); block(m, t, 0.5, 0.5, 1.6, 2.1, (0.05, 0.05, 0.05), top=True, b0=-0.6)   # open tractor: just the seat
    for ax, r_ in ((-1.0, 1.0), (1.0, 1.0)):
        block(m, t, 0.5, 1.9, 0.0, 1.9, (0.02, 0.02, 0.02), top=True, a0=ax, b0=-0.6)
    for ax in (-0.7, 0.7):
        block(m, t, 0.3, 0.9, 0.0, 0.9, (0.02, 0.02, 0.02), top=True, a0=ax, b0=1.6)
    return m


def cypress(rnd, hgt=13.0):
    m = M(); col = (0.008, 0.016, 0.008)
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
    """The village knoll added on top of the real ground (zero a few hundred metres away)."""
    u, v = np.asarray(u, float), np.asarray(v, float)
    return sum(h0 * np.exp(-((u - (u0 + 35 * np.sin(v / 220 + 0.5))) / 85.0) ** 2) * np.exp(-((v - v0) / 300.0) ** 2) for u0, v0, h0 in VILL)


def ground(u, v):
    return float(C["hills"].terrain_height(C["x0"] - u, v, micro=False)) + float(bumps(u, v))   # micro=False: the same ground at preview and final quality (final triples the near micro relief)


def visible(u, v, z):
    """Roof-height point (z + 12) seen from both the default camera and the window close-up camera (line of sight over the ground)."""
    for c in (tuple(C["B"].CAM_POSE_DEFAULT[:3]) if "B" in C else (1.62, -0.5, 1.4), (-1.45, -0.33, 1.3)):
        p0, p1 = np.array(c), np.array([C["x0"] - u, v, z + 12.0])
        f = np.linspace(0.02, 0.97, 80)[:, None]
        P = p0 + (p1 - p0) * f
        if (C["hills"].terrain_height(P[:, 0], P[:, 1], micro=False) > P[:, 2] + 0.5).any():
            return False
    return True


def village_hill(room):
    B = C["B"]
    step = 4.0 if FINAL else 8.0
    us = np.arange(UC0 - 330, UC0 + 260, step); vs = np.arange(VC - 800, VC + 800, step)
    U, V = np.meshgrid(us, vs, indexing="ij")
    X = C["x0"] - U
    bp = bumps(U, V)
    Z = C["hills"].terrain_height(X, V) + bp + 0.3 - 1.5 * (1 - np.clip(bp / 2.0, 0, 1))   # sinks under the real ground where the knoll fades out
    pal = np.array([(0.085, 0.105, 0.032), (0.15, 0.115, 0.04), (0.04, 0.075, 0.012), (0.026, 0.045, 0.017), (0.125, 0.09, 0.05), (0.085, 0.105, 0.032), (0.05, 0.09, 0.014)])   # = the hills module's vine / hay / green / wood / tilled / maize albedos
    cid = (np.floor(U / 40 + 0.4 * np.sin(V / 90)).astype(int) * 7919 + np.floor(V / 32).astype(int) * 104729) % len(pal)
    col = pal[cid] * (1 + 0.12 * np.random.default_rng(5).standard_normal(U.shape)[..., None])
    col = np.concatenate([col, 1.0 - np.isin(cid, (0, 5))[..., None]], -1)   # alpha = 1 - vineyard mask (stripes in the shader)
    verts = np.stack([X, V, Z], -1).reshape(-1, 3)
    W = len(vs)
    idx = np.arange(len(us) * W).reshape(len(us), W)
    quad = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    me = B.mesh_from("Settle_Ridge", verts.tolist(), quad.tolist(), smooth=True)
    me.color_attributes.new("Col", "FLOAT_COLOR", "POINT").data.foreach_set("color", col.reshape(-1, 4).ravel())
    me.materials.append(C["mound"])
    B.new_obj("Settle_Ridge", me, room)


def route(p0, p1, ds=14.0, maxgrade=0.07):
    """Contour-hugging road from p0 to p1 (u, v): each step picks the heading closest to the goal whose grade stays below maxgrade."""
    p = np.array(p0, float); goal = np.array(p1, float); out = [p.copy()]
    for _ in range(1500):
        dv = goal - p
        if np.hypot(*dv) < 2 * ds:
            break
        a0 = math.atan2(dv[1], dv[0]); z0 = ground(*p)
        best = None
        for da in np.radians(np.arange(-80, 81, 8.0)):
            q = p + ds * np.array([math.cos(a0 + da), math.sin(a0 + da)])
            c = abs(da) + 40 * max(0.0, abs(ground(*q) - z0) / ds - maxgrade)
            if len(out) > 2 and np.hypot(*(q - out[-2])) < 0.9 * ds:   # no turning back on itself
                c += 5
            if best is None or c < best[0]:
                best = (c, q)
        p = best[1]; out.append(p.copy())
    assert np.hypot(*(goal - p)) < 2 * ds, (p0, p1)
    out.append(goal)
    return np.array(out)


def ribbon(room, name, pts, width, col, amp=0.0, seed=0, step=10.0, walls=True, edge=None):
    """Road strip draped over the real ground (+15 cm); where the cross slope exceeds ~14 % a stone retaining wall holds the uphill bank."""
    B = C["B"]
    pts = np.array(pts, float)
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    s = np.r_[np.arange(0, L[-1], step), L[-1]]
    u, v = np.interp(s, L, pts[:, 0]), np.interp(s, L, pts[:, 1])
    tan = np.gradient(np.stack([u, v], 1), axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    nrm = np.stack([-tan[:, 1], tan[:, 0]], 1)
    if amp:
        r = np.random.default_rng(seed); p1, p2 = r.uniform(0, 6.3, 2)
        off = amp * (np.sin(s / 140 + p1) + 0.5 * np.sin(s / 53 + p2)) * np.abs(np.sin(np.pi * s / s[-1])) ** 0.5
        u, v = u + off * nrm[:, 0], v + off * nrm[:, 1]
    w = (np.maximum(width, 0.0026 * u) * (1 + 0.22 * np.sin(s / 41 + seed) + 0.1 * np.sin(s / 13 + 2 * seed)))[:, None]   # width varies along the road
    c = np.stack([u, v], 1)
    Lp, Rp = c - nrm * w / 2, c + nrm * w / 2
    Z = lambda P: C["hills"].terrain_height(C["x0"] - P[:, 0], P[:, 1]) + bumps(P[:, 0], P[:, 1])
    zl, zr = Z(Lp) + 0.15 + 0.0003 * u, Z(Rp) + 0.15 + 0.0003 * u
    V = [[(C["x0"] - a, b, z) for (a, b), z in zip(P, zz)] for P, zz in ((Lp, zl), (Rp, zr))]
    n = len(s)
    me = B.mesh_from(name, V[0] + V[1], [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)])
    me.materials.append(col)
    B.new_obj(name, me, room)
    if edge is not None:   # lighter verge strips (worn gravel shoulders) just outside the asphalt, slightly lower
        for sg in (-1, 1):
            a_, b_ = (Lp - nrm * 0.0, Lp - nrm * 0.7) if sg < 0 else (Rp, Rp + nrm * 0.7)
            Ve = [[(C["x0"] - a, b, float(z) - 0.03) for (a, b), z in zip(P, Z(P) + 0.15 + 0.0003 * u)] for P in (a_, b_)]
            me2 = B.mesh_from(name + "E", Ve[0] + Ve[1], [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)])
            me2.materials.append(edge)
            B.new_obj(name + "E", me2, room)
    if walls:
        cross = (Z(c + nrm * (w / 2 + 3)) - Z(c - nrm * (w / 2 + 3))) / (w[:, 0] + 6)
        for i in range(n - 1):
            if abs(cross[i]) > 0.14 and u[i] < 1200:
                up = Rp if cross[i] > 0 else Lp; zz = zr if cross[i] > 0 else zl
                hgt = float(np.clip(abs(cross[i]) * 6, 0.8, 2.6))
                a, b = up[i], up[i + 1]
                C["walls"].face([(a[1], a[0], zz[i] - 0.4), (b[1], b[0], zz[i + 1] - 0.4), (b[1], b[0], zz[i + 1] + hgt), (a[1], a[0], zz[i] + hgt)], (0.42, 0.34, 0.25))
                C["walls"].face([(a[1], a[0], zz[i] + hgt), (b[1], b[0], zz[i + 1] + hgt), (b[1] + 0.0, b[0] + 0.3 * np.sign(cross[i]), zz[i + 1] + hgt), (a[1], a[0] + 0.3 * np.sign(cross[i]), zz[i] + hgt)], (0.5, 0.42, 0.32))
    for i_ in range(2, len(c) - 2, 3):   # roadside trees, hedge-like: irregularly spaced, either side
        if np.random.default_rng(i_ + int(seed * 7)).random() < 0.55 and u[i_] > 250:
            sg_ = 1 if (i_ // 3) % 2 else -1
            C["tree_pts"].append((c[i_, 0] + sg_ * nrm[i_, 0] * 5.0, c[i_, 1] + sg_ * nrm[i_, 1] * 5.0, 0 if i_ % 5 else 1))
    return c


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
    """Brick campanile: shaft in bands, clock, open belfry (corner and middle piers: sky shows through), dentil cornice, pyramid with cusp."""
    br = (0.3, 0.16, 0.11); w = 7.4; st = (0.5, 0.4, 0.27)
    block(m, t, w, w, -8.0, hgt, br, mat=4)
    for zb_ in (hgt * 0.33, hgt * 0.66):   # stone string courses
        block(m, t, w + 0.4, w + 0.4, zb_, zb_ + 0.5, st, top=True)
    zb = hgt
    block(m, t, w + 0.5, w + 0.5, zb, zb + 0.6, st, top=True)          # belfry floor
    bw = w - 0.6
    for ax in (-bw / 2 + 0.7, 0.0, bw / 2 - 0.7):                       # 3x3 piers -> two open bays per face
        for ay in (-bw / 2 + 0.7, 0.0, bw / 2 - 0.7):
            if abs(ax) + abs(ay) < 0.1:
                block(m, t, 1.0, 1.0, zb + 0.6, zb + 8.0, (0.2, 0.2, 0.2), top=True)   # the bell's dark mass in the middle
            else:
                block(m, t, 1.3, 1.3, zb + 0.6, zb + 8.0, br, mat=4)
    for sgn in (-1, 1):                                                   # arch heads over the bays
        for ac in (-bw / 4 - 0.1, bw / 4 + 0.1):
            for (ya, xa) in ((sgn * (bw / 2 + 0.01), None), (None, sgn * (bw / 2 + 0.01))):
                pts = [(ac - 1.2, 0, 0), (ac + 1.2, 0, 0)] + [(ac + 1.2 * math.cos(k * math.pi / 6), 0, 1.2 * math.sin(k * math.pi / 6)) for k in range(7)]
                if ya is not None:
                    m.face([t(p[0], ya, zb + 5.3 + p[2]) for p in pts], br, 4)
                else:
                    m.face([t(xa, p[0], zb + 5.3 + p[2]) for p in pts], br, 4)
    block(m, t, w + 1.0, w + 1.0, zb + 8.0, zb + 9.0, st, top=True)
    for k in range(int((w + 1.0) / 0.9)):                                  # dentils under the cornice
        for sgn in (-1, 1):
            xa = -(w + 1.0) / 2 + 0.45 + k * 0.9
            block(m, t, 0.4, 0.5, zb + 7.6, zb + 8.0, st, top=True, a0=xa, b0=sgn * (w / 2 + 0.3))
            block(m, t, 0.5, 0.4, zb + 7.6, zb + 8.0, st, top=True, a0=sgn * (w / 2 + 0.3), b0=xa)
    pyramid(m, t, w, w, zb + 9.0, 9.0, (0.24, 0.11, 0.075), ov=0.3)
    block(m, t, 0.5, 0.5, zb + 17.5, zb + 19.0, st, top=True)                # cusp: ball and cross
    block(m, t, 0.12, 0.12, zb + 19.0, zb + 21.0, (0.05, 0.05, 0.05), top=True)
    block(m, t, 1.0, 0.1, zb + 20.0, zb + 20.12, (0.05, 0.05, 0.05), top=True)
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
    """Castle: a lower brick-and-stone mass with machicolation corbels and merlons, curtain wall with a gate, a taller keep and two round towers."""
    st = (0.42, 0.35, 0.25); bk = (0.38, 0.2, 0.12); w, d, h = 34.0, 24.0, 14.0
    block(m, t, w, d, -10.0, h, bk, mat=4)
    block(m, t, w + 0.3, d + 0.3, 5.0, 5.6, st, top=True)                                   # stone string course
    for dy in (-d / 2, d / 2):   # corbel row (machicolation) and merlons on the long sides
        for k in range(int(w / 1.3)):
            block(m, t, 0.6, 0.7, h - 1.3, h, st, top=True, a0=-w / 2 + 0.7 + k * 1.3, b0=dy + (-0.35 if dy < 0 else 0.35))
        for k in range(int(w / 3.4)):
            block(m, t, 1.8, 1.0, h, h + 1.6, st, top=True, a0=-w / 2 + 1.7 + k * 3.4, b0=dy)
    for dx in (-w / 2, w / 2):
        for k in range(int(d / 3.4)):
            block(m, t, 1.0, 1.8, h, h + 1.6, st, top=True, a0=dx, b0=-d / 2 + 1.7 + k * 3.4)
    for sx in (-1, 1):   # round corner towers: stone shafts, corbels, conical coppi caps
        cx, cy, r, ht = sx * (w / 2 - 0.5), -d / 2 + 0.5, 4.6, 22.0
        N = 14
        for k in range(N):
            a0_, a1_ = 2 * math.pi * k / N, 2 * math.pi * (k + 1) / N
            P = lambda a, rr, z: t(cx + rr * math.cos(a), cy + rr * math.sin(a), z)
            m.face([P(a0_, r, -10), P(a1_, r, -10), P(a1_, r, ht), P(a0_, r, ht)], st, 0)
            m.face([P(a0_, r + 0.7, ht - 1.2), P(a1_, r + 0.7, ht - 1.2), P(a1_, r + 0.7, ht + 0.3), P(a0_, r + 0.7, ht + 0.3)], st)
            m.face([P(a0_, r + 0.8, ht + 0.3), P(a1_, r + 0.8, ht + 0.3), (cx, cy, 0) and t(cx, cy, ht + 8.0)], (0.26, 0.11, 0.07), 3)
    kx, ky = -w / 4, d / 4                                                                 # the keep: taller, square, brick, with its own battlement
    block(m, t, 10.0, 10.0, h - 1.0, h + 11.0, bk, mat=4, a0=kx, b0=ky)
    for k in range(5):
        for sgn in (-1, 1):
            block(m, t, 1.4, 1.0, h + 11.0, h + 12.6, st, top=True, a0=kx - 4.0 + k * 2.0, b0=ky + sgn * 5.0)
            block(m, t, 1.0, 1.4, h + 11.0, h + 12.6, st, top=True, a0=kx + sgn * 5.0, b0=ky - 4.0 + k * 2.0)
    gable(m, t, 9.0, 9.0, h + 11.0, 2.5, (0.26, 0.11, 0.07), st, ov=0.2, a0=kx, b0=ky)
    block(m, t, 16.0, 1.2, -10.0, 8.0, st, top=True, a0=w / 2 + 8.0, b0=-d / 2 + 2.0)       # curtain wall to the right with a gate arch and merlons
    for k in range(5):
        block(m, t, 1.6, 1.0, 8.0, 9.4, st, top=True, a0=w / 2 + 1.5 + k * 3.2, b0=-d / 2 + 2.0)
    arch(m, t, w / 2 + 8.0, 0.0, 3.6, 3.0, yy=-d / 2 + 1.35)
    for k in range(2):   # arched windows in rows on the front
        for ac in (-12, -7, -2, 3, 8, 12):
            arch(m, t, ac, 3.0 + k * 4.5, 1.2, 1.7, yy=-d / 2 - 0.1)


def village(room, rnd):
    """Hilltop village: church + campanile on the crest, castle at the right end, houses stepping down the slope in 7 rows."""
    B = C["B"]
    m = M(); lit = C["lit"]
    pal = [(0.40, 0.28, 0.12), (0.52, 0.45, 0.32), (0.55, 0.53, 0.47), (0.33, 0.29, 0.23), (0.45, 0.32, 0.22), (0.34, 0.17, 0.11), (0.5, 0.4, 0.2), (0.52, 0.45, 0.32), (0.55, 0.53, 0.47), (0.5, 0.36, 0.31), (0.56, 0.5, 0.38), (0.5, 0.36, 0.31)]   # ochre, beige, grey-white, raw stone, faded rust, brick, yellow wash
    CH, TW, CA = -34.0, -12.0, 175.0
    # (row offset t from the crest line, half length of the row, minimum storeys, maximum storeys): lowest rows are shorter and lower
    rows = [(30.0, 200, 3, 4), (14.0, 220, 3, 4), (-4.0, 235, 3, 4), (-20.0, 215, 3, 4), (-36.0, 180, 2, 4), (-52.0, 140, 2, 3), (-68.0, 90, 2, 3)]
    laundry_done = False
    for (tr, half, f0, f1) in rows:
        s_ = -half
        while s_ < half:
            w = rnd.uniform(7.5, 12.5); d = rnd.uniform(8.0, 11.0)
            sc = s_ + w / 2
            res = tr > -30 and (abs(sc - CH) < 17 + w / 2 + (0 if tr < 10 else 5) or abs(sc - TW) < 9 + w / 2 or abs(sc - CA) < 22 + w / 2)
            if res and (tr == -4.0 or abs(tr + 4) < 20):
                s_ += 3.0; continue
            if rnd.random() < 0.1 + 0.45 * (abs(sc) / half) ** 3:   # gap: a small garden with hazelnut / walnut trees (rarely a cypress)
                C["tree_pts"].append((UC(VC + sc) + tr, VC + sc, rnd.choice((0, 1, 1))))
                if rnd.random() < 0.2:
                    C["cyp_pts"].append((UC(VC + sc) + tr + 3, VC + sc))
                s_ += w; continue
            v = VC + sc; uc = float(UC(v)) + tr + rnd.uniform(-1.5, 1.5)
            th = math.atan(float(UC(v + 1) - UC(v - 1)) / 2.0)
            hh = min(ground(uc + dy, v + dx) for dx in (-w / 2, w / 2) for dy in (-d / 2, d / 2))
            fl = rnd.randint(max(1, f0 - 1), f1 + 1)
            if abs(sc) > 150: fl = min(fl, 3)
            wc = jit(pal[rnd.randrange(len(pal))], rnd, 0.14)
            t = T(v, uc, hh, th + (math.pi / 2 if rnd.random() < 0.1 else 0.0) + rnd.uniform(-0.07, 0.07))
            lau = (not laundry_done) and tr == -20.0 and abs(sc - 40) < 25 and fl >= 2
            laundry_done = laundry_done or lau
            house(m, t, w, d, fl, wc, jit(rnd.choice([(0.24, 0.125, 0.085), (0.28, 0.15, 0.10), (0.21, 0.12, 0.09), (0.32, 0.17, 0.115), (0.2, 0.17, 0.15), (0.17, 0.16, 0.14)]), rnd, 0.2), rnd, True, lit, laundry=lau)
            s_ += w + rnd.uniform(0.0, 1.2)
    def at(sc, tr=-4.0):
        v = VC + sc; uc = float(UC(v)) + tr
        return T(v, uc, ground(uc, v) - 0.5, math.atan(float(UC(v + 1) - UC(v - 1)) / 2.0))
    church(m, at(CH), rnd)
    tower(m, at(TW, -2.0), 38.0, rnd)
    castle(m, at(CA, 0.0), rnd)
    # walled terrace below the crest row and a cypress row up the cemetery lane
    for k in range(5):
        C["cyp_pts"].append((UC(VC + CH + 30) - 30, VC + CH + 22 + k * 8.0))
    B.new_obj("Settle_Village", m.mesh("Settle_Village", C["x0"]), room)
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
    g2 = nt.nodes.new("ShaderNodeMath"); g2.operation = "MULTIPLY_ADD"; g2.inputs[1].default_value = -0.45; g2.inputs[2].default_value = 1.0; nt.links.new(g.outputs[0], g2.inputs[0])
    rr = nt.nodes.new("ShaderNodeMath"); rr.operation = "MULTIPLY"; nt.links.new(g2.outputs[0], rr.inputs[1])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"; mx.inputs[0].default_value = 1.0
    nt.links.new(oi.outputs["Random"], mr.inputs[0]); nt.links.new(mr.outputs[0], rr.inputs[0])
    sep = nt.nodes.new("ShaderNodeCombineColor")
    for k in ("Red", "Green", "Blue"):
        nt.links.new(rr.outputs[0], sep.inputs[k])
    nt.links.new(at.outputs["Color"], mx.inputs[6]); nt.links.new(sep.outputs[0], mx.inputs[7])
    nt.links.new(mx.outputs[2], b.inputs["Base Color"])
    def tex(mt, tid, scale, gain=2.0, nrm=0.6, sat=0.7, haze=0.0 if "aerial" in __import__("sys").modules["__main__"].A["ext"] else 0.12):  # aerial owns haze when loaded
        """Multiply the vertex colour by a Poly Haven photo texture (object-space box projection); roughness + normal map from it."""
        import fetch
        mp = fetch.fetch_texture(tid, "draft")   # 1k: the village is under 1000 px wide even in the 2880 render; 4k x3 plus the hills pushed the final render past the 16 GB limit
        n_ = mt.node_tree; N_ = n_.nodes.new; b_ = n_.nodes["Principled BSDF"]
        tc = N_("ShaderNodeTexCoord"); mpn = N_("ShaderNodeMapping"); mpn.inputs["Scale"].default_value = (scale,) * 3
        n_.links.new(tc.outputs["Object"], mpn.inputs[0])
        def img(path, nc):
            i = N_("ShaderNodeTexImage"); i.image = bpy.data.images.load(path); i.projection = "BOX"; i.projection_blend = 0.2
            i.image.colorspace_settings.name = "Non-Color" if nc else "sRGB"
            n_.links.new(mpn.outputs[0], i.inputs[0]); return i
        d = img(mp["Diffuse"], False)
        cam = N_("ShaderNodeCameraData"); fade = N_("ShaderNodeMapRange")   # footprint: once a texel is under a pixel (~ 250..900 m) average to the mean
        fade.inputs["From Min"].default_value, fade.inputs["From Max"].default_value = 250.0, 900.0
        fade.inputs["To Min"].default_value, fade.inputs["To Max"].default_value = 1.0, 0.0
        n_.links.new(cam.outputs["View Distance"], fade.inputs["Value"])
        dm = N_("ShaderNodeMix"); dm.data_type = "RGBA"; dm.inputs[6].default_value = (0.5, 0.5, 0.5, 1.0)
        n_.links.new(fade.outputs["Result"], dm.inputs[0]); n_.links.new(d.outputs["Color"], dm.inputs[7]); d = dm
        old = b_.inputs["Base Color"].links[0].from_socket
        mx = N_("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"; mx.inputs[0].default_value = 1.0
        n_.links.new(old, mx.inputs[6]); n_.links.new(d.outputs[2], mx.inputs[7])
        gm = N_("ShaderNodeVectorMath"); gm.operation = "SCALE"; gm.inputs["Scale"].default_value = gain
        hs = N_("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = sat   # aerial perspective: -40 % chroma
        n_.links.new(mx.outputs[2], gm.inputs[0]); n_.links.new(gm.outputs[0], hs.inputs["Color"])
        hz = N_("ShaderNodeMix"); hz.data_type = "RGBA"; hz.inputs[0].default_value = haze; hz.inputs[7].default_value = (0.42, 0.40, 0.42, 1.0)   # extra aerial haze: lift towards a pale sky tone
        n_.links.new(hs.outputs[0], hz.inputs[6]); n_.links.new(hz.outputs[2], b_.inputs["Base Color"])
        r = img(mp["Rough"], True); n_.links.new(r.outputs["Color"], b_.inputs["Roughness"])
        nm = N_("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 1.0; nm_fade = N_("ShaderNodeMath"); nm_fade.operation = "MULTIPLY"; n_.links.new(fade.outputs["Result"], nm_fade.inputs[0]); nm_fade.inputs[1].default_value = 1.0; n_.links.new(nm_fade.outputs[0], nm.inputs["Strength"])
        n_.links.new(img(mp["nor_gl"], True).outputs["Color"], nm.inputs["Color"]); n_.links.new(nm.outputs[0], b_.inputs["Normal"])
        return mt
    mound = main.copy(); mound.name = "Settle_Mound"
    roof, brick = main.copy(), main.copy(); roof.name, brick.name = "Settle_Roof", "Settle_Brick"
    tex(main, "plastered_wall_02", 0.35); tex(roof, "roof_tiles", 0.8, 2.2, sat=0.95, haze=0.0); tex(brick, "red_brick", 0.5, 2.0)
    dark = B.plain("Settle_Win", (0.02, 0.02, 0.025), 0.2)
    litm = B.plain("Settle_Lit", (1.0, 0.62, 0.3), 0.5, emit=5.0)
    litm.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = lit_emission(C["el"])
    verge = B.plain("Settle_Verge", (0.17, 0.15, 0.115), 1.0); C["edge"] = verge
    ro = B.plain("Settle_Gravel", (0.13, 0.105, 0.075), 1.0)
    asp = B.plain("Settle_Asphalt", (0.06, 0.057, 0.052), 1.0)
    B.hazify(mound, 14000.0)
    C["mound"] = mound
    for mt in (main, mound, dark, litm, ro, asp, roof, brick, verge):   # no Fresnel sheen at grazing view angles (the built-in terrain does the same)
        mt.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.0
    for mt, L in ((main, 6500.0), (roof, 6500.0), (brick, 6500.0), (dark, 6500.0), (litm, 6000.0), (ro, 8000.0), (asp, 8000.0), (verge, 8000.0)):
        B.hazify(mt, L)
    return [main, dark, litm, roof, brick, mound], ro, asp


def apply(B, room, el, az):
    import hills
    assert hasattr(hills, "terrain_height"), "run --ext hills before settlements"
    rnd = __import__("random").Random(7)
    C.update(B=B, hills=hills, x0=-B.RX / 2 - B.WALL_T, lit=0.02, el=el, lit_left=3, walls=M(), cyp_pts=[], tree_pts=[])
    B.EXTERIOR_OBJS = tuple(B.EXTERIOR_OBJS) + ("Settle",)   # keep the --quality final grunge pass off these
    mats, gravel, asphalt = mats_(B)
    C["mats"] = mats
    global UC0, VC
    for (uc0, vc, _h) in VILL:
        UC0, VC = uc0, vc
        village_hill(room)
        village(room, rnd)
    # cascine: best crest (ground above its 80 m ring) in each bearing window that both cameras see
    cs = []
    for k, (tb, r0) in enumerate([(-21.0, 1050.0), (-5.0, 700.0), (6.0, 1050.0), (13.0, 650.0), (-27.0, 650.0)]):
        best = None
        for R in np.arange(r0, r0 + 801.0, 50.0):   # widened (was +200 m): the lower near ground hides some of the old sites
            for th in np.arange(tb - 8.0, tb + 8.1, 1.0):
                u, v = R * math.cos(math.radians(th)), R * math.sin(math.radians(th))
                z = ground(u, v)
                ring = np.mean([ground(u + 80 * math.cos(a), v + 80 * math.sin(a)) for a in np.arange(0, 6.3, 0.785)])
                if z - ring > -2.0 and all(math.hypot(u - u0_, v - v0_) > 320.0 for u0_, v0_, _h in VILL) and visible(u, v, z) and (best is None or z - ring > best[0]):
                    best = (z - ring, u, v)
        if best:
            cs.append((best[1], best[2], k))
    assert len(cs) >= 3, cs
    sites = [(round(float(u)), round(float(v)), k) for u, v, k in cs]
    sd = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache"); os.makedirs(sd, exist_ok=True)
    import json
    json.dump(sites, open(os.path.join(sd, f"settlements_sites_{QUALITY}.json"), "w"))
    other = os.path.join(sd, f"settlements_sites_{'preview' if FINAL else 'final'}.json")
    if os.path.exists(other):   # placement must not depend on quality
        assert [tuple(x) for x in json.load(open(other))] == sites, ("cascine differ between preview and final", sites, json.load(open(other)))
    assert min(math.hypot(u, v) for u, v, _ in cs) >= 600.0, cs
    print('settlements: cascine', [(round(u), round(v)) for u, v, _ in cs], flush=True)
    # roads: contour-following strade bianche from the foreground crossroads (with pilone) up to the village and out to the farms
    X = (430.0, -140.0)
    foot = (UC0 - 80, VC + 30)
    ra = ribbon(room, "Settle_RoadA", np.vstack([route((300, -330), X), route(X, foot)]), 4.5, asphalt, amp=8, seed=1, edge=C["edge"])
    for (u, v, k) in cs:
        ribbon(room, f"Settle_Road{k}", route(X if k % 2 else foot, (u - 25, v)), 3.0, gravel, amp=6, seed=20 + k)
    ribbon(room, "Settle_RoadRidge", [(UC0 + 12, VC - 600), (UC0 + 14, VC - 300), (UC0 + 10, VC), (UC0 + 12, VC + 300), (UC0 + 12, VC + 560)], 4.5, asphalt, amp=3, seed=3, walls=False, edge=C["edge"])
    ribbon(room, "Settle_RoadLane", [foot, (UC0 - 30, VC - 40), (UC0 + 12, VC - 10)], 3.5, asphalt, amp=3, seed=7, walls=False)
    # pilone votivo at the crossroads (instanced mesh)
    pu, pv = X[0] - 6.0, X[1] - 5.0
    B.new_obj("Settle_Pilone", pilone(rnd).mesh("Settle_PiloneProto"), room, (C["x0"] - pu, pv, ground(pu, pv)))
    cyp = cypress(rnd).mesh("Settle_CypressProto")
    for (u, v, k) in cs:
        hi = math.hypot(u, v) < LOD_HI
        me = cascina(k, hi, rnd).mesh(f"Settle_CascinaProto{k}")
        SETTLEMENTS.append((f"cascina{k}", float(u), float(v), 45.0))
        z = ground(u, v)
        gu, gv = (ground(u + 8, v) - ground(u - 8, v)) / 16, (ground(u, v + 8) - ground(u, v - 8)) / 16
        rz = math.atan2(gu, -gv)   # long axis along the contour
        rz = rz - math.pi * np.sign(rz) if abs(rz) > math.pi / 2 else rz
        rz = float(np.clip(rz, -0.9, 0.9))
        print(f"cascina{k} u={u:.0f} v={v:.0f} bearing={math.degrees(math.atan2(v, u)):.1f} elev={math.degrees(math.atan2(z - 1.4, math.hypot(u, v))):.2f}")
        B.new_obj(f"Settle_Cascina{k}", me, room, (C["x0"] - u, v, z), (0, 0, rz)).scale = (rnd.uniform(0.7, 1.4), rnd.uniform(0.7, 1.4), 1.0)
        C["cyp_pts"].append((u - 22.0, v + 4.5 + 14.0 * math.sin(rz)) if k % 2 == 0 else (u - 22.0, v - 4.5))   # one cypress at most farms; the Langhe have few
        for q_ in range(3):
            C["tree_pts"].append((u + rnd.uniform(-40, 40), v + rnd.uniform(-40, 40), 1))
    # road-side cypress rows on the last stretch to the village
    for i_, (u, v) in enumerate(ra[(ra[:, 0] > 700)][::3]):   # poplars and broadleaf clumps along the road
        C["tree_pts"].append((u + 5.0, v + 5.0, 2 if i_ % 3 == 0 else 1))
        if i_ % 4 == 0:
            C["tree_pts"].append((u - 6.0, v - 5.0, 1))
    for (u, v) in C["cyp_pts"]:
        B.new_obj("Settle_Cypress", cyp, room, (C["x0"] - u, v, ground(u, v)), (0, 0, 0)).scale = (1.0, 1.0, rnd.uniform(0.85, 1.15))
    protos = {"broad": B._proto("tree_small_02", ["tree_small_02_LOD1", "tree_small_02_trunk"], "draft"),
              }   # no jacaranda (cannot grow in the Langhe): every settlement tree uses the generic Poly Haven broadleaf
    for n_, (u, v, k) in enumerate(C["tree_pts"]):
        objs, zmin, hh, wd = protos["broad"]
        hgt = {0: rnd.uniform(3.5, 5.0), 1: rnd.uniform(8, 13), 2: rnd.uniform(16, 22)}[k]   # hazelnut / walnut / poplar
        sc_ = hgt / hh
        e = B.new_obj(f"Settle_Tree{n_}", None, room, (C["x0"] - u, v, ground(u, v) - zmin * sc_), (0, 0, rnd.uniform(0, 6.28)))
        sx = sc_ * (0.45 if k == 2 else rnd.uniform(0.85, 1.2))   # poplars are narrow
        e.scale = (sx, sx, sc_)
        for o in objs:
            c_ = o.copy(); c_.hide_render = False; c_.hide_viewport = False
            bpy.context.scene.collection.objects.link(c_); c_.parent = e
    cm = [car(rnd).mesh(f"Settle_CarProto{k}") for k in range(3)]
    for (u, v, k) in cs:                                            # a car or two parked at each farm
        for q_ in range(rnd.randint(1, 2)):
            cu, cv = u - 16.0 - 4.0 * q_, v + 10.0 + 3.0 * q_
            B.new_obj("Settle_Car", cm[(k + q_) % 3], room, (C["x0"] - cu, cv, ground(cu, cv)), (0, 0, rnd.uniform(-0.5, 0.5)))
    tr_mesh = tractor(rnd).mesh("Settle_TractorProto")
    for R in np.arange(520.0, 900.0, 20.0):                         # a tractor in the first visible field
        tu, tv = R * math.cos(0.03), R * math.sin(0.03)
        if visible(tu, tv, ground(tu, tv)):
            B.new_obj("Settle_Tractor", tr_mesh, room, (C["x0"] - tu, tv, ground(tu, tv)), (0, 0, 0.4)); break
    cb = ciabot(rnd).mesh("Settle_CiabotProto"); nc = 0
    while nc < (40 if FINAL else 14):
        R = rnd.uniform(300, 1400); thd = rnd.uniform(-25, 28); u, v = R * math.cos(math.radians(thd)), R * math.sin(math.radians(thd))
        if visible(u, v, ground(u, v)):
            B.new_obj("Settle_Ciabot", cb, room, (C["x0"] - u, v, ground(u, v)), (0, 0, rnd.uniform(-0.8, 0.8))).scale = (1, 1, 1) if R < 900 else (1.8, 1.8, 1.8)
            nc += 1
    route_ = [(r[0], r[1] + 12.0) for r in ra[(ra[:, 0] > 480) & (ra[:, 0] < 1250)][::8]]
    poles(room, route_[:7], rnd)
    B.new_obj("Settle_Walls", C["walls"].mesh("Settle_Walls", C["x0"]), room)
    print(f"settlements: {len(cs)} cascine, {len(route_[:7])} poles, {len(C['cyp_pts'])} cypresses, {len(C['walls'].f)} wall faces")
