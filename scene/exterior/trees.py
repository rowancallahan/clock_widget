"""Trees for the window view (--ext trees): hero cedar, oak/hornbeam woods, Lombardy poplars along a stream, hazelnut orchards
(5 x 5 m grid), walnuts by the house, hedgerows on field edges. Procedural (Poly Haven has no oak/hornbeam/poplar/hazel/walnut/cedar).

REPLACES built-ins: the cedar (objects "Cedar*") and scatter_trees() (objects "Tree_*", "TreeProto_*"). Nothing else is touched.

Per species a few seeded variants, each with 3 LODs that share one skeleton: LOD0 (< 90 m) bark tubes + alpha leaf cards, LOD1 (< 350 m)
lumpy leaf blobs + main limbs, LOD2 trunk + a few big blobs. Mesh data is shared by all instances (Cycles instances them); per-instance
colour variation comes from Object Info Random. Leaves are mixed with a translucent lobe so the evening sun glows through them.
Placement uses B.terrain_h, B.in_vine, B.row_rho; woods sit on valley floors and north-facing slopes outside the vineyard, thin out with
distance and towards ridges. Asserts only."""
import bpy, math, os
import numpy as np

# name: height, crown width / height, trunk fraction, limbs, clumps, clump radius / height, trunk radius / height, shape, leaf colour (linear)
SP = {
    "oak":      dict(H=19.0, W=0.85, T=0.30, limbs=6, clumps=30, cr=0.135, tr=0.026, shape="dome",   stems=1, col=(0.026, 0.050, 0.011)),
    "hornbeam": dict(H=17.0, W=0.55, T=0.26, limbs=7, clumps=28, cr=0.115, tr=0.022, shape="ovoid",  stems=1, col=(0.034, 0.066, 0.015)),
    "poplar":   dict(H=26.0, W=0.17, T=0.10, limbs=15, clumps=26, cr=0.070, tr=0.016, shape="column", stems=1, col=(0.042, 0.075, 0.019)),
    "hazel":    dict(H=4.6,  W=0.95, T=0.20, limbs=7, clumps=10, cr=0.230, tr=0.016, shape="dome",   stems=4, col=(0.052, 0.090, 0.019)),
    "walnut":   dict(H=14.0, W=1.05, T=0.33, limbs=6, clumps=26, cr=0.150, tr=0.030, shape="dome",   stems=1, col=(0.032, 0.064, 0.013)),
    "hedge":    dict(H=5.5,  W=0.85, T=0.14, limbs=5, clumps=9,  cr=0.240, tr=0.020, shape="dome",   stems=3, col=(0.030, 0.056, 0.012)),
}
NV = 3                                  # variants per species
CEDAR_UV = (96.0, 14.0)                 # (u out of the window wall, v along it)
QUALITY = os.environ.get("EXT_QUALITY", "preview")
assert QUALITY in ("preview", "final"), QUALITY
# preview: <= 3 min on CPU. final: everything heavier (see README): LOD0/LOD1 reach further, 2.5x leaf cards, one more blob subdivision,
# 4 lobes per clump, twice the tube rings and 2.5x path resampling with bark fissure displacement in real geometry, 4k bark + Poly Haven
# LOD0 (full-density) meshes instead of LOD1, denser woods.
Q = dict(preview=dict(lod=(90.0, 350.0), cards=1.0, K=0, lobes=3, rings=1, resample=1, assets="draft", real_lod=1, wood=9.0),
         final=dict(lod=(250.0, 900.0), cards=2.5, K=1, lobes=4, rings=2, resample=3, assets="final", real_lod=0, wood=6.0))[QUALITY]
LOD_D = Q["lod"]
_CUBE = {}


# ------------------------------------------------------------------ mesh helpers
class Acc:
    def __init__(s):
        s.V, s.F, s.C, s.U, s.M, s.n = [], [], [], [], [], 0

    def add(s, v, f, c, uv=None, mi=0):
        v = np.asarray(v, float); f = np.asarray(f, int)
        assert v.ndim == 2 and f.ndim == 2 and len(c) == len(v)
        s.V.append(v); s.F.append(f + s.n); s.C.append(np.asarray(c, float)); s.n += len(v)
        s.U.append(np.asarray(uv, float) if uv is not None else np.zeros((len(v), 2))); s.M.append(np.full(len(f), mi, np.int32))

    def mesh(s, B, name):
        assert s.n, name
        V, F, C, U = np.concatenate(s.V), np.concatenate(s.F), np.concatenate(s.C), np.concatenate(s.U)
        me = B.mesh_from(name, V.tolist(), F.tolist(), smooth=True)
        at = me.color_attributes.new("Shade", "FLOAT_COLOR", "POINT")
        at.data.foreach_set("color", np.stack([C, C, C, np.ones_like(C)], -1).flatten())
        uv = me.uv_layers.new(name="UV")
        vi = np.empty(len(me.loops), dtype=np.int32); me.loops.foreach_get("vertex_index", vi)
        uv.data.foreach_set("uv", U[vi].flatten())
        me.polygons.foreach_set("material_index", np.concatenate(s.M))
        return me


def cube_sphere(K):
    """Unit-sphere directions (n,3) and outward-wound quads (m,4) of a cube sphere with K cells per cube edge (no poles)."""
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


def blob(acc, rng, c, r, K, bright, amp=0.28, squash=1.0):
    """Lumpy leaf mass: noise-displaced cube sphere, shade by up-facing and by brightness."""
    P, Q = cube_sphere(K)
    ph = rng.uniform(0, 6.3, (6, 3)); fr = np.concatenate([rng.uniform(1.5, 3.0, 3), rng.uniform(5.0, 9.0, 3)])
    nz = sum(np.sin(P @ (np.array([1.0, 0.7, 0.4]) * fr[i] + ph[i]) + ph[i, 0]) * (1.0 if i < 3 else 0.55) for i in range(6)) / 4.5
    rad = r * (1 + amp * nz)[:, None]
    V = np.asarray(c)[None] + P * rad * np.array([1, 1, squash])
    sh = bright * (0.50 + 0.50 * np.clip(P[:, 2] * 0.5 + 0.5, 0, 1)) * (0.85 + 0.15 * nz)
    acc.add(V, Q, sh, mi=1)


def cards(acc, rng, c, r, n, size, bright):
    """n leaf-spray cards (UV 0..1) scattered in a sphere of radius r around c."""
    d = rng.normal(size=(n, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    P = np.asarray(c)[None] + d * r * rng.random((n, 1)) ** 0.45 * np.array([1, 1, 0.85])
    nrm = rng.normal(size=(n, 3)) + np.array([0, 0, 0.7]); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    a = np.cross(nrm, rng.normal(size=(n, 3))); a /= np.linalg.norm(a, axis=1, keepdims=True)
    b = np.cross(nrm, a)
    sz = size * rng.uniform(0.7, 1.3, (n, 1))
    quad = np.stack([P - a * sz - b * sz, P + a * sz - b * sz, P + a * sz + b * sz, P - a * sz + b * sz], 1)
    rr = np.linalg.norm(P - np.asarray(c)[None], axis=1) / max(r, 1e-3)
    sh = bright * (0.55 + 0.45 * rr) * (0.55 + 0.45 * np.clip(P[:, 2] - c[2] + r, 0, 2 * r) / (2 * r))
    acc.add(quad.reshape(-1, 3), np.arange(n * 4).reshape(n, 4), np.repeat(sh, 4), np.tile([[0, 0], [1, 0], [1, 1], [0, 1]], (n, 1)), mi=1)


def rtube(path, r0, r1, seg, B, rng):
    """Tapered tube whose surface carries bark fissures in the geometry itself (radial displacement); final resamples the path and doubles the rings."""
    path = np.asarray(path, float)
    seg *= Q["rings"]
    if Q["resample"] > 1:
        t0 = np.linspace(0, 1, len(path)); t1 = np.linspace(0, 1, (len(path) - 1) * Q["resample"] + 1)
        path = np.stack([np.interp(t1, t0, path[:, i]) for i in range(3)], 1)
    v, q = B._tube(path, r0, r1, seg)
    n = len(path)
    ctr = np.repeat(path, seg, axis=0)
    th = np.tile(np.arange(seg) * 2 * np.pi / seg, n)
    sl = np.repeat(np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]), seg)
    ph = rng.uniform(0, 6.3, 3)
    rad = np.repeat(np.linspace(r0, r1, n), seg)
    f = 1 + 0.08 * (0.6 * np.sin(6 * th + ph[0] + 0.7 * sl / (r0 + 0.05)) + 0.4 * np.sin(11 * th + ph[1] - 1.3 * sl / (r0 + 0.05)) + 0.25 * np.sin(23 * th + ph[2] + 3 * sl))
    return ctr + (v - ctr) * f[:, None], q


def tube(acc, path, r0, r1, seg, B, rng):
    v, q = rtube(path, r0, r1, seg, B, rng)
    acc.add(v, q, np.full(len(v), 0.5), mi=0)


def bez(p0, p1, p2, n):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2


# ------------------------------------------------------------------ deciduous skeleton + LODs
def envelope(sp, z):
    """Horizontal crown radius at height z (m)."""
    H, zt = sp["H"], sp["H"] * sp["T"]
    R = H * sp["W"] / 2
    t = np.clip((z - zt) / (H - zt), 0, 1)
    if sp["shape"] == "column":
        return R * (0.35 + 0.65 * np.sin(np.pi * np.clip(t * 0.9 + 0.08, 0, 1)) ** 0.7)
    if sp["shape"] == "ovoid":
        return R * np.sqrt(np.clip(1 - ((t - 0.42) / 0.62) ** 2, 0.02, 1))
    return R * np.sqrt(np.clip(1 - ((t - 0.48) / 0.56) ** 2, 0.02, 1))


def skeleton(sp, rng):
    H = sp["H"]; zt = H * sp["T"]; tr = H * sp["tr"]
    limbs, tubes, clumps = [], [], []
    stems = []
    for i in range(sp["stems"]):
        a = rng.uniform(0, 6.28); off = (0.0 if sp["stems"] == 1 else 0.18 * H * sp["W"] * 0.5)
        b0 = np.array([np.cos(a) * off, np.sin(a) * off, 0.0])
        top = b0 + np.array([rng.normal(0, 0.04 * H), rng.normal(0, 0.04 * H), zt * rng.uniform(0.85, 1.0)])
        path = bez(b0, (b0 + top) / 2 + np.array([rng.normal(0, 0.03 * H), rng.normal(0, 0.03 * H), 0.0]), top, 6)
        stems.append(path); tubes.append((path, tr * (1.0 if sp["stems"] == 1 else 0.6) * (1.25 if i == 0 else 1.0), tr * 0.55, 8, 0))
    ga = rng.uniform(0, 6.28)
    for j in range(sp["limbs"]):
        st = stems[j % len(stems)]
        k = rng.integers(max(1, len(st) // 2), len(st))
        p0 = st[k]
        a = ga + j * 2.39996 + rng.normal(0, 0.25)
        d = np.array([np.cos(a), np.sin(a), 0.0])
        zt_ = p0[2] + (H - p0[2]) * rng.uniform(0.15 if sp["shape"] != "column" else 0.25, 0.95)
        r_ = envelope(sp, zt_) * rng.uniform(0.55, 1.0)
        end = np.array([p0[0] * 0 + d[0] * r_, d[1] * r_, zt_]) + np.array([st[-1][0], st[-1][1], 0]) * 0.0
        mid = np.array([p0[0] + d[0] * r_ * 0.35, p0[1] + d[1] * r_ * 0.35, p0[2] + (zt_ - p0[2]) * (0.15 if sp["shape"] != "column" else 0.6)])
        path = bez(p0, mid, end, 7)
        rl = tr * rng.uniform(0.38, 0.55)
        tubes.append((path, rl, tr * 0.06, 6, 0)); limbs.append(path)
        clumps.append((end, rng.uniform(0.9, 1.2)))
        for s in range(2 if sp["limbs"] <= 8 else 1):    # secondary branches near the end
            t0 = path[rng.integers(3, 6)]
            ang = rng.uniform(0, 6.28); rr = envelope(sp, t0[2]) * rng.uniform(0.25, 0.6)
            e2 = np.array([t0[0] + np.cos(ang) * rr * 0.6, t0[1] + np.sin(ang) * rr * 0.6, t0[2] + (H - t0[2]) * rng.uniform(-0.05, 0.25)])
            h2 = np.hypot(e2[0], e2[1]); lim = envelope(sp, e2[2]) * 0.95
            if h2 > lim:
                e2[:2] *= lim / h2
            tubes.append((bez(t0, (t0 + e2) / 2 + np.array([0, 0, 0.05 * H]), e2, 5), rl * 0.5, tr * 0.04, 5, 1))
            clumps.append((e2, rng.uniform(0.8, 1.15)))
    # fill the crown: extra clumps inside the envelope (no see-through holes), then the apex
    while len(clumps) < sp["clumps"]:
        z = rng.uniform(zt + 0.08 * (H - zt), H * 0.97); a = rng.uniform(0, 6.28)
        r = envelope(sp, z) * rng.uniform(0.0, 0.85) ** 0.7
        clumps.append((np.array([r * np.cos(a), r * np.sin(a), z]), rng.uniform(0.75, 1.1)))
    clumps.append((np.array([rng.normal(0, 0.03 * H), rng.normal(0, 0.03 * H), H * 0.93]), 0.8))
    return tubes, clumps


def build_tree(B, sp, rng, nm):
    tubes, clumps = skeleton(sp, rng)
    H = sp["H"]; cr = sp["cr"] * H
    cc = np.array([0.0, 0.0, H * (sp["T"] + 1) / 2])
    meshes = {}
    for lod in range(3):
        acc = Acc()
        for (path, r0, r1, seg, minor) in tubes:
            if lod == 0 or (lod == 1 and not minor) or (lod == 2 and seg == 8):
                tube(acc, path, r0, r1, seg if lod == 0 else max(4, seg - 2), B, rng)
        sub = clumps if lod < 2 else clumps[::2]
        for (c, f) in sub:
            r = cr * f * (1.0 if lod < 2 else 1.4)
            hf = 0.7 + 0.5 * np.clip((c[2] / H), 0, 1) + rng.normal(0, 0.06)
            if lod == 0:
                nc = int(np.clip(r * r * 6.0 * (3.0 if sp["H"] < 8 else 1.0), 18, 70) * Q["cards"])
                cards(acc, rng, c, r * 1.1, nc, np.clip(r * 0.42, 0.14, 0.55), hf)
            else:
                for sub_ in (range(Q["lobes"]) if lod == 1 else range(1)):     # a few overlapping lobes per clump
                    off = rng.normal(0, 0.45 * r, 3) * np.array([1, 1, 0.6]) * (sub_ > 0)
                    blob(acc, rng, c + off, r * (1.05 if sub_ == 0 else 0.62), (3 if lod == 1 else 2) + Q["K"], hf * rng.uniform(0.85, 1.15), 0.34, 0.82)
        meshes[lod] = acc.mesh(B, f"{nm}_{lod}")
    return meshes


# ------------------------------------------------------------------ cedar of Lebanon
def build_cedar(B, rng, H=25.0):
    """Trunk with root flare, 9 near-horizontal limbs in tiers, ~4 flat needle pads per limb (two stacked layers each), tiered leader."""
    acc = Acc()
    tz = np.linspace(0, 0.33 * H, 14)
    trunk = np.stack([0.6 * np.sin(tz / 5.0), 0.35 * np.cos(tz / 4.0) - 0.35, tz], -1)
    v, q = rtube(trunk, 1.45, 0.85, 14, B, rng)
    trunk = np.asarray(trunk)
    nr_ = len(v) // (14 * Q["rings"])
    flare = np.repeat(1 + 0.5 * np.exp(-np.arange(nr_) * 13.0 / (nr_ - 1) / 1.4), 14 * Q["rings"])[:, None]     # root flare in the lowest rings
    tr_i = np.interp(np.linspace(0, 1, nr_), np.linspace(0, 1, len(trunk)), np.arange(len(trunk)))
    c0 = np.repeat(np.stack([np.interp(tr_i, np.arange(len(trunk)), trunk[:, i]) for i in range(3)], 1), 14 * Q["rings"], axis=0); v = c0 + (v - c0) * flare
    acc.add(v, q, np.full(len(v), 0.5), mi=0)
    az0 = rng.uniform(0, 6.28)

    def pad(c, R, d, tilt, layer, shade):
        na, nr = 22 * Q["rings"], 5 * Q["rings"]
        aa = np.linspace(0, 2 * np.pi, na, endpoint=False)
        edge = 0.80 + 0.20 * np.sin(3 * aa + rng.uniform(0, 6)) * np.sin(5 * aa + rng.uniform(0, 6))
        rg = (np.linspace(0, 1, nr + 1)[:, None] ** 0.85) * edge[None] * R
        x, y = rg * np.cos(aa)[None] * 1.12, rg * np.sin(aa)[None]
        z = 0.5 * np.sin(x * 0.9 + rng.uniform(0, 6)) * 0.35 + 0.30 * np.sin(y * 1.1 + rng.uniform(0, 6)) + 0.45 * (rg / R) ** 2 * (np.cos(aa) * d[0] + np.sin(aa) * d[1])[None] + tilt * x
        V = np.stack([c[0] + x, c[1] + y, c[2] + z - 0.3 * layer], -1).reshape(-1, 3)
        ii = np.arange(nr)[:, None] * na + np.arange(na)[None]; jj = np.arange(nr)[:, None] * na + (np.arange(na)[None] + 1) % na
        F = np.stack([ii, jj, jj + na, ii + na], -1).reshape(-1, 4)
        uv = np.stack([np.repeat(np.linspace(0, 1, nr + 1) ** 0.85, na) * 0 + (rg / R).flatten(), np.tile(aa / 6.2832, nr + 1)], -1)
        acc.add(V, F, np.full(len(V), shade * (1.0 - 0.28 * layer) * rng.uniform(0.85, 1.1)), uv, mi=1)

    for i in range(9):
        a = az0 + i * 2.39996 + rng.normal(0, 0.2)
        d = np.array([np.cos(a), np.sin(a)])
        zb = 0.075 * H + i * 0.040 * H + rng.uniform(0, 0.015 * H)
        base = trunk[np.argmin(np.abs(tz - zb))]
        ln = (0.62 - 0.045 * i) * H * rng.uniform(0.85, 1.1)
        t = np.linspace(0, 1, 11)[:, None]
        path = np.concatenate([base[0] + d[0] * ln * t ** 0.9, base[1] + d[1] * ln * t ** 0.9,
                               base[2] + 0.07 * ln * np.minimum(t * 3, 1) * (1 - 0.3 * t) + 0.012 * ln * np.sin(t * 5 + i)], 1)
        tube(acc, path, 0.50 - 0.03 * i, 0.07, 6, B, rng)
        for tt in (0.38, 0.58, 0.78, 0.96):
            c = path[int(tt * 10)] + np.array([0, 0, 0.5])
            R = 0.27 * H * (1.12 - 0.5 * tt) * rng.uniform(0.85, 1.15) * (1 - 0.04 * i)
            for layer in (0, 1):
                pad(c + np.array([rng.normal(0, 0.3), rng.normal(0, 0.3), 0.0]), R * (1 - 0.18 * layer), d, rng.normal(0, 0.05), layer, 0.9)
    lead = np.stack([trunk[-1, 0] + 0.5 * np.sin(np.linspace(0, 3, 10)), trunk[-1, 1] + 0.3 * np.cos(np.linspace(0, 3, 10)), np.linspace(trunk[-1, 2], 0.86 * H, 10)], -1)
    tube(acc, lead, 0.65, 0.06, 6, B, rng)
    for zf, rf in ((0.40, 0.16), (0.50, 0.14), (0.60, 0.115), (0.70, 0.09), (0.79, 0.065), (0.87, 0.04)):
        c = lead[min(9, int((zf - 0.33) / 0.53 * 9))]
        for layer in (0, 1):
            pad(np.array([c[0], c[1], zf * H]), rf * H * (1 - 0.15 * layer), np.array([1.0, 0.0]), 0.0, layer, 0.95)
    return acc.mesh(B, "CedarHero")


# ------------------------------------------------------------------ materials
def material(B, name, col, kind, L=4000.0):
    """kind: 'bark', 'blob' (opaque lumpy leaves), 'card' (alpha leaf sprays, UV 0..1), 'pad' (alpha needle pad, UV = radius, angle)."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes.new; L_ = nt.links.new
    bsd = nt.nodes["Principled BSDF"]; out = nt.nodes["Material Output"]
    bsd.inputs["Roughness"].default_value = 0.9 if kind == "bark" else 0.75
    bsd.inputs["Specular IOR Level"].default_value = 0.03
    tc = N("ShaderNodeTexCoord")
    def mul(a, b_):
        n = N("ShaderNodeMix"); n.data_type, n.blend_type = "RGBA", "MULTIPLY"; n.inputs[0].default_value = 1.0
        L_(a, n.inputs[6]); L_(b_, n.inputs[7]); return n.outputs[2]
    def noise(scale, detail=3, vec="Object"):
        n = N("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
        L_(tc.outputs[vec], n.inputs["Vector"]); return n.outputs["Fac"]
    def gain(fac, lo, hi):
        g = N("ShaderNodeMapRange"); g.inputs["From Min"].default_value = 0.25; g.inputs["From Max"].default_value = 0.75
        g.inputs["To Min"].default_value = lo; g.inputs["To Max"].default_value = hi; g.clamp = True
        L_(fac, g.inputs[0]); return g.outputs[0]
    def grey(sock):
        c = N("ShaderNodeCombineColor")
        for ch in ("Red", "Green", "Blue"):
            L_(sock, c.inputs[ch])
        return c.outputs[0]
    if kind == "bark":
        maps = B.fetch.fetch_texture("bark_brown_02", Q["assets"])           # Poly Haven, CC0; 4k in final
        mp = N("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.45, 0.45, 0.45)
        L_(tc.outputs["Object"], mp.inputs[0])
        def img(path, nc):
            im = N("ShaderNodeTexImage"); im.image = bpy.data.images.load(path); im.projection = "BOX"; im.projection_blend = 0.25
            if nc:
                im.image.colorspace_settings.name = "Non-Color"
            L_(mp.outputs[0], im.inputs[0]); return im
        d_, r_, n_ = img(maps["Diffuse"], False), img(maps["Rough"], True), img(maps["nor_gl"], True)
        tint = N("ShaderNodeRGB"); tint.outputs[0].default_value = (*(c * 5.0 for c in col), 1)   # col is the old procedural bark colour
        L_(mul(d_.outputs["Color"], tint.outputs[0]), bsd.inputs["Base Color"])
        L_(r_.outputs["Color"], bsd.inputs["Roughness"])
        nm_ = N("ShaderNodeNormalMap"); L_(n_.outputs["Color"], nm_.inputs["Color"]); nm_.inputs["Strength"].default_value = 1.0
        L_(nm_.outputs["Normal"], bsd.inputs["Normal"])
        final = bsd.outputs[0]
    else:
        base = N("ShaderNodeRGB"); base.outputs[0].default_value = (*col, 1)
        oi = N("ShaderNodeObjectInfo")
        var = N("ShaderNodeMix"); var.data_type = "RGBA"
        var.inputs[7].default_value = (col[0] * 1.7, col[1] * 1.3, col[2] * 0.5, 1)           # yellower individual
        L_(oi.outputs["Random"], var.inputs[0]); L_(base.outputs[0], var.inputs[6])
        sh = N("ShaderNodeAttribute"); sh.attribute_name = "Shade"
        c = mul(var.outputs[2], sh.outputs["Color"])
        c = mul(c, grey(gain(noise(0.9, 4), 0.55, 1.35)))
        c = mul(c, grey(gain(noise(5.0, 3), 0.8, 1.2)))
        L_(c, bsd.inputs["Base Color"])
        tl = N("ShaderNodeBsdfTranslucent")
        L_(c, tl.inputs["Color"])
        mix = N("ShaderNodeMixShader"); mix.inputs[0].default_value = 0.35
        L_(bsd.outputs[0], mix.inputs[1]); L_(tl.outputs[0], mix.inputs[2])
        final = mix.outputs[0]
    L_(final, out.inputs["Surface"])
    B.hazify(m, L)
    if kind in ("card", "pad", "blobA"):   # alpha after the haze mix, so the holes stay transparent
        uvm = N("ShaderNodeUVMap"); uvm.uv_map = "UV"
        sep = N("ShaderNodeSeparateXYZ"); L_(uvm.outputs[0], sep.inputs[0])
        if kind == "blobA":
            fac = N("ShaderNodeMath"); fac.operation = "MULTIPLY_ADD"; fac.inputs[1].default_value = 9.0; fac.inputs[2].default_value = -3.1; fac.use_clamp = True
            L_(noise(1.3, 4), fac.inputs[0]); alpha = fac.outputs[0]
        elif kind == "card":
            cen = N("ShaderNodeVectorMath"); cen.operation = "SUBTRACT"; cen.inputs[1].default_value = (0.5, 0.5, 0)
            L_(uvm.outputs[0], cen.inputs[0])
            ln = N("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L_(cen.outputs[0], ln.inputs[0])
            rad = ln.outputs["Value"]                                                       # 0 centre .. 0.5 edge
            nz = noise(7.0, 2, "UV")
            a = N("ShaderNodeMath"); a.operation = "SUBTRACT"; a.inputs[0].default_value = 0.52; L_(rad, a.inputs[1])
            b2 = N("ShaderNodeMath"); b2.operation = "ADD"; L_(a.outputs[0], b2.inputs[0])
            nn = N("ShaderNodeMath"); nn.operation = "MULTIPLY_ADD"; nn.inputs[1].default_value = 0.55; nn.inputs[2].default_value = -0.27; L_(nz, nn.inputs[0])
            L_(nn.outputs[0], b2.inputs[1])
            fac = N("ShaderNodeMath"); fac.operation = "MULTIPLY"; fac.inputs[1].default_value = 12.0; fac.use_clamp = True; L_(b2.outputs[0], fac.inputs[0])
            alpha = fac.outputs[0]
        else:
            nz1, nz2 = noise(1.6, 3), noise(9.0, 2)
            s = N("ShaderNodeMath"); s.operation = "SUBTRACT"; s.inputs[0].default_value = 1.08; L_(sep.outputs["X"], s.inputs[1])
            e1 = N("ShaderNodeMath"); e1.operation = "MULTIPLY_ADD"; e1.inputs[1].default_value = 0.8; L_(nz1, e1.inputs[0]); L_(s.outputs[0], e1.inputs[2])
            e2 = N("ShaderNodeMath"); e2.operation = "MULTIPLY_ADD"; e2.inputs[1].default_value = 0.5; L_(nz2, e2.inputs[0]); L_(e1.outputs[0], e2.inputs[2])
            e3 = N("ShaderNodeMath"); e3.operation = "SUBTRACT"; e3.inputs[1].default_value = 0.75; L_(e2.outputs[0], e3.inputs[0])
            fac = N("ShaderNodeMath"); fac.operation = "MULTIPLY"; fac.inputs[1].default_value = 7.0; fac.use_clamp = True; L_(e3.outputs[0], fac.inputs[0])
            alpha = fac.outputs[0]
        src = out.inputs["Surface"].links[0].from_socket
        tp = N("ShaderNodeBsdfTransparent"); mx = N("ShaderNodeMixShader")
        L_(alpha, mx.inputs[0]); L_(tp.outputs[0], mx.inputs[1]); L_(src, mx.inputs[2]); L_(mx.outputs[0], out.inputs["Surface"])
    m.diffuse_color = (*col, 1)
    return m


# ------------------------------------------------------------------ terrain analysis and placement
def blur(a, s):
    k = np.exp(-0.5 * (np.arange(-3 * int(s), 3 * int(s) + 1) / s) ** 2); k /= k.sum()
    a = np.apply_along_axis(lambda r: np.convolve(np.pad(r, len(k) // 2, mode="edge"), k, "valid"), 0, a)
    return np.apply_along_axis(lambda r: np.convolve(np.pad(r, len(k) // 2, mode="edge"), k, "valid"), 1, a)


def smooth_noise(rng, scale, n=6):
    ph = rng.uniform(0, 6.28, (n, 3)); ang = rng.uniform(0, 6.28, n)
    k = np.stack([np.cos(ang), np.sin(ang)], 1) * rng.uniform(0.6, 1.4, (n, 1)) * 2 * np.pi / scale
    return lambda u, v: sum(np.sin(u * k[i, 0] + v * k[i, 1] + ph[i, 0]) for i in range(n)) / n


def field_maps(B, room):
    """Grid (u, v, h, relief vs 70 m / 220 m blur, north-facing factor) used for placement."""
    du = 8.0
    us = np.arange(30.0, 1400.0, du); vs = np.arange(-900.0, 900.0, du)
    U, V = np.meshgrid(us, vs, indexing="ij")
    h = B.terrain_h(U, V)
    rel = h - blur(h, 70 / du); ridge = h - blur(h, 220 / du)
    hu, hv = np.gradient(h, du, axis=0), np.gradient(h, du, axis=1)
    gl = np.stack([-hu, hv], -1)                                 # room-local (x = x0 - u) gradient
    Rm = np.array(room.matrix_world.to_3x3())[:2, :2]
    gw = gl @ Rm.T                                               # world (x east, y north) gradient
    down = -gw; nrm = np.linalg.norm(down, axis=-1) + 1e-9
    north = np.clip((down[..., 1] / nrm) * 1.4, -1, 1) * np.clip(nrm / 0.05, 0, 1)   # +1 when the slope faces north and is not flat
    return dict(us=us, vs=vs, du=du, h=h, rel=rel, ridge=ridge, north=north, slope=np.hypot(hu, hv))


def sample(F, name, u, v):
    iu = np.clip(((np.asarray(u) - F["us"][0]) / F["du"]).astype(int), 0, len(F["us"]) - 1)
    iv = np.clip(((np.asarray(v) - F["vs"][0]) / F["du"]).astype(int), 0, len(F["vs"]) - 1)
    return F[name][iu, iv]


def poisson(rng, n_try, dmin, accept):
    """Dart throwing with a cell hash; accept(u, v) -> probability of keeping the candidate."""
    pts, cell = [], {}
    for u, v in zip(*accept.cand):
        p = accept(u, v)
        if rng.random() > p:
            continue
        ci, cj = int(u // dmin), int(v // dmin)
        if any((ci + a, cj + b) in cell and np.hypot(cell[(ci + a, cj + b)][0] - u, cell[(ci + a, cj + b)][1] - v) < dmin for a in (-1, 0, 1) for b in (-1, 0, 1)):
            continue
        cell[(ci, cj)] = (u, v); pts.append((u, v))
    return pts


def stream(F, B):
    """Thalweg: steepest descent on the 70 m-smoothed terrain from a high start until it enters the vineyard (u < 520) or leaves the grid."""
    hs = blur(F["h"], 35 / F["du"])
    gu, gv = np.gradient(hs, F["du"], axis=0), np.gradient(hs, F["du"], axis=1)
    p = np.array([1250.0, 120.0]); path = [p.copy()]
    for _ in range(400):
        i = int(np.clip((p[0] - F["us"][0]) / F["du"], 0, len(F["us"]) - 1)); j = int(np.clip((p[1] - F["vs"][0]) / F["du"], 0, len(F["vs"]) - 1))
        g = np.array([gu[i, j], gv[i, j]])
        if np.linalg.norm(g) < 1e-4:
            break
        p = p - g / np.linalg.norm(g) * 8.0 + np.array([0.0, 0.8 * math.sin(len(path) * 0.21)])
        if p[0] < 540 or p[0] > 1390 or abs(p[1]) > 880:
            break
        path.append(p.copy())
    return np.array(path)


REAL = {   # Poly Haven CC0 models used near the camera instead of procedural trees: species -> [(asset, part name template, height m)]
    "walnut": [("jacaranda_tree", ("jacaranda_tree_LOD{l}", "jacaranda_tree_trunk_LOD{l}"), 15.0)],
    "hazel": [("island_tree_01", ("island_tree_01_LOD{l}",), 4.6), ("island_tree_02", ("island_tree_02_LOD{l}",), 4.4)],
}
_HAZED = set()


def bake_asset(B, asset, parts, height):
    """Load Poly Haven parts, bake the evaluated geometry (full density, no decimation), recentre to base at origin and scale to height."""
    from mathutils import Matrix, Vector
    with bpy.data.libraries.load(B.fetch.fetch_model(asset, Q["assets"])) as (src, dst):
        assert all(n in src.objects for n in parts), (asset, parts)
        dst.objects = list(parts)
    objs = dst.objects
    for o in objs:
        bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.evaluated_get(dg).bound_box]
    lo = Vector(min(p[i] for p in pts) for i in range(3)); hi = Vector(max(p[i] for p in pts) for i in range(3))
    sc = height / (hi.z - lo.z)
    M = Matrix.Scale(sc, 4) @ Matrix.Translation(Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z)))
    out = []
    for o in objs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        me.transform(M @ o.matrix_world)
        for m in me.materials:
            if m and m.name not in _HAZED:
                B.hazify(m, 4000.0); _HAZED.add(m.name)
        out.append(bpy.data.objects.new(f"TreeAsset_{asset}_{o.name}", me))
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    return out


def gn_instance(o, coll):
    """Geometry nodes: instance the child collections (variants) of coll on the points of o, picking by 'variant';
    'rot' (euler: lean x/y + yaw) and 'scl' (non-uniform) are per point."""
    ng = bpy.data.node_groups.new(o.name + "_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes.new; L = ng.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    ci = N("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = coll
    ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    ip = N("GeometryNodeInstanceOnPoints"); ip.inputs["Pick Instance"].default_value = True
    def attr(name, ty):
        a = N("GeometryNodeInputNamedAttribute"); a.data_type = ty; a.inputs["Name"].default_value = name; return a.outputs["Attribute"]
    rot = N("FunctionNodeEulerToRotation"); L(attr("rot", "FLOAT_VECTOR"), rot.inputs[0])
    L(gi.outputs[0], ip.inputs["Points"]); L(ci.outputs["Instances"], ip.inputs["Instance"])
    L(attr("variant", "INT"), ip.inputs["Instance Index"]); L(rot.outputs[0], ip.inputs["Rotation"]); L(attr("scl", "FLOAT_VECTOR"), ip.inputs["Scale"])
    L(ip.outputs["Instances"], go.inputs[0])
    o.modifiers.new("Trees", "NODES").node_group = ng


def apply(B, room, el, az):
    import time as _t
    t0 = _t.time()
    bpy.context.view_layer.update()
    gone = [o for o in bpy.data.objects if o.name.startswith(("Cedar", "Tree_", "TreeProto_"))]
    assert gone, "expected the built-in cedar and scatter_trees objects to replace"
    for o in gone:
        bpy.data.objects.remove(o, do_unlink=True)
    rng = np.random.default_rng(2026)
    x0 = -B.RX / 2 - B.WALL_T
    cp = [float(t) for t in os.environ["CAM_POSE"].split(",")] if os.environ.get("CAM_POSE") else list(B.CAM_POSE_DEFAULT)
    cam_u, cam_v = x0 - cp[0], cp[1]
    F = field_maps(B, room)

    # ---- prototypes
    mats = {}
    for k, sp in SP.items():
        mats[k] = (material(B, f"TreeLeaf_{k}_blob", sp["col"], "blob"), material(B, f"TreeLeaf_{k}_card", sp["col"], "card"), material(B, f"TreeLeaf_{k}_blobA", sp["col"], "blobA"))
    bark = material(B, "TreeBark", (0.14, 0.12, 0.10), "bark")
    protos = {k: [build_tree(B, sp, np.random.default_rng(100 + 10 * i + j), f"Tree_{k}{j}") for j in range(NV)] for i, (k, sp) in enumerate(SP.items())}
    cedar = build_cedar(B, np.random.default_rng(11), 25.0)
    cm = material(B, "CedarHero_pad", (0.010, 0.040, 0.058), "pad")
    cb = material(B, "CedarHero_bark", (0.10, 0.09, 0.085), "bark")

    # ---- placement: list of (species, u, v, scale)
    items = []
    ridge_k = lambda u, v: float(np.clip(1.0 - (sample(F, "ridge", u, v) - 2.0) / 8.0, 0.05, 1.0)) * float(np.exp(-(u / 1000.0) ** 2))
    wn = smooth_noise(rng, 260.0); wn2 = smooth_noise(rng, 90.0)
    cu, cv = np.meshgrid(np.arange(40.0, 1330.0, 9.0), np.arange(-860.0, 860.0, 9.0), indexing="ij")
    cu = (cu + rng.uniform(-4, 4, cu.shape)).ravel(); cv = (cv + rng.uniform(-4, 4, cv.shape)).ravel()
    sel = rng.permutation(len(cu)); cu, cv = cu[sel], cv[sel]

    def wood_p(u, v):
        if B.in_vine(u, v) or B.row_rho(u, v) < 45.0 or u < 70:
            return 0.0
        fl = max(0.0, -float(sample(F, "rel", u, v)) / 3.0)                     # valley floor
        no = max(0.0, float(sample(F, "north", u, v)))                           # north-facing slope
        patch = 0.5 + 0.5 * wn(u, v) * 1.6 + 0.5 * wn2(u, v)
        d = np.clip((patch - 0.35) * 2.2, 0, 1) * min(1.0, 0.18 + 1.2 * fl + 0.9 * no)
        return float(d * ridge_k(u, v) * 0.95)
    wood_p.cand = (cu, cv)
    wood = poisson(rng, 0, Q["wood"], wood_p)
    for (u, v) in wood:
        fl = float(sample(F, "rel", u, v)); no = float(sample(F, "north", u, v))
        k = "hornbeam" if (fl < -1.5 and rng.random() < 0.6) or rng.random() < 0.3 else "oak"
        items.append((k, u, v, rng.uniform(0.7, 1.15) * (0.75 if no < 0 else 1.0)))

    # Lombardy poplars along the stream, both banks
    sp_ = stream(F, B)
    assert len(sp_) > 10, f"stream too short: {len(sp_)}"
    if True:
        seg = np.hypot(*np.diff(sp_, axis=0).T); s_ = np.concatenate([[0], np.cumsum(seg)])
        for s in np.arange(0, s_[-1], 8.0):
            i = min(np.searchsorted(s_, s), len(sp_) - 2); t = sp_[i + 1] - sp_[i]; t = t / (np.linalg.norm(t) + 1e-9); n = np.array([-t[1], t[0]])
            for side in (-1, 1):
                if rng.random() < 0.8:
                    q = sp_[i] + n * side * rng.uniform(5.0, 8.0) + t * rng.uniform(-2, 2)
                    if not B.in_vine(q[0], q[1]):
                        items.append(("poplar", q[0], q[1], rng.uniform(0.8, 1.1)))
    # hazelnut orchards: 5 x 5 m grids on gentle ground beyond the vineyard
    orch = []
    for (u0, v0, nu_, nv_, rot) in ((580, -210, 22, 16, 0.0), (640, 130, 18, 22, 0.25), (760, -60, 26, 14, -0.15), (560, 330, 16, 18, 0.4)):
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(nu_):
            for j in range(nv_):
                a, b = i * 5.0, j * 5.0
                u, v = u0 + a * ca - b * sa, v0 + a * sa + b * ca
                if B.in_vine(u, v) or sample(F, "slope", u, v) > 0.14:
                    continue
                orch.append(("hazel", u + rng.normal(0, 0.25), v + rng.normal(0, 0.25), rng.uniform(0.9, 1.1)))
    items += orch
    # walnuts by the house (the room is the farm house) and hedgerows on field edges
    items += [("walnut", 72.0, -9.0, 0.8), ("walnut", 58.0, 36.0, 1.0), ("walnut", 110.0, -48.0, 0.9)]
    items += [("hazel", 33.0, -11.0, 1.0), ("hazel", 40.0, -17.0, 1.05), ("hazel", 27.0, -20.0, 0.95), ("hazel", 36.0, 24.0, 1.0), ("hazel", 44.0, 31.0, 0.95)]   # the garden: real scanned trees close to the window
    def hedge(p0, p1, step=4.5, tall_every=11, mul=1.0):
        p0, p1 = np.array(p0, float), np.array(p1, float); L = np.linalg.norm(p1 - p0); d = (p1 - p0) / L
        for i, s in enumerate(np.arange(0, L, step)):
            if rng.random() < 0.12:
                continue                                                         # gaps
            q = p0 + d * s + np.array([-d[1], d[0]]) * rng.normal(0, 0.7)
            if B.row_rho(q[0], q[1]) < 35:
                continue
            items.append(("oak" if i % tall_every == 5 else "hedge", q[0], q[1], rng.uniform(0.35, 0.5) if i % tall_every == 5 else rng.uniform(0.8, 1.3) * mul))
    hedge((38, -330), (38, -70), 6.0, 10 ** 6, 0.55); hedge((38, 90), (38, 300), 6.0, 10 ** 6, 0.55)                      # meadow edge in front of the vines
    hedge((518, -400), (518, 360)); hedge((300, -418), (520, -418)); hedge((300, 378), (520, 378))
    for k_ in range(-3, 4):                                                       # field boundaries parallel to the rows
        c = np.array([300.0, 0.0]) + 95.0 * k_ * np.array([-B.ROW_D[1], B.ROW_D[0]])
        a, b = c - 260 * np.array(B.ROW_D), c + 260 * np.array(B.ROW_D)
        hedge(a, b, 5.0)
    items = [it for it in items if 30 < it[1] < 1380 and abs(it[2]) < 900]

    # ---- instances: one geometry-nodes "instance on points" object per (species, LOD); variants are child collections of a hidden collection
    pts = {}
    for idx, (k, u, v, sc) in enumerate(items):
        d = math.hypot(u - cam_u, v - cam_v)
        lod = 0 if d < LOD_D[0] else (1 if d < LOD_D[1] else 2)
        z = float(B.terrain_h(u, v)) - 0.2 * sc
        lean = 0.012 if k == "poplar" else 0.045
        pts.setdefault((k, lod), []).append((x0 - u, v, z, (rng.normal(0, lean), rng.normal(0, lean), rng.uniform(0, 6.283)),
                                            (sc * rng.uniform(0.9, 1.1), sc * rng.uniform(0.9, 1.1), sc * rng.uniform(0.93, 1.07)), idx))
    n = {0: 0, 1: 0, 2: 0}; per = {}
    real = {}
    for (k, lod), P in pts.items():
        coll = bpy.data.collections.new(f"TreeVariants_{k}_{lod}")      # not linked to the scene: only the node group instances it
        if k in REAL and lod < 2:
            if k not in real:
                real[k] = [bake_asset(B, a_, [t.format(l=Q["real_lod"]) for t in tpl], h_) for (a_, tpl, h_) in REAL[k]]
            variants = real[k]
        else:
            variants = []
            for j in range(NV):
                me = protos[k][j][lod]
                me.materials.append(bark); me.materials.append(mats[k][(1, 2, 0)[lod]])
                variants.append([bpy.data.objects.new(f"TreeVar_{k}{j}_{lod}", me)])
        for j, parts in enumerate(variants):
            sub = bpy.data.collections.new(f"TreeVar_{k}_{lod}_{j}"); coll.children.link(sub)
            for po in parts:
                sub.objects.link(po)
        pm = bpy.data.meshes.new(f"TreePts_{k}_{lod}")
        pm.from_pydata([p[:3] for p in P], [], [])
        for nm_, col in (("rot", 3), ("scl", 4)):
            at = pm.attributes.new(nm_, "FLOAT_VECTOR", "POINT"); at.data.foreach_set("vector", np.array([p[col] for p in P], np.float32).flatten())
        at = pm.attributes.new("variant", "INT", "POINT"); at.data.foreach_set("value", np.array([p[5] % len(variants) for p in P], np.int32))
        o = B.new_obj(f"Tree_{k}_{lod}", pm, room)
        gn_instance(o, coll)
        n[lod] += len(P); per[k] = per.get(k, 0) + len(P)
    # ---- hero cedar, composed into the window: ~8 deg right of the window axis, 96 m out (top just reaches the window head from the default camera)
    u, v = CEDAR_UV
    z = float(B.terrain_h(u, v, dip=False)) - 0.3
    o = B.new_obj("CedarHero", cedar, room, (x0 - u, v, z), (0, 0, 0.7))
    cedar.materials.append(cb); cedar.materials.append(cm)
    assert sum(n.values()) > 800, n
    print(f"trees[{QUALITY}]: {sum(n.values())} instances LOD0/1/2 = {n[0]}/{n[1]}/{n[2]}  {per}  + hero cedar, {_t.time() - t0:.1f}s")
