"""Procedural antique Italian books for the library bookcase (BkUnder_*) and the desk stack (DeskBook_*).
apply(B, room): B is the build module, room the Room object. INT_QUALITY=preview (default; coarse proxies tagged proxy=True) | final.
Geometry: structured grids (spine with raised bands; boards; page block) deformed per book (warped boards, swollen block, sag, dented corners).
Shader: leather grain, gilt-tooling mask, wear that changes the light response (burnished spine glossier, cracked hinge rougher,
gilt worn dull, abraded edges, foxed page edges). Type: Bodoni Moda (SIL OFL 1.1, Indestructible Type / Owen Earl), fetched into scene/cache. Asserts only."""
import math, os, random, urllib.request
import bpy, bmesh, numpy as np
from mathutils import Matrix
from PIL import Image, ImageDraw, ImageFont

FINE = os.environ.get("INT_QUALITY", "preview") == "final"
assert os.environ.get("INT_QUALITY", "preview") in ("preview", "final")
TB, SQ = 0.0025, 0.003                      # board thickness, squares (board overhang)
DENS = 8000 if FINE else 2500               # mask px per metre
STEP = 0.0025 if FINE else 0.014            # board / page grid pitch (m)
ZSTEP, NTH = (0.0006, 16) if FINE else (0.004, 8)   # spine row pitch, arc segments
_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "interior")
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/bodonimoda/BodoniModa%5Bopsz%2Cwght%5D.ttf"
lin = lambda c: tuple((x / 255) ** 2.2 for x in c)
PAL = {
    "oxblood": ((98, 22, 24), "leather"), "bottle": ((32, 66, 46), "leather"), "tan": ((156, 100, 54), "leather"),
    "brown": ((78, 46, 28), "leather"), "burgundy": ((112, 52, 38), "leather"), "black": ((34, 28, 26), "leather"),
    "navy": ((30, 42, 80), "cloth"), "olive": ((88, 86, 44), "cloth"), "slate": ((52, 64, 82), "cloth"), "rust": ((132, 62, 40), "cloth"),
    "vellum": ((218, 204, 168), "vellum")}
# (author, title, imprint, preferred kind or None, volumes). Public-domain Italian classics, farming, ledgers, dictionary. Plain-text imprints.
CAT = [
    ("MANZONI", "I PROMESSI SPOSI", "MILANO · 1840", "leather", 3), ("DANTE", "LA DIVINA COMMEDIA", "FIRENZE · LE MONNIER", "leather", 3),
    ("LEOPARDI", "CANTI", "FIRENZE · 1845", "leather", 1), ("VERGA", "I MALAVOGLIA", "MILANO · TREVES 1881", "cloth", 1),
    ("DE AMICIS", "CUORE", "MILANO · TREVES 1886", "cloth", 1), ("COLLODI", "PINOCCHIO", "FIRENZE · BEMPORAD", "cloth", 1),
    ("CARDUCCI", "ODI BARBARE", "BOLOGNA · 1877", "leather", 1), ("PASCOLI", "MYRICAE", "LIVORNO · 1891", "cloth", 1),
    ("FOGAZZARO", "PICCOLO MONDO ANTICO", "MILANO · 1895", "cloth", 1), ("MANZONI", "ADELCHI · IL CONTE DI CARMAGNOLA", "MILANO · 1822", "leather", 1),
    ("IL VINO BAROLO", "LANGHE", "ALBA · 1902", "cloth", 1), ("ALMANACCO", "AGRARIO", "TORINO · 1898", "cloth", 1),
    ("MANUALE DEL", "VITICOLTORE", "CASALE · 1889", "cloth", 1), ("TRATTATO DI", "VITICOLTURA", "TORINO · 1875", "leather", 2),
    ("L'ARTE DI FAR", "IL VINO", "ASTI · 1868", "leather", 1), ("REGISTRO", "VENDEMMIE", "CANTINA · 1887-1911", "vellum", 1),
    ("LIBRO MASTRO", "CONTI CORRENTI", "ALBA · 1894", "vellum", 1), ("REGISTRO", "DEI RACCOLTI", "1903-1921", "vellum", 1),
    ("VOCABOLARIO", "ITALIANO-LATINO", "TORINO · PARAVIA", "leather", 1), ("DIZIONARIO", "DELLA LINGUA ITALIANA", "FIRENZE · BARBÈRA", "leather", 2),
    ("BOCCACCIO", "DECAMERON", "FIRENZE · 1857", "leather", 2), ("PETRARCA", "CANZONIERE", "FIRENZE · 1860", "leather", 1),
    ("ARIOSTO", "ORLANDO FURIOSO", "VENEZIA · 1840", "leather", 2), ("TASSO", "GERUSALEMME LIBERATA", "MILANO · 1855", "leather", 1),
    ("PELLICO", "LE MIE PRIGIONI", "TORINO · 1832", "cloth", 1), ("D'AZEGLIO", "ETTORE FIERAMOSCA", "TORINO · 1833", "leather", 1)]
ROM = ["I", "II", "III", "IV", "V", "VI"]


def font(size, wght=600, opsz=28):
    p = os.path.join(_dir, "BodoniModa.ttf"); os.makedirs(_dir, exist_ok=True)
    if not os.path.exists(p):
        with urllib.request.urlopen(urllib.request.Request(FONT_URL, headers={"User-Agent": "scene/1"}), timeout=60) as r: data = r.read()
        assert data[:4] in (b"\x00\x01\x00\x00", b"true"), "font download is not a TTF"; open(p, "wb").write(data)
    f = ImageFont.truetype(p, max(6, int(size))); f.set_variation_by_axes([wght, opsz]); return f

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




def surface_mat(name, col, kind, mask=None, gilt=(212, 170, 80), metallic_gilt=True, label=None, wear=0.6, seed=0, spine=False, crack=0.0):
    """Leather / cloth / vellum. mask: packed image, R = gilt tooling / print, G = glued label panel (UV 0..1).
    Wear drives the light response: burnished (glossier) rubbed leather, abraded (rougher, paler) edges, cracked hinge (rough, dark, sunk), worn dull gilt."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL": nt.nodes.remove(n)
    out = nt.nodes["Material Output"]; b = nt.nodes.new("ShaderNodeBsdfPrincipled"); nt.links.new(b.outputs[0], out.inputs["Surface"])
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (seed * 0.37, seed * 0.11, seed * 0.23)
    nt.links.new(tc.outputs["Object"], mp.inputs[0]); P = mp.outputs[0]
    bv = nt.nodes.new("ShaderNodeBevel"); bv.inputs["Radius"].default_value = 0.0015; bv.samples = 4
    gn = nt.nodes.new("ShaderNodeNewGeometry"); dot = nt.nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    nt.links.new(bv.outputs[0], dot.inputs[0]); nt.links.new(gn.outputs["Normal"], dot.inputs[1])
    edge = M(nt, "MULTIPLY", mr(nt, dot.outputs["Value"], 0.985, 0.80, 0.0, 1.0), mr(nt, noise(nt, P, 220, 5), 0.30, 0.55, 0.25, 1.0), clamp=True)
    edge = M(nt, "MULTIPLY", edge, wear * 3.4, clamp=True)          # abrasion: leather torn down to the fibre / board
    mott = noise(nt, P, 18, 6); fine = noise(nt, P, 500, 3)
    base = tuple(lin(col)); wornc = tuple(min(1.0, c * 1.5 + 0.05) for c in base)
    if mask:
        im = nt.nodes.new("ShaderNodeTexImage"); im.image = mask; im.interpolation = "Linear"; im.extension = "EXTEND"; nt.links.new(tc.outputs["UV"], im.inputs[0])
        sep = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(im.outputs["Color"], sep.inputs[0])
        dull = mr(nt, noise(nt, P, 38, 4), 0.38, 0.66, 0.0, 1.0)     # tarnished / worn-flat gilt
        g_ = M(nt, "MULTIPLY", sep.outputs["Red"], M(nt, "MULTIPLY", M(nt, "SUBTRACT", 1.0, edge), mr(nt, noise(nt, P, 90, 3), 0.3, 0.5, 0.65, 1.0)), clamp=True)
        lab = sep.outputs["Green"]
    else: g_ = 0.0; lab = 0.0; dull = 0.0
    c = mixc(nt, mr(nt, mott, 0.3, 0.7, 0.0, 0.8), base, tuple(x * 0.42 for x in base))
    if label: c = mixc(nt, lab, c, lin(label))
    lum = 0.3 * base[0] + 0.5 * base[1] + 0.2 * base[2]
    scuff = mr(nt, noise(nt, P, 11, 5), 0.52, 0.78, 0.0, 0.55 * wear); c = mixc(nt, scuff, c, tuple(0.55 * x + 0.45 * lum + 0.03 for x in base))
    c = mixc(nt, edge, c, wornc)
    crk = 0.0
    if kind == "leather" and crack > 0:                                # craquelure along the hinge (spine UV u near 0/1) or patchy on boards
        vc = nt.nodes.new("ShaderNodeTexVoronoi"); vc.feature = "DISTANCE_TO_EDGE"; vc.inputs["Scale"].default_value = 170; nt.links.new(P, vc.inputs["Vector"])
        warp = M(nt, "ADD", vc.outputs["Distance"], M(nt, "MULTIPLY", noise(nt, P, 400, 2), 0.02))
        lines = mr(nt, warp, 0.0, 0.09, 1.0, 0.0)
        if spine:
            uvs = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["UV"], uvs.inputs[0])
            zone = mr(nt, M(nt, "ABSOLUTE", M(nt, "SUBTRACT", M(nt, "MULTIPLY", uvs.outputs["X"], 2.0), 1.0)), 0.68, 0.92, 0.0, 1.0)
        else: zone = mr(nt, noise(nt, P, 7, 3), 0.62, 0.75, 0.0, 1.0)
        crk = M(nt, "MULTIPLY", M(nt, "MULTIPLY", lines, zone), mr(nt, noise(nt, P, 21, 3), 0.35, 0.55, 0.3, 1.0) if spine else 1.0)
        crk = M(nt, "MULTIPLY", crk, crack, clamp=True)
        c = mixc(nt, M(nt, "MULTIPLY", crk, 0.75), c, tuple(x * 0.35 for x in base))
    gilt_c = mixc(nt, M(nt, "MULTIPLY", dull, 0.75), lin(gilt), tuple(x * 0.35 + 0.015 for x in lin(gilt)))
    c = mixc(nt, g_, c, gilt_c); nt.links.new(c, b.inputs["Base Color"])
    if kind == "leather":
        v = nt.nodes.new("ShaderNodeTexVoronoi"); v.feature = "F1"; v.inputs["Scale"].default_value = 1100; nt.links.new(P, v.inputs["Vector"])
        v2 = nt.nodes.new("ShaderNodeTexVoronoi"); v2.inputs["Scale"].default_value = 330; nt.links.new(P, v2.inputs["Vector"])
        grain = M(nt, "ADD", M(nt, "MULTIPLY", v.outputs["Distance"], 0.6), M(nt, "MULTIPLY", v2.outputs["Distance"], 0.5)); rough = 0.46
    elif kind == "cloth":
        w1 = nt.nodes.new("ShaderNodeTexWave"); w1.bands_direction = "Z"; w1.inputs["Scale"].default_value = 1500; nt.links.new(P, w1.inputs["Vector"])
        w2 = nt.nodes.new("ShaderNodeTexWave"); w2.bands_direction = "Y"; w2.inputs["Scale"].default_value = 1500; nt.links.new(P, w2.inputs["Vector"])
        grain = M(nt, "ADD", M(nt, "MULTIPLY", w1.outputs["Fac"], w2.outputs["Fac"]), M(nt, "MULTIPLY", fine, 0.5)); rough = 0.85
    else:
        grain = M(nt, "MULTIPLY", fine, 0.7); rough = 0.5
    h = M(nt, "ADD", M(nt, "MULTIPLY", grain, 0.5), M(nt, "MULTIPLY", g_, -0.9))
    h = M(nt, "ADD", h, M(nt, "MULTIPLY", lab, 0.7))
    if crk: h = M(nt, "ADD", h, M(nt, "MULTIPLY", crk, -2.0))        # cracks are sunk
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0006; bp.inputs["Strength"].default_value = 0.8
    nt.links.new(h, bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    # roughness: burnished patches glossier, abraded edge + cracks rougher, gilt rough only where worn
    rub = M(nt, "MULTIPLY", mr(nt, noise(nt, P, 9, 4), 0.42, 0.72, 0.0, 1.0), M(nt, "SUBTRACT", 1.0, edge), clamp=True) if kind != "cloth" else 0.0
    r_ = M(nt, "ADD", rough, M(nt, "MULTIPLY", mott, 0.2)); r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", fine, 0.1))
    r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", edge, 0.38))
    if kind != "cloth": r_ = M(nt, "SUBTRACT", r_, M(nt, "MULTIPLY", rub, 0.26))
    if crk: r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", crk, 0.4))
    gr = M(nt, "ADD", 0.24, M(nt, "MULTIPLY", dull, 0.42)) if mask else 0.3
    r_ = M(nt, "ADD", M(nt, "MULTIPLY", r_, M(nt, "SUBTRACT", 1.0, g_)), M(nt, "MULTIPLY", g_, gr), clamp=True)
    r_ = M(nt, "MAXIMUM", r_, 0.16); nt.links.new(r_, b.inputs["Roughness"])
    nt.links.new(M(nt, "MULTIPLY", g_, (M(nt, "SUBTRACT", 1.0, M(nt, "MULTIPLY", dull, 0.55)) if metallic_gilt else 0.0)), b.inputs["Metallic"])
    b.inputs["Specular IOR Level"].default_value = 0.4
    if kind == "leather":
        nt.links.new(M(nt, "ADD", 0.08, M(nt, "MULTIPLY", rub, 0.4)), b.inputs["Coat Weight"]); nt.links.new(M(nt, "SUBTRACT", 0.42, M(nt, "MULTIPLY", rub, 0.25)), b.inputs["Coat Roughness"])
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
        fx = M(nt, "MAXIMUM", M(nt, "MULTIPLY", fox, 0.55), M(nt, "MULTIPLY", fox2, 0.5))   # foxing: brown mould spots, paper there is rougher and darker
        c = mixc(nt, fx, tint, (0.24, 0.12, 0.04)); c = mixc(nt, M(nt, "MULTIPLY", wv.outputs["Fac"], 0.28), c, tuple(x * 0.55 for x in tint))
        nt.links.new(c, b.inputs["Base Color"]); nt.links.new(M(nt, "ADD", 0.62, M(nt, "ADD", M(nt, "MULTIPLY", fx, 0.28), M(nt, "MULTIPLY", wv.outputs["Fac"], 0.1))), b.inputs["Roughness"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0002; bp.inputs["Strength"].default_value = 0.7
    nt.links.new(wv.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    m.diffuse_color = (*tint, 1); return m


def fit_lines(td_font, lines, maxw, maxh, cap):
    """Largest size so every line fits maxw (px) and the stack fits maxh; returns size."""
    lo, hi = 6, int(cap)
    while lo < hi:
        s = (lo + hi + 1) // 2; f = font(s)
        if max(f.getlength(t) for t in lines) <= maxw and len(lines) * s * 1.18 <= maxh: lo = s
        else: hi = s - 1
    return lo


def split_title(t, d, W, ph):
    """Choose 1-3 lines for t (word splits) maximising the type size."""
    words = t.split(); best = None
    def cands():
        yield [t]
        for i in range(1, len(words)): yield [" ".join(words[:i]), " ".join(words[i:])]
        for i in range(1, len(words)):
            for j in range(i + 1, len(words)): yield [" ".join(words[:i]), " ".join(words[i:j]), " ".join(words[j:])]
    for ls in cands():
        s = fit_lines(None, ls, ph * 0.92, W * 0.84, W * 0.36)
        if best is None or s > best[0] * 1.12: best = (s, ls)
    return best


def put(arr, zy0, zy1, lines, size, W, wght=600):
    """Draw centred lines into the spine mask (R channel) between pixel rows zy0..zy1; text runs along the spine, head -> tail."""
    ph = int(zy1 - zy0); tw = Image.new("L", (ph, W), 0); td = ImageDraw.Draw(tw); f = font(size, wght); lh = size * 1.18
    for k, t in enumerate(lines): td.text((ph / 2, W / 2 + (k - (len(lines) - 1) / 2) * lh), t, font=f, fill=255, anchor="mm")
    t = np.array(tw.rotate(-90, expand=True)); y0 = int(zy0); arr[y0:y0 + t.shape[0], :t.shape[1], 0] = np.maximum(arr[y0:y0 + t.shape[0], :t.shape[1], 0], t[:arr.shape[0] - y0, :arr.shape[1]])


def spine_mask(L, h, bands, entry, vol, style):
    """RGB mask (R gilt/print, G label), width = spine arc length L, height h; row 0 = head. Panels: author, title, volume, ornaments, imprint."""
    W, H = max(8, int(L * DENS)), int(h * DENS); im = Image.new("RGB", (W, H), (0, 0, 0)); d = ImageDraw.Draw(im)
    px = lambda z: (h - z) * DENS; lw = max(2, int(0.0008 * DENS))
    for zc in bands:
        for dz in (-0.0075, -0.0058, 0.0058, 0.0075): d.line([(0, px(zc + dz)), (W, px(zc + dz))], fill=(255, 0, 0), width=lw)
    for dz in (0.003, 0.005):
        for y in (px(h - dz), px(dz)): d.line([(0, y), (W, y)], fill=(255, 0, 0), width=lw)
    edges = [h] + sorted(bands, reverse=True) + [0.0]; pan = [(edges[i] - 0.009, edges[i + 1] + 0.009) for i in range(len(edges) - 1)]
    pan = [p for p in pan if p[0] - p[1] > 0.011]; n = len(pan); arr = np.array(im)
    author, title, imprint = entry[0], entry[1], entry[2]; role = {}
    if style == "plain" or n < 2: pan = []
    elif n == 2: role = {0: "title", 1: "imprint"}
    elif n == 3: role = {0: "author", 1: "title", 2: "imprint"}
    else: role = {0: "author", 1: "title", 2: "vol" if vol else "orn", n - 1: "imprint"}
    for i, (z1, z0) in enumerate(pan):
        zy0, zy1 = px(z1), px(z0); ph = zy1 - zy0; r = role.get(i, "orn")
        if style == "label" and r == "title": arr[int(zy0):int(zy1), int(W * 0.1):int(W * 0.9), 1] = 255
        if r == "author":
            s = fit_lines(None, [author], ph * 0.9, W * 0.7, W * 0.2); put(arr, zy0, zy1, [author], s, W, 500)
        elif r == "title" and n == 2: s = fit_lines(None, [author, title], ph * 0.9, W * 0.8, W * 0.2); put(arr, zy0, zy1, [author, title], s, W)
        elif r == "title":
            s, ls = split_title(title, None, W, ph); put(arr, zy0, zy1, ls, s, W)
        elif r == "vol": s = fit_lines(None, ["VOL. " + vol], ph * 0.8, W * 0.5, W * 0.18); put(arr, zy0, zy1, ["VOL. " + vol], s, W, 500)
        elif r == "imprint":
            ls = imprint.split(" · ") if " · " in imprint and ph < W * 1.6 else [imprint]; s = fit_lines(None, ls, ph * 0.92, W * 0.8, W * 0.12); put(arr, zy0, zy1, ls, s, W, 450)
        elif style not in ("plain", "direct"):
            im2 = Image.fromarray(arr); d2 = ImageDraw.Draw(im2); s = min(W * 0.28, (z1 - z0) * DENS * 0.4); cx, cy = W / 2, (zy0 + zy1) / 2
            d2.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], outline=(255, 0, 0), width=lw); d2.ellipse([cx - s * .12, cy - s * .12, cx + s * .12, cy + s * .12], fill=(255, 0, 0)); arr = np.array(im2)
    # gilt rules were drawn on im before panels; merge
    base = np.array(im); arr[..., 0] = np.maximum(arr[..., 0], base[..., 0]); return Image.fromarray(arr)


def board_mask(w, h, gilt_frame):
    W, H = int(w * DENS), int(h * DENS); im = Image.new("RGB", (W, H), (0, 0, 0)); d = ImageDraw.Draw(im); lw = max(2, int(0.0007 * DENS))
    for inset in ((0.009, 0.012) if gilt_frame == "double" else (0.010,)):
        i = inset * DENS; d.rectangle([i, i, W - i, H - i], outline=(255, 0, 0), width=lw)
    for cx, cy in ((0.017, 0.017), (w - 0.017, 0.017), (0.017, h - 0.017), (w - 0.017, h - 0.017)):
        s = 0.004 * DENS; cx, cy = cx * DENS, cy * DENS; d.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], fill=(255, 0, 0))
    return im


def lf(rnd, k=3, f0=40.0):
    """Smooth random field f(x, z) in about [-1, 1]: a few random plane waves."""
    p = [(rnd.uniform(0.3, 1) * f0 * rnd.choice((-1, 1)), rnd.uniform(0.3, 1) * f0 * rnd.choice((-1, 1)), rnd.uniform(0, 6.28)) for _ in range(k)]
    return lambda x, z: sum(np.sin(a * x + b * z + c) for a, b, c in p) / k * 1.6


def build_book(name, w, h, dep, spec, mats, rnd, sag=0.0):
    """Local frame: x 0 (fore-edge) .. dep (spine), y +-w/2, z 0..h. Returns (object, deformed vertex array, spine arc length, band z list, xc)."""
    kind, bands_n = spec["kind"], spec["bands"]
    pw = w - 2 * TB; ry = pw / 2 + TB; rx = ry * (0.9 if kind != "vellum" else 0.5); xc = dep - rx - 0.003
    assert pw > 0.012 and xc > 0.05
    th = np.linspace(-math.pi / 2, math.pi / 2, NTH + 1); ex, ey = rx * np.cos(th), ry * np.sin(th)
    cum = np.concatenate([[0], np.cumsum(np.hypot(np.diff(ex), np.diff(ey)))]); L = cum[-1]
    panel_w = np.array(([0.55, 1.7] + [1.0] * (bands_n - 1))[:bands_n + 1]); fr = np.cumsum(panel_w) / panel_w.sum()
    bz = [h * (0.95 - 0.88 * f) for f in fr[:-1]] if bands_n else []
    bands = [(zc, 0.0035, rnd.uniform(0.0011, 0.0017)) for zc in bz]
    nz = int(math.ceil(h / ZSTEP)); z = np.linspace(0, h, nz + 1); d = np.zeros_like(z)
    for zc, hw, H_ in bands: t = np.clip(np.abs(z - zc) / hw, 0, 1); d += H_ * (0.5 + 0.5 * np.cos(np.pi * t)) ** 1.5
    d += 0.0012 * (0.5 + 0.5 * np.cos(np.pi * np.clip(np.minimum(z, h - z) / 0.006, 0, 1))) ** 2
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UV"); gl = bm.verts.layers.int.new("grp")
    def gridp(pts, mi, g, uvf, flip=False):
        """Quad grid over an (nu+1, nv+1, 3) point array; group g tags the vertices for the deformation."""
        V = [[bm.verts.new(p) for p in row] for row in pts]
        for row in V:
            for v in row: v[gl] = g
        for i in range(len(V) - 1):
            for j in range(len(V[0]) - 1):
                q = (V[i][j], V[i + 1][j], V[i + 1][j + 1], V[i][j + 1]); f = bm.faces.new(q[::-1] if flip else q); f.material_index = mi
                for lp in f.loops: lp[uvl].uv = uvf(lp.vert.co)
    def ln(a, b, step): return np.linspace(a, b, max(1, int(math.ceil(abs(b - a) / step))) + 1)
    # spine (group 0)
    sv = [[bm.verts.new((xc + ex[i] + d[j] * math.cos(th[i]), ey[i] + d[j] * 0.5 * math.sin(th[i]), z[j])) for j in range(nz + 1)] for i in range(NTH + 1)]
    for i in range(NTH):
        for j in range(nz):
            f = bm.faces.new((sv[i][j], sv[i + 1][j], sv[i + 1][j + 1], sv[i][j + 1])); f.material_index = 0
            for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))): lp[uvl].uv = (cum[ii] / L, z[jj] / h)
    for jj, up in ((nz, True), (0, False)):
        inner = [bm.verts.new((xc + (rx - 0.0012) * math.cos(t_), (ry - 0.0012) * math.sin(t_), z[jj] + (-0.0004 if up else 0.0004))) for t_ in th]
        for i in range(NTH):
            q = (sv[i][jj], sv[i + 1][jj], inner[i + 1], inner[i]); f = bm.faces.new(q if up else q[::-1]); f.material_index = 0
            for lp in f.loops: lp[uvl].uv = (0.0, 0.0)
    for r_ in sv:
        for v in r_: v[gl] = 0
    # boards (group 1): closed boxes from six grids
    xb = xc + 0.0005; bu = lambda p: (p.x / xb, p.z / h); zero = lambda p: (0.0, 0.0)
    X, Z = ln(0, xb, STEP), ln(0, h, STEP)
    for s in (-1, 1):
        ya, yb = s * (ry - TB), s * ry
        g = lambda xs, ys, zs: np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), -1)
        gridp(g(X, [yb], Z)[:, 0], 1, 1, bu, s < 0); gridp(g(X, [ya], Z)[:, 0], 1, 1, bu, s > 0)       # outer / inner face
        gridp(g([0.0], [ya, yb], Z)[0], 1, 1, bu, s > 0)                                                   # fore-edge
        gridp(g(X, [ya, yb], [h])[:, :, 0], 1, 1, bu, s < 0); gridp(g(X, [ya, yb], [0.0])[:, :, 0], 1, 1, bu, s > 0)   # head / tail
        gridp(g([xb], [ya, yb], Z)[0], 1, 1, bu, s < 0)                                                    # hinge edge
    # page block (group 2): rows along x, rounded spine side
    ox, oy = rx - 0.0012, pw / 2; zb, zt = SQ, h - SQ
    xf = ln(SQ, xc, STEP); phi = np.linspace(0, math.radians(84), max(4, NTH // 2) + 1)[1:]
    xr = np.concatenate([xf, xc + ox * np.sin(phi)]); wr = np.concatenate([np.full(len(xf), oy), oy * np.cos(phi)])
    cols = lambda wv: np.linspace(-wv, wv, max(2, int(math.ceil(2 * oy / STEP))) + 1)
    Zp = ln(zb, zt, STEP); nc = len(cols(oy)); R = len(xr)
    cap = lambda zv: np.array([[(xr[r], cols(wr[r])[c], zv) for c in range(nc)] for r in range(R)])
    gridp(cap(zt), 3, 2, zero, True); gridp(cap(zb), 2, 2, zero, False)
    for sgn in (-1, 1):
        pts = np.array([[(xr[r], sgn * wr[r], zz) for zz in Zp] for r in range(R)]); gridp(pts, 2, 2, zero, sgn > 0)
    gridp(np.array([[(SQ, cols(oy)[c], zz) for zz in Zp] for c in range(nc)]), 2, 2, zero, True)
    gridp(np.array([[(xr[-1], cols(wr[-1])[c], zz) for zz in Zp] for c in range(nc)]), 2, 2, zero, False)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if f.material_index in (1, 2, 3)])
    # ---- per-book deformation: swollen block, warped boards, sag, dented corners
    vs = list(bm.verts); co = np.array([v.co for v in vs]); gp = np.array([v[gl] for v in vs]); x_, y_, z_ = co.T.copy()
    sw = rnd.uniform(0.0, 0.05); bulge = np.abs(np.sin(np.pi * np.clip(z_ / h, 0, 1))) ** 0.8 * (0.55 + 0.45 * (1 - np.clip(x_ / xc, 0, 1)))
    y_ = y_ * (1 + sw * bulge) + sag * (z_ / h) ** 2
    fb = [lf(rnd, 3, 30.0) for _ in (0, 1)]; amp = [rnd.uniform(0.0002, 0.0016) for _ in (0, 1)]; tw = [rnd.uniform(-0.0015, 0.0015) for _ in (0, 1)]
    for k, s in enumerate((-1, 1)):
        sel = (gp == 1) & (np.sign(co[:, 1]) == s)
        f = amp[k] * (np.clip(x_ / xc, 0, 1.1)) ** 1.4 * (0.3 + np.sin(np.pi * np.clip(z_ / h, 0, 1))) + 0.0005 * fb[k](x_, z_) + tw[k] * (x_ / xc) * (z_ / h - 0.5)
        y_ = np.where(sel, y_ + s * f, y_)
        for _ in range(rnd.choice((0, 0, 1, 1, 2, 3)) if k == 0 or rnd.random() < 0.5 else 0):     # dented corners
            cx, cz = rnd.choice((0, xb)), rnd.choice((0, h)); dd = np.hypot(x_ - cx, z_ - cz); gs = np.exp(-(dd / 0.0035) ** 2) * (dd < 0.01)
            sdent = sel & (gs > 0); y_ = np.where(sdent, y_ - s * 0.0009 * rnd.uniform(0.5, 1.3) * gs, y_)
            x_ = np.where(sdent, x_ + (xb / 2 - cx) / abs(xb / 2 - cx) * 0.0016 * gs, x_); z_ = np.where(sdent, z_ + (h / 2 - cz) / abs(h / 2 - cz) * 0.0016 * gs, z_)
    fp = lf(rnd, 3, 90.0); selp = (gp == 2) & (z_ > h - 0.005); z_ = np.where(selp, z_ + 0.0007 * fp(x_, y_ * 3) + 0.0005 * np.sin(np.pi * np.clip(x_ / xc, 0, 1)), z_)
    assert np.isfinite(co).all() and np.isfinite(y_).all() and np.isfinite(z_).all() and np.isfinite(x_).all(), [np.isfinite(a).all() for a in (co, x_, y_, z_)]
    for v, p in zip(vs, np.stack([x_, y_, z_], -1)): v.co = p
    for f in bm.faces: f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > 0.7: e.smooth = False
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m_ in mats: me.materials.append(m_)
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    if FINE:
        bv = o.modifiers.new("bev", "BEVEL"); bv.width = 0.0007; bv.segments = 2; bv.limit_method = "ANGLE"; bv.angle_limit = math.radians(40)
    else: o["proxy"] = True
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    assert co[:, 2].min() > -0.0008 and abs(co[:, 2].max() - h) < 0.004 and co[:, 0].max() <= dep + 0.0006, (name, co[:, 2].min(), co[:, 2].max() - h)
    assert np.abs(co[:, 1]).max() < w / 2 * 1.08 + abs(sag) + 0.003, (name, w, np.abs(co[:, 1]).max())
    return o, co, L, bz, xc


def new_spec(rnd, entry):
    kind = entry[3] if entry[3] and rnd.random() < 0.85 else rnd.choice(("leather", "cloth", "leather"))
    nm = rnd.choice([k for k, v in PAL.items() if v[1] == kind])
    bands = (rnd.choice((0, 4, 4, 5, 5)) if kind == "leather" else 0)
    return dict(col=PAL[nm][0], kind=kind, bands=bands, name=nm)


def make_book(name, w, h, dep, spec, entry, vol, rnd, shared, seed, sag=0.0):
    kind = spec["kind"]
    style = ("label" if rnd.random() < 0.6 else "tooled") if kind == "leather" else ("label" if kind == "vellum" else "direct")
    pw = w - 2 * TB; ry = pw / 2 + TB; rx = ry * (0.9 if kind != "vellum" else 0.5)
    panel_w = np.array(([0.55, 1.7] + [1.0] * (spec["bands"] - 1))[:spec["bands"] + 1]) if spec["bands"] else None
    bz = [h * (0.95 - 0.88 * f) for f in (np.cumsum(panel_w) / panel_w.sum())[:-1]] if spec["bands"] else ([h * 0.82, h * 0.62, h * 0.30] if kind != "vellum" else [h * 0.78])
    th = np.linspace(-math.pi / 2, math.pi / 2, NTH + 1); L = float(np.hypot(np.diff(rx * np.cos(th)), np.diff(ry * np.sin(th))).sum())
    gold = kind != "cloth" or rnd.random() < 0.5
    gilt = (212, 170, 80) if gold else ((20, 18, 16) if spec["col"][0] > 70 else (200, 180, 120)); metal = gold
    if kind == "vellum": gilt, metal = (26, 20, 16), False           # ledgers: ink, not gilt
    sm = spine_mask(L, h, bz, entry, vol, style)
    cr = rnd.uniform(0.2, 1.0)
    spine = surface_mat("Book_spine", spec["col"], kind, load_img(sm), gilt, metal, label=rnd.choice([(96, 24, 26), (30, 60, 44), (20, 20, 22)]) if style == "label" and kind != "vellum" else ((226, 214, 184) if style == "label" else None),
                        wear=rnd.uniform(0.3, 0.9), seed=seed, spine=True, crack=cr)
    bmk = board_mask(dep - rx, h, rnd.choice(("double", "single"))) if (kind == "leather" and rnd.random() < 0.55) else None
    cover = surface_mat("Book_cover", spec["col"], kind, load_img(bmk) if bmk else None, gilt, metal, wear=rnd.uniform(0.3, 0.9), seed=seed + 7, crack=cr * 0.5)
    pg = shared["pages"][rnd.randrange(len(shared["pages"]))]
    mats = [spine, cover, pg, shared["gilt_top"] if rnd.random() < 0.4 else pg]
    return build_book(name, w, h, dep, spec, mats, rnd, sag)


def place(o, co, loc, rz=0.0, rx_=0.0, pivot_y=None):
    """Rotate about x (lean / lie flat) then z; translate so the lowest point is at loc.z and the bbox min/max y at loc.y (pivot_y)."""
    R = Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(rx_, 4, "X"); w_ = (np.array(R)[:3, :3] @ co.T).T
    t = np.array([loc[0], loc[1] - (w_[:, 1].min() if pivot_y == "miny" else (w_[:, 1].max() if pivot_y == "maxy" else (w_[:, 1].min() + w_[:, 1].max()) / 2)), loc[2] - w_[:, 2].min()])
    o.matrix_basis = Matrix.Translation(t) @ R
    return w_ + t


def apply(B, room, el=None, az=None):
    rnd = random.Random(11)
    objs = bpy.data.objects
    back = objs["BkUnder_back"]; x0 = back.location.x - 0.005; Wd = back.dimensions.y; yc = back.location.y; y0, y1 = yc - Wd / 2, yc + Wd / 2
    T, D, PITCH = B.SHELF_T, B.SHELF_D, B.SHELF_PITCH
    from mathutils import Vector
    Ri = room.matrix_world.inverted(); old = [Ri @ (o.matrix_world @ Vector(c)) for o in objs if o.name.startswith("DeskBook_") for c in o.bound_box]
    assert old, "no DeskBook_* to replace"
    cx, cy = (min(p.x for p in old) + max(p.x for p in old)) / 2, (min(p.y for p in old) + max(p.y for p in old)) / 2
    for o in [o for o in objs if o.name.startswith("BkUnder_book") or o.name.startswith("DeskBook_")]: objs.remove(o, do_unlink=True)
    shared = {"pages": [pages_mat("Book_pages_a", lin((226, 208, 168))), pages_mat("Book_pages_b", lin((205, 180, 128))), pages_mat("Book_pages_c", lin((236, 224, 194)))],
              "gilt_top": pages_mat("Book_gilttop", (0, 0, 0), True)}
    deck = []
    def nxt():
        if not deck: deck.extend(rnd.sample(CAT, len(CAT)))
        return deck.pop()
    n_books = 0; GAP = 0.0032
    for k in range(2):
        zs = k * PITCH + T; zmax = zs + (PITCH - T) - 0.004
        yy = y0 + T + 0.008; yend = y1 - T - 0.008
        tail = 0.20 if k == 0 else 0.13
        i = 0; stand_end = yend - tail; last = None
        while True:
            ent = nxt(); n_set = min(ent[4], rnd.choice((1, 1, 2, 3))); h = rnd.uniform(0.15, 0.28) * (1.0 if ent[3] != "vellum" else 1.05); w = rnd.uniform(0.022, 0.05); sp = new_spec(rnd, ent)
            for v in range(n_set):
                hh = min(zmax - zs, h + rnd.uniform(-0.004, 0.004)); ww = w if n_set > 1 else rnd.uniform(0.022, 0.05); dep = hh * rnd.uniform(0.62, 0.7)
                if yy + ww > stand_end: break
                o, co, L, bz, xc = make_book(f"BkUnder_book{k}_{i}", ww, hh, dep, sp, ent, ROM[v] if n_set > 1 else None, rnd, shared, n_books)
                xs = x0 + 0.012 + dep + rnd.uniform(0.0, 0.05)
                place(o, co, (xs - dep, yy + ww / 2, zs)); o.parent = room; yy += ww + GAP; i += 1; n_books += 1; last = (yy, hh)
            else: continue
            break
        if k == 1:
            for lean in range(2):
                h = rnd.uniform(0.17, 0.24); w = rnd.uniform(0.025, 0.04); dep = h * 0.66; ent = nxt()
                if lean == 0: yn = yy - GAP
                a = math.radians(rnd.uniform(10, 17)); sp = new_spec(rnd, ent)
                o, co, L, bz, xc = make_book(f"BkUnder_book{k}_{i}", w, h, dep, sp, ent, None, rnd, shared, n_books, sag=rnd.uniform(0.002, 0.006))   # sagging leaner
                hn = last[1] if lean == 0 else h; xs = x0 + 0.012 + dep + 0.03
                y_piv = yn + min(hn, h * 0.95) * math.tan(a); Rm = np.array(Matrix.Rotation(a, 4, "X"))[:3, :3]; wl = (Rm @ co.T).T
                o.matrix_basis = Matrix.Translation((xs - dep, y_piv - wl[:, 1].min(), zs - wl[:, 2].min())) @ Matrix.Rotation(a, 4, "X")
                o.parent = room; i += 1; n_books += 1; yn = y_piv + w / math.cos(a) + 0.001; yy = yn; last = (yn, h)
        else:
            zf = zs; yf0 = yy + 0.012
            for s_ in range(3):
                h = rnd.uniform(0.15, 0.19); w = rnd.uniform(0.025, 0.04); dep = h * 0.66; ent = nxt()
                if zf + w + 0.004 > zmax: break
                sp = new_spec(rnd, ent)
                o, co, L, bz, xc = make_book(f"BkUnder_book{k}_{i}", w, h, dep, sp, ent, None, rnd, shared, n_books)
                xs = x0 + 0.012 + dep + rnd.uniform(0.03, 0.06)
                place(o, co, (xs - dep, yf0 + rnd.uniform(0.0, 0.01), zf), math.radians(rnd.uniform(-4, 4)), math.pi / 2, pivot_y="miny")
                o.parent = room; zf += w + 0.003; i += 1; n_books += 1
    zf = 0.75
    for s_, (h, w) in enumerate(((0.255, 0.045), (0.225, 0.035), (0.19, 0.03))):
        ent = nxt(); dep = h * 0.68; sp = dict(new_spec(rnd, ent), kind="leather", col=PAL["oxblood"][0] if s_ == 0 else PAL["bottle"][0] if s_ == 1 else PAL["tan"][0], bands=5)
        o, co, L, bz, xc = make_book(f"DeskBook_{s_}", w, h, dep, sp, ent, None, rnd, shared, 100 + s_)
        place(o, co, (cx - dep / 2 + rnd.uniform(-0.01, 0.01), cy, zf), math.radians(rnd.uniform(-5, 5)), math.pi / 2)
        o.parent = room; zf += w + 0.003
    print("books:", n_books, "bookcase + 3 desk; quality", "final" if FINE else "preview (proxy)")
