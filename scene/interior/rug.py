"""Antique Persian rug (2.0 x 3.0 m, name "Rug") with real knotted-pile geometry, plain-weave kilim ends and twisted fringe ("RugFringe").
apply(B, room): B is the build module. Pile: 4 mm knots, one vertex every 2 mm displaced by the knot height (corroded dark dyes lower,
worn patches lower, selvedge cord higher) + a tuft dome; a 1 mm/px bump and colour map add the tuft detail; sheen gives the wool lustre."""
import math, os
import bpy, numpy as np
from PIL import Image

W_, D_, KN, PX = 2.0, 3.0, 0.004, 4                  # rug size, knot size, texture px per knot
NX, NY = round(W_ / KN), round(D_ / KN)
HP, DOME = 0.0066, 0.0010                             # mean pile height, tuft dome amplitude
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
    # ---- dye corrosion (dark dyes sit lower), selvedge cord, wear
    dark = (img.sum(-1) < 190); ht -= 0.0007 * dark
    ht += 0.0006 * (d < 0.010) * ~kil
    img *= (1 + 0.11 * smooth_noise(NY, 1, 40, 1, 5))[:, :, None] * (1 + 0.05 * smooth_noise(NY, NX, 6, 4, 6))[:, :, None]   # abrash: weft-wise dye variation
    img *= rng.uniform(0.93, 1.07, (NY, NX, 1))
    wear = np.clip((smooth_noise(NY, NX, 14, 9, 8) + 0.35 * smooth_noise(NY, NX, 90, 60, 9) + 0.2 * smooth_noise(NY, NX, 400, 250, 10) - 0.15) * 2.2, 0, 1) * 0.8 * (~kil)
    wear = np.maximum(wear, np.clip((0.03 - d) / 0.03, 0, 1) * 0.7 * (~kil))
    ht += rng.normal(0, 0.0003, (NY, NX)).clip(-0.0006, 0.0006); ht -= 0.0030 * wear
    img = img * (1 - 0.4 * wear[:, :, None]) + (np.array([196, 172, 132]) * (0.6 + 0.4 * wear[:, :, None])) * 0.35 * wear[:, :, None]
    return np.clip(img, 0, 255), ht, wear


def make_maps(img, ht, wear):
    os.makedirs(_dir, exist_ok=True); rng = np.random.default_rng(4)
    big = np.repeat(np.repeat(img, PX, 0), PX, 1)
    u = (np.arange(PX) + 0.5) / PX - 0.5; r2 = (u[:, None] ** 2 + u[None, :] ** 2) * 4         # tuft dome inside each knot
    dome = np.tile(np.clip(1 - 0.85 * r2, 0.12, 1), (NY, NX))
    gap = np.tile(np.clip(1 - 0.5 * (np.abs(u[:, None]) > 0.4), 0, 1), (NY, NX))
    fib = rng.normal(0, 0.04, big.shape[:2])
    col = big * (0.62 + 0.38 * dome)[:, :, None] * (1 + fib)[:, :, None]
    hb = np.repeat(np.repeat((ht - ht.min()) / (ht.max() - ht.min()), PX, 0), PX, 1); hmap = np.clip(0.5 * dome + 0.5 * hb + fib * 0.6, 0, 1)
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
    b.inputs["Sheen Weight"].default_value = 0.3; b.inputs["Sheen Roughness"].default_value = 0.35; b.inputs["Sheen Tint"].default_value = (0.75, 0.55, 0.42, 1)
    m.diffuse_color = (0.3, 0.06, 0.04, 1); return m


def pile_mesh(ht):
    PITCH = KN / 2; nx, ny = NX * 2, NY * 2
    xs = np.linspace(-W_ / 2, W_ / 2, nx + 1); ys = np.linspace(-D_ / 2, D_ / 2, ny + 1); XX, YY = np.meshgrid(xs, ys)
    fi = (XX + W_ / 2) / KN; fj = (YY + D_ / 2) / KN; ii = np.clip(fi.astype(int), 0, NX - 1); jj = np.clip(fj.astype(int), 0, NY - 1); fx, fy = fi - ii, fj - jj
    dome = np.clip(1 - 2 * ((fx - 0.5) ** 2 + (fy - 0.5) ** 2) * 2, 0, 1)
    z = ht[jj, ii] + DOME * dome * (ht[jj, ii] > 0.004)
    z = np.clip(z, 0.0012, None)
    co = np.stack([XX, YY, z], -1).reshape(-1, 3)
    vid = np.arange((nx + 1) * (ny + 1)).reshape(ny + 1, nx + 1)
    top = np.stack([vid[:-1, :-1], vid[:-1, 1:], vid[1:, 1:], vid[1:, :-1]], -1).reshape(-1, 4)
    base = len(co); co = np.concatenate([co, np.array([[-W_ / 2, -D_ / 2, 0], [W_ / 2, -D_ / 2, 0], [W_ / 2, D_ / 2, 0], [-W_ / 2, D_ / 2, 0]])])
    # skirt: edge vertices dropped to z = 0
    ring = [vid[0, :], vid[:, -1], vid[-1, ::-1], vid[::-1, 0]]; sk = []; pts = [co]; off = len(co)
    for r in ring:
        low = co[r].copy(); low[:, 2] = 0; pts.append(low); lid = np.arange(off, off + len(r)); off += len(r)
        sk.append(np.stack([r[:-1], r[1:], lid[1:], lid[:-1]], -1))
    co = np.concatenate(pts); faces = np.concatenate([top] + sk + [np.array([[base + 3, base + 2, base + 1, base]])]) if False else np.concatenate([top] + sk)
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


def fringe(rnd, mat):
    """Twisted two-strand tassels from each short end, lying on the floor with a gentle random wander."""
    n_b, seg, sides, L = 250, 36, 5, 0.075; r_t = 0.0007; verts, quads = [], []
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


def apply(B, room):
    old = bpy.data.objects["Rug"]; loc = old.location.copy(); assert abs(old.dimensions.x - W_) < 1e-3 and abs(old.dimensions.y - D_) < 1e-3, "rug footprint differs from DIMENSIONS.md"
    bpy.data.objects.remove(old, do_unlink=True)
    img, ht, wear = pattern(); ci, hi = make_maps(img, ht, wear)
    me = pile_mesh(ht); me.materials.append(rug_material(ci, hi))
    o = bpy.data.objects.new("Rug", me); bpy.context.scene.collection.objects.link(o); o.parent = room; o.location = (loc.x, loc.y, 0.0)
    f = fringe(np.random.default_rng(1) if False else __import__("random").Random(2), fringe_mat()); f.parent = room; f.location = (loc.x, loc.y, 0.0)
    bpy.context.view_layer.update()
    assert abs(o.dimensions.x - W_) < 1e-4 and abs(o.dimensions.y - D_) < 1e-4 and o.dimensions.z <= 0.0100 + 0.003, o.dimensions[:]
    print("rug: %d faces, pile top %.4f m, wear %.0f %%" % (len(me.polygons), o.dimensions.z, 100 * wear.mean()))
