"""Antique hand-knotted wool rug (2.0 x 3.0 m, name "Rug"): short dense pile (8 mm), worn lower in traffic zones with the warp showing, corded
selvedge, kilim ends, twisted fringe ("RugFringe"), gentle waves. INT_QUALITY=preview: coarse proxy mesh (proxy=True). final: 2 mm displaced pile
+ "RugFuzz" (sparse stray fibre tips, Principled Hair) and RUG_FIBRES=1 adds a full strand pile "RugFibres" (see docs/rug-fuzz.md).
apply(B, room): B is the build module."""
import math, os
import bpy, numpy as np
from mathutils import Matrix
from PIL import Image

W_, D_, KN, PX = 2.0, 3.0, 0.004, 4                  # rug size, knot size, texture px per knot
NX, NY = round(W_ / KN), round(D_ / KN)
HP, DOME = 0.0080, 0.0005
LIFT, LR = 0.018, 0.26                                  # one corner (+x, -y) curls up 18 mm, radius 26 cm
lift_at = lambda X, Y: LIFT * np.clip(1 - np.hypot(X - W_ / 2, Y + D_ / 2) / LR, 0, 1) ** 2
FINE = os.environ.get("INT_QUALITY", "preview") == "final"
assert os.environ.get("INT_QUALITY", "preview") in ("preview", "final")                             # mean pile height, tuft dome amplitude
_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "interior")
C = {"red": (122, 30, 24), "red2": (104, 24, 22), "ind": (26, 38, 78), "ivo": (212, 196, 156), "och": (190, 138, 56), "sage": (92, 108, 74), "brn": (46, 28, 20)}
C = {k: np.array(v, float) for k, v in C.items()}


def smooth_noise(ny, nx, cy, cx, seed):
    r = np.random.default_rng(seed).random((cy, cx)).astype(np.float32)
    return np.array(Image.fromarray(r, "F").resize((nx, ny), Image.BICUBIC)) * 2 - 1


def tri(x): return np.abs(((x % 1.0) * 2) - 1)       # triangle wave 0..1..0


def pattern():
    rng = np.random.default_rng(3)
    ix, iy = np.arange(NX), np.arange(NY)
    X0 = np.broadcast_to(((ix + 0.5) * KN - W_ / 2)[None, :], (NY, NX)); Y0 = np.broadcast_to(((iy + 0.5) * KN - D_ / 2)[:, None], (NY, NX))
    X = X0 + 0.003 * smooth_noise(NY, NX, 12, 8, 1); Y = Y0 + 0.003 * smooth_noise(NY, NX, 18, 8, 2)   # hand-knotted wobble
    img = np.zeros((NY, NX, 3)); img[:] = C["red"]; ht = np.full((NY, NX), HP)
    def paint(mask, col): img[mask] = col
    ax, ay = np.abs(X), np.abs(Y); d = np.minimum(W_ / 2 - ax, D_ / 2 - ay)
    # ---- field: flower lattice
    gy = np.floor(Y / 0.11); lx = (((X + 0.055 * (gy % 2)) / 0.11) % 1 - 0.5) * 0.11; ly = ((Y / 0.11) % 1 - 0.5) * 0.11
    paint(np.abs(lx) + np.abs(ly) < 0.014, C["och"])
    for ox, oy in ((0.032, 0), (-0.032, 0), (0, 0.032), (0, -0.032)): paint(np.abs(lx - ox) + np.abs(ly - oy) < 0.007, C["ivo"])
    # ---- medallion (diamond metric, serrated)
    m = ax / 0.55 + ay / 0.85 + 0.035 * tri(Y * 9) + 0.02 * tri(X * 13)
    for lo, hi, col in ((0.0, 0.18, "ivo"), (0.18, 0.34, "ind"), (0.34, 0.40, "ivo"), (0.40, 0.56, "red2"), (0.56, 0.64, "och"), (0.64, 0.74, "ind"), (0.74, 0.78, "ivo")):
        paint((m >= lo) & (m < hi), C[col])
    paint(m < 0.09, C["och"]); paint(((m > 0.44) & (m < 0.52)) & (tri(np.arctan2(Y, X) * 8 / math.pi) < 0.35), C["ivo"])
    pen = ax / 0.16 + np.abs(ay - 0.93) / 0.24 + 0.03 * tri(Y * 14)     # pendants
    paint(pen < 1.0, C["ivo"]); paint(pen < 0.82, C["ind"]); paint(pen < 0.34, C["och"])
    # ---- corner spandrels
    Xf, Yf = W_ / 2 - 0.332, D_ / 2 - 0.332
    sp = np.abs(ax - Xf) / 0.42 + np.abs(ay - Yf) / 0.66 + 0.03 * tri(Y * 11)
    paint((sp < 1.0) & (ax < Xf + 0.05) & (ay < Yf + 0.05), C["och"]); paint((sp < 0.92) & (ax < Xf + 0.05) & (ay < Yf + 0.05), C["ind"])
    paint((sp < 0.40) & (ax < Xf + 0.05) & (ay < Yf + 0.05) & (np.abs(lx) + np.abs(ly) < 0.03), C["red2"])
    # ---- borders
    side = (W_ / 2 - ax) < (D_ / 2 - ay); a = np.where(side, Y, X); c = d - 0.185; P = 0.15; p = ((a / P) % 1 - 0.5) * P; par = np.floor(a / P) % 2
    inb = d < 0.332; paint(inb, C["red"])
    bands = ((0, 0.010, "ind"), (0.010, 0.028, "ivo"), (0.028, 0.042, "red"), (0.068, 0.080, "ivo"), (0.080, 0.290, "ind"), (0.290, 0.300, "ivo"), (0.300, 0.322, "red"), (0.322, 0.332, "och"))
    for lo, hi, col in bands: paint((d >= lo) & (d < hi), C[col])
    zz = (d >= 0.042) & (d < 0.068); paint(zz, C["ind"]); paint(zz & ((d - 0.042) / 0.026 > tri(a / 0.03)), C["och"])
    mb = (d >= 0.080) & (d < 0.290); t1 = np.abs(p) / 0.062 + np.abs(c) / 0.098 + 0.05 * tri(a / 0.02); t2 = np.abs(p) / 0.05 + np.abs(c) / 0.07
    for lo, hi, col in ((0.0, 0.28, "och"), (0.28, 0.62, "red"), (0.62, 0.78, "ivo"), (0.78, 1.0, "sage")): paint(mb & (par == 0) & (t1 >= lo) & (t1 < hi), C[col])
    for lo, hi, col in ((0.0, 0.5, "ivo"), (0.5, 0.75, "och"), (0.75, 1.0, "red2")): paint(mb & (par == 1) & (t2 >= lo) & (t2 < hi), C[col])
    paint(mb & (np.abs(p) > 0.068) & (np.abs(c) < 0.015), C["red"])
    # ---- kilim ends: flat plain-weave stripes
    kil = ay > D_ / 2 - 0.028; stripe = np.floor((D_ / 2 - ay) / 0.006) % 4
    img[kil] = np.where((stripe == 0)[kil][:, None], C["ivo"], np.where((stripe == 2)[kil][:, None], C["ind"], C["red"])); ht[kil] = 0.0024
    # ---- dye corrosion (dark dyes sit lower), corded selvedge, traffic wear, waves
    dark = (img.sum(-1) < 190); ht -= 0.0007 * dark
    sel = (d < 0.010) & ~kil; ht += 0.0010 * sel                                    # bound selvedge: overcast wrap stitches on a cord
    img[sel] = np.where((tri((Y + 0.6 * ax) / 0.0045) > 0.5)[sel][:, None], C["ind"], C["red2"] * 0.8)
    img *= (1 + 0.11 * smooth_noise(NY, 1, 40, 1, 5))[:, :, None] * (1 + 0.05 * smooth_noise(NY, NX, 6, 4, 6))[:, :, None]   # abrash: weft-wise dye variation
    img *= rng.uniform(0.93, 1.07, (NY, NX, 1))
    patch = np.clip((smooth_noise(NY, NX, 14, 9, 8) + 0.35 * smooth_noise(NY, NX, 90, 60, 9) + 0.2 * smooth_noise(NY, NX, 400, 250, 10) - 0.25) * 2.2, 0, 1) * 0.55
    traffic = (0.8 * np.exp(-(X / 0.45) ** 2) + 0.7 * np.exp(-(((X + 0.35) / 0.4) ** 2 + ((Y - 0.55) / 0.55) ** 2)) + 0.6 * np.exp(-(((X - 0.45) / 0.35) ** 2 + ((Y + 0.8) / 0.5) ** 2))) \
        * np.clip(0.55 + 0.9 * smooth_noise(NY, NX, 30, 20, 11), 0, 1)
    wear = np.clip(patch + traffic * 0.8, 0, 1) * (~kil)
    wear = np.maximum(wear, np.clip((0.03 - d) / 0.03, 0, 1) * 0.5 * (~kil))
    warp = np.clip((wear - 0.62) / 0.25, 0, 1) * (d > 0.02)                            # pile worn through: warp threads show
    ht += rng.normal(0, 0.0003, (NY, NX)).clip(-0.0006, 0.0006); ht -= 0.0042 * wear + 0.0012 * warp
    img = img * (1 - 0.4 * wear[:, :, None]) + (np.array([196, 172, 132]) * (0.6 + 0.4 * wear[:, :, None])) * 0.35 * wear[:, :, None]
    tx = np.clip((W_ / 2 - ax) / 0.06, 0, 1); ty = np.clip((D_ / 2 - ay - 0.15) / 0.25, 0, 1)
    und = 0.0045 * (0.5 + 0.5 * smooth_noise(NY, NX, 5, 4, 21)) * tx * ty + 0.003 * (0.5 + 0.5 * smooth_noise(NY, NX, 11, 8, 22)) * tx * ty   # gently wavy, never below the floor
    return np.clip(img, 0, 255), ht, wear, warp, und


def make_maps(img, ht, wear, warp):
    os.makedirs(_dir, exist_ok=True); rng = np.random.default_rng(4)
    big = np.repeat(np.repeat(img, PX, 0), PX, 1)
    u = (np.arange(PX) + 0.5) / PX - 0.5; r2 = (u[:, None] ** 2 + u[None, :] ** 2) * 4         # tuft dome inside each knot
    dome = np.tile(np.clip(1 - 0.85 * r2, 0.12, 1), (NY, NX))
    gap = np.tile(np.clip(1 - 0.5 * (np.abs(u[:, None]) > 0.4), 0, 1), (NY, NX))
    fib = rng.normal(0, 0.04, big.shape[:2])
    col = big * (0.8 + 0.2 * dome)[:, :, None] * (1 + fib)[:, :, None]
    wb = np.repeat(np.repeat(warp, PX, 0), PX, 1)[:, :, None]; stripe = rng.uniform(0.0, 1.0, big.shape[1])[None, :, None]   # warp threads: pale undyed wool, ~1 mm pitch
    col = col * (1 - wb) + wb * np.array([204, 190, 156])[None, None, :] * (0.62 + 0.38 * stripe)
    hb = np.repeat(np.repeat((ht - ht.min()) / (ht.max() - ht.min()), PX, 0), PX, 1); hmap = np.clip(0.5 * dome * (1 - 0.6 * wb[:, :, 0]) + 0.5 * hb + fib * 0.6 + wb[:, :, 0] * 0.15 * stripe[:, :, 0], 0, 1)
    cp, hp = os.path.join(_dir, "rug_col.png"), os.path.join(_dir, "rug_bump.png")
    Image.fromarray(np.flipud(col).clip(0, 255).astype(np.uint8)).save(cp); Image.fromarray(np.flipud(hmap * 255).astype(np.uint8)).save(hp)
    ci = bpy.data.images.load(cp); ci.pack(); hi = bpy.data.images.load(hp); hi.colorspace_settings.name = "Non-Color"; hi.pack()
    return ci, hi


def rug_material(ci, hi):
    m = bpy.data.materials.new("Rug"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    c = nt.nodes.new("ShaderNodeTexImage"); c.image = ci; c.interpolation = "Linear"; nt.links.new(tc.outputs["UV"], c.inputs[0])
    h = nt.nodes.new("ShaderNodeTexImage"); h.image = hi; h.interpolation = "Cubic"; nt.links.new(tc.outputs["UV"], h.inputs[0])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2400; nz.inputs["Detail"].default_value = 3; nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    add = nt.nodes.new("ShaderNodeMath"); add.operation = "MULTIPLY_ADD"; add.inputs[1].default_value = 0.35; nt.links.new(nz.outputs["Fac"], add.inputs[0]); nt.links.new(h.outputs["Color"], add.inputs[2])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0015; bp.inputs["Strength"].default_value = 1.0
    nt.links.new(add.outputs[0], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    nt.links.new(c.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.88; b.inputs["Specular IOR Level"].default_value = 0.15
    b.inputs["Sheen Weight"].default_value = 0.6; b.inputs["Sheen Roughness"].default_value = 0.3; b.inputs["Sheen Tint"].default_value = (0.85, 0.68, 0.55, 1)
    # asperity scattering stand-in (Koenderink & Pont 2003): a microfibre sheen lobe, strongest at grazing, tinted by the dye, mixed over the pile BSDF
    sh = nt.nodes.new("ShaderNodeBsdfSheen"); sh.distribution = "MICROFIBER"; sh.inputs["Roughness"].default_value = 0.35
    tint = nt.nodes.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.inputs[0].default_value = 0.6; tint.inputs[6].default_value = (1, 1, 1, 1); nt.links.new(c.outputs["Color"], tint.inputs[7]); nt.links.new(tint.outputs[2], sh.inputs["Color"])
    mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.3; nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(sh.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    m.diffuse_color = (0.3, 0.06, 0.04, 1); return m


def surf_z(ht, und, X, Y):
    """Pile top height at arbitrary points: knot height + tuft dome + low waves."""
    from scipy.ndimage import map_coordinates
    fi = (X + W_ / 2) / KN; fj = (Y + D_ / 2) / KN; ii = np.clip(fi.astype(int), 0, NX - 1); jj = np.clip(fj.astype(int), 0, NY - 1); fx, fy = fi - ii, fj - jj
    dome = np.clip(1 - 4 * ((fx - 0.5) ** 2 + (fy - 0.5) ** 2), 0, 1)
    hs = map_coordinates(ht, [fj - 0.5, fi - 0.5], order=1, mode="nearest")            # bilinear between knot centres: no stair-steps
    z = np.clip(hs + DOME * dome * (hs > 0.004), 0.003, None)   # worn spots keep 3 mm of body above the tiles
    return z + map_coordinates(und, [fj - 0.5, fi - 0.5], order=1, mode="nearest") + lift_at(X, Y)


def pile_mesh(ht, und, reg=(0, NX, 0, NY), sub=2.0, under=1.0):
    """Displaced pile grid over knot region reg, `sub` vertices per knot (2 = 2 mm). under < 1 gives a low underlay for real fibres."""
    ix0, ix1, iy0, iy1 = reg; nx, ny = max(2, round((ix1 - ix0) * sub)), max(2, round((iy1 - iy0) * sub))
    xs = -W_ / 2 + KN * np.linspace(ix0, ix1, nx + 1); ys = -D_ / 2 + KN * np.linspace(iy0, iy1, ny + 1); XX, YY = np.meshgrid(xs, ys)
    z = surf_z(ht, und, XX, YY) * under
    co = np.stack([XX, YY, z], -1).reshape(-1, 3)
    vid = np.arange((nx + 1) * (ny + 1)).reshape(ny + 1, nx + 1)
    top = np.stack([vid[:-1, :-1], vid[:-1, 1:], vid[1:, 1:], vid[1:, :-1]], -1).reshape(-1, 4)
    base = len(co)
    # skirt: edge vertices dropped to z = 0
    ring = [vid[0, :], vid[:, -1], vid[-1, ::-1], vid[::-1, 0]]; sk = []; pts = [co]; off = len(co)
    for r in ring:
        low = co[r].copy(); low[:, 2] = lift_at(co[r][:, 0], co[r][:, 1]); pts.append(low); lid = np.arange(off, off + len(r)); off += len(r)
        sk.append(np.stack([r[:-1], r[1:], lid[1:], lid[:-1]], -1))
    co = np.concatenate(pts); faces = np.concatenate([top] + sk)
    uv = np.stack([(co[:, 0] + W_ / 2) / W_, (co[:, 1] + D_ / 2) / D_], -1)
    me = bpy.data.meshes.new("Rug")
    me.vertices.add(len(co)); me.vertices.foreach_set("co", co.astype(np.float32).ravel())
    me.loops.add(len(faces) * 4); me.loops.foreach_set("vertex_index", faces.astype(np.int32).ravel())
    me.polygons.add(len(faces)); me.polygons.foreach_set("loop_start", np.arange(len(faces), dtype=np.int32) * 4)
    me.update(); me.validate()
    assert len(me.polygons) == len(faces), "polygon offsets not applied"
    me.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    ul = me.uv_layers.new(name="UV"); ul.data.foreach_set("uv", uv[faces.ravel()].astype(np.float32).ravel())
    return me


def fringe(rnd, mat, n_b=250, seg=36):
    """Twisted two-strand tassels from each short end, lying on the floor with a gentle random wander."""
    sides, L = 5, 0.075; r_t = 0.0007; verts, quads = [], []
    for end in (-1, 1):
        for k in range(n_b):
            x0 = -W_ / 2 + 0.006 + k * (W_ - 0.012) / (n_b - 1); amp = rnd.uniform(0.0, 0.012); fr = rnd.uniform(1.0, 2.5); ph = rnd.uniform(0, 6.28); lean = rnd.uniform(-0.01, 0.01); ln = L * rnd.uniform(0.85, 1.0)
            for s in (0, 1):
                ph0 = s * math.pi + rnd.uniform(0, 0.4); ring0 = len(verts)
                for t_i in range(seg + 1):
                    t = t_i / seg; y = end * (D_ / 2 - 0.004 + ln * t)
                    xc = x0 + amp * math.sin(fr * 3.1 * t + ph) * t + lean * t; zc = 0.0018 + 0.0030 * math.exp(-t * 9)
                    tw = ph0 + t * ln / 0.012 * 2 * math.pi; cx, cz = xc + 0.00065 * math.cos(tw), zc + 0.00065 * math.sin(tw) * 0.6
                    taper = 1.0 - 0.35 * t ** 4
                    for q in range(sides):
                        a = 2 * math.pi * q / sides; verts.append((cx + r_t * taper * math.cos(a), y, cz + r_t * taper * math.sin(a)))
                for t_i in range(seg):
                    for q in range(sides):
                        a0 = ring0 + t_i * sides + q; a1 = ring0 + t_i * sides + (q + 1) % sides
                        quads.append((a0, a1, a1 + sides, a0 + sides))
    me = bpy.data.meshes.new("RugFringe"); me.from_pydata(verts, [], quads); me.validate()
    for p in me.polygons: p.use_smooth = True
    me.materials.append(mat); o = bpy.data.objects.new("RugFringe", me); bpy.context.scene.collection.objects.link(o)
    assert min(v[2] for v in verts) > 0.0, "fringe below the floor"
    return o


def fringe_mat():
    m = bpy.data.materials.new("RugFringe"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 40; nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs[6].default_value = (0.30, 0.23, 0.14, 1); mx.inputs[7].default_value = (0.10, 0.07, 0.04, 1)
    nt.links.new(nz.outputs["Fac"], mx.inputs[0]); nt.links.new(mx.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.85; b.inputs["Sheen Weight"].default_value = 0.5; m.diffuse_color = (0.5, 0.4, 0.27, 1); return m


def hair_mat(ci, name="RugFibre", tip_fade=0.0):
    """Wool fibre: Principled Hair (Chiang). Wool: IOR ~1.55, scaly cuticle (high radial roughness), lanolin coat ~0.1. Colour from the rug image at the fibre root."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL": nt.nodes.remove(n)
    h = nt.nodes.new("ShaderNodeBsdfHairPrincipled"); h.model = "CHIANG"; h.parametrization = "COLOR"; nt.links.new(h.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "surface_uv_coordinate"
    im = nt.nodes.new("ShaderNodeTexImage"); im.image = ci; im.interpolation = "Linear"; nt.links.new(uv.outputs[0], im.inputs[0])
    g = nt.nodes.new("ShaderNodeGamma"); g.inputs[1].default_value = 0.85; nt.links.new(im.outputs["Color"], g.inputs[0]); nt.links.new(g.outputs[0], h.inputs["Color"])
    for k, v in (("Roughness", 0.5), ("Radial Roughness", 0.7), ("Coat", 0.10), ("IOR", 1.55), ("Offset", math.radians(3)), ("Random Roughness", 0.25)): h.inputs[k].default_value = v
    return m


def curves_obj(name, P, rad, uv, mat):
    N, K, _ = P.shape
    cv = bpy.data.hair_curves.new(name); cv.add_curves([K] * N); cv.position_data.foreach_set("vector", P.astype(np.float32).ravel())
    cv.attributes.new("radius", "FLOAT", "POINT").data.foreach_set("value", np.broadcast_to(rad, (N, K)).astype(np.float32).ravel())
    cv.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE").data.foreach_set("vector", uv.astype(np.float32).ravel())
    cv.materials.append(mat); o = bpy.data.objects.new(name, cv); bpy.context.scene.collection.objects.link(o); assert len(cv.curves) == N
    sc = bpy.context.scene; sc.cycles_curves.shape = "THICK"; sc.cycles_curves.subdivisions = 1
    return o


def strays(ht, und, wear, reg, density, seed=7):
    """Sparse stray fibre tips (1.5-5 mm) standing out of the pile: fewer where worn. Returns (points (N,3,3), uv)."""
    rng = np.random.default_rng(seed); ix0, ix1, iy0, iy1 = reg; area = (ix1 - ix0) * (iy1 - iy0) * KN * KN; N = int(density * area)
    X = -W_ / 2 + KN * rng.uniform(ix0, ix1, N); Y = -D_ / 2 + KN * rng.uniform(iy0, iy1, N)
    jj = np.clip(((Y + D_ / 2) / KN).astype(int), 0, NY - 1); ii = np.clip(((X + W_ / 2) / KN).astype(int), 0, NX - 1); keep = rng.random(N) < (1 - 0.75 * wear[jj, ii]); X, Y, jj, ii = X[keep], Y[keep], jj[keep], ii[keep]; N = len(X)
    z0 = surf_z(ht, und, X, Y) - 0.0006; L = rng.uniform(0.0012, 0.0038, N); th = np.radians(rng.uniform(5, 70, N)); ph = rng.uniform(0, 2 * np.pi, N)
    d = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1); t = np.array([0.0, 0.5, 1.0])[None, :, None]
    P = np.stack([X, Y, z0], -1)[:, None, :] + d[:, None, :] * L[:, None, None] * t + (np.array([0, 0, -1.0])[None, :] * (0.45 * L * np.sin(th) ** 2)[:, None] + np.stack([rng.normal(0, 0.5, N) * L, rng.normal(0, 0.5, N) * L, 0 * L], -1))[:, None, :] * t ** 2
    return P, np.stack([(X + W_ / 2) / W_, (Y + D_ / 2) / D_], -1)


def fibres(ht, und, reg, per_knot=6, seed=9):
    """Strand pile: per_knot strands per knot cell, rooted at the base, ending at the pile top, leaning outward from the tuft centre."""
    rng = np.random.default_rng(seed); ix0, ix1, iy0, iy1 = reg; I, J = np.meshgrid(np.arange(ix0, ix1), np.arange(iy0, iy1)); I = np.repeat(I.ravel(), per_knot); J = np.repeat(J.ravel(), per_knot); N = len(I)
    fx, fy = rng.uniform(0.02, 0.98, N), rng.uniform(0.02, 0.98, N); X = -W_ / 2 + (I + fx) * KN; Y = -D_ / 2 + (J + fy) * KN
    zt = surf_z(ht, und, X, Y) * rng.uniform(0.9, 1.08, N); z0 = 0.0006 + 0.0 * zt
    lean = 0.0022 * (zt / HP); ox, oy = (fx - 0.5), (fy - 0.5); nrm = np.hypot(ox, oy) + 1e-6; ox, oy = ox / nrm, oy / nrm
    t = np.linspace(0, 1, 4)[None, :]; curl = rng.normal(0, 0.0006, (N, 2))
    P = np.stack([X[:, None] + (lean * ox)[:, None] * t ** 2 + curl[:, 0:1] * np.sin(3 * t), Y[:, None] + (lean * oy)[:, None] * t ** 2 + curl[:, 1:2] * np.sin(3 * t), z0[:, None] + (zt - z0)[:, None] * t], -1)
    return P, np.stack([(X + W_ / 2) / W_, (Y + D_ / 2) / D_], -1)


def floor_top(loc):
    """Highest cotto tile top under the rug footprint (+10 cm margin), room coords. The tiles stand 1.6-4 mm proud of the z=0 mortar bed;
    a rug laid at z=0 let them poke through its edge and fringe. A heavy rug rests on the high tiles, so the whole rug sits there."""
    fl = bpy.data.objects.get("CottoFloor")
    if fl is None: return 0.0
    assert fl.matrix_local == Matrix.Identity(4), "CottoFloor is not in room coords"
    co = np.empty(len(fl.data.vertices) * 3); fl.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    m = (np.abs(co[:, 0] - loc.x) < W_ / 2 + 0.1) & (np.abs(co[:, 1] - loc.y) < D_ / 2 + 0.1); assert m.sum() > 1000, m.sum()
    z = float(co[m, 2].max()); assert 0.001 < z < 0.008, z
    return z + 0.0003


def apply(B, room, el=None, az=None):
    old = bpy.data.objects["Rug"]; loc = old.location.copy(); z0 = floor_top(loc); assert abs(old.dimensions.x - W_) < 1e-3 and abs(old.dimensions.y - D_) < 1e-3, "rug footprint differs from DIMENSIONS.md"
    bpy.data.objects.remove(old, do_unlink=True)
    img, ht, wear, warp, und = pattern(); ci, hi = make_maps(img, ht, wear, warp); full = (0, NX, 0, NY); real = FINE and os.environ.get("RUG_FIBRES") == "1"
    me = pile_mesh(ht, und, full, 2.0 if FINE else 0.5, 0.45 if real else 1.0); me.materials.append(rug_material(ci, hi))
    o = bpy.data.objects.new("Rug", me); bpy.context.scene.collection.objects.link(o); o.parent = room; o.location = (loc.x, loc.y, z0)
    if not FINE: o["proxy"] = True
    f = fringe(__import__("random").Random(2), fringe_mat(), 250 if FINE else 60, 36 if FINE else 8); f.parent = room; f.location = (loc.x, loc.y, z0)
    if FINE:
        hm = hair_mat(ci)
        P, uv = strays(ht, und, wear, full, float(os.environ.get("RUG_FUZZ", 300000))); fz = curves_obj("RugFuzz", P, np.array([4e-5, 3e-5, 1e-5]), uv, hm); fz.parent = room; fz.location = (loc.x, loc.y, z0)
        print("fuzz curves", len(P))
        if real:
            P, uv = fibres(ht, und, full, int(os.environ.get("RUG_PER_KNOT", 6))); fb = curves_obj("RugFibres", P, np.array([7e-5, 6e-5, 5e-5, 3e-5]), uv, hm); fb.parent = room; fb.location = (loc.x, loc.y, z0)
            print("fibre curves", len(P))
    bpy.context.view_layer.update()
    assert abs(o.dimensions.x - W_) < 1e-4 and abs(o.dimensions.y - D_) < 1e-4 and o.dimensions.z <= 0.0400, o.dimensions[:]
    assert min(v.co.z for v in me.vertices) >= -1e-6, "pile below the floor"
    print("rug: %d faces, pile top %.4f m, wear %.0f %%, warp showing %.1f %%" % (len(me.polygons), o.dimensions.z, 100 * wear.mean(), 100 * (warp > 0.5).mean()))
