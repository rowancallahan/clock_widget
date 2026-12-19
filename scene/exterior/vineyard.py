"""Nebbiolo vineyards (Guyot, girapoggio) for the window view.  Enable with `--ext vineyard`.

Replaces built-in objects:
  * deletes object `VineRows` (and its material `Vine`): the thin straight 30 deg ribbons;
  * zeroes the alpha of Terrain's `Col` attribute, which switches the Terrain shader's own row stripes off
    (the Terrain object itself stays; its meadow colours show between parcels).
Adds (all objects are named `VineRows_*`, materials `Vine*`, so finish_materials() skips them):
  * parcels = elliptical plots whose rows follow the terrain contours (blended to a per-parcel heading where it is flat);
    parallel offsets of one contour, pitch 2.3-2.5 m, cut by a 0.96 ellipse, the house meadow (u < MEADOW_U) and the cedar knoll.
  * VineRows_Ground: one ground strip per alley, with row coordinates as vertex data: grass, bare strip under the vines,
    two tractor tracks; beyond FAR_R the same shader paints the canopy stripes and fades to a mean colour (texture LOD).
  * VineRows_Hedge (mid LOD, to HEDGE_R): hedge meshes 0.5 m thick, 0.6-1.9 m, flat-trimmed top, gaps for dead vines.
  * VineRows_Leaves / _Grapes / _Trunks (near LOD, r < NEAR_R): leaf polygons over the hedge shell, green bunches, trunks.
  * VineRows_Posts / _Wire: chestnut posts every 5.5 m, 4 wires; end posts lean outward with a strut and a ground-anchor wire.
  * VineRows_Roses: a rose bush (leaves + flowers) at each row end.
"""
import math
import os
import sys
import bpy
import numpy as np

QUALITY = os.environ.get("EXT_QUALITY", "preview")   # "final": 8K ambientCG maps, 1.5x leaf density, near LOD to 90 m, 2.8x grass density to 55 m, berries to 40 m, 10-sided posts, 6-sided wires, finer hedge sampling (sized to fit ~16 GB)
assert QUALITY in ("preview", "final")
FINAL = QUALITY == "final"
HAZE_L = 4000.0
MEADOW_U = 70.0                 # no vines nearer than this (house meadow)
CAM = np.array([-3.15, 0.45])   # camera in plan (u, v); LOD distances
WEDGE = 27.0                    # deg: only the part of the terrain the window can see is built
NEAR_R, HEDGE_R, POST_R, WIRE_R, FAR_R = (125.0 if FINAL else 95.0), 700.0, 450.0, (170.0 if FINAL else 120.0), 650.0   # vines start at MEADOW_U 70 m, so the leaf LOD covers 70-95 m (125 final)
PSEG, WSEG = (10, 6) if FINAL else (6, 4)
WIRES = (0.75, 1.15, 1.50, 1.95)
PROF = np.array([(-.17, .60), (-.24, .78), (-.27, 1.2), (-.26, 1.5), (-.21, 1.68), (.21, 1.68), (.26, 1.5), (.27, 1.2), (.24, .78), (.17, .60)])   # VSP, topped at 1.68 m
# (centre u, v, half length along rows, half width, fallback heading deg)
FALL_LINE = (0, 2, 3)   # parcel indices whose rows run down the fall line
PARCELS = [(62, -4, 90, 34, -6), (150, 20, 80, 42, -40), (215, -75, 120, 55, 12), (330, 60, 130, 70, -30),
           (470, -150, 170, 90, 25), (520, 50, 170, 100, -5), (700, 160, 220, 120, 35), (760, -90, 230, 120, 70),
           (960, 40, 300, 160, -20)]


def contour_ref(B, c, head, half, step=1.0, fall=False):
    """Polyline through c following the terrain contour (heading `head` where the slope is < 1.7 deg)."""
    b0 = np.array([math.cos(math.radians(head)), math.sin(math.radians(head))])
    def grad(p):
        e = 25.0
        return np.array([(_H(p[0] + e, p[1], dip=False) - _H(p[0] - e, p[1], dip=False)) / (2 * e),
                         (_H(p[0], p[1] + e, dip=False) - _H(p[0], p[1] - e, dip=False)) / (2 * e)])
    halves = []
    for sgn in (1, -1):
        p, tp, pts = np.array(c, float), b0 * sgn, []
        for _ in range(int(half / step) + 2):
            g = grad(p); gn = np.linalg.norm(g)
            tc = np.array([-g[1], g[0]]) / (gn + 1e-9)
            tc = tc if tc @ tp > 0 else -tc
            bb = b0 if b0 @ tp > 0 else -b0
            w = 0.0 if fall else min(1.0, gn / 0.03)   # fall: straight rows up/down the slope (rittochino), so they read as separate converging rows from the window
            t = w * tc + (1 - w) * bb; t /= np.linalg.norm(t)
            tp = 0.85 * tp + 0.15 * t; tp /= np.linalg.norm(tp)
            p = p + tp * step; pts.append(p.copy())
        halves.append(np.array(pts))
    ref = np.concatenate([halves[1][::-1], [np.array(c, float)], halves[0]])
    # smooth the heading (girapoggio rows curve gently), then re-integrate from the centre
    T = np.gradient(ref, axis=0)
    th = np.unwrap(np.arctan2(T[:, 1], T[:, 0]))
    ker = np.ones(81) / 81
    th = np.convolve(np.pad(th, 40, mode="edge"), ker, "valid")
    T = np.stack([np.cos(th), np.sin(th)], 1)
    c0 = len(ref) // 2
    pos = np.cumsum(np.concatenate([[T[0] * 0], T[1:] * step]), axis=0)
    pos += np.array(c, float) - pos[c0]
    return pos


def inside(poly, pts):
    """Even-odd point in polygon, vectorised over pts (n, 2)."""
    x, y = pts[:, 0], pts[:, 1]
    res = np.zeros(len(pts), bool)
    for (x0, y0), (x1, y1) in zip(poly, np.roll(poly, -1, 0)):
        cond = (y0 > y) != (y1 > y)
        xi = x0 + (y - y0) * (x1 - x0) / (y1 - y0 + 1e-12)
        res ^= cond & (x < xi)
    return res


def layout(B, rng):
    """-> list of parcels: dict(PP (nk, ni, 2), real (nk, ni), view (nk, ni), pitch, s (ni,), ref, k)."""
    out, polys = [], []
    for pi, (cu, cv, a, b, head) in enumerate(PARCELS):
        pitch = rng.uniform(2.3, 2.5)
        ref = contour_ref(B, (cu, cv), head, a * 1.05, fall=pi in FALL_LINE)
        T = np.gradient(ref, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True)
        N = np.stack([-T[:, 1], T[:, 0]], 1)
        seg = np.linalg.norm(np.diff(ref, axis=0), axis=1)
        s = np.concatenate([[0], np.cumsum(seg)]); s -= s[len(ref) // 2]
        K = int(b / pitch)
        ks = np.arange(-K, K + 1)
        PP = ref[None] + (ks * pitch)[:, None, None] * N[None]
        ell = (s[None, :] / a) ** 2 + ((ks * pitch)[:, None] / b) ** 2
        real = ell < 0.96 ** 2
        kap = np.gradient(np.unwrap(np.arctan2(T[:, 1], T[:, 0])), s)                 # curvature (1/m), +ve = turning left
        real &= (1 - kap[None] * (ks * pitch)[:, None]) > 0.4                          # no folded (cusped) offset rows
        real &= PP[..., 0] > MEADOW_U
        real &= B.row_rho(PP[..., 0], PP[..., 1]) > 30.0
        for q in polys:   # not inside an earlier parcel
            real &= ~inside(q, PP.reshape(-1, 2)).reshape(real.shape)
        ph = np.linspace(0, 2 * np.pi, 120, endpoint=False)
        ci = np.clip(np.searchsorted(s, a * np.cos(ph)), 0, len(s) - 1)
        polys.append(ref[ci] + (b * np.sin(ph))[:, None] * N[ci])
        th = np.degrees(np.arctan2(PP[..., 1] - CAM[1], PP[..., 0] - CAM[0]))
        view = real & (np.abs(th) < WEDGE) & (PP[..., 0] < 1450)
        if view.any():
            out.append(dict(PP=PP, real=real, view=view, pitch=pitch, s=s, ks=ks, T=T, N=N, id=pi))
    assert out, "no parcel in view"
    return out


def runs(m):
    """[(i0, i1)] inclusive runs of True."""
    d = np.diff(np.concatenate([[0], m.astype(int), [0]]))
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0] - 1))


def dist(P):
    return np.hypot(P[..., 0] - CAM[0], P[..., 1] - CAM[1])


def stride_idx(i0, i1, rr, table):
    """Indices i0..i1 (inclusive) thinned by distance table [(r_max, stride)]; always keeps the last."""
    idx, i = [], i0
    while i <= i1:
        idx.append(i)
        i += next(st for rm, st in table if rr[i - i0] < rm)
    if idx[-1] != i1:
        idx.append(i1)
    return np.array(idx)


# ---------------------------------------------------------------------------------------------- mesh accumulation
class Acc:
    def __init__(self):
        self.V, self.C, self.F, self.n = [], [], [], 0

    def add(self, V, faces, col=1.0):
        V = np.asarray(V, float).reshape(-1, 3)
        assert np.isfinite(V).all()
        col = np.broadcast_to(np.asarray(col, float), (len(V), 3)) if np.ndim(col) else np.full((len(V), 3), col)
        self.V.append(V); self.C.append(col)
        for f in faces:
            self.F.append(np.asarray(f) + self.n)
        self.n += len(V)

    def build(self, B, name, room, mat, smooth=True):
        assert self.n > 0, name
        V = np.concatenate(self.V)
        F = [f.reshape(-1, f.shape[-1]).tolist() for f in self.F]
        faces = [t for g in F for t in g]
        me = B.mesh_from(name, V.tolist(), faces, smooth=smooth)
        col = np.concatenate(self.C)
        at = me.color_attributes.new("Shade", "FLOAT_COLOR", "POINT")
        at.data.foreach_set("color", np.concatenate([col, np.ones((len(col), 1))], 1).ravel())
        o = B.new_obj(name, me, room)
        o.data.materials.append(mat)
        print(f"  {name}: {len(V)} verts, {len(faces)} faces", flush=True)
        return o


def to_room(B, u, v, z):
    x0 = -B.RX / 2 - B.WALL_T
    return np.stack([x0 - np.asarray(u), np.asarray(v), np.asarray(z)], -1)


def basis(a):
    a = a / np.linalg.norm(a, axis=-1, keepdims=True)
    ref = np.where(np.abs(a[..., 2:3]) < 0.9, np.array([0, 0, 1.0]), np.array([1.0, 0, 0]))
    e1 = np.cross(a, ref); e1 /= np.linalg.norm(e1, axis=-1, keepdims=True)
    return a, e1, np.cross(a, e1)


def prisms(base, axis, r, length, seg=6, taper=1.0):
    """n tapered prisms from base along axis (room coords). -> V (n*2seg, 3), [quads, caps]"""
    base = np.atleast_2d(base); n = len(base)
    a, e1, e2 = basis(np.broadcast_to(axis, base.shape).astype(float))
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    ring = np.cos(ang)[None, :, None] * e1[:, None] + np.sin(ang)[None, :, None] * e2[:, None]
    r = np.broadcast_to(np.asarray(r, float), (n,))[:, None, None]
    L = np.broadcast_to(np.asarray(length, float), (n,))[:, None]
    bot = base[:, None] + r * ring
    top = (base + a * L)[:, None] + (r * taper) * ring
    V = np.concatenate([bot, top], 1).reshape(-1, 3)
    j = np.arange(seg); j2 = (j + 1) % seg
    q = np.stack([j, j2, seg + j2, seg + j], -1)[None] + (np.arange(n) * 2 * seg)[:, None, None]
    cap = (seg + j)[None] + (np.arange(n) * 2 * seg)[:, None]
    return V, [q, cap]


def pc(V, seg):
    """Post vertex shade: bottom ring 0 (soil-splashed, dark), top ring 1."""
    n = len(V) // (2 * seg)
    return np.tile(np.concatenate([np.zeros(seg), np.ones(seg)]), n)[:, None].repeat(3, 1)


def tube(P, r, up=np.array([0, 0, 1.0]), seg=4):
    """Thin tube along polyline P (m, 3)."""
    T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True)
    Nn = np.cross(up, T); Nn /= np.linalg.norm(Nn, axis=1, keepdims=True)
    Z = np.cross(T, Nn)
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    ring = P[:, None] + r * (np.cos(ang)[None, :, None] * Nn[:, None] + np.sin(ang)[None, :, None] * Z[:, None])
    j = np.arange(seg); j2 = (j + 1) % seg
    i = np.arange(len(P) - 1)[:, None, None] * seg
    q = np.stack([j, j2, seg + j2, seg + j], -1)[None] + i
    return ring.reshape(-1, 3), [q]


def tubes(P, r, seg=4):
    """Thin tubes along n polylines P (n, m, 3) -> V, [quads]"""
    n, m, _ = P.shape
    T = np.gradient(P, axis=1); T /= np.linalg.norm(T, axis=2, keepdims=True) + 1e-9
    Nn = np.cross(np.array([0, 0, 1.0]), T); Nn /= np.linalg.norm(Nn, axis=2, keepdims=True) + 1e-9
    Z = np.cross(T, Nn)
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    ring = P[:, :, None] + r * (np.cos(ang)[None, None, :, None] * Nn[:, :, None] + np.sin(ang)[None, None, :, None] * Z[:, :, None])
    j = np.arange(seg); j2 = (j + 1) % seg
    q = np.stack([j, j2, seg + j2, seg + j], -1)[None, None] + (np.arange(m - 1) * seg)[None, :, None, None] + (np.arange(n) * m * seg)[:, None, None, None]
    return ring.reshape(-1, 3), [q]


_ph = (1 + 5 ** 0.5) / 2
OCT = np.array([(-1, _ph, 0), (1, _ph, 0), (-1, -_ph, 0), (1, -_ph, 0), (0, -1, _ph), (0, 1, _ph), (0, -1, -_ph), (0, 1, -_ph), (_ph, 0, -1), (_ph, 0, 1), (-_ph, 0, -1), (-_ph, 0, 1)], float)
OCT /= np.linalg.norm(OCT, axis=1, keepdims=True)    # icosahedron (kept under the old name): 12 verts, 20 faces
OCT_F = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)])
BERRY = 48


# leaf template: palmate 5-lobed outline, petiole at the origin, blade along +y
_th = np.linspace(0, 2 * np.pi, 11)[:-1]
_r = 0.5 * (0.72 + 0.28 * np.cos(5 * (_th - np.pi / 2)))
_r[(np.degrees(_th) > 255) & (np.degrees(_th) < 285)] *= 0.55   # petiolar sinus
LEAF = np.concatenate([[(0, 0.5)], np.stack([_r * np.cos(_th), 0.5 + _r * np.sin(_th)], 1)])   # centre + 10 outline pts
LEAF_F = np.array([(0, 1 + i, 1 + (i + 1) % 10) for i in range(10)])


def leaves(C, nrm, size, rng, col, cup=0.35):
    """Leaf polygons at C (n, 3) facing nrm, random roll with a drooping bias. -> V, [faces], colour per vertex"""
    n = len(C)
    nrm = nrm / np.linalg.norm(nrm, axis=1, keepdims=True)
    t = 0.7 * np.array([0, 0, -1.0]) + rng.standard_normal((n, 3))
    t -= (t * nrm).sum(1, keepdims=True) * nrm
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    s = np.cross(nrm, t)
    x, y = LEAF[:, 0][None, :, None] * size[:, None, None], LEAF[:, 1][None, :, None] * size[:, None, None]
    rad = np.hypot(LEAF[:, 0], LEAF[:, 1] - 0.5)[None, :, None] * 2
    V = C[:, None] + x * s[:, None] + y * t[:, None] + cup * size[:, None, None] * rad ** 2 * nrm[:, None] * 0.5
    nv = len(LEAF)
    F = LEAF_F[None] + (np.arange(n) * nv)[:, None, None]
    colr = np.stack([np.repeat(col[:, 0], nv), np.tile(LEAF[:, 0] + 0.5, n), np.tile(LEAF[:, 1], n)], 1)   # Shade attribute: R = brightness, G/B = leaf-space uv for the vein pattern
    return V.reshape(-1, 3), [F], colr


ACG = {"grass": "Grass004", "soil": "Ground109"}   # ambientCG, CC0
RES_TEX = "8K" if FINAL else "2K"


def fetch_acg(asset):
    """ambientCG zip -> scene/cache/acg/<asset>_<res>/ ; returns dict of map name -> path."""
    import urllib.request, zipfile
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "acg", f"{asset}_{RES_TEX}")
    if not os.path.isdir(d):
        os.makedirs(d)
        zp = d + ".zip"
        with urllib.request.urlopen(urllib.request.Request(f"https://ambientcg.com/get?file={asset}_{RES_TEX}-JPG.zip", headers={"User-Agent": "scene-layout/1"}), timeout=600) as r, open(zp, "wb") as f:
            f.write(r.read())
        zipfile.ZipFile(zp).extractall(d)
        os.remove(zp)
    out = {k: os.path.join(d, f"{asset}_{RES_TEX}-JPG_{k}.jpg") for k in ("Color", "NormalGL", "Roughness", "Displacement")}
    assert all(os.path.exists(v) for v in out.values()), out
    return out


# ---------------------------------------------------------------------------------------------- materials
def node_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    return m, m.node_tree, m.node_tree.nodes["Principled BSDF"]


def shade_attr(nt):
    a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = "Shade"
    return a.outputs["Color"]


def tint(nt, col, var, scale=6.0, shade=True):
    """colour * (1 +- var noise) * Shade attribute"""
    N_ = nt.nodes.new
    tc = N_("ShaderNodeTexCoord")
    nz = N_("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = 5
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    mr = N_("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 1 - var; mr.inputs["To Max"].default_value = 1 + var
    mr.inputs["From Min"].default_value = 0.3; mr.inputs["From Max"].default_value = 0.7
    nt.links.new(nz.outputs["Fac"], mr.inputs[0])
    m1 = N_("ShaderNodeMix"); m1.data_type, m1.blend_type = "RGBA", "MULTIPLY"; m1.inputs[0].default_value = 1.0
    m1.inputs[6].default_value = (*col, 1)
    g = N_("ShaderNodeCombineColor")
    for c in ("Red", "Green", "Blue"):
        nt.links.new(mr.outputs[0], g.inputs[c])
    nt.links.new(g.outputs[0], m1.inputs[7])
    if not shade:
        return m1.outputs[2]
    m2 = N_("ShaderNodeMix"); m2.data_type, m2.blend_type = "RGBA", "MULTIPLY"; m2.inputs[0].default_value = 1.0
    nt.links.new(m1.outputs[2], m2.inputs[6]); nt.links.new(shade_attr(nt), m2.inputs[7])
    return m2.outputs[2]


def bump(nt, b, scale, strength, dist_=0.05, voronoi=False):
    N_ = nt.nodes.new
    tc = N_("ShaderNodeTexCoord")
    t = N_("ShaderNodeTexVoronoi" if voronoi else "ShaderNodeTexNoise"); t.inputs["Scale"].default_value = scale
    nt.links.new(tc.outputs["Object"], t.inputs["Vector"])
    bp = N_("ShaderNodeBump"); bp.inputs["Strength"].default_value = strength; bp.inputs["Distance"].default_value = dist_
    nt.links.new(t.outputs["Distance" if voronoi else "Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])


def leaf_mat(B, name, col, trans, rough=0.45, bump_scale=30.0, veins=False):
    m, nt, b = node_mat(name)
    b.inputs["Roughness"].default_value = max(rough, 0.7); b.inputs["Specular IOR Level"].default_value = 0.03   # grazing-angle specular turns distant foliage into cream sky mirrors
    N_ = nt.nodes.new
    vor = N_("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = bump_scale * 1.3
    nt.links.new(N_("ShaderNodeTexCoord").outputs["Object"], vor.inputs["Vector"])
    bw = N_("ShaderNodeRGBToBW"); nt.links.new(vor.outputs["Color"], bw.inputs[0])
    mr = N_("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.55; mr.inputs["To Max"].default_value = 1.3
    nt.links.new(bw.outputs[0], mr.inputs[0])
    cc = N_("ShaderNodeCombineColor")
    for c_ in ("Red", "Green", "Blue"):
        nt.links.new(mr.outputs[0], cc.inputs[c_])
    cm = N_("ShaderNodeMix"); cm.data_type, cm.blend_type = "RGBA", "MULTIPLY"; cm.inputs[0].default_value = 1.0
    nt.links.new(tint(nt, col, 0.25, 4.0, shade=not veins), cm.inputs[6]); nt.links.new(cc.outputs[0], cm.inputs[7])
    base_out = cm.outputs[2]
    if veins:
        def mth(op, a=None, c=None, clamp=False):
            n_ = N_("ShaderNodeMath"); n_.operation = op; n_.use_clamp = clamp
            for i, v in enumerate((a, c)):
                if isinstance(v, (int, float)):
                    n_.inputs[i].default_value = v
                elif v is not None:
                    nt.links.new(v, n_.inputs[i])
            return n_.outputs[0]
        sp = N_("ShaderNodeSeparateColor"); nt.links.new(shade_attr(nt), sp.inputs[0])
        x = mth("SUBTRACT", sp.outputs["Green"], 0.5); y = sp.outputs["Blue"]
        ang = mth("ARCTAN2", x, y); rr = mth("SQRT", mth("ADD", mth("MULTIPLY", x, x), mth("MULTIPLY", y, y)))
        cs = mth("COSINE", mth("MULTIPLY", ang, 2 * math.pi / 0.611))
        vein = mth("MULTIPLY", mth("DIVIDE", mth("SUBTRACT", cs, 0.78), 0.2, clamp=True), mth("SUBTRACT", 1.0, mth("DIVIDE", mth("SUBTRACT", rr, 0.55), 0.4, clamp=True)))
        gain = N_("ShaderNodeCombineColor")
        for c_ in ("Red", "Green", "Blue"):
            nt.links.new(mth("MULTIPLY", sp.outputs["Red"], mth("ADD", 1.0, mth("MULTIPLY", vein, 0.9))), gain.inputs[c_])
        vm = N_("ShaderNodeMix"); vm.data_type, vm.blend_type = "RGBA", "MULTIPLY"; vm.inputs[0].default_value = 1.0
        nt.links.new(base_out, vm.inputs[6]); nt.links.new(gain.outputs[0], vm.inputs[7]); base_out = vm.outputs[2]
        bp = N_("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.6; bp.inputs["Distance"].default_value = 0.004
        nt.links.new(vein, bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    nt.links.new(base_out, b.inputs["Base Color"])
    if not veins:
        bump(nt, b, bump_scale, 0.2, voronoi=True)
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tcol = tint(nt, trans, 0.2, 4.0, shade=not veins)
    if veins:
        sp2 = N_("ShaderNodeSeparateColor"); nt.links.new(shade_attr(nt), sp2.inputs[0]); g2 = N_("ShaderNodeCombineColor")
        for c_ in ("Red", "Green", "Blue"):
            nt.links.new(sp2.outputs["Red"], g2.inputs[c_])
        tm = N_("ShaderNodeMix"); tm.data_type, tm.blend_type = "RGBA", "MULTIPLY"; tm.inputs[0].default_value = 1.0
        nt.links.new(tcol, tm.inputs[6]); nt.links.new(g2.outputs[0], tm.inputs[7]); tcol = tm.outputs[2]
    nt.links.new(tcol, tr.inputs["Color"])
    mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.45   # translucency: low sun glows through the canopy
    nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    B.hazify(m, HAZE_L)
    return m


def simple_mat(B, name, col, rough, var=0.25, scale=6.0, metal=0.0, shade=True, bump_s=None, spec=0.3):
    m, nt, b = node_mat(name)
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = spec
    nt.links.new(tint(nt, col, var, scale, shade), b.inputs["Base Color"])
    if bump_s:
        bump(nt, b, *bump_s)
    B.hazify(m, HAZE_L)
    return m


def grass_mat(B):
    """Blades: the Shade attribute is the blade colour; backlit blades glow through a translucent lobe."""
    m, nt, b = node_mat("VineGrass")
    b.inputs["Roughness"].default_value = 0.6; b.inputs["Specular IOR Level"].default_value = 0.08
    sh = shade_attr(nt)
    nt.links.new(sh, b.inputs["Base Color"])
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    br = nt.nodes.new("ShaderNodeMix"); br.data_type, br.blend_type = "RGBA", "MULTIPLY"; br.inputs[0].default_value = 1.0
    br.inputs[7].default_value = (3.0, 3.4, 1.4, 1); nt.links.new(sh, br.inputs[6])
    nt.links.new(br.outputs[2], tr.inputs["Color"])
    mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.45
    nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    B.hazify(m, HAZE_L)
    return m


def grape_mat(B):
    m = simple_mat(B, "VineGrape", (1, 1, 1), 0.45, 0.08, 8.0, spec=0.35)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Sheen Weight"].default_value = 0.5; b.inputs["Sheen Roughness"].default_value = 0.4   # waxy bloom
    b.inputs["Subsurface Weight"].default_value = 0.3; b.inputs["Subsurface Radius"].default_value = (0.6, 0.9, 0.2)
    return m


def wood_mat(B):
    m, nt, b = node_mat("VineWood")
    b.inputs["Roughness"].default_value = 0.8; b.inputs["Specular IOR Level"].default_value = 0.2
    N_ = nt.nodes.new
    tc = N_("ShaderNodeTexCoord"); mp = N_("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (40, 40, 3)   # grain along Z
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nz = N_("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 6
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    cr = N_("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (0.05, 0.042, 0.035, 1); cr.color_ramp.elements[1].color = (0.19, 0.17, 0.145, 1)   # old chestnut, weathered grey-brown
    nt.links.new(nz.outputs["Fac"], cr.inputs[0])
    sp_ = N_("ShaderNodeSeparateColor"); nt.links.new(shade_attr(nt), sp_.inputs[0])
    ft = N_("ShaderNodeMath"); ft.operation = "MULTIPLY"; ft.use_clamp = True; ft.inputs[1].default_value = 5.0; nt.links.new(sp_.outputs["Red"], ft.inputs[0])   # foot: dark over the lowest ~0.4 m
    fm = N_("ShaderNodeMix"); fm.data_type = "RGBA"; fm.inputs[7].default_value = (1, 1, 1, 1); fm.inputs[6].default_value = (0.10, 0.075, 0.05, 1)   # soil splash
    nt.links.new(ft.outputs[0], fm.inputs[0])
    wm_ = N_("ShaderNodeMix"); wm_.data_type, wm_.blend_type = "RGBA", "MULTIPLY"; wm_.inputs[0].default_value = 1.0
    nt.links.new(cr.outputs[0], wm_.inputs[6]); nt.links.new(fm.outputs[2], wm_.inputs[7]); nt.links.new(wm_.outputs[2], b.inputs["Base Color"])
    bp = N_("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.6; bp.inputs["Distance"].default_value = 0.01
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    B.hazify(m, HAZE_L)
    return m


def ground_mat(B):
    """Row-aware ground. Vertex attribute 'VG': R = metres across the alley from the row on its left, G = metres along, B = far-LOD ramp,
    A = row pitch."""
    m, nt, b = node_mat("VineGround")
    b.inputs["Roughness"].default_value = 1.0; b.inputs["Specular IOR Level"].default_value = 0.0   # any specular mirrors the sky at grazing angles
    N_ = nt.nodes.new
    def math_(op, a=None, c=None, d=None, clamp=False):
        n_ = N_("ShaderNodeMath"); n_.operation = op; n_.use_clamp = clamp
        for i, v in enumerate((a, c, d)):
            if isinstance(v, (int, float)):
                n_.inputs[i].default_value = v
            elif v is not None:
                nt.links.new(v, n_.inputs[i])
        return n_.outputs[0]
    def sstep(x, lo, hi):
        t = math_("DIVIDE", math_("SUBTRACT", x, lo), hi - lo, clamp=True)
        return math_("MULTIPLY", math_("MULTIPLY", t, t), math_("SUBTRACT", 3.0, math_("MULTIPLY", t, 2.0)))
    at = N_("ShaderNodeAttribute"); at.attribute_name = "VG"
    sp = N_("ShaderNodeSeparateColor"); nt.links.new(at.outputs["Color"], sp.inputs[0])
    R, G, Bf, pitch = sp.outputs["Red"], sp.outputs["Green"], sp.outputs["Blue"], at.outputs["Alpha"]
    d0 = math_("MINIMUM", R, math_("SUBTRACT", pitch, R))                      # distance to the nearest row line
    c = math_("ABSOLUTE", math_("SUBTRACT", R, math_("MULTIPLY", pitch, 0.5)))  # distance from the alley centre
    tc0 = N_("ShaderNodeTexCoord"); en = N_("ShaderNodeTexNoise"); en.inputs["Scale"].default_value = 5.0; en.inputs["Detail"].default_value = 4
    nt.links.new(tc0.outputs["Object"], en.inputs["Vector"])
    d = math_("ADD", d0, math_("MULTIPLY", math_("SUBTRACT", en.outputs["Fac"], 0.5), 0.25))   # irregular edge
    under = math_("SUBTRACT", 1.0, sstep(d, 0.30, 0.345))                      # bare tilled strip under the vines, crisp edge
    track = math_("MULTIPLY", math_("SUBTRACT", 1.0, sstep(math_("ABSOLUTE", math_("SUBTRACT", c, 0.72)), 0.06, 0.20)), 0.8)   # wheel tracks 1.44 m apart
    tc = N_("ShaderNodeTexCoord")
    def noise(scale, detail=4):
        n_ = N_("ShaderNodeTexNoise"); n_.inputs["Scale"].default_value = scale; n_.inputs["Detail"].default_value = detail
        nt.links.new(tc.outputs["Object"], n_.inputs["Vector"])
        return n_.outputs["Fac"]
    patch, fine = noise(0.12), noise(14.0, 3)
    def mix(a, c_, f):
        n_ = N_("ShaderNodeMix"); n_.data_type = "RGBA"
        n_.inputs[6].default_value, n_.inputs[7].default_value = (*a, 1), (*c_, 1)
        nt.links.new(f, n_.inputs[0]); return n_
    grass = mix((0.075, 0.105, 0.016), (0.25, 0.18, 0.045), math_("MULTIPLY", math_("SUBTRACT", patch, 0.25), 2.0, clamp=True))   # green with dry-straw patches
    fv = math_("ADD", 0.7, math_("MULTIPLY", fine, 0.6))
    gv = N_("ShaderNodeMix"); gv.data_type, gv.blend_type = "RGBA", "MULTIPLY"; gv.inputs[0].default_value = 1.0
    gc = N_("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        nt.links.new(fv, gc.inputs[ch])
    nt.links.new(gc.outputs[0], gv.inputs[7])
    soil = mix((0.17, 0.105, 0.05), (0.26, 0.17, 0.08), fine)
    # scanned (ambientCG CC0) clay soil with stones for the under-vine strip and the wheel tracks, scanned lawn for the alleys
    tg, ts = fetch_acg(ACG["grass"]), fetch_acg(ACG["soil"])
    mp = N_("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.5, 0.5, 0.5); nt.links.new(tc.outputs["Object"], mp.inputs[0])
    def tex(path, noncolor=False):
        n_ = B.img_node(nt, path, noncolor); n_.projection = "FLAT"; nt.links.new(mp.outputs[0], n_.inputs[0]); return n_
    g_col, s_col = tex(tg["Color"]), tex(ts["Color"])
    cam0 = N_("ShaderNodeCameraData")
    fd = math_("DIVIDE", math_("SUBTRACT", cam0.outputs["View Distance"], 70.0), 300.0, clamp=True)   # texture detail fades to its mean colour before it can alias
    def to_mean(col_sock, mean):
        n_ = N_("ShaderNodeMix"); n_.data_type = "RGBA"; n_.inputs[7].default_value = (*mean, 1)
        nt.links.new(fd, n_.inputs[0]); nt.links.new(col_sock, n_.inputs[6]); return n_.outputs[2]
    dry = mix((1.0, 1.0, 1.0), (3.0, 2.0, 0.6), math_("MULTIPLY", math_("SUBTRACT", patch, 0.3), 2.5, clamp=True))   # sun-dried straw patches
    gm = N_("ShaderNodeMix"); gm.data_type, gm.blend_type = "RGBA", "MULTIPLY"; gm.inputs[0].default_value = 1.0
    nt.links.new(g_col.outputs["Color"], gm.inputs[6]); nt.links.new(dry.outputs[2], gm.inputs[7])
    grass_tex = to_mean(gm.outputs[2], (0.07, 0.10, 0.025))
    sw = N_("ShaderNodeMix"); sw.data_type, sw.blend_type = "RGBA", "MULTIPLY"; sw.inputs[0].default_value = 1.0; sw.inputs[7].default_value = (1.35, 1.0, 0.62, 1)   # warm the clay towards (0.18, 0.13, 0.08)
    nt.links.new(s_col.outputs["Color"], sw.inputs[6])
    soil_tex = to_mean(sw.outputs[2], (0.20, 0.13, 0.06))
    g_nrm, s_nrm = N_("ShaderNodeNormalMap"), N_("ShaderNodeNormalMap")
    nt.links.new(tex(tg["NormalGL"], True).outputs["Color"], g_nrm.inputs["Color"]); nt.links.new(tex(ts["NormalGL"], True).outputs["Color"], s_nrm.inputs["Color"])
    g_nrm.inputs["Strength"].default_value = s_nrm.inputs["Strength"].default_value = 0.8
    nt.links.new(grass_tex, gv.inputs[6])
    c_tr = N_("ShaderNodeMix"); c_tr.data_type = "RGBA"
    nt.links.new(track, c_tr.inputs[0]); nt.links.new(gv.outputs[2], c_tr.inputs[6]); nt.links.new(soil_tex, c_tr.inputs[7])
    c_un = N_("ShaderNodeMix"); c_un.data_type = "RGBA"
    nt.links.new(under, c_un.inputs[0]); nt.links.new(c_tr.outputs[2], c_un.inputs[6]); nt.links.new(soil_tex, c_un.inputs[7])
    # far LOD: canopy stripe painted on the ground, then fade to the mean colour
    band = math_("MULTIPLY", Bf, math_("SUBTRACT", 1.0, sstep(d, 0.20, 0.34)))
    c_bd = mix((0, 0, 0), (0.028, 0.06, 0.011), band); nt.links.new(c_un.outputs[2], c_bd.inputs[6])
    cam = N_("ShaderNodeCameraData")
    fade = math_("MULTIPLY", Bf, math_("DIVIDE", math_("SUBTRACT", cam.outputs["View Distance"], 800.0), 1200.0, clamp=True))
    c_fd = mix((0, 0, 0), (0.075, 0.095, 0.022), fade); nt.links.new(c_bd.outputs[2], c_fd.inputs[6])
    ve = N_("ShaderNodeAttribute"); ve.attribute_name = "VE"
    c_ed = mix((0, 0, 0), (0.27, 0.20, 0.065), ve.outputs["Fac"]); nt.links.new(c_fd.outputs[2], c_ed.inputs[6])   # blend into the Terrain meadow at the row ends
    nt.links.new(c_ed.outputs[2], b.inputs["Base Color"])
    tp = N_("ShaderNodeBsdfTransparent"); mxa = N_("ShaderNodeMixShader")   # sheet dissolves into the Terrain at the row ends
    nt.links.new(ve.outputs["Fac"], mxa.inputs[0]); nt.links.new(b.outputs[0], mxa.inputs[1]); nt.links.new(tp.outputs[0], mxa.inputs[2])
    nt.links.new(mxa.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    bp = N_("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.4; bp.inputs["Distance"].default_value = 0.04
    nm = N_("ShaderNodeMix"); nm.data_type = "VECTOR"   # soil normals where the soil shows, lawn normals elsewhere
    nt.links.new(math_("MAXIMUM", under, track, clamp=True), nm.inputs[0]); nt.links.new(g_nrm.outputs[0], nm.inputs[4]); nt.links.new(s_nrm.outputs[0], nm.inputs[5])
    dsp = N_("ShaderNodeMix"); dsp.data_type = "FLOAT"   # scan displacement used as bump height (soil clods, grass relief)
    nt.links.new(math_("MAXIMUM", under, track, clamp=True), dsp.inputs[0])
    nt.links.new(tex(tg["Displacement"], True).outputs["Color"], dsp.inputs[2]); nt.links.new(tex(ts["Displacement"], True).outputs["Color"], dsp.inputs[3])
    bm = N_("ShaderNodeBump"); bm.inputs["Strength"].default_value = 0.8; bm.inputs["Distance"].default_value = 0.05
    nt.links.new(dsp.outputs[0], bm.inputs["Height"]); nt.links.new(nm.outputs[1], bm.inputs["Normal"])
    nt.links.new(bm.outputs["Normal"], b.inputs["Normal"])
    B.hazify(m, HAZE_L)
    return m


# ---------------------------------------------------------------------------------------------- build
_STATE = {}


def _H(u, v, dip=True):
    """Ground height at plan (u out from the window wall, v lateral): hills.terrain_height when `--ext hills` ran first, else the built-in."""
    h = _STATE.get("hills")
    if h is None:
        return _STATE["B"].terrain_h(u, v, dip=dip)
    return h.terrain_height(_STATE["x0"] - np.asarray(u, float), np.asarray(v, float))


def apply(B, room, el, az):
    rng = np.random.default_rng(15)
    ext = [e for e in (sys.argv[sys.argv.index("--ext") + 1].split(",") if "--ext" in sys.argv else [])]
    if "hills" in ext and ext.index("hills") > ext.index("vineyard") and not hasattr(sys.modules.get("hills"), "terrain_height"):
        # `--ext ...,vineyard,hills,...`: the rows need hills' ground, so apply hills now and turn its later call into a no-op
        import hills
        hills.apply(B, room, el, az)
        hills.apply = lambda *a_, **k_: print("hills: already applied by vineyard.py", flush=True)
        print("ext hills (applied by vineyard)", flush=True)
    _STATE.update(B=B, x0=-B.RX / 2 - B.WALL_T, hills=sys.modules.get("hills") if hasattr(sys.modules.get("hills"), "terrain_height") else None)
    B.VINE_U0 = MEADOW_U   # build.in_vine() / the meadow's vine-edge fade follow the real first row
    print("vineyard ground:", "hills.terrain_height" if _STATE["hills"] else "built-in terrain_h", flush=True)
    if "VineRows" in bpy.data.objects:   # built-in rows (already gone when hills ran first)
        bpy.data.objects.remove(bpy.data.objects["VineRows"], do_unlink=True)
        bpy.data.materials.remove(bpy.data.materials["Vine"])
    if "Terrain" in bpy.data.objects:    # built-in Terrain only: hills replaces it
        col = bpy.data.objects["Terrain"].data.color_attributes["Col"]
        col.data.foreach_set("color", np.zeros(len(col.data) * 4))   # alpha 0: Terrain's own stripes off

    if os.environ.get("VINE_PROFILE"):   # ground profile along the window axis and what the camera (eye above the sill) can see of it
        uu = np.array([10, 15, 20, 25, 30, 40, 50, 70, 100, 150, 200, 300, 500, 800, 1200.0])
        zz = _H(uu, 0.45 + 0 * uu); eye = float(os.environ.get("EYE_Z", 1.35)); eye0 = eye + B.HOUSE_Z * 0 - 0.0 
        ang = np.degrees(np.arctan2(zz - eye, uu + 3.15)); vis = ang >= np.maximum.accumulate(np.concatenate([[-90], ang[:-1]])) - 1e-9
        eye0 = float(os.environ.get("EYE_Z", 1.35)) + 0.0; ths = np.radians(np.arange(-26, 27, 4.0)); us = np.array([24, 35, 50, 70, 100, 140, 200, 300, 450, 700, 1000.0])
        print("VIEWSHED rows u, cols bearing", np.degrees(ths).astype(int).tolist())
        for th_ in ths[:0]: pass
        U_ = np.linspace(10, 1200, 800)
        for u in us:
            row = []
            for th_ in ths:
                rr_ = u + 3.15
                uu_ = rr_ * np.cos(th_) - 3.15; vv_ = 0.45 + rr_ * np.sin(th_)
                ray_u = np.linspace(10, u, 60)
                rz = _H(ray_u * np.cos(th_), 0.45 + (ray_u + 3.15) * np.sin(th_))
                ang_all = np.arctan2(rz - eye0, ray_u + 3.15)
                z0 = float(_H(uu_, vv_)); e = 1.0
                gz = (_H(uu_ + e, vv_) - _H(uu_ - e, vv_)) / (2 * e)
                row.append((round(z0, 0), int(np.degrees(np.arctan(abs(gz)))), "V" if (np.arctan2(z0 - eye0, rr_) >= ang_all.max() - 1e-6) else "."))
            print("u", int(u), row, flush=True)
        print("PROFILE u z angle visible:", [(int(u), round(float(z), 1), round(float(a_), 1), bool(v_)) for u, z, a_, v_ in zip(uu, zz, ang, vis)], flush=True)
    parcels = layout(B, rng)
    for p in parcels:   # polylines with z
        PP = p["PP"]; p["Z"] = _H(PP[..., 0], PP[..., 1])
        p["R"] = dist(PP)
    mats = dict(
        leaf=leaf_mat(B, "VineLeaf", (0.022, 0.048, 0.02), (0.07, 0.13, 0.05), veins=True),   # in-image canopy was yellow-olive (0.16,0.19,0.02): greener albedo, translucency carries the warmth only on lit edges
        hedge=leaf_mat(B, "VineHedge", (0.012, 0.04, 0.01), (0.02, 0.07, 0.015), rough=0.55, bump_scale=50.0),
        grape=grape_mat(B),
        wood=wood_mat(B),
        wire=simple_mat(B, "VineWire", (0.14, 0.125, 0.115), 0.7, 0.2, 3.0, metal=0.0, shade=False, spec=0.0),   # no sky mirror: wires read as dark aged iron
        shoot=simple_mat(B, "VineShoot", (0.045, 0.075, 0.02), 0.85, 0.25, 30.0, shade=False, spec=0.0),
        trunk=simple_mat(B, "VineTrunk", (0.10, 0.075, 0.055), 0.85, 0.3, 30.0, shade=False, spec=0.0),
        rose=leaf_mat(B, "VineRoseLeaf", (0.025, 0.07, 0.012), (0.05, 0.12, 0.01), veins=True),
        flower=simple_mat(B, "VineRoseFlower", (1, 1, 1), 0.5, 0.05, 5.0, spec=0.4),
        leafy=leaf_mat(B, "VineLeafYellow", (0.11, 0.10, 0.012), (0.24, 0.22, 0.03), veins=True),   # mid-July: a few older leaves yellowing
        ground=ground_mat(B),
        grass=grass_mat(B),
        clod=simple_mat(B, "VineClod", (0.20, 0.13, 0.075), 0.95, 0.25, 40.0, spec=0.1),
    )
    G, H, Lf, Gr, Tr, Po, Wi, Ro, Fl, Gs, Cl, Ly, Sh = (Acc() for _ in range(13))

    # ---- ground strips (one quad per alley and sample, vertices duplicated for the across coordinate)
    gv, gc, gf, ge = [], [], [], []
    ng = 0
    for p in parcels:
        PP, Z, view, R = p["PP"], p["Z"], p["view"], p["R"]
        nk, ni = view.shape
        ref_r = R[nk // 2]
        I = stride_idx(0, ni - 1, ref_r, [(60, 2), (250, 4), (1e9, 10)])
        ok = view[:, I]
        valid = ok[:-1, :-1] & ok[:-1, 1:] & ok[1:, :-1] & ok[1:, 1:]
        valid = valid[:, :]  # (nk-1, len(I)-1)
        # vertices: (nk-1, len(I), 2) -> left row k (across 0) and right row k+1 (across pitch)
        L, Rr = PP[:-1][:, I], PP[1:][:, I]
        lift = lambda r: 0.03 + 0.0003 * r
        zl = Z[:-1][:, I] + lift(R[:-1][:, I]); zr = Z[1:][:, I] + lift(R[1:][:, I])
        V = np.stack([to_room(B, L[..., 0], L[..., 1], zl), to_room(B, Rr[..., 0], Rr[..., 1], zr)], 2)   # (nk-1, ni', 2, 3)
        far = np.clip((R[:-1][:, I] - FAR_R) / 100.0, 0, 1)
        along = np.broadcast_to(p["s"][I][None], far.shape)
        rl = (p["real"][:-1][:, I] & p["real"][1:][:, I])
        ef = np.zeros(far.shape)
        sI = p["s"][I]
        for kk in range(far.shape[0]):
            for (a0, a1) in runs(rl[kk]):
                ef[kk, a0:a1 + 1] = 1 - np.clip(np.minimum(sI[a0:a1 + 1] - sI[a0], sI[a1] - sI[a0:a1 + 1]) / 7.0, 0, 1)
        ge.append(np.repeat(ef[:, :, None], 2, 2).reshape(-1))
        C = np.zeros(V.shape[:3] + (4,))
        C[:, :, 1, 0] = p["pitch"]; C[..., 1] = along[..., None]; C[..., 2] = far[..., None]; C[..., 3] = p["pitch"]
        idx = np.arange(V.shape[0] * V.shape[1] * 2).reshape(V.shape[:3])
        q = np.stack([idx[:, :-1, 0], idx[:, 1:, 0], idx[:, 1:, 1], idx[:, :-1, 1]], -1)[valid]
        gv.append(V.reshape(-1, 3)); gc.append(C.reshape(-1, 4)); gf.append(q + ng); ng += V.size // 3
    GV = np.concatenate(gv); GF = np.concatenate(gf)
    assert len(GF) > 0
    me = B.mesh_from("VineRows_Ground", GV.tolist(), GF.tolist(), smooth=True)
    at = me.color_attributes.new("VG", "FLOAT_COLOR", "POINT"); at.data.foreach_set("color", np.concatenate(gc).ravel())
    at2 = me.color_attributes.new("VE", "FLOAT_COLOR", "POINT"); ev = np.concatenate(ge)
    at2.data.foreach_set("color", np.stack([ev, ev, ev, np.ones_like(ev)], 1).ravel())
    go = B.new_obj("VineRows_Ground", me, room); go.data.materials.append(mats["ground"])
    print(f"  ground: {len(GV)} verts {len(GF)} quads", flush=True)

    # ---- per-row geometry
    nrow = nplant = nend = 0
    for p in parcels:
        PP, Z, view, real, R = p["PP"], p["Z"], p["view"], p["real"], p["R"]
        nk, ni = view.shape
        for k in range(nk):
            for (r0, r1) in runs(real[k]):
                sub = view[k, r0:r1 + 1]
                for (s0, s1) in runs(sub):
                    i0, i1 = r0 + s0, r0 + s1
                    if i1 - i0 < 8:
                        continue
                    nrow += 1
                    start_real, end_real = i0 == r0, i1 == r1
                    rr = R[k, i0:i1 + 1]
                    xyz = lambda idx, h=0.0: to_room(B, PP[k, idx, 0], PP[k, idx, 1], Z[k, idx] + h)
                    # hedge core: only beyond the leaf-instanced zone (no smooth wall up close)
                    ih_all = stride_idx(i0, i1, rr, [(300, 1), (500, 2), (1e9, 4)] if FINAL else [(100, 1), (300, 3), (1e9, 6)])
                    ih = ih_all                                  # full list kept for wires and cordon
                    for (c0, c1) in runs(dist(PP[k, ih_all]) >= NEAR_R):
                      if c1 - c0 < 2:
                        continue
                      ih_c = ih_all[c0:c1 + 1]
                      P3 = np.stack([PP[k, ih_c, 0], PP[k, ih_c, 1], Z[k, ih_c]], 1)
                      Tg = np.gradient(P3[:, :2], axis=0); Tg /= np.linalg.norm(Tg, axis=1, keepdims=True)
                      Nn = np.stack([-Tg[:, 1], Tg[:, 0]], 1)
                      m = len(ih_c)
                      sm = lambda w: np.convolve(rng.standard_normal(m + 8), np.ones(5) / 5, "same")[4:-4] * w
                      wj = np.clip(1 + sm(0.5), 0.75, 1.25)
                      hj = 1.68 + np.clip(sm(0.2), -0.08, 0.08)
                      dead = rng.random(m) < 0.10; hj[dead] = 1.3 + rng.uniform(0, 0.3, dead.sum())   # gaps 10%
                      lat = PROF[:, 0][None] * wj[:, None]
                      hh = np.where(PROF[:, 1][None] > 1.65, hj[:, None], PROF[:, 1][None])
                      u_ = P3[:, 0, None] + lat * Nn[:, 0, None]; v_ = P3[:, 1, None] + lat * Nn[:, 1, None]
                      Vh = to_room(B, u_, v_, P3[:, 2, None] + hh).reshape(-1, 3)
                      NP_ = len(PROF)
                      j = np.arange(NP_); j2 = (j + 1) % NP_
                      q = np.stack([j, j2, NP_ + j2, NP_ + j], -1)[None] + (np.arange(m - 1) * NP_)[:, None, None]
                      shade = np.tile(0.75 + 0.5 * (PROF[:, 1] - 0.6) / 1.3, m)[:, None] * (0.85 + 0.3 * rng.random((m * NP_, 1)))
                      caps = np.stack([np.arange(NP_), (m - 1) * NP_ + np.arange(NP_)])
                      H.add(Vh, [q, caps], np.repeat(shade, 3, 1))
                    # plants along the row at ~0.9 m (arclength resample)
                    pts = np.stack([PP[k, i0:i1 + 1, 0], PP[k, i0:i1 + 1, 1]], 1)
                    cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
                    tl = np.gradient(pts, axis=0); tl /= np.linalg.norm(tl, axis=1, keepdims=True)
                    near = rr.min() < NEAR_R + 30
                    if rr.min() < POST_R:
                        sp = np.concatenate([[0], np.cumsum(rng.uniform(5.2, 5.8, int(cl[-1] / 5.2) + 1))]); sp = sp[sp < cl[-1]]
                        sp = np.unique(np.concatenate([sp, [cl[-1]]]))
                        pu = np.interp(sp, cl, pts[:, 0]); pv = np.interp(sp, cl, pts[:, 1])
                        pz = _H(pu, pv)
                        keep = dist(np.stack([pu, pv], 1)) < POST_R
                        mid = np.ones(len(sp), bool); mid[0] = not start_real; mid[-1] = not end_real   # real ends get end posts below
                        sel = keep & mid
                        base = to_room(B, pu[sel], pv[sel], pz[sel] - 0.15)
                        V, F = prisms(base, np.array([0, 0, 1.0]) + rng.normal(0, 0.035, (len(base), 3)), rng.uniform(0.04, 0.05, len(base)), rng.uniform(2.05, 2.2, len(base)), seg=PSEG)   # leaning, uneven posts
                        Po.add(V, F, pc(V, PSEG))
                        for flag, ie, sgn in ((start_real, 0, -1), (end_real, len(sp) - 1, 1)):
                            if not flag or dist(np.array([[pu[ie], pv[ie]]]))[0] > POST_R:
                                continue
                            nend += 1
                            tdir = np.array([np.interp(sp[ie], cl, tl[:, 0]), np.interp(sp[ie], cl, tl[:, 1])]) * sgn   # outward
                            top = np.array([pu[ie], pv[ie], pz[ie]])
                            out3 = np.array([tdir[0], tdir[1], 0.0])
                            b0 = to_room(B, top[0], top[1], top[2] - 0.2)
                            ax = np.array([-out3[0], out3[1], 0.0])   # room x = -u
                            ax = ax * math.sin(math.radians(12)) + np.array([0, 0, math.cos(math.radians(12))])
                            V, F = prisms(b0, ax, 0.065, 2.35, seg=7)
                            Po.add(V, F, pc(V, 7))
                            gnd = to_room(B, top[0] + tdir[0] * 2.6, top[1] + tdir[1] * 2.6, _H(top[0] + tdir[0] * 2.6, top[1] + tdir[1] * 2.6))
                            stm = to_room(B, top[0] + tdir[0] * 1.7, top[1] + tdir[1] * 1.7, _H(top[0] + tdir[0] * 1.7, top[1] + tdir[1] * 1.7))
                            hi = b0 + ax * 1.75                              # strut meets the post
                            V, F = prisms(stm - np.array([0, 0, 0.05]), hi - stm, 0.04, np.linalg.norm(hi - stm), seg=5)
                            Po.add(V, F, pc(V, 5))
                            wtop = b0 + ax * 2.2                            # anchor wire: post head -> ground anchor
                            Vw, Fw = tube(np.linspace(wtop, gnd, 8), 0.004)
                            Wi.add(Vw, Fw, 1.0)
                            dw = (wtop - gnd) / np.linalg.norm(wtop - gnd)   # ground anchor stake in line with the wire
                            Va_, Fa_ = prisms(gnd - dw * 0.25, dw, 0.03, 0.55, seg=5); Po.add(Va_, Fa_, pc(Va_, 5))
                            # rose bush beside the end post
                            c = np.array([top[0] + tdir[0] * 0.6, top[1] + tdir[1] * 0.6, 0.0]) + np.array([-tdir[1], tdir[0], 0.0]) * 0.45
                            c[2] = _H(c[0], c[1])
                            if dist(c[None, :2])[0] < 350:
                                nc = 10                                   # arching canes, compound leaves along them, flowers at the tips
                                ang_ = rng.uniform(0, 2 * np.pi, nc)
                                dirs = np.stack([np.cos(ang_), np.sin(ang_), 0 * ang_], 1)
                                tt_ = np.linspace(0, 1, 7)[None, :, None]
                                reach = rng.uniform(0.35, 0.6, (nc, 1, 1)); hmax = rng.uniform(0.7, 1.0, (nc, 1, 1))
                                base = to_room(B, c[0], c[1], c[2] + 0.02)
                                PC = base + dirs[:, None] * (reach * tt_) + np.array([0, 0, 1.0]) * (hmax * (1.6 * tt_ - 0.9 * tt_ ** 2) * 0.62)
                                Vc, Fc = tubes(PC, 0.006, seg=4)
                                Tr.add(Vc, Fc, 1.0)
                                nodes = PC[:, 2:].reshape(-1, 3)                       # 5 nodes per cane, 3 leaflets each
                                nodes3 = np.repeat(nodes, 3, 0) + 0.03 * rng.standard_normal((len(nodes) * 3, 3))
                                out3_ = np.repeat(np.repeat(dirs, 5, 0), 3, 0) * 0.6 + np.array([0, 0, 0.7]) + 0.6 * rng.standard_normal((len(nodes3), 3))
                                Vl, Flf, cl_ = leaves(nodes3, out3_, rng.uniform(0.04, 0.065, len(nodes3)), rng, (0.7 + 0.5 * rng.random((len(nodes3), 1))).repeat(3, 1))
                                Ro.add(Vl, Flf, cl_)
                                tips = PC[:, -1]
                                nfl = nc
                                cols = np.array([(0.30, 0.01, 0.03), (0.5, 0.05, 0.10), (0.65, 0.3, 0.36)])[rng.integers(0, 3, nfl)]
                                Vf, Ff = prisms(tips, np.array([0, 0, 1.0]) + 0.4 * rng.standard_normal((nfl, 3)), 0.014, 0.035, seg=8, taper=1.9)   # open cup
                                Fl.add(Vf, Ff, np.repeat(cols, 16, 0))
                                Vf2, Ff2 = prisms(tips + np.array([0, 0, 0.012]), np.array([0, 0, 1.0]), 0.018, 0.02, seg=8, taper=0.6)             # outer petals
                                Fl.add(Vf2, Ff2, np.repeat(cols * 0.8, 16, 0))
                    # wires
                    if rr.min() < WIRE_R:
                        iw = ih[dist(PP[k, ih]) < WIRE_R]
                        if len(iw) > 3:
                            for hw in WIRES:
                                W3 = xyz(iw, hw)
                                cw = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(W3, axis=0), axis=1))])
                                x_ = (cw % 5.5) / 5.5
                                W3[:, 2] -= 0.025 * 4 * x_ * (1 - x_)        # catenary-like sag between posts
                                Vw, Fw = tube(W3, 0.003, seg=WSEG)
                                Wi.add(Vw, Fw, 1.0)
                    if rr.min() < 200:   # trunks, one per vine
                        sp = np.arange(0.3, cl[-1], 1.0)
                        tu = np.interp(sp, cl, pts[:, 0]); tv = np.interp(sp, cl, pts[:, 1])
                        kp = dist(np.stack([tu, tv], 1)) < 200
                        V, F = prisms(to_room(B, tu[kp], tv[kp], _H(tu[kp], tv[kp]) - 0.05), np.array([0, 0, 1.0]), 0.03, 0.8, seg=5, taper=0.8)
                        Tr.add(V, F, 1.0)
                    # near LOD: leaves, bunches
                    if near:
                        sp = np.arange(0.3, cl[-1], 0.9)
                        sp = sp + rng.uniform(-0.08, 0.08, len(sp))
                        sp = sp[(sp > 0) & (sp < cl[-1])]
                        pu = np.interp(sp, cl, pts[:, 0]); pv = np.interp(sp, cl, pts[:, 1])
                        keep = dist(np.stack([pu, pv], 1)) < NEAR_R
                        sp, pu, pv = sp[keep], pu[keep], pv[keep]
                        if len(sp) == 0:
                            continue
                        tx = np.interp(sp, cl, tl[:, 0]); ty = np.interp(sp, cl, tl[:, 1])
                        pz = _H(pu, pv)
                        nplant += len(sp)
                        n_ = len(sp)
                        rp = dist(np.stack([pu, pv], 1))
                        NLp = (np.where(rp < 28, 560, 330) * (1.5 if FINAL else 1.0)).astype(int)
                        pi_ = np.repeat(np.arange(n_), NLp); NLt = len(pi_)
                        sm1 = lambda w: np.convolve(rng.standard_normal(n_ + 8), np.ones(5) / 5, "same")[4:-4] * w   # smooth along the row
                        hv = np.clip(sm1(0.25), -0.08, 0.08)[pi_]                    # canopy height varies +-15 cm along the row
                        lean = np.clip(sm1(0.15), -0.06, 0.06)[pi_]                  # slight lean / sag between posts
                        pf = rng.uniform(0.8, 1.2, n_)                               # brightness per plant, not per row
                        thin = rng.random(n_) < 0.15                                 # thin or missing vines
                        side = rng.choice([-1.0, 1.0, 0.0], size=NLt, p=[0.4, 0.4, 0.2])    # 0 = top
                        lat_ = np.where(side == 0, rng.uniform(-0.22, 0.22, NLt), side * np.where(rng.random(NLt) < 0.4, rng.uniform(0.0, 0.17, NLt), rng.uniform(0.17, 0.30, NLt)))   # 40% inside the canopy
                        h0 = rng.uniform(0.62, 1.92, NLt)
                        hgt = np.where(side == 0, rng.uniform(1.75, 1.95, NLt) + hv, 0.62 + (h0 - 0.62) * (1 + hv / 1.3))
                        lat_ = lat_ + lean * (hgt / 1.68)
                        gap = ((side != 0) & (hgt > 0.65) & (hgt < 1.2) & (rng.random(NLt) < 0.6)) | (rng.random(NLt) < 0.10) | (thin[pi_] & (hgt < 1.4) & (rng.random(NLt) < 0.8)) | ((hgt < 0.95) & (rng.random(NLt) < 0.3))   # fruit zone, random gaps, thin vines, thinner low down
                        al = rng.uniform(-0.5, 0.5, NLt)
                        Nx, Ny = -ty[pi_], tx[pi_]
                        u_ = pu[pi_] + tx[pi_] * al + Nx * lat_; v_ = pv[pi_] + ty[pi_] * al + Ny * lat_
                        C = to_room(B, u_, v_, pz[pi_] + hgt)
                        outp = np.stack([-(Nx * side), Ny * side, np.where(side == 0, 1.0, 0.25)], 1) + 0.5 * rng.standard_normal((NLt, 3))
                        kp = ~gap
                        C, outp, side, hgt, lat_k, pf_k = C[kp], outp[kp], side[kp], hgt[kp], lat_[kp], pf[pi_][kp]
                        inner = np.where(np.abs(lat_k) < 0.15, 0.45, 1.0)              # deep shadow inside the canopy
                        sh = ((0.65 + 0.6 * rng.random(len(C))) * pf_k * inner)[:, None].repeat(3, 1) * (0.8 + 0.3 * (hgt[:, None] / 1.9))
                        yel = (rng.random(len(C)) < np.where(hgt < 1.3, 0.07, 0.025))      # older, lower leaves yellow first
                        szl = rng.uniform(0.10, 0.16, len(C))
                        Vl, Flf, cl_ = leaves(C[~yel], outp[~yel], szl[~yel], rng, sh[~yel])
                        Lf.add(Vl, Flf, cl_)
                        Vl, Flf, cl_ = leaves(C[yel], outp[yel], szl[yel], rng, sh[yel])
                        Ly.add(Vl, Flf, cl_)
                        # unruly vertical shoots poking 20-40 cm above the top wire (1.95 m)
                        nu = n_ * 2
                        ui = rng.integers(0, n_, nu)
                        su = to_room(B, pu[ui], pv[ui], pz[ui] + 1.85) + np.stack([ty[ui], tx[ui], 0 * tx[ui]], 1) * rng.uniform(-0.15, 0.15, nu)[:, None]
                        tu = np.linspace(0, 1, 5)[None, :, None]
                        Lu = rng.uniform(0.3, 0.5, nu)[:, None, None]
                        wob = rng.normal(0, 0.12, (nu, 1, 3)) * np.array([1, 1, 0])
                        Pu = su[:, None] + np.array([0, 0, 1.0]) * Lu * tu + wob * tu ** 2
                        Vs2, Fs2 = tubes(Pu, 0.004)
                        Sh.add(Vs2, Fs2, 1.0)
                        lp2 = Pu[:, 2:].reshape(-1, 3)
                        ln2 = np.array([0, 0, 0.8]) + 0.7 * rng.standard_normal((len(lp2), 3))
                        Vl, Flf, cl_ = leaves(lp2, ln2, rng.uniform(0.11, 0.17, len(lp2)), rng, (0.8 + 0.5 * rng.random((len(lp2), 1))).repeat(3, 1))
                        Lf.add(Vl, Flf, cl_)
                        # ---- alley: mown cover crop (real blades, clover and dandelion leaves) and bare tilled clods under the row
                        pitch_ = p["pitch"]
                        gr_n = 100 if FINAL else 36
                        if rp.min() < (95 if FINAL else 85):
                            sel_ = rp < (95 if FINAL else 85)
                            ii = np.where(sel_)[0]
                            NT = int(0.9 * (pitch_ - 0.8) * gr_n)
                            ti = np.repeat(ii, NT); nt_ = len(ti)
                            lat = rng.uniform(0.38, pitch_ - 0.38, nt_); al = rng.uniform(-0.45, 0.45, nt_)
                            keep = ~((np.abs(np.abs(lat - pitch_ / 2) - 0.72) < 0.13) & (rng.random(nt_) < 0.6))   # flattened wheel tracks
                            ti, lat, al = ti[keep], lat[keep], al[keep]; nt_ = len(ti)
                            gu = pu[ti] + tx[ti] * al - ty[ti] * lat; gv_ = pv[ti] + ty[ti] * al + tx[ti] * lat
                            g0 = to_room(B, gu, gv_, _H(gu, gv_))
                            NBL = 6
                            bo = np.repeat(g0, NBL, 0) + rng.normal(0, 0.025, (nt_ * NBL, 3)) * np.array([1, 1, 0])
                            hb = rng.uniform(0.04, 0.12, nt_ * NBL); hb *= np.where(rng.random(nt_ * NBL) < 0.1, 1.8, 1.0)   # a few taller stems
                            phi = rng.uniform(0, 2 * np.pi, nt_ * NBL)
                            dh = np.stack([np.cos(phi), np.sin(phi), 0 * phi], 1); wv = np.stack([-np.sin(phi), np.cos(phi), 0 * phi], 1) * 0.0035
                            up_ = np.array([0, 0, 1.0])
                            bend = hb[:, None] * 0.45 * dh
                            Pb = [bo - wv, bo + wv, bo + up_ * hb[:, None] * 0.55 + bend * 0.35 - wv * 0.8, bo + up_ * hb[:, None] * 0.55 + bend * 0.35 + wv * 0.8, bo + up_ * hb[:, None] + bend]
                            Vg = np.stack(Pb, 1).reshape(-1, 3)
                            dryb = rng.random(nt_) < 0.18
                            cg = np.where(dryb[:, None], np.array([0.21, 0.17, 0.05]), np.array([0.045, 0.10, 0.012])) * rng.uniform(0.7, 1.3, (nt_, 1))
                            cg = np.repeat(cg, NBL, 0)
                            colg = np.stack([cg * 0.45, cg * 0.45, cg * 0.95, cg * 0.95, cg * 1.3], 1).reshape(-1, 3)
                            idg = np.arange(nt_ * NBL)[:, None] * 5
                            Fg = np.concatenate([idg + np.array([0, 1, 3]), idg + np.array([0, 3, 2]), idg + np.array([2, 3, 4])])
                            Gs.add(Vg, [Fg], colg)
                            # clover leaflets and dandelion rosettes, lying on the lawn
                            nw = nt_ // 6
                            wi = rng.integers(0, nt_, nw)
                            wc = to_room(B, gu[wi] + rng.normal(0, 0.1, nw), gv_[wi] + rng.normal(0, 0.1, nw), np.zeros(nw))
                            wc[:, 2] = _H(-(wc[:, 0] + B.RX / 2 + B.WALL_T), wc[:, 1]) + 0.012
                            nlf = 5
                            Cw = np.repeat(wc, nlf, 0); Nw = np.tile([0, 0, 1.0], (nw * nlf, 1)) + 0.45 * rng.standard_normal((nw * nlf, 3))
                            dand = np.repeat(rng.random(nw) < 0.4, nlf)
                            szw = np.where(dand, rng.uniform(0.05, 0.09, nw * nlf), rng.uniform(0.022, 0.034, nw * nlf))
                            Vl, Flf, cl_ = leaves(Cw, Nw, szw, rng, (0.55 + 0.5 * rng.random((len(Cw), 1))).repeat(3, 1))
                            Lf.add(Vl, Flf, cl_)
                            # clods and stones on the bare strip
                            ncl = max(1, int(0.5 * len(ii) * (1.1 if not FINAL else 2.4)))          # clusters of 4: about half the old count
                            ci0 = rng.choice(ii, ncl); cl0 = rng.uniform(-0.45, 0.45, ncl); cs0 = rng.choice([-1.0, 1.0], ncl) * rng.uniform(0.0, 0.3, ncl)
                            nclod = ncl * 4
                            ci = np.repeat(ci0, 4); cl2 = np.repeat(cl0, 4) + rng.normal(0, 0.07, nclod); cs = np.repeat(cs0, 4) + rng.normal(0, 0.05, nclod)
                            cu = pu[ci] + tx[ci] * cl2 - ty[ci] * cs; cv = pv[ci] + ty[ci] * cl2 + tx[ci] * cs
                            rad = np.clip(0.008 + rng.exponential(0.011, nclod), 0.008, 0.05)       # mostly small, a few larger
                            cc_ = to_room(B, cu, cv, _H(cu, cv)) + np.stack([0 * rad, 0 * rad, rad * 0.05], 1)   # half-embedded
                            yaw = rng.uniform(0, 2 * np.pi, nclod)[:, None]
                            P_ = OCT[None] * (1 + 0.3 * rng.standard_normal((nclod, 12, 1))) * (rad[:, None, None] * np.stack([1.0 + 0 * rad, rng.uniform(0.6, 1.2, nclod), 0.38 + 0 * rad], 1)[:, None, :])   # flat, angular
                            Px, Py = P_[..., 0] * np.cos(yaw) - P_[..., 1] * np.sin(yaw), P_[..., 0] * np.sin(yaw) + P_[..., 1] * np.cos(yaw)
                            P_ = np.stack([Px, Py, np.maximum(P_[..., 2], -0.1 * rad[:, None])], -1)
                            Vc = (cc_[:, None] + P_).reshape(-1, 3)
                            Fc = OCT_F[None] + (np.arange(nclod) * 12)[:, None, None]
                            Cl.add(Vc, [Fc], (rng.uniform(0.7, 1.2, (nclod, 1)) * np.where(rng.random((nclod, 1)) < 0.15, 1.5, 1.0)).repeat(3, 1).repeat(12, 0))
                        # bunches hang below the leaf wall, 8-10 per vine, green and tight (pre-veraison); berries when close
                        nb = n_ * 9
                        bi = rng.integers(0, n_, nb)
                        bl = rng.choice([-1.0, 1.0], nb) * rng.uniform(0.2, 0.3, nb)
                        bu = pu[bi] - ty[bi] * bl + tx[bi] * rng.uniform(-0.4, 0.4, nb)
                        bv = pv[bi] + tx[bi] * bl + ty[bi] * rng.uniform(-0.4, 0.4, nb)
                        top = to_room(B, bu, bv, pz[bi] + rng.uniform(0.78, 0.95, nb))
                        BL = rng.uniform(0.12, 0.2, nb)
                        purple = np.zeros(nb, bool)   # 19 July: pre-veraison, all green
                        bc = np.where(purple[:, None], np.array([0.06, 0.04, 0.05]), np.array([0.05, 0.10, 0.018])) * rng.uniform(0.8, 1.2, (nb, 1))
                        nr_ = np.where(dist(np.stack([bu, bv], 1)) < (40 if FINAL else 30))[0]
                        fr_ = np.setdiff1d(np.arange(nb), nr_)     # cones only where berries are too small to draw
                        if len(fr_):
                            V, F = prisms(top[fr_] - np.array([0, 0, 1.0]) * BL[fr_, None], np.array([0, 0, 1.0]) + rng.standard_normal((len(fr_), 3)) * 0.1, 0.006, BL[fr_], seg=6, taper=4.0)
                            Gr.add(V, F, (bc[fr_] * 0.55).repeat(12, 0))
                        if len(nr_):
                            t_ = rng.random((len(nr_), BERRY)); an = rng.uniform(0, 2 * np.pi, t_.shape)
                            rc = (0.03 * (1 - t_) + 0.007)
                            cen = top[nr_, None] - np.array([0, 0, 1.0]) * (BL[nr_, None, None] * t_[..., None]) + rc[..., None] * np.stack([np.cos(an), np.sin(an), 0 * an], -1)
                            Vb = (cen[:, :, None] + OCT[None, None] * rng.uniform(0.0065, 0.009, t_.shape)[..., None, None]).reshape(-1, 3)
                            Fb = OCT_F[None] + (np.arange(len(nr_) * BERRY) * 12)[:, None, None]
                            Gr.add(Vb, [Fb], (bc[nr_, None] * rng.uniform(0.85, 1.15, t_.shape + (1,))).reshape(-1, 3).repeat(12, 0))
                        # shoots arching over the top wire and drooping, with leaves along them
                        ns = n_ * 6
                        si = rng.integers(0, n_, ns)
                        sd = rng.choice([-1.0, 1.0], ns)
                        Nr = np.stack([ty[si], tx[si], 0 * tx[si]], 1)          # lateral, room coords
                        Tr_ = np.stack([-tx[si], ty[si], 0 * tx[si]], 1)        # along, room coords
                        dirh = sd[:, None] * Nr + 0.5 * rng.standard_normal((ns, 1)) * Tr_
                        dirh /= np.linalg.norm(dirh, axis=1, keepdims=True)
                        st = to_room(B, pu[si], pv[si], pz[si] + rng.uniform(1.45, 1.7, ns)) + Nr * (sd * rng.uniform(0.0, 0.2, ns))[:, None]
                        tt = np.linspace(0, 1, 6)[None, :, None]
                        Ls = rng.uniform(0.4, 0.9, ns)[:, None, None]
                        P6 = st[:, None] + dirh[:, None] * (Ls * tt) + np.array([0, 0, 1.0]) * (0.25 * np.sin(np.pi * 0.9 * tt) - 0.5 * Ls * tt ** 2)
                        Vs, Fs = tubes(P6, 0.004)
                        Sh.add(Vs, Fs, 1.0)   # arching shoots: dark green-brown, not specular (they read as white hoops)
                        lp = P6[:, 2:].reshape(-1, 3)
                        ln = np.repeat(np.array([0, 0, 0.6])[None], len(lp), 0) + 0.5 * np.repeat(dirh, 4, 0) + 0.5 * rng.standard_normal((len(lp), 3))
                        Vl, Flf, cl_ = leaves(lp, ln, rng.uniform(0.11, 0.16, len(lp)), rng, (0.7 + 0.6 * rng.random((len(lp), 1))).repeat(3, 1))
                        Lf.add(Vl, Flf, cl_)
                        # cordon along the fruiting wire
                        icd = ih[dist(PP[k, ih]) < NEAR_R + 30]
                        if len(icd) > 3:
                            Vc, Fc = tube(xyz(icd, 0.8), 0.02, seg=5)
                            Tr.add(Vc, Fc, 1.0)
    print(f"vineyard: {nrow} row pieces, {nplant} near vines, {nend} row ends", flush=True)
    assert nrow > 20 and nplant > 100 and nend > 4
    H.build(B, "VineRows_Hedge", room, mats["hedge"], smooth=False)
    Lf.build(B, "VineRows_Leaves", room, mats["leaf"], smooth=False)
    Ly.build(B, "VineRows_LeavesYellow", room, mats["leafy"], smooth=False)
    Gr.build(B, "VineRows_Grapes", room, mats["grape"])
    Tr.build(B, "VineRows_Trunks", room, mats["trunk"])
    Po.build(B, "VineRows_Posts", room, mats["wood"], smooth=False)
    Wi.build(B, "VineRows_Wire", room, mats["wire"])
    Ro.build(B, "VineRows_Roses", room, mats["rose"], smooth=False)
    Sh.build(B, "VineRows_Shoots", room, mats["shoot"])
    Gs.build(B, "VineRows_Grass", room, mats["grass"], smooth=False)
    Cl.build(B, "VineRows_Clods", room, mats["clod"])
    Fl.build(B, "VineRows_RoseFlowers", room, mats["flower"], smooth=False)
