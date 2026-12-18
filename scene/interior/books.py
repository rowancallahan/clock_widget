"""Procedural Italian books (1880-1930 editions) for the library bookcase (BkUnder_*) and the desk stack (DeskBook_*).
apply(B, room): B is the build module, room the Room object.  INT_QUALITY=preview|final (default final).

Every book is unique: own size, binding, wear seed and warp.  Real geometry: rounded spine with raised bands and head caps, board overhang
("squares"), inset page block, all on dense grids (0.4 mm rows on the spine, 4 mm grids on boards/pages in final) with low-amplitude deformation:
warped boards, swollen page block, dented corners, sagging leaners.  Shader: leather grain / cloth weave bump, gilt-tooling emboss mask, rubbed areas
glossier, cracked areas rougher, gilt worn dull, edge wear, foxed page edges.  Scuffing here is per-material; the global grime pass is separate.
Typeface: Bodoni Moda (Owen Earle, SIL Open Font Licence 1.1, google/fonts), downloaded to scene/cache/fonts on first use.
Titles: public-domain Italian classics plus plain-text period imprints (no logos). No error handling on purpose: asserts only."""
import math, os, random, urllib.request
import bpy, bmesh, numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFont

Q = os.environ.get("INT_QUALITY", "final"); assert Q in ("preview", "final")
FINAL = Q == "final"
ROW, NTH, DENS, GRID, BEVSEG = (0.0004, 32, 7000, 0.004, 3) if FINAL else (0.002, 10, 2500, 0.012, 1)
TB, SQ = 0.0025, 0.003                       # board thickness, squares (board overhang)
_here = os.path.dirname(os.path.abspath(__file__)); _dir = os.path.join(_here, "..", "cache", "interior"); _fonts = os.path.join(_here, "..", "cache", "fonts")
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/bodonimoda/BodoniModa%5Bopsz%2Cwght%5D.ttf"
FONT = os.path.join(_fonts, "BodoniModa.ttf")
if not os.path.exists(FONT):
    os.makedirs(_fonts, exist_ok=True); urllib.request.urlretrieve(FONT_URL, FONT)
assert os.path.getsize(FONT) > 100000
_fc = {}
def font(size, wght=800):
    if (size, wght) not in _fc:
        f = ImageFont.truetype(FONT, max(6, int(size))); f.set_variation_by_axes([wght, 11]); _fc[(size, wght)] = f
    return _fc[(size, wght)]

lin = lambda c: tuple((x / 255) ** 2.2 for x in c)
PAL = {  # name: (sRGB, kind)
    "oxblood": ((98, 22, 24), "leather"), "bottle": ((32, 66, 46), "leather"), "tan": ((156, 100, 54), "leather"), "brown": ((78, 46, 28), "leather"),
    "burgundy": ((112, 52, 38), "leather"), "black": ((34, 28, 26), "leather"), "navy": ((30, 42, 80), "cloth"), "olive": ((88, 86, 44), "cloth"),
    "slate": ((52, 64, 82), "cloth"), "rust": ((132, 62, 40), "cloth"), "vellum": ((218, 204, 168), "vellum")}
# (author, title, volumes, imprint, size class) size: s small 0.15-0.19, m 0.19-0.24, l 0.24-0.29
CAT = [("MANZONI", "I PROMESSI SPOSI", 3, "LE MONNIER · FIRENZE", "m"), ("DANTE", "LA DIVINA COMMEDIA", 3, "BARBÈRA · FIRENZE", "m"), ("LEOPARDI", "CANTI", 1, "LE MONNIER · FIRENZE", "s"),
       ("VERGA", "I MALAVOGLIA", 1, "TREVES · MILANO", "s"), ("VERGA", "MASTRO-DON GESUALDO", 1, "TREVES · MILANO", "s"), ("COLLODI", "PINOCCHIO", 1, "PARAVIA · TORINO", "s"),
       ("DE AMICIS", "CUORE", 1, "TREVES · MILANO", "s"), ("CARDUCCI", "ODI BARBARE", 1, "ZANICHELLI · BOLOGNA", "s"), ("PASCOLI", "MYRICAE", 1, "GIUSTI · LIVORNO", "s"),
       ("FOGAZZARO", "PICCOLO MONDO ANTICO", 1, "HOEPLI · MILANO", "m"), ("PETRARCA", "IL CANZONIERE", 1, "BARBÈRA · FIRENZE", "s"), ("ARIOSTO", "ORLANDO FURIOSO", 4, "LE MONNIER · FIRENZE", "m"),
       ("TASSO", "GERUSALEMME LIBERATA", 1, "BARBÈRA · FIRENZE", "m"), ("FOSCOLO", "DEI SEPOLCRI", 1, "LE MONNIER · FIRENZE", "s"), ("GOLDONI", "COMMEDIE SCELTE", 2, "SONZOGNO · MILANO", "m"),
       ("BOCCACCIO", "IL DECAMERONE", 2, "SONZOGNO · MILANO", "m"), ("MACHIAVELLI", "IL PRINCIPE", 1, "BARBÈRA · FIRENZE", "s"), ("NIEVO", "CONFESSIONI D'UN ITALIANO", 2, "LE MONNIER · FIRENZE", "m"),
       ("PELLICO", "LE MIE PRIGIONI", 1, "PARAVIA · TORINO", "s"), ("ALFIERI", "TRAGEDIE", 3, "LE MONNIER · FIRENZE", "m"), ("D'ANNUNZIO", "IL PIACERE", 1, "TREVES · MILANO", "s"),
       ("GUICCIARDINI", "STORIA D'ITALIA", 4, "BARBÈRA · FIRENZE", "l"), ("MANZONI", "ADELCHI", 1, "LE MONNIER · FIRENZE", "s"), ("DE SANCTIS", "STORIA DELLA LETT. ITALIANA", 2, "MORANO · NAPOLI", "l"),
       ("", "IL VINO BAROLO", 1, "UTET · TORINO", "m"), ("", "ALMANACCO AGRARIO", 1, "HOEPLI · MILANO", "m"), ("", "MANUALE DEL VIGNAIUOLO", 1, "HOEPLI · MILANO", "s"),
       ("", "ENOLOGIA PRATICA", 1, "HOEPLI · MILANO", "s"), ("", "TRATTATO DI VITICOLTURA", 2, "UTET · TORINO", "l"), ("", "L'ARTE DI FARE IL VINO", 1, "BARBÈRA · FIRENZE", "s"),
       ("", "CANTINA E CAMPAGNA", 1, "HOEPLI · MILANO", "m"), ("", "LE MALATTIE DELLA VITE", 1, "UTET · TORINO", "s"), ("", "IL PODERE PIEMONTESE", 1, "UTET · TORINO", "m")]
ROM = ["I", "II", "III", "IV", "V", "VI"]


# ------------------------------------------------------------------------------------------------------------------ shader helpers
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
    bv = nt.nodes.new("ShaderNodeBevel"); bv.inputs["Radius"].default_value = 0.0015; bv.samples = 6
    gn = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    nt.links.new(bv.outputs[0], dot.inputs[0]); nt.links.new(gn.outputs["Normal"], dot.inputs[1])
    nz_w = noise(nt, P, 220, 5)
    edge = M(nt, "MULTIPLY", mr(nt, dot.outputs["Value"], 0.985, 0.80, 0.0, 1.0), mr(nt, nz_w, 0.30, 0.55, 0.25, 1.0), clamp=True)
    edge = M(nt, "MULTIPLY", edge, wear * 2.6, clamp=True)
    mott = noise(nt, P, 18, 6); fine = noise(nt, P, 500, 3)
    base = tuple(lin(col)); wornc = tuple(min(1.0, c * 1.9 + 0.07) for c in base)
    scuff = mr(nt, noise(nt, P, 11, 5), 0.52, 0.78, 0.0, 1.0)                 # rubbed patches
    vc = nt.nodes.new("ShaderNodeTexVoronoi"); vc.feature = "DISTANCE_TO_EDGE"; vc.inputs["Scale"].default_value = 70; nt.links.new(P, vc.inputs["Vector"])
    crack = M(nt, "MULTIPLY", mr(nt, vc.outputs["Distance"], 0.0, 0.035, 1.0, 0.0), mr(nt, noise(nt, P, 7, 3), 0.55, 0.7, 0.0, 1.0))   # dried-out cracks along the joints
    if mask:
        im = nt.nodes.new("ShaderNodeTexImage"); im.image = mask; im.interpolation = "Linear"; im.extension = "EXTEND"
        nt.links.new(tc.outputs["UV"], im.inputs[0])
        sep = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(im.outputs["Color"], sep.inputs[0])
        gwear = M(nt, "MULTIPLY", M(nt, "SUBTRACT", 1.0, edge), mr(nt, noise(nt, P, 90, 3), 0.3, 0.5, 0.65, 1.0))
        g_ = M(nt, "MULTIPLY", sep.outputs["Red"], gwear, clamp=True)       # rubbed, broken gilt
        lab = sep.outputs["Green"]
    else:
        g_ = 0.0; lab = 0.0; gwear = 1.0
    c = mixc(nt, M(nt, "MULTIPLY", mr(nt, mott, 0.35, 0.65, 0.0, 0.5), 1.0), base, tuple(c * 0.55 for c in base))
    if label: c = mixc(nt, lab, c, lin(label))
    lum = 0.3 * base[0] + 0.5 * base[1] + 0.2 * base[2]
    c = mixc(nt, M(nt, "MULTIPLY", scuff, 0.55 * wear), c, tuple(0.55 * x + 0.45 * lum + 0.03 for x in base))
    c = mixc(nt, M(nt, "MULTIPLY", crack, 0.5), c, tuple(x * 0.6 for x in base))
    c = mixc(nt, edge, c, wornc)
    c = mixc(nt, g_, c, lin(gilt))
    nt.links.new(c, b.inputs["Base Color"])
    if kind == "leather":
        v = nt.nodes.new("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = 1100; nt.links.new(P, v.inputs["Vector"])
        v2 = nt.nodes.new("ShaderNodeTexVoronoi"); v2.inputs["Scale"].default_value = 330; nt.links.new(P, v2.inputs["Vector"])
        grain = M(nt, "ADD", M(nt, "MULTIPLY", v.outputs["Distance"], 0.6), M(nt, "MULTIPLY", v2.outputs["Distance"], 0.5)); rough = 0.42
    elif kind == "cloth":
        w1 = nt.nodes.new("ShaderNodeTexWave"); w1.bands_direction = "Z"; w1.inputs["Scale"].default_value = 1500; nt.links.new(P, w1.inputs["Vector"])
        w2 = nt.nodes.new("ShaderNodeTexWave"); w2.bands_direction = "Y"; w2.inputs["Scale"].default_value = 1500; nt.links.new(P, w2.inputs["Vector"])
        grain = M(nt, "ADD", M(nt, "MULTIPLY", w1.outputs["Fac"], w2.outputs["Fac"]), M(nt, "MULTIPLY", fine, 0.5)); rough = 0.85
    else:
        grain = M(nt, "MULTIPLY", fine, 0.7); rough = 0.5
    h = M(nt, "ADD", M(nt, "MULTIPLY", grain, 0.5), M(nt, "MULTIPLY", g_, -0.9))
    h = M(nt, "ADD", h, M(nt, "MULTIPLY", lab, 0.7)); h = M(nt, "ADD", h, M(nt, "MULTIPLY", crack, -0.8))
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0006; bp.inputs["Strength"].default_value = 0.8
    nt.links.new(h, bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    r_ = M(nt, "ADD", rough, M(nt, "MULTIPLY", mott, 0.2))
    r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", scuff, -0.18 if kind == "leather" else 0.05))        # rubbed leather turns glossy
    r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", crack, 0.28)); r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", edge, 0.3))   # cracks and worn edges are matt
    gil = M(nt, "ADD", 0.22, M(nt, "MULTIPLY", M(nt, "SUBTRACT", 1.0, gwear), 0.5))               # worn gilt turns dull
    r_ = M(nt, "ADD", M(nt, "MULTIPLY", r_, M(nt, "SUBTRACT", 1.0, g_)), M(nt, "MULTIPLY", g_, gil), clamp=True)
    nt.links.new(r_, b.inputs["Roughness"])
    nt.links.new(M(nt, "MULTIPLY", g_, (1.0 if metallic_gilt else 0.0) if mask else 0.0), b.inputs["Metallic"])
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


# ------------------------------------------------------------------------------------------------------------------ gilt masks
def text_strip(txt, length_px, width_px, wght, frac=0.9, maxsize=400):
    """White-on-black strip of txt fitted to length_px x width_px (text runs along the length)."""
    size = 8
    while size < maxsize and font(size + 1, wght).getlength(txt) < length_px * frac and size + 1 < width_px * 0.7: size += 1
    tw = Image.new("L", (int(length_px), int(width_px)), 0); ImageDraw.Draw(tw).text((length_px / 2, width_px / 2), txt, font=font(size, wght), fill=255, anchor="mm")
    return tw


def spine_mask(L, h, bands, author, title, vol, imprint, style):
    """RGB mask (R gilt, G label), width = spine arc length L, height h; row 0 = head. Title in panel 1, author in panel 2, imprint in the last panel."""
    W, H = max(8, int(L * DENS)), int(h * DENS); r = np.zeros((H, W, 3), np.uint8); im = Image.fromarray(r); d = ImageDraw.Draw(im)
    px = lambda z: (h - z) * DENS; lw = max(2, int(0.0008 * DENS))
    for zc in bands:
        for dz in (-0.0075, -0.0058, 0.0058, 0.0075): d.line([(0, px(zc + dz)), (W, px(zc + dz))], fill=(255, 0, 0), width=lw)
    for dz in (0.003, 0.005):
        for y in (px(h - dz), px(dz)): d.line([(0, y), (W, y)], fill=(255, 0, 0), width=lw)
    edges = [h] + sorted(bands, reverse=True) + [0.0]; r = np.array(im)
    def put(txt, z1, z0, wght, across=0.5, frac=0.9, size_w=0.7):
        nonlocal r
        y0, y1 = int(px(z1)), int(px(z0)); t = np.array(text_strip(txt, (y1 - y0), W * size_w, wght, frac).rotate(-90, expand=True))   # reads head -> tail
        tx = int(W * across - t.shape[1] / 2); tx = max(0, min(tx, W - t.shape[1])); sub = r[y0:y0 + t.shape[0], tx:tx + t.shape[1], 0]
        sub[:] = np.maximum(sub, t[:sub.shape[0], :sub.shape[1]])
    n_pan = len(edges) - 1
    for i in range(n_pan):
        z0, z1 = edges[i + 1] + 0.009, edges[i] - 0.009; zm = (z0 + z1) / 2
        if z1 - z0 < 0.012 or style == "plain": continue
        if i == 1 and title:
            if style == "label": r[int(px(z1)):int(px(z0)), int(W * 0.08):int(W * 0.92), 1] = 255
            put(title, z1, z0, 800, 0.5 if not vol else 0.36, 0.92)
            if vol: put("VOL. " + vol, z1, z0, 600, 0.78, 0.5, 0.4)
        elif i == 2 and author: put(author, z1, z0, 700, 0.5, 0.88)
        elif i == n_pan - 1 and imprint and n_pan > 3: put(imprint, z1, z0, 500, 0.5, 0.95, 0.35)
        elif style in ("tooled", "label"):
            im = Image.fromarray(r); d = ImageDraw.Draw(im); s = min(W * 0.28, (z1 - z0) * DENS * 0.4); cx, cy = W / 2, px(zm)
            d.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], outline=(255, 0, 0), width=lw); d.ellipse([cx - s * 0.12, cy - s * 0.12, cx + s * 0.12, cy + s * 0.12], fill=(255, 0, 0)); r = np.array(im)
    return Image.fromarray(r)


def board_mask(w, h, kind, author, title):
    W, H = int(w * DENS), int(h * DENS); im = Image.new("RGB", (W, H), (0, 0, 0)); d = ImageDraw.Draw(im); lw = max(2, int(0.0007 * DENS))
    for inset in ((0.009, 0.012) if kind == "double" else (0.010,)):
        i = inset * DENS; d.rectangle([i, i, W - i, H - i], outline=(255, 0, 0), width=lw)
    for cx, cy in ((0.017, 0.017), (w - 0.017, 0.017), (0.017, h - 0.017), (w - 0.017, h - 0.017)):
        s = 0.004 * DENS; cx, cy = cx * DENS, cy * DENS; d.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], fill=(255, 0, 0))
    if title and kind == "double":                       # small gilt title on the front board
        sz = int(W * 0.07)
        while font(sz, 800).getlength(title) > W * 0.78: sz -= 2
        d.text((W / 2, H * 0.38), title, font=font(sz, 800), fill=(255, 0, 0), anchor="mm")
    return im


# ------------------------------------------------------------------------------------------------------------------ geometry
def build_book(name, w, h, dep, spec, mats, rnd, sag=0.0):
    """Local frame: x 0 (fore-edge) .. dep (spine), y +-w/2, z 0..h. Returns (object, local vertex array, spine arc length)."""
    kind = spec["kind"]; bands_n = spec["bands"]
    pw = w - 2 * TB; ry = pw / 2 + TB; rx = ry * (0.9 if kind != "vellum" else 0.5); xc = dep - rx - 0.003
    assert pw > 0.012 and xc > 0.05
    nth = NTH; th = np.linspace(-math.pi / 2, math.pi / 2, nth + 1); ex, ey = rx * np.cos(th), ry * np.sin(th)
    cum = np.concatenate([[0], np.cumsum(np.hypot(np.diff(ex), np.diff(ey)))]); L = cum[-1]
    bz, bw_ = spec["bz"], spec["bw"]
    nz = int(math.ceil(h / ROW)); z = np.linspace(0, h, nz + 1); dd = np.zeros_like(z)
    for zc, hh_ in zip(bz, bw_): dd += hh_ * (0.5 + 0.5 * np.cos(np.pi * np.clip(np.abs(z - zc) / 0.0035, 0, 1))) ** 1.5 * (1 + 0.04 * np.sin(z * 900 + zc * 50))
    zd = np.minimum(z, h - z); dd += 0.0012 * (0.5 + 0.5 * np.cos(np.pi * np.clip(zd / 0.006, 0, 1))) ** 2
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UV")
    sv = [[bm.verts.new((xc + ex[i] + dd[j] * math.cos(th[i]), ey[i] + dd[j] * 0.5 * math.sin(th[i]), z[j])) for j in range(nz + 1)] for i in range(nth + 1)]
    for i in range(nth):
        for j in range(nz):
            f = bm.faces.new((sv[i][j], sv[i + 1][j], sv[i + 1][j + 1], sv[i][j + 1])); f.material_index = 0
            for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))): lp[uvl].uv = (cum[ii] / L, z[jj] / h)
    for jj, up in ((nz, True), (0, False)):
        inner = [bm.verts.new((xc + (rx - 0.0012) * math.cos(t_), (ry - 0.0012) * math.sin(t_), z[jj] + (-0.0004 if up else 0.0004))) for t_ in th]
        for i in range(nth):
            q = (sv[i][jj], sv[i + 1][jj], inner[i + 1], inner[i]); f = bm.faces.new(q if up else q[::-1]); f.material_index = 0
            for lp in f.loops: lp[uvl].uv = (0.0, 0.0)
    nxb, nzb = max(2, int(xc / GRID)), max(2, int(h / GRID)); bx1 = xc + 0.0005
    def slab(s):                                            # board: dense lattice shell
        y0, y1 = (ry - TB, ry) if s > 0 else (-ry, -ry + TB)
        V = {}
        def vv(i, j, k):
            if (i, j, k) not in V: V[(i, j, k)] = bm.verts.new((bx1 * i / nxb, (y0, y1)[k], h * j / nzb))
            return V[(i, j, k)]
        cells = [((i, j, 0), (i + 1, j, 0), (i + 1, j + 1, 0), (i, j + 1, 0)) for i in range(nxb) for j in range(nzb)] + [((i, j, 1), (i, j + 1, 1), (i + 1, j + 1, 1), (i + 1, j, 1)) for i in range(nxb) for j in range(nzb)]
        cells += [((0, j, 0), (0, j + 1, 0), (0, j + 1, 1), (0, j, 1)) for j in range(nzb)] + [((nxb, j, 0), (nxb, j, 1), (nxb, j + 1, 1), (nxb, j + 1, 0)) for j in range(nzb)]
        cells += [((i, 0, 0), (i, 0, 1), (i + 1, 0, 1), (i + 1, 0, 0)) for i in range(nxb)] + [((i, nzb, 0), (i + 1, nzb, 0), (i + 1, nzb, 1), (i, nzb, 1)) for i in range(nxb)]
        fs = []
        for c in cells:
            f = bm.faces.new([vv(*p) for p in c]); f.material_index = 1; fs.append(f)
            for lp in f.loops: lp[uvl].uv = (lp.vert.co.x / bx1, lp.vert.co.z / h)
        bmesh.ops.recalc_face_normals(bm, faces=fs)
    slab(-1); slab(1)
    ox, oy = rx - 0.0012, pw / 2; nxp = max(2, int((xc - SQ) / GRID)); nzp = max(2, int((h - 2 * SQ) / GRID)); nfe = max(2, int(pw / 0.003))
    pr = [(SQ + (xc - SQ) * i / nxp, -oy) for i in range(nxp)] + [(xc + ox * math.cos(t_), oy * math.sin(t_)) for t_ in th] + [(xc - (xc - SQ) * i / nxp, oy) for i in range(1, nxp)]
    pr += [(SQ, oy - 2 * oy * i / nfe) for i in range(nfe)]
    zs_ = np.linspace(SQ, h - SQ, nzp + 1); rings = [[bm.verts.new((x, y, zz)) for x, y in pr] for zz in zs_]; npr = len(pr); pf = []
    for j in range(nzp):
        for k in range(npr): pf.append(bm.faces.new((rings[j][k], rings[j][(k + 1) % npr], rings[j + 1][(k + 1) % npr], rings[j + 1][k])))
    pf.append(bm.faces.new(rings[0])); top = bm.faces.new(rings[-1][::-1]); pf.append(top)
    for f in pf:
        f.material_index = 2
        for lp in f.loops: lp[uvl].uv = (0.0, 0.0)
    top.material_index = 3
    bmesh.ops.recalc_face_normals(bm, faces=pf)
    for f in bm.faces: f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > 0.7: e.smooth = False
    # --- region per vertex (0 spine, 1 board, 2 pages) then low-amplitude deformation
    reg = np.array([min(f.material_index for f in v.link_faces) for v in bm.verts]); reg[reg == 3] = 2
    co = np.array([v.co[:] for v in bm.verts])
    co = deform(co, reg, w, h, dep, xc, ry, spec, rnd, sag)
    for v, c_ in zip(bm.verts, co): v.co = c_
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m_ in mats: me.materials.append(m_)
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    bv = o.modifiers.new("bev", "BEVEL"); bv.width = 0.0007; bv.segments = BEVSEG; bv.limit_method = "ANGLE"; bv.angle_limit = math.radians(40)
    if not FINAL: o["proxy"] = True
    out = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", out); out = out.reshape(-1, 3)
    assert out[:, 2].min() > -0.004 and out[:, 0].max() <= dep + 0.002 and abs(out[:, 1]).max() < w / 2 + 0.004 + abs(sag), (out.min(0), out.max(0), w, dep, h)
    return o, out, L


def deform(co, reg, w, h, dep, xc, ry, spec, rnd, sag):
    """Slightly warped boards, swollen page block, dented corners, low-frequency noise, sagging leaners. Amplitudes ~0.2-1.5 mm."""
    x, y, z = co[:, 0].copy(), co[:, 1].copy(), co[:, 2].copy(); sy = np.sign(y + 1e-9)
    swell = rnd.uniform(0.0002, 0.0010) * spec.get("swell", 1.0); warp = rnd.uniform(-0.0010, 0.0010) * spec.get("warp", 1.0); twist = rnd.uniform(-0.0006, 0.0006)
    prof = np.sin(np.pi * np.clip(z / h, 0, 1)) * np.sin(np.pi * np.clip(x / max(xc, 1e-3), 0, 1))
    dy = np.zeros_like(y)
    dy += np.where(reg == 2, sy * swell * np.sin(np.pi * np.clip((z - SQ) / (h - 2 * SQ), 0, 1)), 0)                    # page block swells toward its middle
    dy += np.where(reg == 1, sy * swell * 0.9 * prof + warp * prof + twist * (z / h - 0.5) * (x / xc), 0)             # boards follow it, plus warp and twist
    dy += np.where(reg == 0, sy * swell * 0.9 * np.sin(np.pi * np.clip(z / h, 0, 1)) * np.abs(y) / ry, 0)
    dx = np.zeros_like(x); dz = np.zeros_like(z)
    for cx, cz in ((0.0, 0.0), (xc, 0.0), (0.0, h), (xc, h)):                                                     # dented / rounded corners on the boards
        a = rnd.uniform(0.0, 1.0) ** 2 * 0.0016; g = np.exp(-((x - cx) ** 2 + (z - cz) ** 2) / (0.007 ** 2)) * (reg == 1)
        dx += g * a * np.sign(xc / 2 - cx); dz += g * a * np.sign(h / 2 - cz); dy -= g * a * 0.5 * sy
    ph = [rnd.uniform(0, 6.28) for _ in range(6)]
    nzz = (np.sin(z * 90 + ph[0]) * np.sin(x * 70 + ph[1]) + 0.6 * np.sin(z * 210 + ph[2] + x * 130) + 0.4 * np.sin(x * 300 + ph[3] - z * 170)) * 0.00012   # fine waviness
    dy += nzz * sy * (reg != 2); dx += np.sin(z * 60 + ph[4]) * 0.00015 * (reg == 1); dz += np.sin(x * 80 + ph[5]) * 0.0001 * (reg == 1)
    if sag: dy += sag * (z / h) ** 2                                                                              # leaner: bows down under its own weight
    return np.stack([x + dx, y + dy, z + dz], 1)


def new_spec(rnd, kind_hint=None):
    nm = kind_hint or rnd.choice(list(PAL)); col, kind = PAL[nm]
    return dict(col=col, kind=kind, name=nm, cover_col=col, cover_kind=kind)


def finish_spec(spec, h, rnd):
    kind = spec["kind"]; nb = 0
    if kind == "leather": nb = rnd.choice((0, 4, 4, 5, 5)) if h > 0.2 else rnd.choice((0, 4, 4))
    if spec.get("flat"): nb = 0
    spec["bands"] = nb
    if nb:
        pw_ = np.array(([0.55, 1.7] + [1.0] * (nb - 1))[:nb + 1]); spec["bz"] = [h * (0.95 - 0.88 * f) for f in (np.cumsum(pw_) / pw_.sum())[:-1]]
        spec["bw"] = [rnd.uniform(0.0011, 0.0017) for _ in range(nb)]
    else:
        spec["bz"] = []; spec["bw"] = []
        spec["fake"] = [h * 0.82, h * 0.62, h * 0.30] if kind != "vellum" else [h * 0.78]
    return spec


def make_book(name, w, h, dep, spec, entry, vol, rnd, shared, seed, sag=0.0):
    spec = finish_spec(spec, h, rnd); kind = spec["kind"]; author, title, imprint = entry
    style = ("label" if rnd.random() < 0.6 else "tooled") if kind == "leather" else ("plain" if kind == "vellum" and rnd.random() < 0.4 else "direct")
    pw = w - 2 * TB; ry = pw / 2 + TB; rx = ry * (0.9 if kind != "vellum" else 0.5)
    bz = spec["bz"] or spec["fake"]
    th = np.linspace(-math.pi / 2, math.pi / 2, NTH + 1); L = float(np.hypot(np.diff(rx * np.cos(th)), np.diff(ry * np.sin(th))).sum())
    gold = kind != "cloth" or rnd.random() < 0.5
    gilt = (212, 170, 80) if gold else ((20, 18, 16) if spec["col"][0] > 70 else (200, 180, 120)); metal = gold
    sm = spine_mask(L, h, bz, author, title, vol, imprint, style)
    lab = rnd.choice([(96, 24, 26), (30, 60, 44), (20, 20, 22)]) if style == "label" else None
    spine = surface_mat("Book_spine", spec["col"], kind, load_img(sm), gilt, metal, label=lab, wear=rnd.uniform(0.3, 0.9), seed=seed)
    bmk = board_mask(dep - rx, h, rnd.choice(("double", "single")), author, title) if (kind == "leather" and rnd.random() < 0.55) else None
    cover = surface_mat("Book_cover", spec["cover_col"], spec["cover_kind"], load_img(bmk) if bmk else None, gilt, metal, wear=rnd.uniform(0.3, 0.9), seed=seed + 7)
    pg = shared["pages"][rnd.randrange(len(shared["pages"]))]
    mats = [spine, cover, pg, shared["gilt_top"] if rnd.random() < 0.4 else pg]
    return build_book(name, w, h, dep, spec, mats, rnd, sag)


def place(o, co, loc, rz=0.0, rx_=0.0, pivot_y=None):
    R = Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(rx_, 4, "X"); w_ = (np.array(R)[:3, :3] @ co.T).T
    t = np.array([loc[0], loc[1] - (w_[:, 1].min() if pivot_y == "miny" else (w_[:, 1].max() if pivot_y == "maxy" else (w_[:, 1].min() + w_[:, 1].max()) / 2)), loc[2] - w_[:, 2].min()])
    o.matrix_basis = Matrix.Translation(t) @ R
    return w_ + t


SIZES = {"s": (0.15, 0.19), "m": (0.19, 0.24), "l": (0.24, 0.285)}


def pick_entry(rnd, used):
    ents = [e for e in CAT if e[1] not in used] or CAT
    e = rnd.choice(ents); used.add(e[1]); return e


def apply(B, room):
    rnd = random.Random(11); objs = bpy.data.objects
    back = objs["BkUnder_back"]; x0 = back.location.x - 0.005; Wd = back.dimensions.y; yc = back.location.y; y0, y1 = yc - Wd / 2, yc + Wd / 2
    T, PITCH = B.SHELF_T, B.SHELF_PITCH
    Ri = room.matrix_world.inverted(); old = [Ri @ (o.matrix_world @ Vector(c)) for o in objs if o.name.startswith("DeskBook_") for c in o.bound_box]
    assert old, "no DeskBook_* to replace"
    cx, cy = (min(p.x for p in old) + max(p.x for p in old)) / 2, (min(p.y for p in old) + max(p.y for p in old)) / 2
    for o in [o for o in objs if o.name.startswith("BkUnder_book") or o.name.startswith("DeskBook_")]: objs.remove(o, do_unlink=True)
    shared = {"pages": [pages_mat("Book_pages_a", lin((226, 208, 168))), pages_mat("Book_pages_b", lin((205, 180, 128))), pages_mat("Book_pages_c", lin((236, 224, 194)))],
              "gilt_top": pages_mat("Book_gilttop", (0, 0, 0), True)}
    used = set(); n_books = 0; polys = 0
    def spawn(name, w, h, dep, spec, entry, vol, sag=0.0):
        nonlocal n_books, polys
        o, co, L = make_book(name, w, h, dep, spec, entry, vol, rnd, shared, n_books, sag); n_books += 1; polys += len(o.data.polygons); return o, co
    for k in range(2):
        zs = k * PITCH + T; zmax = zs + (PITCH - T) - 0.004
        yy = y0 + T + 0.008; yend = y1 - T - 0.008; tail = 0.21 if k == 0 else 0.13; stand_end = yend - tail; i = 0; last = None; special = 0
        while True:
            r_ = rnd.random(); ent = pick_entry(rnd, used); author, title, nv, imprint, sc = ent
            if r_ < 0.1 and special < 2:                      # ledger (registro) or dictionary: tall, thick
                special += 1; sp = new_spec(rnd, "black"); sp["cover_col"], sp["cover_kind"] = PAL["olive"] if rnd.random() < .5 else PAL["rust"]
                h, w = rnd.uniform(0.26, 0.285), rnd.uniform(0.045, 0.06); sets = [("", "REGISTRO" if rnd.random() < 0.6 else "VOCABOLARIO", "", 1)]; sp["flat"] = True
            else:
                lo, hi = SIZES[sc]; h = rnd.uniform(lo, hi); w = rnd.uniform(0.022, 0.05); sp = new_spec(rnd); sets = [(author, title, imprint, nv)]
            a_, t_, im_, nv_ = sets[0]; nv_ = max(1, min(nv_, 4)) if nv_ > 1 else 1
            for v in range(nv_):
                hh = min(zmax - zs, h + rnd.uniform(-0.003, 0.003)); ww = (w if nv_ > 1 else rnd.uniform(0.022, 0.05)) * rnd.uniform(0.96, 1.04); dep = hh * rnd.uniform(0.62, 0.7)
                if yy + ww > stand_end: break
                s2 = dict(sp)
                o, co = spawn(f"BkUnder_book{k}_{i}", ww, hh, dep, s2, (a_, t_, im_), ROM[v] if nv_ > 1 else None)
                xs = x0 + 0.012 + dep + rnd.uniform(0.0, 0.05); place(o, co, (xs - dep, yy + ww / 2, zs))
                o.parent = room; yy += ww + 0.0015; i += 1; last = (yy, hh)
            else:
                continue
            break
        if k == 1:                                         # leaning books: bottom away from the run, top resting on the last standing book
            yn = yy - 0.0015
            for lean in range(2):
                h = rnd.uniform(0.17, 0.24); w = rnd.uniform(0.025, 0.04); dep = h * 0.66; a = math.radians(rnd.uniform(10, 17)); au, ti, nv, im, sc = pick_entry(rnd, used)
                o, co = spawn(f"BkUnder_book{k}_{i}", w, h, dep, new_spec(rnd), (au, ti, im), None, sag=rnd.uniform(0.002, 0.005))
                hn = last[1] if lean == 0 else h; xs = x0 + 0.012 + dep + 0.03; y_piv = yn + min(hn, h * 0.95) * math.tan(a)
                R = np.array(Matrix.Rotation(a, 4, "X"))[:3, :3]; rc = (R @ co.T).T
                o.matrix_basis = Matrix.Translation((xs - dep, y_piv - rc[:, 1].min(), zs - rc[:, 2].min())) @ Matrix.Rotation(a, 4, "X")
                o.parent = room; i += 1; yn = y_piv + w / math.cos(a) + 0.001; last = (yn, h)
        else:
            zf = zs; yf0 = yy + 0.012
            for s_ in range(3):
                h = rnd.uniform(0.15, 0.19); w = rnd.uniform(0.025, 0.04); dep = h * 0.66
                if zf + w > zmax: break
                au, ti, nv, im, sc = pick_entry(rnd, used)
                o, co = spawn(f"BkUnder_book{k}_{i}", w, h, dep, new_spec(rnd), (au, ti, im), None)
                xs = x0 + 0.012 + dep + rnd.uniform(0.03, 0.06)
                place(o, co, (xs - dep, yf0 + rnd.uniform(0.0, 0.01), zf), math.radians(rnd.uniform(-4, 4)), math.pi / 2, pivot_y="miny")
                o.parent = room; zf += w + 0.001; i += 1
    zt = 0.75; zf = zt
    for s_, (h, w) in enumerate(((0.255, 0.045), (0.225, 0.035), (0.19, 0.03))):
        dep = h * 0.68; sp = new_spec(rnd, ("oxblood", "bottle", "tan")[s_]); au, ti, nv, im, sc = pick_entry(rnd, used)
        o, co = spawn(f"DeskBook_{s_}", w, h, dep, sp, (au, ti, im), None)
        place(o, co, (cx - dep / 2 + rnd.uniform(-0.01, 0.01), cy, zf), math.radians(rnd.uniform(-5, 5)), math.pi / 2); o.parent = room; zf += w + 0.001
    print(f"books[{Q}]: {n_books} books, {polys} polys")
