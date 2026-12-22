"""The mown lawn (CGF, see veg_common): ground mesh with slight unevenness and the 2 bare dirt patches of the photo, real blade geometry
near the camera (Geometry-Nodes instanced clumps of ribbon blades: no hair / particle systems), a textured turf shader farther away,
dandelions and clover.

  VegLawnGround  variable-resolution grid (4 cm near the camera, 25 cm far), x -22..24, y -4..34 m, z = veg_common.ground_z with the dark
                 patch sunk ~3 cm. Point attributes: dirt (dark bare soil, photo row ~742 column ~587), dirt2 (dry thin patch, column ~730),
                 bank (0 lawn .. 1 reed-bed litter / mud beyond the front line). Material: turf with mowing stripes, clover-ish darker
                 blotches, dry spots; soil; bank litter.
  VegLawnBlades  LOD0 clumps (28 blades, 4-9 cm) at ~700 / m2 inside the view frustum to 9 m and within 2.5 m of the camera;
                 LOD1 bigger clumps at ~140 / m2 from 9 m to the reed front.  Blades: 4-segment V ribbons, attribute bu (0 base .. 1 tip).
  VegDandelions  rosettes + flower heads (photo: in bloom; july: few flowers, some seed clocks).   VegClover  trifoliate patches.
"""
import math
import numpy as np
import veg_common as C

# photo pixel (column, row) -> CGF ground points; semi-axes (m) from the pixel widths (SPEC 3 / review round 0)
SOIL = [(588, 746, (0.25, 0.17), 0.045),       # bare soil in sun (544-636, 722-760), a shallow hollow
        (211, 842, (0.23, 0.15), 0.02),        # in the cabin shadow (160-262, 824-853)
        (1262, 575, (0.22, 0.16), 0.015),      # worn spot at the right edge
        (615, 600, (0.08, 0.10), 0.01), (20, 632, (0.12, 0.10), 0.01)]                                      # two hand-sized ones
DRY = [(728, 744, (0.20, 0.12)), (945, 776, (0.15, 0.10)), (1066, 788, (0.12, 0.05)), (540, 546, (0.42, 0.16)), (1035, 514, (0.45, 0.22)), (1040, 584, (0.24, 0.15))]      # straw-dry patches
SOIL = [dict(c=C.pix_to_ground(u, v)[:2], a=a, sink=k) for u, v, a, k in SOIL]
DRY = [dict(c=C.pix_to_ground(u, v)[:2], a=a) for u, v, a in DRY]
TREE_BASE = (-7.2, 13.4)


def axes(n0, n1, s0, s1, a, b):
    """1D coordinate list from a to b: spacing s0 inside [n0, n1], growing linearly to s1 outside."""
    xs = [n0]
    x = n0
    while x < b:
        d = 0 if x < n1 else (x - n1)
        x += min(s1, s0 + 0.04 * d); xs.append(x)
    x = n0
    while x > a:
        d = n0 - x
        x -= min(s1, s0 + 0.04 * d); xs.insert(0, x)
    return np.array(xs)


def ell(x, y, c, a, rng_amp=0.25, seed=0):
    """Noisy ellipse mask 0..1 (1 inside)."""
    dx, dy = (x - c[0]) / a[0], (y - c[1]) / a[1]
    ang = np.arctan2(dy, dx)
    r = np.hypot(dx, dy) * (1 + rng_amp * (0.5 * np.sin(3 * ang + seed) + 0.3 * np.sin(7 * ang + 2 * seed) + 0.2 * np.sin(13 * ang + seed)))
    return 1 - C.smoothstep(0.75, 1.1, r)


def masks(x, y):
    d1 = np.max([ell(x, y, q["c"], q["a"], seed=1 + i) for i, q in enumerate(SOIL)], 0)
    d2 = np.max([ell(x, y, q["c"], q["a"], 0.35, seed=4 + i) for i, q in enumerate(DRY)], 0)
    return d1, d2, C.smoothstep(-0.2, 0.8, C.front_dist(x, y))


def mow(x, y):
    """Blade height factor: worn short round the bare spots and in the dry patches (tall blades in front would hide them at this eye height)."""
    k = np.max([ell(x, y, q["c"], (q["a"][0] + 0.05, q["a"][1] + 0.14), 0.25) for q in SOIL], 0)
    return (1 - 0.6 * k) * (1 - 0.45 * masks(x, y)[1])


def sink(x, y):
    return np.sum([q["sink"] * ell(x, y, q["c"], q["a"], seed=1 + i) for i, q in enumerate(SOIL)], 0)


def ground_mesh(coll_, parent=None):
    xs = axes(-4.0, 4.0, 0.05, 0.30, -22.0, 24.0)
    ys = axes(2.0, 8.0, 0.05, 0.30, -4.0, 34.0)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    Z = C.ground_z(X, Y)
    d1, d2, bank = masks(X, Y)
    Z = Z - sink(X, Y) - 0.006 * d2
    nx, ny = X.shape
    i = np.arange(nx - 1)[:, None] * ny + np.arange(ny - 1)[None]
    F = np.stack([i, i + ny, i + ny + 1, i + 1], -1).reshape(-1, 4)
    V = np.stack([X, Y, Z], -1).reshape(-1, 3)
    me = C.mesh_from("VegLawnGround", V, F, {"dirt": ("POINT", d1.ravel()), "dirt2": ("POINT", d2.ravel()), "bank": ("POINT", bank.ravel())})
    return C.obj("VegLawnGround", me, coll_, parent)


def turf_mat(season):
    m, nt = C.new_mat("VegTurf_" + season)
    tc = nt.n("ShaderNodeTexCoord"); P = tc.outputs["Object"]
    g0, g1 = ((0.24, 0.25, 0.035), (0.42, 0.40, 0.07)) if season == "photo" else ((0.075, 0.19, 0.03), (0.14, 0.27, 0.045))
    n1 = nt.noise(P, 0.35, 3); n2 = nt.noise(P, 3.0, 6); n3 = nt.noise(P, 40.0, 4)
    col = nt.ramp(nt.math("ADD", nt.math("MULTIPLY", n1.outputs["Fac"], 0.6), nt.math("MULTIPLY", n2.outputs["Fac"], 0.4)), g0, g1, 0.35, 0.65)
    # mowing stripes along the camera axis (barely visible, as in the photo)
    sx = nt.n("ShaderNodeSeparateXYZ"); nt.l(P, sx.inputs[0])
    stripe = nt.math("SINE", nt.math("MULTIPLY", nt.math("ADD", sx.outputs["X"], nt.math("MULTIPLY", sx.outputs["Y"], 0.08)), 2 * math.pi / 1.1))
    col = nt.mix(nt.maprange(stripe, -1, 1, 0.0, 0.10), col, (0.26, 0.30, 0.08))
    col = nt.mix(nt.maprange(n3.outputs["Fac"], 0.3, 0.7, 0.0, 0.35), col, (0.08, 0.10, 0.02))               # fine blade-scale speckle
    dry = nt.maprange(nt.noise(P, 1.3, 5).outputs["Fac"], 0.62, 0.72, 0.0, 0.5 if season == "photo" else 0.25)
    col = nt.mix(dry, col, (0.30, 0.30, 0.12))
    col = nt.mix(1.0, col, (0.42, 0.40, 0.36), "MULTIPLY")                                           # thatch under the blades
    crumb = nt.noise(P, 90.0, 8, 0.7); clod = nt.noise(P, 14.0, 4)                                    # crumbs of ~1 cm and damp and dry areas
    soil = nt.ramp(nt.math("ADD", nt.math("MULTIPLY", crumb.outputs["Fac"], 0.65), nt.math("MULTIPLY", clod.outputs["Fac"], 0.35)), (0.045, 0.028, 0.018), (0.27, 0.185, 0.120), 0.36, 0.64)
    col = nt.mix(nt.attr("dirt"), col, soil)
    col = nt.mix(nt.attr("dirt2"), col, (0.62, 0.50, 0.29))
    litter = nt.ramp(nt.noise(P, 6.0, 5).outputs["Fac"], (0.08, 0.06, 0.035), (0.28, 0.21, 0.12))
    col = nt.mix(nt.attr("bank"), col, litter)
    b = nt.n("ShaderNodeBsdfPrincipled", Roughness=0.9); b.inputs["Specular IOR Level"].default_value = 0.3
    nt.l(col, b.inputs["Base Color"])
    bp = nt.n("ShaderNodeBump", Strength=0.6, Distance=0.004); nt.l(n3.outputs["Fac"], bp.inputs["Height"]); 
    bs = nt.n("ShaderNodeBump", Distance=0.012); nt.l(nt.attr("dirt"), bs.inputs["Strength"]); nt.l(crumb.outputs["Fac"], bs.inputs["Height"]); nt.l(bp.outputs[0], bs.inputs["Normal"]); nt.l(bs.outputs[0], b.inputs["Normal"])
    sheen = nt.n("ShaderNodeBsdfTranslucent"); nt.l(nt.mix(1.0, col, (1.2, 1.2, 0.6), "MULTIPLY"), sheen.inputs["Color"])
    mx = nt.n("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.12; nt.l(b.outputs[0], mx.inputs[1]); nt.l(sheen.outputs[0], mx.inputs[2])
    nt.l(mx.outputs[0], nt.out.inputs["Surface"])
    return m


# ------------------------------------------------------------------ prototypes
def ribbon(V, F, A, pts, w, side, fold=0.3):
    pts = np.asarray(pts, float); n = len(pts)
    tan = np.gradient(pts, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    sd = side - (tan @ side)[:, None] * tan; sd /= np.maximum(np.linalg.norm(sd, axis=1, keepdims=True), 1e-9)
    nr = np.cross(tan, sd); w = np.asarray(w)[:, None]
    o = sum(len(v) for v in V)
    V.append(np.stack([pts + sd * w + nr * w * fold, pts, pts - sd * w + nr * w * fold], 1).reshape(-1, 3))
    i = np.arange(n - 1)[:, None] * 3 + o
    F.append(np.concatenate([np.stack([i, i + 1, i + 4, i + 3], -1), np.stack([i + 1, i + 2, i + 5, i + 4], -1)], 1).reshape(-1, 4))
    A.append(np.repeat(np.linspace(0, 1, n), 3))


def blade_clump(rng, nb, hr, r0max=0.03):
    V, F, A = [], [], []
    for _ in range(nb):
        ph, bend = rng.uniform(0, 2 * np.pi), rng.uniform(0, 2 * np.pi)
        r0 = r0max * math.sqrt(rng.random()); h = rng.uniform(*hr) * (1.25 if rng.random() < 0.04 else 1.0)
        base = np.array([r0 * math.cos(ph), r0 * math.sin(ph), -0.005])
        d = np.array([math.cos(bend), math.sin(bend), 0.0]); side = np.array([-d[1], d[0], rng.normal(0, 0.3)])
        flop = rng.uniform(0.05, 0.5) if rng.random() < 0.8 else rng.uniform(0.6, 1.2)      # mown turf stands; a few blades lie over
        ts = np.linspace(0, 1, 5)
        pts = base + d[None] * (h * flop * ts ** 2)[:, None] + np.array([0, 0, 1.0])[None] * (h * (ts - 0.35 * flop * ts ** 2))[:, None]
        cut = rng.random() < 0.7                                   # mown: blunt, slightly frayed tip
        w = rng.uniform(0.0005, 0.0010) * ((1 - ts) ** 0.5 * (0.0 if not cut else 0.0) + (1 - 0.65 * ts ** 2 if cut else (1 - ts) ** 0.7)) + 0.0002
        ribbon(V, F, A, pts, w, side)
    return np.concatenate(V), np.concatenate(F), np.concatenate(A)


def dandelion(rng, flowers, puffs, leaf_r=0.075):
    V, F, A, P = [], [], [], []
    def add(fn, part):
        nv = sum(len(v) for v in V); fn(); nv2 = sum(len(v) for v in V); P.append(np.full(nv2 - nv, part, float))
    nl = rng.integers(8, 14)
    for i in range(nl):                       # toothed leaves arching just over the mown turf
        az = i * 2.4 + rng.normal(0, 0.3); L = leaf_r * rng.uniform(0.6, 1.1)
        ts = np.linspace(0, 1, 25); lift = rng.uniform(0.020, 0.034); az_ = az + rng.normal(0, 0.35) * ts ** 2      # flat rosette, half sunk in the turf
        pts = np.stack([np.cos(az_) * L * ts, np.sin(az_) * L * ts, lift * np.sin(np.pi * np.clip(ts * 0.8, 0, 1)) ** 0.5 + 0.004], -1)
        lobe = 1 - 0.62 * ((ts * 5.5 + rng.random()) % 1.0) * (ts < 0.86)                                          # saw-toothed lobes pointing back to the root
        w = 0.0115 * (0.25 + 0.75 * ts ** 0.8) * np.sqrt(np.clip((1 - ts) * 5, 0, 1)) * lobe + 0.0006
        add(lambda: ribbon(V, F, A, pts, w, np.array([-np.sin(az), np.cos(az), 0.0]), 0.15), 0)
    for k in range(flowers + puffs):          # stems + heads
        az = rng.uniform(0, 6.3); hgt = rng.uniform(0.055, 0.080) * (1.8 if k >= flowers else 1.0)
        top = np.array([np.cos(az) * 0.03, np.sin(az) * 0.03, hgt])
        pts = np.linspace([0, 0, 0], top, 5) + np.array([0, 0, 0])
        add(lambda: ribbon(V, F, A, pts, np.full(5, 0.0012), np.array([1.0, 0, 0]), 1.0), 1)
        if k < flowers:                       # head: 3 rings of ligules, an open shallow cup
            def head():
                for ring, (n, ln, tilt) in enumerate(((22, 0.011, 0.2), (16, 0.008, 0.5), (10, 0.005, 0.9))):
                    for j in range(n):
                        a = 2 * np.pi * (j + 0.5 * ring) / n
                        d = np.array([np.cos(a) * math.cos(tilt), np.sin(a) * math.cos(tilt), math.sin(tilt)])
                        p = np.stack([top, top + d * ln * 0.5, top + d * ln], 0)
                        ribbon(V, F, A, p, np.array([0.0012, 0.0016, 0.0012]), np.array([-np.sin(a), np.cos(a), 0.0]), 0.0)
            add(head, 2)
        else:                                 # seed clock: radial pappus spokes
            def puff():
                u = rng.normal(size=(60, 3)); u /= np.linalg.norm(u, axis=1, keepdims=True)
                for d in u:
                    p = np.stack([top, top + d * 0.012, top + d * 0.02], 0)
                    ribbon(V, F, A, p, np.array([0.0003, 0.0003, 0.0012]), np.cross(d, [0.3, 0.2, 0.9]), 0.0)
            add(puff, 3)
    return np.concatenate(V), np.concatenate(F), np.concatenate(A), np.concatenate(P)


def clover(rng, nleaves, flowers):
    V, F, A, P = [], [], [], []
    def leaflet(c, az, s):
        t = np.linspace(0, 2 * np.pi, 13)[:-1]
        r = s * (0.75 + 0.25 * np.abs(np.cos(t / 2))) * (1 - 0.25 * np.exp(-((t - np.pi) ** 2) / 0.1))   # obcordate: notch at the tip
        loc = np.stack([np.cos(t) * r * 0.75 + s, np.sin(t) * r * 0.75, 0.15 * r * np.cos(t)], -1)
        R = np.array([[np.cos(az), -np.sin(az), 0], [np.sin(az), np.cos(az), 0], [0, 0, 1]])
        pts = c + loc @ R.T
        o = sum(len(v) for v in V)
        V.append(np.vstack([c + np.array([s, 0, 0]) @ R.T + np.array([0, 0, 0.002]), pts]))
        F.append(np.array([[o, o + 1 + j, o + 1 + (j + 1) % 12, o] for j in range(12)]))
        A.append(np.concatenate([[0.0], np.ones(12)])); P.append(np.full(13, 4.0))
    for i in range(nleaves):
        az = rng.uniform(0, 6.3); rr = 0.03 * math.sqrt(rng.random())
        hgt = rng.uniform(0.02, 0.06)
        c = np.array([rr * np.cos(az), rr * np.sin(az), hgt])
        n0 = sum(len(v) for v in V)
        ribbon(V, F, A, np.linspace(c * [1, 1, 0], c, 4), np.full(4, 0.0007), np.array([1.0, 0, 0]), 1.0)
        P.append(np.full(sum(len(v) for v in V) - n0, 1.0))
        s = rng.uniform(0.005, 0.009); rot = rng.uniform(0, 6.3)
        for k in range(3):
            leaflet(c, rot + 2 * np.pi * k / 3, s)
    for i in range(flowers):
        az = rng.uniform(0, 6.3); c = np.array([0.025 * np.cos(az), 0.025 * np.sin(az), rng.uniform(0.06, 0.1)])
        n0 = sum(len(v) for v in V)
        ribbon(V, F, A, np.linspace(c * [1, 1, 0], c, 4), np.full(4, 0.0008), np.array([1.0, 0, 0]), 1.0)
        u = rng.normal(size=(40, 3)); u[:, 2] = np.abs(u[:, 2]) * 0.6; u /= np.linalg.norm(u, axis=1, keepdims=True)
        for d in u:
            ribbon(V, F, A, np.stack([c, c + d * 0.005, c + d * 0.009]), np.array([0.0006, 0.0012, 0.001]), np.cross(d, [0.3, 0.2, 0.9]), 0.0)
        P.append(np.full(sum(len(v) for v in V) - n0, 5.0))
    return np.concatenate(V), np.concatenate(F), np.concatenate(A), np.concatenate(P)


# ------------------------------------------------------------------ materials
def blade_mat(season):
    m, nt = C.new_mat("VegBlade_" + season)
    bu = nt.attr("bu"); rnd = nt.attr_any("rnd")
    g0, g1 = ((0.17, 0.19, 0.03), (0.65, 0.62, 0.125)) if season == "photo" else ((0.06, 0.18, 0.025), (0.14, 0.29, 0.045))
    col = nt.ramp(rnd, g0, g1)
    gp = nt.n("ShaderNodeNewGeometry").outputs["Position"]                                              # lawn mottling at 0.2-3 m
    m1 = nt.noise(gp, 0.45, 3).outputs["Fac"]; m2 = nt.noise(gp, 3.5, 2).outputs["Fac"]
    col = nt.mix(nt.maprange(m1, 0.35, 0.65, 0.0, 0.7), col, (0.12, 0.15, 0.025))
    col = nt.mix(nt.maprange(m2, 0.45, 0.7, 0.0, 0.5), col, (0.50, 0.45, 0.12))
    col = nt.mix(nt.maprange(nt.attr_any("dry"), 0.0, 1.0, 0.0, 0.9), col, (0.78, 0.65, 0.36))         # the photo's straw-dry patches
    col = nt.mix(nt.maprange(bu, 0.3, 0.9, 0.95, 0.0), col, (0.035, 0.05, 0.012))                       # dark base (self-shadowed thatch)
    col = nt.mix(nt.math("MULTIPLY", nt.maprange(bu, 0.8, 1.0, 0.0, 1.0), nt.maprange(rnd, 0.5, 1.0, 0.0, 0.8)), col, (0.42, 0.40, 0.16))  # mown tips dry
    C.plant_surface(nt, col, trans=0.35, rough=0.45, spec=0.45, trans_tint=(1.15, 1.3, 0.5))
    return m


def flower_mat(season):
    m, nt = C.new_mat("VegLawnFlora_" + season)
    pt = nt.attr("part"); rnd = nt.attr_any("rnd")
    leaf = nt.ramp(rnd, (0.045, 0.085, 0.016), (0.11, 0.165, 0.032))
    col = nt.mix(nt.math("COMPARE", pt, 1.0), leaf, (0.10, 0.16, 0.04))
    col = nt.mix(nt.math("COMPARE", pt, 2.0), col, (0.50, 0.355, 0.001))      # dandelion yellow, dark enough to stay under the eye post's shoulder (brighter clips to white)
    col = nt.mix(nt.math("COMPARE", pt, 3.0), col, (0.80, 0.80, 0.78))       # seed clock
    col = nt.mix(nt.math("COMPARE", pt, 4.0), col, nt.ramp(nt.attr("bu"), (0.12, 0.19, 0.03), (0.20, 0.27, 0.05)))  # clover leaflets
    col = nt.mix(nt.math("COMPARE", pt, 5.0), col, (0.85, 0.82, 0.78))       # clover flower
    C.plant_surface(nt, col, trans=0.3, rough=0.7, spec=0.12)
    return m


# ------------------------------------------------------------------ placement
def frustum_pts(rng, dens, y0, y1, extra_r=0.0, half=0.78, margin=1.5):
    """Uniform random points in the camera wedge |x| < margin + half * y for y in [y0, y1] (plus a disc of radius extra_r at the feet)."""
    w1 = margin + half * y1
    n = int(dens * (y1 - y0) * 2 * w1)
    P = np.stack([rng.uniform(-w1, w1, n), rng.uniform(y0, y1, n)], -1)
    keep = (np.abs(P[:, 0]) < margin + half * np.maximum(P[:, 1], 0)) | (np.hypot(P[:, 0], P[:, 1]) < extra_r)
    return P[keep]


def lawn_ok(rng, P, edge=0.0):
    x, y = P[:, 0], P[:, 1]
    d1, d2, bank = masks(x, y)
    ok = (C.front_dist(x, y) < -0.15 + edge) & (d1 < 0.03) & (rng.random(len(P)) > d2 * 0.5)       # bare soil: no blades; dry: thin
    ok &= np.hypot(x - TREE_BASE[0], y - TREE_BASE[1]) > 0.55
    return P[ok]


def build(season, coll_, parent=None, dens0=220.0, dens1=42.0):
    import bpy
    C.season_ok(season)
    rng = np.random.default_rng(21)
    ground = ground_mesh(coll_, parent); ground.data.materials.append(turf_mat(season))
    # blades
    bc = C.proto_coll("VegBladeProtos", coll_)
    bm = blade_mat(season)
    nv0 = 12
    for i in range(nv0 * 2):
        big = i >= nv0
        V, F, A = blade_clump(rng, 330 if big else 270, (0.040, 0.047), 0.14 if big else 0.07)   # mown to 4-6 cm
        me = C.mesh_from(f"VegBladeClump{i:02d}", V, F, {"bu": ("POINT", A)})
        me.materials.append(bm)
        o = C.obj(me.name, me, bc); o.location = (0, 0, -500)
    out = {"VegLawnGround": ground}
    for lod, (dens, y0, y1, er) in enumerate(((dens0, -2.5, 9.0, 2.5), (dens1, 9.0, 26.0, 0.0))):
        P = lawn_ok(rng, frustum_pts(rng, dens, y0, y1, er))
        n = len(P)
        z = C.ground_z(P[:, 0], P[:, 1])
        idx = rng.integers(0, nv0, n) + (nv0 if lod else 0)
        rot = np.stack([rng.normal(0, 0.08, n), rng.normal(0, 0.08, n), rng.uniform(0, 2 * np.pi, n)], -1)
        s = rng.uniform(0.8, 1.15, n) * (1.0 if lod == 0 else 1.1)
        scl = np.stack([s, s, s * rng.uniform(0.8, 1.1, n) * mow(P[:, 0], P[:, 1])], -1)
        o = C.instancer(f"VegLawnBlades{lod}", bc, coll_, np.stack([P[:, 0], P[:, 1], z], -1), idx, rot, scl,
                         {"rnd": rng.random(n), "dry": masks(P[:, 0], P[:, 1])[1]}, parent)
        out[o.name] = o
    r2 = np.random.default_rng(77)                                          # sparse tufts creeping into the bare soil (own generator: the lawn's blades stay as they were)
    P = np.concatenate([np.array(d["c"]) + r2.uniform(-1.3, 1.3, (400, 2)) * d["a"] for d in SOIL]); d1 = masks(P[:, 0], P[:, 1])[0]
    P = P[(d1 >= 0.03) & (r2.random(len(P)) < 0.45 * (1 - d1) ** 1.5 + 0.02)]; n = len(P); s = r2.uniform(0.35, 0.8, n); assert n > 20, n
    o = C.instancer("VegSoilTufts", bc, coll_, np.stack([P[:, 0], P[:, 1], C.ground_z(P[:, 0], P[:, 1])], -1), r2.integers(0, nv0, n), np.stack([r2.normal(0, 0.2, n), r2.normal(0, 0.2, n), r2.uniform(0, 6.28, n)], -1),
                    np.stack([s * 0.7, s * 0.7, s], -1), {"rnd": r2.random(n), "dry": np.full(n, 0.4)}, parent); out[o.name] = o
    C.exclude(bc)
    # un-mown grass fringe at the reed foot (photo: columns 290-690, 6-10 px high; thin beyond)
    gc = C.proto_coll("VegFringeProtos", coll_)
    for i in range(6):
        V, F, A = blade_clump(rng, 34, (0.09, 0.24), 0.06); me = C.mesh_from(f"VegFringeClump{i}", V, F, {"bu": ("POINT", A)}); me.materials.append(bm)
        o = C.obj(me.name, me, gc); o.location = (0, 0, -500)
    F_ = C.front_line(); xf = rng.uniform(-9.0, 16.0, 9000); yf = np.interp(xf, F_[:, 0], F_[:, 1]) + rng.normal(0.0, 0.16, len(xf))
    uf = C.project(np.stack([xf, yf, C.ground_z(xf, yf)], -1))[:, 0]
    w_ = np.interp(uf, [60, 270, 330, 660, 720, 1060, 1100, 1280], [0.10, 0.15, 0.9, 1.0, 0.25, 0.12, 0.4, 0.5]) * (0.55 + 0.45 * np.sin(xf * 2.1 + np.sin(xf * 5.3)))
    k = rng.random(len(xf)) < w_; xf, yf, w_ = xf[k], yf[k], w_[k]; n = len(xf); s = rng.uniform(0.6, 1.1, n) * (0.6 + 0.4 * w_)
    o = C.instancer("VegLawnFringe", gc, coll_, np.stack([xf, yf, C.ground_z(xf, yf) - 0.005], -1), rng.integers(0, 6, n), np.stack([rng.normal(0, 0.15, n), rng.normal(0, 0.15, n), rng.uniform(0, 6.28, n)], -1),
                    np.stack([s, s, s], -1), {"rnd": rng.random(n) * 0.5}, parent)
    out[o.name] = o; C.exclude(gc)
    # dandelions (clustered, more on the right half and around the patches, as in the photo) and clover patches
    fc = C.proto_coll("VegFloraProtos", coll_)
    fm = flower_mat(season)
    kinds = []
    for i in range(10):
        if season == "photo":
            fl, pf = (1, 0) if i < 3 else (0, 0)            # most rosettes have no open flower
        else:
            fl, pf = (1, 0) if i < 1 else (0, 0)            # no seed clocks: at this size they read as mushrooms
        V, F, A, Pp = dandelion(rng, fl, pf)
        me = C.mesh_from(f"VegDandelion{i}", V, F, {"bu": ("POINT", A), "part": ("POINT", Pp)}); me.materials.append(fm)
        o = C.obj(me.name, me, fc); o.location = (0, 0, -500); kinds.append(0)
    for i in range(6):
        V, F, A, Pp = clover(rng, int(rng.integers(10, 20)), (0 if season == "photo" else int(rng.integers(1, 3))) if i < 2 else 0)
        me = C.mesh_from(f"VegClover{i}", V, F, {"bu": ("POINT", A), "part": ("POINT", Pp)}); me.materials.append(fm)
        o = C.obj(me.name, me, fc); o.location = (0, 0, -500); kinds.append(1)
    kinds = np.array(kinds)
    cl = frustum_pts(rng, 1.7 if season == "photo" else 0.5, 2.0, 18.0)
    cl = cl[rng.random(len(cl)) < np.where(cl[:, 0] > 0, 1.0, 0.3) * np.clip(1.5 - cl[:, 1] / 10, 0.12, 1)]           # photo: x > 640, y > 690
    pts, idx = [], []
    for c in cl:
        k = 0 if rng.random() < (0.45 + 0.4 * (c[0] > 0)) else 1
        m = int(rng.integers(3, 14)); P = c + rng.normal(0, 0.35 if k == 0 else 0.15, (m, 2))
        pts.append(P); idx.append(np.where(kinds == k)[0][rng.integers(0, (kinds == k).sum(), m)])
    P = np.concatenate(pts); idx = np.concatenate(idx)
    ok = lawn_ok(rng, np.concatenate([P, idx[:, None]], 1), -0.3)
    P, idx = ok[:, :2], ok[:, 2].astype(np.int32)
    n = len(P)
    rot = np.stack([np.zeros(n), np.zeros(n), rng.uniform(0, 2 * np.pi, n)], -1)
    s = rng.uniform(0.7, 1.2, n); scl = np.stack([s, s, s], -1)
    o = C.instancer("VegLawnFlora", fc, coll_, np.stack([P[:, 0], P[:, 1], C.ground_z(P[:, 0], P[:, 1]) - 0.003], -1), idx, rot, scl, {"rnd": rng.random(n)}, parent)
    out[o.name] = o
    C.exclude(fc)
    return out
