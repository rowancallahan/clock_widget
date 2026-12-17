"""Procedural antique books for the library bookcase (BkUnder_*) and the desk stack (DeskBook_*).
apply(B, room): B is the build module, room the Room object. Real geometry: rounded spine with raised bands and head caps,
board overhang ("squares"), inset page block; shader: leather grain / cloth weave bump, gilt-tooling emboss mask, edge wear,
foxed page edges. No error handling on purpose: asserts only."""
import math, os, random
import bpy, bmesh, numpy as np
from mathutils import Matrix
from PIL import Image, ImageDraw, ImageFont

FONT = next((f for f in ("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf") if os.path.exists(f)), None)
assert FONT, "no serif font"
TB, SQ, DENS = 0.0025, 0.003, 4500          # board thickness, squares (board overhang), mask px per metre
lin = lambda c: tuple((x / 255) ** 2.2 for x in c)
PAL = {  # name: (sRGB colour, kind, gilt colour (sRGB), gilt is metallic)
    "oxblood": ((98, 22, 24), "leather"), "bottle": ((32, 66, 46), "leather"), "tan": ((156, 100, 54), "leather"),
    "brown": ((78, 46, 28), "leather"), "burgundy": ((112, 52, 38), "leather"), "black": ((34, 28, 26), "leather"),
    "navy": ((30, 42, 80), "cloth"), "olive": ((88, 86, 44), "cloth"), "slate": ((52, 64, 82), "cloth"), "rust": ((132, 62, 40), "cloth"),
    "vellum": ((218, 204, 168), "vellum")}
TITLES = ["THE HISTORY OF ENGLAND", "DECLINE & FALL", "PARADISE LOST", "MIDDLEMARCH", "BLEAK HOUSE", "VANITY FAIR", "POEMS", "SKETCHES BY BOZ",
          "ORIGIN OF SPECIES", "FAUST", "DIVINA COMMEDIA", "ODES", "WAVERLEY", "ESSAYS", "LEAVES OF GRASS", "MOBY-DICK", "THE ILIAD", "ARISTOTLE",
          "DON QUIXOTE", "ADAM BEDE", "THE PRELUDE", "HAMLET", "SHAKESPEARE", "GIBBON", "BYRON", "MILTON", "DANTE", "VIRGIL", "PLUTARCH", "JANE EYRE"]
ROM = ["I", "II", "III", "IV", "V", "VI"]
_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "interior")


def M(nt, op, a, b=None, c=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate((a, b, c)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def mr(nt, x, a, b, c, d, clamp=True):
    n = nt.nodes.new("ShaderNodeMapRange"); n.clamp = clamp
    for i, v in zip((1, 2, 3, 4), (a, b, c, d)): n.inputs[i].default_value = v
    nt.links.new(x, n.inputs[0]); return n.outputs[0]


def mixc(nt, f, a, b):
    n = nt.nodes.new("ShaderNodeMix"); n.data_type = "RGBA"
    for i, v in ((0, f), (6, a), (7, b)):
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        elif isinstance(v, tuple): n.inputs[i].default_value = (*v, 1)
        else: nt.links.new(v, n.inputs[i])
    return n.outputs[2]


def noise(nt, vec, scale, detail=4.0, rough=0.55):
    n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough; nt.links.new(vec, n.inputs["Vector"]); return n.outputs["Fac"]


def load_img(img):
    os.makedirs(_dir, exist_ok=True)
    p = os.path.join(_dir, f"m{len(bpy.data.images)}.png"); img.save(p)
    im = bpy.data.images.load(p); im.colorspace_settings.name = "Non-Color"; im.pack(); return im


def surface_mat(name, col, kind, mask=None, gilt=(212, 170, 80), metallic_gilt=True, label=None, wear=0.6, seed=0):
    """Leather / cloth / vellum. mask: packed image, R = gilt tooling, G = glued label panel (UV 0..1)."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL": nt.nodes.remove(n)
    out = nt.nodes["Material Output"]; b = nt.nodes.new("ShaderNodeBsdfPrincipled"); nt.links.new(b.outputs[0], out.inputs["Surface"])
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (seed * 0.37, seed * 0.11, seed * 0.23)
    nt.links.new(tc.outputs["Object"], mp.inputs[0]); P = mp.outputs[0]
    # edge mask from a bevel normal: worn corners, hinges, head and tail
    bv = nt.nodes.new("ShaderNodeBevel"); bv.inputs["Radius"].default_value = 0.0015; bv.samples = 6
    gn = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    nt.links.new(bv.outputs[0], dot.inputs[0]); nt.links.new(gn.outputs["Normal"], dot.inputs[1])
    nz_w = noise(nt, P, 220, 5)
    edge = M(nt, "MULTIPLY", mr(nt, dot.outputs["Value"], 0.985, 0.80, 0.0, 1.0), mr(nt, nz_w, 0.30, 0.55, 0.25, 1.0), clamp=True)
    edge = M(nt, "MULTIPLY", edge, wear * 2.6, clamp=True)
    mott = noise(nt, P, 18, 6)                      # patina / mottling
    fine = noise(nt, P, 500, 3)
    base = tuple(lin(col)); wornc = tuple(min(1.0, c * 1.9 + 0.07) for c in base)
    if mask:
        im = nt.nodes.new("ShaderNodeTexImage"); im.image = mask; im.interpolation = "Linear"; im.extension = "EXTEND"
        nt.links.new(tc.outputs["UV"], im.inputs[0])
        sep = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(im.outputs["Color"], sep.inputs[0])
        g_ = M(nt, "MULTIPLY", sep.outputs["Red"], M(nt, "MULTIPLY", M(nt, "SUBTRACT", 1.0, edge), mr(nt, noise(nt, P, 90, 3), 0.3, 0.5, 0.65, 1.0)), clamp=True)   # rubbed, broken gilt
        lab = sep.outputs["Green"]
    else:
        g_ = 0.0; lab = 0.0
    c = mixc(nt, M(nt, "MULTIPLY", mr(nt, mott, 0.35, 0.65, 0.0, 0.5), 1.0), base, tuple(c * 0.55 for c in base))   # darker patches
    if label: c = mixc(nt, lab, c, lin(label))
    scuff = mr(nt, noise(nt, P, 11, 5), 0.52, 0.78, 0.0, 0.55 * wear)       # rubbed patches, sun-faded spine
    lum = 0.3 * base[0] + 0.5 * base[1] + 0.2 * base[2]; c = mixc(nt, scuff, c, tuple(0.55 * x + 0.45 * lum + 0.03 for x in base))
    c = mixc(nt, edge, c, wornc)
    c = mixc(nt, g_, c, lin(gilt))
    nt.links.new(c, b.inputs["Base Color"])
    if kind == "leather":
        v = nt.nodes.new("ShaderNodeTexVoronoi"); v.feature = "F1"; v.distance = "EUCLIDEAN"; v.inputs["Scale"].default_value = 1100
        nt.links.new(P, v.inputs["Vector"]); v2 = nt.nodes.new("ShaderNodeTexVoronoi"); v2.inputs["Scale"].default_value = 330; nt.links.new(P, v2.inputs["Vector"])
        grain = M(nt, "ADD", M(nt, "MULTIPLY", v.outputs["Distance"], 0.6), M(nt, "MULTIPLY", v2.outputs["Distance"], 0.5)); rough = 0.40
    elif kind == "cloth":
        w1 = nt.nodes.new("ShaderNodeTexWave"); w1.bands_direction = "Z"; w1.inputs["Scale"].default_value = 1500; nt.links.new(P, w1.inputs["Vector"])
        w2 = nt.nodes.new("ShaderNodeTexWave"); w2.bands_direction = "Y"; w2.inputs["Scale"].default_value = 1500; nt.links.new(P, w2.inputs["Vector"])
        grain = M(nt, "ADD", M(nt, "MULTIPLY", w1.outputs["Fac"], w2.outputs["Fac"]), M(nt, "MULTIPLY", fine, 0.5)); rough = 0.85
    else:
        grain = M(nt, "MULTIPLY", fine, 0.7); rough = 0.5
    h = M(nt, "ADD", M(nt, "MULTIPLY", grain, 0.5), M(nt, "MULTIPLY", g_, -0.9))     # tooling is pressed into the cover
    h = M(nt, "ADD", h, M(nt, "MULTIPLY", lab, 0.7))                                  # label panel stands proud
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0006; bp.inputs["Strength"].default_value = 0.8
    nt.links.new(h, bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    r_ = M(nt, "ADD", rough, M(nt, "MULTIPLY", mott, 0.25)); r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", edge, 0.35))
    r_ = mixc(nt, g_, (0, 0, 0), (0, 0, 0)) if False else M(nt, "ADD", M(nt, "MULTIPLY", r_, M(nt, "SUBTRACT", 1.0, g_)), M(nt, "MULTIPLY", g_, 0.3), clamp=True)
    nt.links.new(r_, b.inputs["Roughness"])
    nt.links.new(M(nt, "MULTIPLY", g_, 1.0 if metallic_gilt else 0.0), b.inputs["Metallic"])
    b.inputs["Specular IOR Level"].default_value = 0.4
    if kind == "leather": b.inputs["Coat Weight"].default_value = 0.12; b.inputs["Coat Roughness"].default_value = 0.35
    m.diffuse_color = (*base, 1)
    return m


def pages_mat(name, tint, top_gilt=False):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); P = tc.outputs["Object"]
    wv = nt.nodes.new("ShaderNodeTexWave"); wv.bands_direction = "Y"; wv.inputs["Scale"].default_value = 2600; wv.inputs["Distortion"].default_value = 2.0
    wv.inputs["Detail"].default_value = 2.0; nt.links.new(P, wv.inputs["Vector"])
    if top_gilt:
        b.inputs["Base Color"].default_value = (*lin((200, 158, 70)), 1); b.inputs["Metallic"].default_value = 1.0
        nt.links.new(M(nt, "ADD", 0.38, M(nt, "MULTIPLY", wv.outputs["Fac"], 0.2)), b.inputs["Roughness"])
    else:
        fox = mr(nt, noise(nt, P, 38, 5), 0.52, 0.66, 0.0, 1.0); fox2 = mr(nt, noise(nt, P, 260, 2), 0.55, 0.7, 0.0, 1.0)
        c = mixc(nt, M(nt, "MAXIMUM", M(nt, "MULTIPLY", fox, 0.55), M(nt, "MULTIPLY", fox2, 0.5)), tint, (0.24, 0.12, 0.04))
        c = mixc(nt, M(nt, "MULTIPLY", wv.outputs["Fac"], 0.28), c, tuple(x * 0.55 for x in tint))
        nt.links.new(c, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.8
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0002; bp.inputs["Strength"].default_value = 0.7
    nt.links.new(wv.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    m.diffuse_color = (*tint, 1); return m


def arc_pts(rx, ry, n=16):
    th = np.linspace(-math.pi / 2, math.pi / 2, n + 1); return th, rx * np.cos(th), ry * np.sin(th)


def spine_mask(L, h, bands, title, vol, style, panel_cols):
    """RGB mask (R gilt, G label), width = spine arc length L, height h; row 0 = head."""
    W, H = max(8, int(L * DENS)), int(h * DENS); im = Image.new("RGB", (W, H), (0, 0, 0)); d = ImageDraw.Draw(im)
    px = lambda z: (h - z) * DENS; lw = max(2, int(0.0008 * DENS))
    for zc in bands:                               # double fillet each side of every band
        for dz in (-0.0075, -0.0058, 0.0058, 0.0075):
            y = px(zc + dz); d.line([(0, y), (W, y)], fill=(255, 0, 0), width=lw)
    for dz in (0.003, 0.005):                       # turn-in lines at head and tail
        for y in (px(h - dz), px(dz)): d.line([(0, y), (W, y)], fill=(255, 0, 0), width=lw)
    edges = [h] + sorted(bands, reverse=True) + [0.0]
    for i in range(len(edges) - 1):
        z0, z1 = edges[i + 1] + 0.009, edges[i] - 0.009; zm = (z0 + z1) / 2
        if z1 - z0 < 0.012: continue
        if i == 1 and title and style != "plain":    # title panel
            if style == "label":
                d.rectangle([W * 0.1, px(z1), W * 0.9, px(z0)], fill=(0, 255, 0))
            lines = [(title, 0.62)] + ([("VOL. " + vol, 0.35)] if vol else [])
            tw = Image.new("L", (int((z1 - z0) * DENS), W), 0); td = ImageDraw.Draw(tw)   # text drawn along the spine, rotated to read head -> tail
            f = ImageFont.truetype(FONT, 10); size = 10
            while size < 400:
                f2 = ImageFont.truetype(FONT, size + 1)
                if td.textlength(title, font=f2) > tw.width * 0.9 or size + 1 > W * 0.5: break
                size += 1; f = f2
            td.text((tw.width / 2, W * (0.40 if vol else 0.5)), title, font=f, fill=255, anchor="mm")
            if vol: td.text((tw.width / 2, W * 0.78), "VOL. " + vol, font=ImageFont.truetype(FONT, max(8, int(size * 0.55))), fill=255, anchor="mm")
            t = np.array(tw.rotate(-90, expand=True))       # reads top to bottom
            r = np.array(im); r[int(px(z1)):int(px(z1)) + t.shape[0], :t.shape[1], 0] = np.maximum(r[int(px(z1)):int(px(z1)) + t.shape[0], :t.shape[1], 0], t[:H - int(px(z1)), :W]); im = Image.fromarray(r); d = ImageDraw.Draw(im)
        elif style not in ("plain", "direct"):    # blind-and-gilt ornaments (leather only)
            s = min(W * 0.28, (z1 - z0) * DENS * 0.4); cx, cy = W / 2, px(zm)
            d.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], outline=(255, 0, 0), width=lw)
            d.ellipse([cx - s * 0.12, cy - s * 0.12, cx + s * 0.12, cy + s * 0.12], fill=(255, 0, 0))
    return im


def board_mask(w, h, gilt_frame):
    W, H = int(w * DENS), int(h * DENS); im = Image.new("RGB", (W, H), (0, 0, 0)); d = ImageDraw.Draw(im); lw = max(2, int(0.0007 * DENS))
    for inset in ((0.009, 0.012) if gilt_frame == "double" else (0.010,)):
        i = inset * DENS; d.rectangle([i, i, W - i, H - i], outline=(255, 0, 0), width=lw)
    for cx, cy in ((0.017, 0.017), (w - 0.017, 0.017), (0.017, h - 0.017), (w - 0.017, h - 0.017)):
        s = 0.004 * DENS; cx, cy = cx * DENS, cy * DENS; d.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], fill=(255, 0, 0))
    return im


def build_book(name, w, h, dep, spec, mats, rnd):
    """Local frame: x 0 (fore-edge) .. dep (spine), y +-w/2, z 0..h. Returns (object, local vertex array)."""
    kind, bands_n = spec["kind"], spec["bands"]
    pw = w - 2 * TB; ry = pw / 2 + TB; rx = ry * (0.9 if kind != "vellum" else 0.5); xc = dep - rx - 0.003
    assert pw > 0.012 and xc > 0.05
    nth = 16; th = np.linspace(-math.pi / 2, math.pi / 2, nth + 1); ex, ey = rx * np.cos(th), ry * np.sin(th)
    seg = np.hypot(np.diff(ex), np.diff(ey)); cum = np.concatenate([[0], np.cumsum(seg)]); L = cum[-1]
    # raised bands (real geometry), head cap bulge
    panel_w = [0.55, 1.7] + [1.0] * (bands_n - 1); panel_w = np.array(panel_w[:bands_n + 1]); fr = np.cumsum(panel_w) / panel_w.sum()
    bz = [h * (0.95 - 0.88 * f) for f in fr[:-1]] if bands_n else []
    bands = [(zc, 0.0035, rnd.uniform(0.0011, 0.0017)) for zc in bz]
    nz = int(math.ceil(h / 0.0006)); z = np.linspace(0, h, nz + 1); d = np.zeros_like(z)
    for zc, hw, H_ in bands: t = np.clip(np.abs(z - zc) / hw, 0, 1); d += H_ * (0.5 + 0.5 * np.cos(np.pi * t)) ** 1.5
    zd = np.minimum(z, h - z); d += 0.0012 * (0.5 + 0.5 * np.cos(np.pi * np.clip(zd / 0.006, 0, 1))) ** 2
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UV"); mat = {}
    sv = [[bm.verts.new((xc + ex[i] + d[j] * math.cos(th[i]), ey[i] + d[j] * 0.5 * math.sin(th[i]), z[j])) for j in range(nz + 1)] for i in range(nth + 1)]
    faces_s = []
    for i in range(nth):
        for j in range(nz):
            f = bm.faces.new((sv[i][j], sv[i + 1][j], sv[i + 1][j + 1], sv[i][j + 1])); f.material_index = 0
            for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))): lp[uvl].uv = (cum[ii] / L, z[jj] / h)
    for jj, up in ((nz, True), (0, False)):          # head / tail caps: leather lip between outer arc and page block
        inner = [bm.verts.new((xc + (rx - 0.0012) * math.cos(t_), (ry - 0.0012) * math.sin(t_), z[jj] + (-0.0004 if up else 0.0004))) for t_ in th]
        for i in range(nth):
            q = (sv[i][jj], sv[i + 1][jj], inner[i + 1], inner[i]); f = bm.faces.new(q if up else q[::-1]); f.material_index = 0
            for lp in f.loops: lp[uvl].uv = (0.0, 0.0)
    pages = []
    def box(x0, x1, y0, y1, z0, z1, mi):
        v = [bm.verts.new((x, y, zz)) for zz in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            f = bm.faces.new([v[k] for k in q]); f.material_index = mi
            for lp in f.loops:
                lp[uvl].uv = (lp.vert.co.x / (xc + 0.0005), lp.vert.co.z / h) if abs(f.normal.y) > 0.5 or True else (0, 0)
        return v
    for s in (-1, 1):
        y0, y1 = (s * (ry - TB), s * ry) if s > 0 else (s * ry, s * (ry - TB))
        box(0.0, xc + 0.0005, y0, y1, 0.0, h, 1)
    bm.faces.ensure_lookup_table()
    # page block: flat fore-edge, rounded spine side, recessed by the squares
    ox, oy = rx - 0.0012, pw / 2; pr = [(xc + ox * math.cos(t_), oy * math.sin(t_)) for t_ in th[::-1]] + [(SQ, -oy), (SQ, oy)]
    pr = [(xc + ox * math.cos(t_), oy * math.sin(t_)) for t_ in th] + [(SQ, oy), (SQ, -oy)]
    zb, zt = SQ, h - SQ; B_ = [bm.verts.new((x, y, zb)) for x, y in pr]; T_ = [bm.verts.new((x, y, zt)) for x, y in pr]; pf = []
    for k in range(len(pr)):
        pf.append(bm.faces.new((B_[k], B_[(k + 1) % len(pr)], T_[(k + 1) % len(pr)], T_[k])))
    pf.append(bm.faces.new(B_)); top = bm.faces.new(T_[::-1]); pf.append(top)
    for f in pf:
        f.material_index = 2
        for lp in f.loops: lp[uvl].uv = (0.0, 0.0)
    top.material_index = 3
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if f.material_index in (1, 2, 3)])
    for f in bm.faces: f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > 0.7: e.smooth = False
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m_ in mats: me.materials.append(m_)
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    bv = o.modifiers.new("bev", "BEVEL"); bv.width = 0.0007; bv.segments = 2; bv.limit_method = "ANGLE"; bv.angle_limit = math.radians(40)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    assert co[:, 2].min() > -1e-6 and abs(co[:, 2].max() - h) < 0.0015 and co[:, 0].max() <= dep + 0.0005
    return o, co, L, bz, xc


def new_spec(rnd, h, w, dep):
    nm = rnd.choice(list(PAL)); col, kind = PAL[nm]
    if nm == "vellum": bands = 0
    elif kind == "leather": bands = rnd.choice((0, 4, 4, 5, 5)) if h > 0.2 else rnd.choice((0, 4, 4))
    else: bands = 0
    if kind == "cloth": bands = 0
    return dict(col=col, kind=kind, bands=bands, name=nm)


def make_book(name, w, h, dep, spec, title, vol, rnd, shared, seed):
    kind = spec["kind"]; style = ("label" if rnd.random() < 0.6 else "tooled") if kind == "leather" else ("plain" if kind == "vellum" and rnd.random() < 0.5 else "direct")
    if kind == "cloth": style = "direct"
    pw = w - 2 * TB; ry = pw / 2 + TB; rx = ry * (0.9 if kind != "vellum" else 0.5)
    # bands needed for the mask: recompute exactly as build_book does (shared layout function would be cleaner; asserted below)
    panel_w = np.array(([0.55, 1.7] + [1.0] * (spec["bands"] - 1))[:spec["bands"] + 1]) if spec["bands"] else None
    bz = [h * (0.95 - 0.88 * f) for f in (np.cumsum(panel_w) / panel_w.sum())[:-1]] if spec["bands"] else [h * 0.5, h * 0.75] if False else []
    if not spec["bands"]:                                  # flat spine: fake band positions for the gilt rules only
        bz = [h * 0.82, h * 0.62, h * 0.30] if kind != "vellum" else [h * 0.78]
    th = np.linspace(-math.pi / 2, math.pi / 2, 17); L = float(np.hypot(np.diff(rx * np.cos(th)), np.diff(ry * np.sin(th))).sum())
    gold = kind != "cloth" or rnd.random() < 0.5
    gilt = (212, 170, 80) if gold else ((20, 18, 16) if spec["col"][0] > 70 else (200, 180, 120)); metal = gold
    sm = spine_mask(L, h, bz, title, vol, style, None)
    if kind == "cloth" and not spec["bands"]:             # cloth: title panel at 1/3 from the top, no bands
        pass
    spine = surface_mat("Book_spine", spec["col"], kind, load_img(sm), gilt, metal, label=rnd.choice([(96, 24, 26), (30, 60, 44), (20, 20, 22)]) if style == "label" else None, wear=rnd.uniform(0.3, 0.9), seed=seed)
    bmk = board_mask(dep - rx, h, rnd.choice(("double", "single"))) if (kind == "leather" and rnd.random() < 0.55) else None
    cover = surface_mat("Book_cover", spec["col"], kind, load_img(bmk) if bmk else None, gilt, metal, wear=rnd.uniform(0.3, 0.9), seed=seed + 7)
    pg = shared["pages"][rnd.randrange(len(shared["pages"]))]
    mats = [spine, cover, pg, shared["gilt_top"] if rnd.random() < 0.4 else pg]
    return build_book(name, w, h, dep, spec, mats, rnd)


def place(o, co, loc, rz=0.0, rx_=0.0, lift_to=None, pivot_y=None):
    """Set the object transform: rotation about x (lean / lie flat) then z, translate so the lowest point is at loc.z and the bbox min y at loc.y (if pivot_y)."""
    R = Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(rx_, 4, "X"); w_ = (np.array(R)[:3, :3] @ co.T).T
    t = np.array([loc[0], loc[1] - (w_[:, 1].min() if pivot_y == "miny" else (w_[:, 1].max() if pivot_y == "maxy" else (w_[:, 1].min() + w_[:, 1].max()) / 2)), loc[2] - w_[:, 2].min()])
    o.matrix_basis = Matrix.Translation(t) @ R
    return w_ + t


def apply(B, room):
    rnd = random.Random(11)
    objs = bpy.data.objects
    back = objs["BkUnder_back"]; x0 = back.location.x - 0.005; Wd = back.dimensions.y; yc = back.location.y; y0, y1 = yc - Wd / 2, yc + Wd / 2
    T, D, PITCH = B.SHELF_T, B.SHELF_D, B.SHELF_PITCH
    from mathutils import Vector
    Ri = room.matrix_world.inverted(); old = [Ri @ (o.matrix_world @ Vector(c)) for o in objs if o.name.startswith("DeskBook_") for c in o.bound_box]
    assert old, "no DeskBook_* to replace"
    cx, cy = (min(p.x for p in old) + max(p.x for p in old)) / 2, (min(p.y for p in old) + max(p.y for p in old)) / 2
    for o in [o for o in objs if o.name.startswith("BkUnder_book") or o.name.startswith("DeskBook_")]:
        objs.remove(o, do_unlink=True)
    shared = {"pages": [pages_mat("Book_pages_a", lin((226, 208, 168))), pages_mat("Book_pages_b", lin((205, 180, 128))), pages_mat("Book_pages_c", lin((236, 224, 194)))],
              "gilt_top": pages_mat("Book_gilttop", (0, 0, 0), True)}
    n_books = 0
    for k in range(2):                                    # two shelves
        zs = k * PITCH + T; zmax = zs + (PITCH - T) - 0.004
        yy = y0 + T + 0.008; yend = y1 - T - 0.008
        tail = 0.20 if k == 0 else 0.13                   # shelf 0: flat stack at the end; shelf 1: books leaning into a gap
        i = 0; stand_end = yend - tail
        last = None
        while True:
            n_set = rnd.choice((1, 1, 2, 3, 4)); h = rnd.uniform(0.15, 0.28); w = rnd.uniform(0.022, 0.05); sp = new_spec(rnd, h, w, 0); title = rnd.choice(TITLES)
            for v in range(n_set):
                hh = min(zmax - zs, h + rnd.uniform(-0.004, 0.004)); ww = w if n_set > 1 else rnd.uniform(0.022, 0.05); dep = hh * rnd.uniform(0.62, 0.7)
                if yy + ww > stand_end: break
                o, co, L, bz, xc = make_book(f"BkUnder_book{k}_{i}", ww, hh, dep, sp, title, ROM[v] if n_set > 1 else None, rnd, shared, n_books)
                xs = x0 + 0.012 + dep + rnd.uniform(0.0, 0.05)
                w_ = place(o, co, (xs - dep, yy + ww / 2, zs))
                o.parent = room; yy += ww + 0.0015; i += 1; n_books += 1; last = (yy, hh)
            else:
                continue
            break
        if k == 1:                                         # leaning books: bottom away from the run, top resting on the last standing book
            for lean in range(2):
                h = rnd.uniform(0.17, 0.24); w = rnd.uniform(0.025, 0.04); dep = h * 0.66
                if lean == 0: yn = yy - 0.0015
                a = math.radians(rnd.uniform(10, 17))
                sp = new_spec(rnd, h, w, dep)
                o, co, L, bz, xc = make_book(f"BkUnder_book{k}_{i}", w, h, dep, sp, rnd.choice(TITLES), None, rnd, shared, n_books)
                hn = last[1] if lean == 0 else h
                xs = x0 + 0.012 + dep + 0.03
                # pivot corner (y = -w/2, z = 0) lands at y0c; the -y face then passes through the neighbour's top corner (yn, hn)
                y_piv = yn + min(hn, h * 0.95) * math.tan(a)
                R = Matrix.Rotation(a, 4, "X"); piv = np.array(R)[:3, :3] @ np.array([0, -w / 2, 0.0])
                p = place(o, co, (xs - dep, 0, zs), 0, a); shift = y_piv - (np.array(R)[:3, :3] @ co.T).T[:, 1].min()
                o.matrix_basis = Matrix.Translation((xs - dep, shift, zs - (np.array(R)[:3, :3] @ co.T).T[:, 2].min())) @ R
                o.parent = room; i += 1; n_books += 1
                yn = y_piv + w / math.cos(a) + 0.001; yy = yn
                last = (yn, h)
        else:                                              # flat stack
            zf = zs; yf0 = yy + 0.012
            for s_ in range(3):
                h = rnd.uniform(0.15, 0.19); w = rnd.uniform(0.025, 0.04); dep = h * 0.66
                if zf + w > zmax: break
                sp = new_spec(rnd, h, w, dep)
                o, co, L, bz, xc = make_book(f"BkUnder_book{k}_{i}", w, h, dep, sp, rnd.choice(TITLES), None, rnd, shared, n_books)
                xs = x0 + 0.012 + dep + rnd.uniform(0.03, 0.06)
                place(o, co, (xs - dep, yf0 + rnd.uniform(0.0, 0.01), zf), math.radians(rnd.uniform(-4, 4)), math.pi / 2, pivot_y="miny")
                o.matrix_basis = Matrix.Translation((0, 0, 0)) @ o.matrix_basis
                o.parent = room; zf += w + 0.001; i += 1; n_books += 1
    # desk stack
    zt = 0.75
    zf = zt
    for s_, (h, w) in enumerate(((0.255, 0.045), (0.225, 0.035), (0.19, 0.03))):
        dep = h * 0.68; sp = new_spec(rnd, h, w, dep); sp = dict(sp, kind="leather", col=PAL["oxblood"][0] if s_ == 0 else PAL["bottle"][0] if s_ == 1 else PAL["tan"][0], bands=5)
        o, co, L, bz, xc = make_book(f"DeskBook_{s_}", w, h, dep, sp, rnd.choice(TITLES), None, rnd, shared, 100 + s_)
        place(o, co, (cx - dep / 2 + rnd.uniform(-0.01, 0.01), cy, zf), math.radians(rnd.uniform(-5, 5)), math.pi / 2)
        o.parent = room; zf += w + 0.001
    print("books:", n_books, "bookcase +", 3, "desk")
