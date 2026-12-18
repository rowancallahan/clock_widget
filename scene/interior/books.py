"""Procedural antique Italian books for the library bookcase (BkUnder_*) and the desk stack (DeskBook_*).
apply(B, room): B is the build module, room the Room object. INT_QUALITY=preview (default; coarse proxies tagged proxy=True) | final.
Geometry: structured grids (spine with raised bands; boards; page block) deformed per book (warped boards, swollen block, sag, dented corners).
Shader: leather grain, gilt-tooling mask, wear that changes the light response (burnished spine glossier, cracked hinge rougher,
gilt worn dull, abraded edges, foxed page edges). Type: Bodoni Moda (SIL OFL 1.1, Indestructible Type / Owen Earl), fetched into scene/cache. Asserts only."""
import math, os, random, sys, urllib.request
import bpy, bmesh, numpy as np
from mathutils import Matrix
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

FINE = os.environ.get("INT_QUALITY", "preview") == "final"
assert os.environ.get("INT_QUALITY", "preview") in ("preview", "final")
TB, SQ = 0.0025, 0.003                      # board thickness, squares (board overhang)
DENS = 8000 if FINE else 2500               # mask px per metre
STEP = 0.0025 if FINE else 0.014            # board / page grid pitch (m)
LEAF = 0.0009 if FINE else 0.014            # page-block column pitch: layered leaves / signature bundles on the edges
SANS = [False]                              # spine_mask switches to the sans face for 1950s-80s paperbacks
ZSTEP, NTH = (0.0006, 16) if FINE else (0.004, 8)   # spine row pitch, arc segments
_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "interior")
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/bodonimoda/BodoniModa%5Bopsz%2Cwght%5D.ttf"
SANS_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/jost/Jost%5Bwght%5D.ttf"   # SIL OFL 1.1, geometric sans of the paperback era (Futura-like)
lin = lambda c: tuple((x / 255) ** 2.2 for x in c)
PAL = {
    "oxblood": ((98, 22, 24), "leather"), "bottle": ((32, 66, 46), "leather"), "tan": ((156, 100, 54), "leather"),
    "brown": ((78, 46, 28), "leather"), "burgundy": ((112, 52, 38), "leather"), "black": ((34, 28, 26), "leather"),
    "navy": ((30, 42, 80), "cloth"), "olive": ((88, 86, 44), "cloth"), "slate": ((52, 64, 82), "cloth"), "rust": ((132, 62, 40), "cloth"),
    "vellum": ((206, 186, 138), "vellum"),
    "pb_ochre": ((190, 144, 66), "paper"), "pb_cream": ((206, 192, 156), "paper"), "pb_teal": ((58, 108, 108), "paper"), "pb_red": ((168, 52, 42), "paper"), "pb_green": ((72, 98, 62), "paper"), "pb_blue": ((58, 78, 128), "paper")}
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
# 1950s-80s Italian-style paperbacks: fictional or public-domain titles, plain text, no logos
PB = [("R. BERTOLA", "LA CASCINA SUL PO", "MILANO · 1962"), ("G. CANAVESIO", "ESTATE A CANELLI", "TORINO · 1968"), ("L. FERRERO", "I VIGNAIOLI", "FIRENZE · 1971"),
      ("A. GALLESIO", "STORIA DI ALBA", "ALBA · 1974"), ("M. SCARPA", "NEBBIA SULLE LANGHE", "MILANO · 1966"), ("P. OBERTO", "VENDEMMIA TARDIVA", "TORINO · 1979"),
      ("E. VIGLINO", "LA VALLE DEL TANARO", "CUNEO · 1957"), ("C. MORRA", "UNA STAGIONE IN CANTINA", "MILANO · 1983"), ("S. BOGLIONE", "IL BAROLO E I SUOI CRU", "ALBA · 1971"),
      ("SALGARI", "I TIGRI DI MOMPRACEM", "MILANO · 1958"), ("PIRANDELLO", "IL FU MATTIA PASCAL", "FIRENZE · 1960"), ("DE MARCHI", "DEMETRIO PIANELLI", "MILANO · 1955")]
CAT += [("NIEVO", "CONFESSIONI D'UN ITALIANO", "FIRENZE · 1867", "leather", 2), ("FOSCOLO", "DEI SEPOLCRI · ORTIS", "MILANO · 1850", "leather", 1), ("GOLDONI", "LA LOCANDIERA", "VENEZIA · 1860", "cloth", 1),
        ("BECCARIA", "DEI DELITTI E DELLE PENE", "LIVORNO · 1764", "vellum", 1), ("MACHIAVELLI", "IL PRINCIPE", "FIRENZE · 1857", "leather", 1), ("VICO", "SCIENZA NUOVA", "NAPOLI · 1830", "leather", 2),
        ("PARINI", "IL GIORNO", "MILANO · 1852", "cloth", 1), ("ARTUSI", "LA SCIENZA IN CUCINA", "FIRENZE · 1891", "cloth", 1), ("CASALIS", "DIZIONARIO DEGLI STATI SARDI", "TORINO · 1836", "leather", 2),
        ("DEMARIA", "LA VITE NELLE LANGHE", "ALBA · 1899", "cloth", 1), ("GRIBAUDI", "STORIA DEL PIEMONTE", "TORINO · 1881", "leather", 2), ("OLIVERO", "MEMORIE DELLE LANGHE", "ALBA · 1876", "cloth", 1),
        ("ALFIERI", "VITA SCRITTA DA ESSO", "FIRENZE · 1861", "leather", 1), ("CELLINI", "VITA", "FIRENZE · 1829", "leather", 1), ("GIUSTI", "POESIE", "FIRENZE · 1859", "cloth", 1), ("CUOCO", "SAGGIO STORICO", "MILANO · 1801", "vellum", 1),
        ("CONTI", "VENDEMMIE E CANTINE", "ASTI · 1870", "cloth", 1), ("SOBRERO", "CHIMICA DEL VINO", "TORINO · 1865", "leather", 1), ("MANZONI", "STORIA DELLA COLONNA INFAME", "MILANO · 1840", "cloth", 1)]
CAT += [(a, t, i, "paper", 1) for a, t, i in PB]
FAV = ("PROMESSI", "ALMANACCO", "REGISTRO", "LIBRO MASTRO")             # the heavily used favourites


def read_amount(entry, rnd):
    """0 = unread and crisp, 1 = read to pieces. Favourites high, multi-volume sets often untouched, the rest moderate."""
    if any(k in (entry[0] + " " + entry[1]) for k in FAV): return rnd.uniform(0.85, 1.0)
    if entry[4] > 1 and rnd.random() < 0.5: return rnd.uniform(0.0, 0.1)
    return min(1.0, max(0.0, rnd.betavariate(2.0, 2.2)))


ROM = ["I", "II", "III", "IV", "V", "VI"]


def font(size, wght=600, opsz=28):
    sans = SANS[0]; p = os.path.join(_dir, "Jost.ttf" if sans else "BodoniModa.ttf"); os.makedirs(_dir, exist_ok=True)
    if not os.path.exists(p):
        with urllib.request.urlopen(urllib.request.Request(SANS_URL if sans else FONT_URL, headers={"User-Agent": "scene/1"}), timeout=60) as r: data = r.read()
        assert data[:4] in (b"\x00\x01\x00\x00", b"true"), "font download is not a TTF"; open(p, "wb").write(data)
    f = ImageFont.truetype(p, max(6, int(size))); f.set_variation_by_axes([min(wght, 700)] if sans else [wght, opsz]); return f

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




def surface_mat(name, col, kind, mask=None, gilt=(212, 170, 80), metallic_gilt=True, label=None, wear=0.6, seed=0, spine=False, crack=0.0, read=0.5, fade=0.0, dust=0.2, fray=0.5, fb=0.0, tone=0, vivid=False, fv=0.0, creases=()):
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
    lum0 = 0.3 * col[0] + 0.5 * col[1] + 0.2 * col[2]; ag = 0.0 if vivid else (0.22 if kind in ("leather", "cloth") else (0.3 if kind == "paper" else 0.0))
    col = tuple(int(c * (1 - ag) + lum0 * ag) for c in col)                      # decades of sun: dyes less saturated
    base = tuple(lin(col)); wornc = tuple(min(1.0, c * 1.5 + 0.05) for c in base)
    if mask:
        im = nt.nodes.new("ShaderNodeTexImage"); im.image = mask; im.interpolation = "Linear"; im.extension = "EXTEND"; nt.links.new(tc.outputs["UV"], im.inputs[0])
        sep = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(im.outputs["Color"], sep.inputs[0])
        dull = mr(nt, noise(nt, P, 38, 4), 0.38, 0.66, 0.0, 1.0)     # tarnished / worn-flat gilt
        g_ = M(nt, "MULTIPLY", sep.outputs["Red"], M(nt, "MULTIPLY", M(nt, "SUBTRACT", 1.0, edge), mr(nt, noise(nt, P, 90, 3), 0.3, 0.5, max(0.05, 0.7 - 0.65 * read), 1.0)), clamp=True)
        dull = M(nt, "MULTIPLY", dull, 0.3 + 0.9 * read)       # unread books keep brighter gilt; aged books dull
        lab = sep.outputs["Green"]
    else: g_ = 0.0; lab = 0.0; dull = 0.0
    c = mixc(nt, mr(nt, mott, 0.3, 0.7, 0.0, 0.8), base, tuple(x * 0.42 for x in base))
    if label: c = mixc(nt, lab, c, lin(label))
    lum = 0.3 * base[0] + 0.5 * base[1] + 0.2 * base[2]
    scuff = mr(nt, noise(nt, P, 11, 5), 0.52, 0.78, 0.0, 0.55 * wear); c = mixc(nt, scuff, c, tuple(0.55 * x + 0.45 * lum + 0.03 for x in base))
    if spine:
        uvy = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["UV"], uvy.inputs[0]); vv = uvy.outputs["Y"]
        ends = mr(nt, M(nt, "MINIMUM", vv, M(nt, "SUBTRACT", 1.0, vv)), 0.09, 0.0, 0.0, 1.0)            # head and tail: scuffed, rubbed through
        edge = M(nt, "MAXIMUM", edge, M(nt, "MULTIPLY", ends, M(nt, "MULTIPLY", mr(nt, noise(nt, P, 160, 4), 0.3, 0.6, 0.35, 1.0), fray)), clamp=True)
        vvn = M(nt, "ADD", vv, M(nt, "MULTIPLY", M(nt, "SUBTRACT", noise(nt, P, 35, 3), 0.5), 0.12)); fgrad = mr(nt, vvn, fv - 0.04, fv + 0.04, 0.0, 1.0) if fv else mr(nt, vv, 0.2, 1.0, 0.45, 1.0); ux = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["UV"], ux.inputs[0]); fgrad = M(nt, "MULTIPLY", fgrad, mr(nt, M(nt, "ADD", ux.outputs["X"], M(nt, "MULTIPLY", M(nt, "SUBTRACT", noise(nt, P, 50, 3), 0.5), 0.08)), fb - 0.05, fb + 0.05, 0.35, 1.0) if fb else 1.0)   # sharp boundary where a neighbour shaded the spine
    else: fgrad = 1.0
    if fade: c = mixc(nt, M(nt, "MULTIPLY", M(nt, "MULTIPLY", mr(nt, noise(nt, P, 6, 2), 0.25, 0.65, 0.7, 1.0), fade), fgrad), c, ((lum * 1.0 + 0.10, lum * 0.93 + 0.08, lum * 0.80 + 0.06) if tone == 0 else (lum * 0.92 + 0.07, lum * 0.88 + 0.06, lum * 1.0 + 0.09)))   # sun-faded toward tan (or grey-violet), most at the head
    if kind in ("vellum", "cloth") and base[0] > 0.3: c = mixc(nt, M(nt, "MULTIPLY", mr(nt, noise(nt, P, 650, 3), 0.42, 0.62, 0.0, 0.55), 0.5 + 0.5 * read), c, (0.18, 0.12, 0.06))   # dirt in the grain of pale cloth / vellum
    c = mixc(nt, edge, c, wornc)
    crk = 0.0
    if kind in ("leather", "paper") and (crack > 0 or creases):                                # craquelure along the hinge (spine UV u near 0/1) or patchy on boards
        vc = nt.nodes.new("ShaderNodeTexVoronoi"); vc.feature = "DISTANCE_TO_EDGE"; vc.inputs["Scale"].default_value = 320; nt.links.new(P, vc.inputs["Vector"])
        warp = M(nt, "ADD", vc.outputs["Distance"], M(nt, "MULTIPLY", noise(nt, P, 400, 2), 0.02))
        lines = mr(nt, warp, 0.0, 0.03, 1.0, 0.0) if kind == "leather" else 0.0
        if spine:
            uvs = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["UV"], uvs.inputs[0])
            zone = mr(nt, M(nt, "ABSOLUTE", M(nt, "SUBTRACT", M(nt, "MULTIPLY", uvs.outputs["X"], 2.0), 1.0)), 0.68, 0.92, 0.0, 1.0)
        else: zone = mr(nt, noise(nt, P, 7, 3), 0.62, 0.75, 0.0, 1.0)
        crk = M(nt, "MULTIPLY", M(nt, "MULTIPLY", lines, zone), mr(nt, noise(nt, P, 21, 3), 0.35, 0.55, 0.3, 1.0) if spine else 1.0)
        crk = M(nt, "MULTIPLY", crk, crack, clamp=True)
        if kind == "paper" and spine and creases:                          # reading creases: thin vertical white lines, broken up
            uxx = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["UV"], uxx.inputs[0])
            for u_ in creases: crk = M(nt, "MAXIMUM", crk, M(nt, "MULTIPLY", mr(nt, M(nt, "ABSOLUTE", M(nt, "SUBTRACT", uxx.outputs["X"], u_)), 0.0, 0.010, 1.0, 0.0), M(nt, "MULTIPLY", mr(nt, noise(nt, P, 45, 3), 0.3, 0.55, 0.15, 1.0), min(1.0, 0.4 + read))))
        c = mixc(nt, M(nt, "MULTIPLY", crk, 0.75), c, tuple(x * 0.35 for x in base) if kind == "leather" else (0.80, 0.77, 0.68))   # leather cracks go dark, paper creases go white
    gilt_c = mixc(nt, M(nt, "MULTIPLY", dull, 0.95), lin(gilt), tuple(x * 0.35 + 0.015 for x in lin(gilt)))
    c = mixc(nt, g_, c, gilt_c)
    zsep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(gn.outputs["Normal"], zsep.inputs[0])      # dust settles on upward-facing surfaces (world normal)
    dustm = M(nt, "MULTIPLY", M(nt, "MULTIPLY", mr(nt, zsep.outputs["Z"], 0.82, 0.97, 0.0, 1.0), mr(nt, noise(nt, P, 60, 3), 0.35, 0.65, 0.3, 1.0)), dust, clamp=True)
    c = mixc(nt, dustm, c, (0.26, 0.23, 0.19)); nt.links.new(c, b.inputs["Base Color"])
    if kind == "leather":
        v = nt.nodes.new("ShaderNodeTexVoronoi"); v.feature = "F1"; v.inputs["Scale"].default_value = 3000; nt.links.new(P, v.inputs["Vector"])
        v2 = nt.nodes.new("ShaderNodeTexVoronoi"); v2.inputs["Scale"].default_value = 1000; nt.links.new(P, v2.inputs["Vector"])
        grain = M(nt, "ADD", M(nt, "MULTIPLY", v.outputs["Distance"], 0.6), M(nt, "MULTIPLY", v2.outputs["Distance"], 0.5)); rough = 0.46
    elif kind == "cloth":
        w1 = nt.nodes.new("ShaderNodeTexWave"); w1.bands_direction = "Z"; w1.inputs["Scale"].default_value = 1500; nt.links.new(P, w1.inputs["Vector"])
        w2 = nt.nodes.new("ShaderNodeTexWave"); w2.bands_direction = "Y"; w2.inputs["Scale"].default_value = 1500; nt.links.new(P, w2.inputs["Vector"])
        grain = M(nt, "ADD", M(nt, "MULTIPLY", w1.outputs["Fac"], w2.outputs["Fac"]), M(nt, "MULTIPLY", fine, 0.5)); rough = 0.85
    elif kind == "paper": grain = M(nt, "MULTIPLY", fine, 0.35); rough = 0.52
    else:
        grain = M(nt, "MULTIPLY", fine, 0.7); rough = 0.5
    rub0 = mr(nt, noise(nt, P, 9, 4), 0.42, 0.72, 0.0, 1.0)                           # smooth worn patches where hands hold the book
    grain = M(nt, "MULTIPLY", grain, M(nt, "SUBTRACT", 1.0, M(nt, "MULTIPLY", rub0, 0.75))) if kind == "leather" else grain
    h = M(nt, "ADD", M(nt, "MULTIPLY", grain, 0.5), M(nt, "MULTIPLY", g_, -0.9))
    h = M(nt, "ADD", h, M(nt, "MULTIPLY", lab, 0.7))
    if crk: h = M(nt, "ADD", h, M(nt, "MULTIPLY", crk, -2.0))        # cracks are sunk
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0003 if kind == "leather" else 0.0006; bp.inputs["Strength"].default_value = 0.32 if kind == "leather" else 0.8
    nt.links.new(h, bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    # roughness: burnished patches glossier, abraded edge + cracks rougher, gilt rough only where worn
    rub = M(nt, "MULTIPLY", mr(nt, noise(nt, P, 9, 4), 0.42, 0.72, 0.0, 1.0), M(nt, "SUBTRACT", 1.0, edge), clamp=True) if kind not in ("cloth", "paper") else 0.0
    r_ = M(nt, "ADD", rough, M(nt, "MULTIPLY", mott, 0.2)); r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", fine, 0.1))
    r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", edge, 0.38))
    if kind not in ("cloth", "paper"): r_ = M(nt, "SUBTRACT", r_, M(nt, "MULTIPLY", rub, 0.26))
    r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", dustm, 0.45))
    if crk: r_ = M(nt, "ADD", r_, M(nt, "MULTIPLY", crk, 0.4))
    gr = M(nt, "ADD", 0.30, M(nt, "MULTIPLY", dull, 0.5)) if mask else 0.3
    r_ = M(nt, "ADD", M(nt, "MULTIPLY", r_, M(nt, "SUBTRACT", 1.0, g_)), M(nt, "MULTIPLY", g_, gr), clamp=True)
    r_ = M(nt, "MAXIMUM", r_, 0.16); nt.links.new(r_, b.inputs["Roughness"])
    nt.links.new(M(nt, "MULTIPLY", g_, (M(nt, "SUBTRACT", 1.0, M(nt, "MULTIPLY", dull, 0.55)) if metallic_gilt else 0.0)), b.inputs["Metallic"])
    b.inputs["Specular IOR Level"].default_value = 0.4
    if kind == "leather":
        nt.links.new(M(nt, "ADD", 0.08, M(nt, "MULTIPLY", rub, 0.4)), b.inputs["Coat Weight"]); nt.links.new(M(nt, "SUBTRACT", 0.42, M(nt, "MULTIPLY", rub, 0.25)), b.inputs["Coat Roughness"])
    m.diffuse_color = (*base, 1)
    return m


def pages_mat(name, tint, top_gilt=False, read=0.5, seed=0):
    """Page-block edge: leaf lines, foxing (darker + rougher), dust on upward faces (more on unread books), finger soiling near the fore-edge of well-read ones."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (seed * 0.21, seed * 0.13, seed * 0.17); nt.links.new(tc.outputs["Object"], mp.inputs[0]); P = mp.outputs[0]
    wv = nt.nodes.new("ShaderNodeTexWave"); wv.bands_direction = "Y"; wv.inputs["Scale"].default_value = 2600; wv.inputs["Distortion"].default_value = 2.0
    wv.inputs["Detail"].default_value = 2.0; nt.links.new(P, wv.inputs["Vector"])
    if top_gilt:
        b.inputs["Base Color"].default_value = (*lin((200, 158, 70)), 1); b.inputs["Metallic"].default_value = 1.0
        nt.links.new(M(nt, "ADD", 0.38, M(nt, "MULTIPLY", wv.outputs["Fac"], 0.2)), b.inputs["Roughness"])
    else:
        fox = mr(nt, noise(nt, P, 38, 5), 0.52, 0.66, 0.0, 1.0); fox2 = mr(nt, noise(nt, P, 260, 2), 0.55, 0.7, 0.0, 1.0)
        fx = M(nt, "MAXIMUM", M(nt, "MULTIPLY", fox, 0.55), M(nt, "MULTIPLY", fox2, 0.5))
        c = mixc(nt, fx, tint, (0.24, 0.12, 0.04)); c = mixc(nt, M(nt, "MULTIPLY", wv.outputs["Fac"], 0.28), c, tuple(x * 0.55 for x in tint))
        sx = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], sx.inputs[0])
        soil = M(nt, "MULTIPLY", mr(nt, sx.outputs["X"], 0.05, 0.0, 0.0, 1.0), M(nt, "MULTIPLY", mr(nt, noise(nt, P, 30, 4), 0.4, 0.65, 0.3, 1.0), read ** 1.5), clamp=True)   # thumbed fore-edge
        c = mixc(nt, M(nt, "MULTIPLY", soil, 0.9), c, (0.13, 0.08, 0.04))
        gn = nt.nodes.new("ShaderNodeNewGeometry"); zs = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(gn.outputs["Normal"], zs.inputs[0])
        dustm = M(nt, "MULTIPLY", M(nt, "MULTIPLY", mr(nt, zs.outputs["Z"], 0.55, 0.95, 0.0, 1.0), mr(nt, noise(nt, P, 50, 3), 0.3, 0.6, 0.35, 1.0)), 0.95 - 0.6 * read, clamp=True)
        c = mixc(nt, dustm, c, (0.30, 0.27, 0.22))
        nt.links.new(c, b.inputs["Base Color"]); nt.links.new(M(nt, "ADD", 0.62, M(nt, "ADD", M(nt, "ADD", M(nt, "MULTIPLY", fx, 0.28), M(nt, "MULTIPLY", wv.outputs["Fac"], 0.1)), M(nt, "MULTIPLY", dustm, 0.3))), b.inputs["Roughness"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0004; bp.inputs["Strength"].default_value = 0.8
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


def spine_mask(L, h, bands, entry, vol, style, motif="diamond"):
    """RGB mask (R gilt/print, G label), width = spine arc length L, height h; row 0 = head. Panels: author, title, volume, ornaments, imprint."""
    W, H = max(8, int(L * DENS)), int(h * DENS); im = Image.new("RGB", (W, H), (0, 0, 0)); d = ImageDraw.Draw(im)
    px = lambda z: (h - z) * DENS; lw = max(2, int(0.0008 * DENS)); SANS[0] = style == "paper"
    if style != "paper":
        for zc in bands:
            for dz in (-0.0075, -0.0058, 0.0058, 0.0075): d.line([(0, px(zc + dz)), (W, px(zc + dz))], fill=(255, 0, 0), width=lw)
        for dz in (0.003, 0.005):
            for y in (px(h - dz), px(dz)): d.line([(0, y), (W, y)], fill=(255, 0, 0), width=lw)
    edges = [h] + sorted(bands, reverse=True) + [0.0]; pan = [(edges[i] - 0.009, edges[i + 1] + 0.009) for i in range(len(edges) - 1)]
    pan = [p for p in pan if p[0] - p[1] > 0.011]; n = len(pan); arr = np.array(im)
    author, title, imprint = entry[0], entry[1], entry[2]; role = {}
    if style == "plain" or n < 2: pan = []
    elif style == "paper": role = {0: "author", 1: "title", n - 1: "imprint"}; pan = pan
    elif n == 2: role = {0: "title", 1: "imprint"}
    elif n == 3: role = {0: "author", 1: "title", 2: "imprint"}
    else: role = {0: "author", 1: "title", 2: "vol" if vol else "orn", n - 1: "imprint"}
    for i, (z1, z0) in enumerate(pan):
        zy0, zy1 = px(z1), px(z0); ph = zy1 - zy0; r = role.get(i, "orn")
        if style in ("label", "paper") and r == "title": arr[int(zy0):int(zy1), int(W * 0.1):int(W * 0.9), 1] = 255
        if r == "author":
            s = fit_lines(None, [author], ph * 0.9, W * 0.7, W * 0.2); put(arr, zy0, zy1, [author], s, W, 500)
        elif r == "title" and n == 2: s = fit_lines(None, [author, title], ph * 0.9, W * 0.8, W * 0.2); put(arr, zy0, zy1, [author, title], s, W)
        elif r == "title":
            s, ls = split_title(title, None, W, ph); put(arr, zy0, zy1, ls, s, W)
        elif r == "vol": s = fit_lines(None, ["VOL. " + vol], ph * 0.8, W * 0.5, W * 0.18); put(arr, zy0, zy1, ["VOL. " + vol], s, W, 500)
        elif r == "imprint":
            ls = imprint.split(" · ") if " · " in imprint and ph < W * 1.6 else [imprint]; s = fit_lines(None, ls, ph * 0.92, W * 0.8, W * 0.12); put(arr, zy0, zy1, ls, s, W, 450)
        elif style not in ("plain", "direct", "paper"):
            im2 = Image.fromarray(arr); d2 = ImageDraw.Draw(im2); s = min(W * 0.28, (z1 - z0) * DENS * 0.4); cx, cy = W / 2, (zy0 + zy1) / 2
            if motif == "diamond":
                d2.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], outline=(255, 0, 0), width=lw); d2.ellipse([cx - s * .12, cy - s * .12, cx + s * .12, cy + s * .12], fill=(255, 0, 0))
            elif motif == "rules":      # plain double fillets across the panel
                for off in (-0.35, -0.2, 0.2, 0.35): d2.line([(W * 0.08, cy + off * s * 1.4), (W * 0.92, cy + off * s * 1.4)], fill=(255, 0, 0), width=lw)
            elif motif == "floral":     # rosette: six petals round a centre, and a leaf pair
                for a_ in range(6):
                    px_, py_ = cx + s * 0.5 * math.cos(a_ * math.pi / 3), cy + s * 0.5 * math.sin(a_ * math.pi / 3); d2.ellipse([px_ - s * .24, py_ - s * .24, px_ + s * .24, py_ + s * .24], outline=(255, 0, 0), width=lw)
                d2.ellipse([cx - s * .14, cy - s * .14, cx + s * .14, cy + s * .14], fill=(255, 0, 0))
            arr = np.array(im2)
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


def build_book(name, w, h, dep, spec, mats, rnd, sag=0.0, read=0.5, mask=None):
    """Local frame: x 0 (fore-edge) .. dep (spine), y +-w/2, z 0..h. Returns (object, deformed vertex array, spine arc length, band z list, xc).
    read 0..1 drives the geometry wear (softened block, rounded/dented corners, swell, dog-ears); mask (spine mask image) debosses the lettering 0.3 mm into the cover."""
    kind, bands_n = spec["kind"], spec["bands"]; paper = kind == "paper"; tb = 0.0009 if paper else TB
    pw = w - 2 * tb; ry = pw / 2 + tb; rx = ry * (0.3 if paper else (0.9 if kind != "vellum" else 0.5)); xc = dep - rx - 0.003
    assert pw > 0.012 and xc > 0.05
    nth = NTH; deb = FINE and mask is not None and not paper
    if deb: nth = max(NTH, int(math.pi * (rx + ry) / 2 / 0.0005))
    th = np.linspace(-math.pi / 2, math.pi / 2, nth + 1); ex, ey = rx * np.cos(th), ry * np.sin(th)
    cum = np.concatenate([[0], np.cumsum(np.hypot(np.diff(ex), np.diff(ey)))]); L = cum[-1]
    panel_w = np.array(([0.55, 1.7] + [1.0] * (bands_n - 1))[:bands_n + 1]); fr = np.cumsum(panel_w) / panel_w.sum()
    bz = [h * (0.95 - 0.88 * f) for f in fr[:-1]] if bands_n else []
    bands = [(zc, 0.0035, rnd.uniform(0.0011, 0.0017)) for zc in bz]
    nz = int(math.ceil(h / (0.0004 if deb else ZSTEP))); z = np.linspace(0, h, nz + 1); d = np.zeros_like(z)
    for zc, hw, H_ in bands: t = np.clip(np.abs(z - zc) / hw, 0, 1); d += H_ * (0.5 + 0.5 * np.cos(np.pi * t)) ** 1.5
    d += 0.0012 * (0.5 + 0.5 * np.cos(np.pi * np.clip(np.minimum(z, h - z) / 0.006, 0, 1))) ** 2
    if paper: d *= 0.0
    dep_ = np.zeros((nth + 1, nz + 1))
    if deb:                                                       # debossed title: blurred mask -> 0.3 mm soft-walled indent
        from scipy.ndimage import map_coordinates
        R = gaussian_filter(np.array(mask)[..., 0].astype(np.float32) / 255.0, 0.00018 * DENS); Hm, Wm = R.shape
        uu = (cum / L)[:, None] * (Wm - 1) * np.ones((1, nz + 1)); vv = ((h - z) / h)[None, :] * (Hm - 1) * np.ones((nth + 1, 1))
        dep_ = 0.0003 * np.clip(map_coordinates(R, [vv, uu], order=1) * 2.0, 0, 1)
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UV"); gl = bm.verts.layers.int.new("grp")
    def gridp(pts, mi, g, uvf, flip=False):
        V = [[bm.verts.new(p) for p in row] for row in pts]
        for row in V:
            for v in row: v[gl] = g
        for i in range(len(V) - 1):
            for j in range(len(V[0]) - 1):
                q = (V[i][j], V[i + 1][j], V[i + 1][j + 1], V[i][j + 1]); f = bm.faces.new(q[::-1] if flip else q); f.material_index = mi
                for lp in f.loops: lp[uvl].uv = uvf(lp.vert.co)
    def ln(a, b, step): return np.linspace(a, b, max(1, int(math.ceil(abs(b - a) / step))) + 1)
    nrm = np.stack([ry * np.cos(th), rx * np.sin(th)], -1); nrm /= np.linalg.norm(nrm, axis=1)[:, None]
    sv = [[bm.verts.new((xc + ex[i] + d[j] * math.cos(th[i]) - dep_[i, j] * nrm[i, 0], ey[i] + d[j] * 0.5 * math.sin(th[i]) - dep_[i, j] * nrm[i, 1], z[j])) for j in range(nz + 1)] for i in range(nth + 1)]
    for i in range(nth):
        for j in range(nz):
            f = bm.faces.new((sv[i][j], sv[i + 1][j], sv[i + 1][j + 1], sv[i][j + 1])); f.material_index = 0
            for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))): lp[uvl].uv = (cum[ii] / L, z[jj] / h)
    for jj, up in ((nz, True), (0, False)):
        inner = [bm.verts.new((xc + (rx - 0.0012) * math.cos(t_), (ry - 0.0012) * math.sin(t_), z[jj] + (-0.0004 if up else 0.0004))) for t_ in th]
        for i in range(nth):
            q = (sv[i][jj], sv[i + 1][jj], inner[i + 1], inner[i]); f = bm.faces.new(q if up else q[::-1]); f.material_index = 0
            for lp in f.loops: lp[uvl].uv = (0.0, 0.0)
    for r_ in sv:
        for v in r_: v[gl] = 0
    # boards (group 1)
    xb = xc + 0.0005; bu = lambda p: (p.x / xb, p.z / h); zero = lambda p: (0.0, 0.0)
    X, Z = ln(0, xb, STEP), ln(0, h, STEP)
    for s in (-1, 1):
        ya, yb = s * (ry - tb), s * ry
        g = lambda xs, ys, zs: np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), -1)
        gridp(g(X, [yb], Z)[:, 0], 1, 1, bu, s < 0); gridp(g(X, [ya], Z)[:, 0], 1, 1, bu, s > 0)
        gridp(g([0.0], [ya, yb], Z)[0], 1, 1, bu, s > 0)
        gridp(g(X, [ya, yb], [h])[:, :, 0], 1, 1, bu, s < 0); gridp(g(X, [ya, yb], [0.0])[:, :, 0], 1, 1, bu, s > 0)
        gridp(g([xb], [ya, yb], Z)[0], 1, 1, bu, s < 0)
    # page block (group 2): rows along x, one column per ~0.9 mm so leaves and signature bundles can show on the edges
    ox, oy = rx - 0.0012, pw / 2; zb, zt = SQ, h - SQ
    xf = ln(SQ, xc, STEP); phi = np.linspace(0, math.radians(84), max(4, 8) + 1)[1:]
    xr = np.concatenate([xf, xc + ox * np.sin(phi)]); wr = np.concatenate([np.full(len(xf), oy), oy * np.cos(phi)])
    ncol = max(2, int(math.ceil(2 * oy / LEAF))); cols = lambda wv: np.linspace(-wv, wv, ncol + 1)
    Zp = ln(zb, zt, 0.001 if FINE else STEP); nc = ncol + 1; R_ = len(xr)
    cap = lambda zv: np.array([[(xr[r], cols(wr[r])[c], zv) for c in range(nc)] for r in range(R_)])
    gridp(cap(zt), 3, 2, zero, True); gridp(cap(zb), 2, 2, zero, False)
    for sgn in (-1, 1):
        pts = np.array([[(xr[r], sgn * wr[r], zz) for zz in Zp] for r in range(R_)]); gridp(pts, 2, 2, zero, sgn > 0)
    gridp(np.array([[(SQ, cols(oy)[c], zz) for zz in Zp] for c in range(nc)]), 2, 2, zero, True)
    gridp(np.array([[(xr[-1], cols(wr[-1])[c], zz) for zz in Zp] for c in range(nc)]), 2, 2, zero, False)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if f.material_index in (1, 2, 3)])
    # ---- per-book deformation, scaled by how much the book has been read
    vs = list(bm.verts); co = np.array([v.co for v in vs]); gp = np.array([v[gl] for v in vs]); x_, y_, z_ = co.T.copy(); y0 = co[:, 1].copy()
    sw = rnd.uniform(0.0, 0.05) * (0.25 + 0.75 * read); bulge = np.abs(np.sin(np.pi * np.clip(z_ / h, 0, 1))) ** 0.8 * (0.55 + 0.45 * (1 - np.clip(x_ / xc, 0, 1)))
    y_ = y_ * (1 + sw * bulge) + sag * (z_ / h) ** 2
    fb = [lf(rnd, 3, 30.0) for _ in (0, 1)]; amp = [rnd.uniform(0.0002, 0.0016) * (0.3 + 0.7 * read) for _ in (0, 1)]; tw = [rnd.uniform(-0.0015, 0.0015) * (0.3 + 0.7 * read) for _ in (0, 1)]
    for k, s in enumerate((-1, 1)):
        sel = (gp == 1) & (np.sign(co[:, 1]) == s)
        f = amp[k] * (np.clip(x_ / xc, 0, 1.1)) ** 1.4 * (0.3 + np.sin(np.pi * np.clip(z_ / h, 0, 1))) + 0.0005 * fb[k](x_, z_) * (0.3 + read) + tw[k] * (x_ / xc) * (z_ / h - 0.5)
        y_ = np.where(sel, y_ + s * f, y_)
        nd = int(round(read * 3.2 * rnd.uniform(0.6, 1.3))) if (k == 0 or rnd.random() < 0.6) else 0
        if paper: nd = max(nd, 2 + int(read * 2))                                   # soft, rounded paperback corners
        for _ in range(nd):                                                    # rubbed / dented corners
            cx, cz = rnd.choice((0, xb)), rnd.choice((0, h)); sg = 0.0025 + 0.0030 * read; dd = np.hypot(x_ - cx, z_ - cz); gs = np.exp(-(dd / sg) ** 2) * (dd < 3 * sg)
            sdent = sel & (gs > 0); y_ = np.where(sdent, y_ - s * (0.0004 + 0.0008 * read) * rnd.uniform(0.6, 1.4) * gs, y_)
            sh = 0.0006 + 0.0030 * read; x_ = np.where(sdent, x_ + (xb / 2 - cx) / abs(xb / 2 - cx) * sh * gs, x_); z_ = np.where(sdent, z_ + (h / 2 - cz) / abs(h / 2 - cz) * sh * gs, z_)
    pg = gp == 2; yn = np.clip((y0 + oy) / (2 * oy), 0, 1)
    nb = max(2, int(2 * oy / 0.0045)); rl = np.random.default_rng(int(rnd.random() * 1e9)); bun = rl.normal(0, 0.00028 * (0.4 + read), nb + 1); lea = rl.normal(0, 0.00013 * (0.5 + read), ncol + 2); lea2 = rl.normal(0, 0.00012, ncol + 2); bun2 = rl.normal(0, 0.00025, nb + 1)
    bi = np.clip((yn * nb).astype(int), 0, nb); li = np.clip((yn * ncol).astype(int), 0, ncol)
    Lf = bun[bi] + lea[li] + 0.0006 * read * (2 * yn - 1) ** 2 - 0.0003                   # fore-edge: uneven page lengths, signature bundles, slight fanning
    x_ = np.where(pg, x_ - Lf * np.exp(-np.clip(x_ - SQ, 0, None) / 0.003), x_)
    Lt = bun2[bi] + lea2[li] + 0.00035 * np.sin(6 * yn + rnd.random() * 6)                 # top / bottom edge: layered pages, uneven
    z_ = np.where(pg & (co[:, 2] > h - 0.005), z_ + Lt * np.exp(-np.clip(zt - z_, 0, None) / 0.002) * 1.0, z_)
    z_ = np.where(pg & (co[:, 2] < 0.005), z_ - Lt * np.exp(-np.clip(z_ - zb, 0, None) / 0.002), z_)
    rr = 0.0008 + 0.0045 * read                                                                # softened, rounded page block
    for zc_, sg_ in ((zt, 1), (zb, -1)):
        a_ = np.clip(rr - (x_ - SQ), 0, None); b_ = np.clip(rr - sg_ * (zc_ - z_), 0, None); am = np.minimum(a_, b_) * 0.55 * pg
        x_ = x_ + am; z_ = z_ - sg_ * am
    if read > 0.55 and rnd.random() < read - 0.25:                                            # dog-eared corner: a few leaves folded
        tri = (x_ - SQ) + (zt - z_); fr_ = np.clip(1 - tri / 0.012, 0, 1) * pg * (y0 > oy - rnd.uniform(0.002, 0.005)); x_ = x_ + 0.0012 * fr_; z_ = z_ - 0.0018 * fr_
    fp = lf(rnd, 3, 90.0); selp = pg & (co[:, 2] > h - 0.005); z_ = np.where(selp, z_ + 0.0005 * fp(x_, y_ * 3) + 0.0004 * np.sin(np.pi * np.clip(x_ / xc, 0, 1)), z_)
    assert np.isfinite(x_).all() and np.isfinite(y_).all() and np.isfinite(z_).all(), name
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
    o["read_amount"] = round(read, 3); o["title"] = spec.get("title", "")
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    assert co[:, 2].min() > -0.0008 and abs(co[:, 2].max() - h) < 0.004 and co[:, 0].max() <= dep + 0.0006, (name, co[:, 2].min(), co[:, 2].max() - h)
    assert np.abs(co[:, 1]).max() < w / 2 * 1.08 + abs(sag) + 0.003, (name, w, np.abs(co[:, 1]).max())
    return o, co, L, bz, xc


def ribbon(o, h, dep, xc, rx, col, rnd):
    """Silk bookmark: emerges from the head between the pages, arches over the spine head and hangs in front of the spine (child of the book object)."""
    xs = xc * rnd.uniform(0.75, 0.95); pts = [(xs, h - 0.004), (xs + 0.002, h + 0.006), (xc + rx * 0.6, h + 0.0075), (dep + 0.0018, h + 0.0030), (dep + 0.0030, h - 0.012), (dep + 0.0034, h - 0.035)]
    pts = np.array(pts); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]); ss = np.linspace(0, s[-1], 40)
    P = np.stack([np.interp(ss, s, pts[:, 0]), np.interp(ss, s, pts[:, 1])], -1); wd = 0.0022; yc = rnd.uniform(-0.004, 0.004); fl = rnd.uniform(-0.004, 0.004)
    verts = [(x, yc + (ss_ / s[-1]) ** 2 * fl + sg * wd, z) for (x, z), ss_ in zip(P, ss) for sg in (-1, 1)]; faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(ss) - 1)]
    me = bpy.data.meshes.new(o.name + "_ribbon"); me.from_pydata(verts, [], faces); me.validate(); [setattr(p, "use_smooth", True) for p in me.polygons]
    m = bpy.data.materials.new("Ribbon"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*lin(col), 1); b.inputs["Roughness"].default_value = 0.35; b.inputs["Sheen Weight"].default_value = 0.8; b.inputs["Anisotropic"].default_value = 0.5
    me.materials.append(m); r = bpy.data.objects.new(o.name + "_ribbon", me); bpy.context.scene.collection.objects.link(r); r.parent = o
    if not FINE: r["proxy"] = True
    return r


def new_spec(rnd, entry):
    kind = entry[3] if entry[3] and (rnd.random() < 0.85 or entry[3] == "paper") else rnd.choice(("leather", "cloth", "leather"))
    nm = rnd.choice([k for k, v in PAL.items() if v[1] == kind])
    bands = (rnd.choice((0, 4, 4, 5, 5)) if kind == "leather" else 0)
    return dict(col=PAL[nm][0], kind=kind, bands=bands, name=nm, title=entry[1])


def make_book(name, w, h, dep, spec, entry, vol, rnd, shared, seed, sag=0.0, ribbon_on=False, sun=1.0, bleach=False, vivid=False, top=False):
    if bleach: spec = dict(spec, col=tuple(int(c * 0.3 + 228 * 0.7) for c in spec["col"]))                 # faded almost white
    kind = spec["kind"]; paper = kind == "paper"; read = read_amount(entry, rnd); tb = 0.0009 if paper else TB
    style = "paper" if paper else (("label" if rnd.random() < 0.6 else "tooled") if kind == "leather" else ("label" if kind == "vellum" else "direct"))
    blind = kind in ("leather", "cloth") and rnd.random() < 0.25                         # blind-stamped: indent only, no gilt
    pw = w - 2 * tb; ry = pw / 2 + tb; rx = ry * (0.3 if paper else (0.9 if kind != "vellum" else 0.5))
    panel_w = np.array(([0.55, 1.7] + [1.0] * (spec["bands"] - 1))[:spec["bands"] + 1]) if spec["bands"] else None
    bz = [h * (0.95 - 0.88 * f) for f in (np.cumsum(panel_w) / panel_w.sum())[:-1]] if spec["bands"] else ([h * 0.82, h * 0.62, h * 0.30] if kind != "vellum" else [h * 0.78])
    th = np.linspace(-math.pi / 2, math.pi / 2, NTH + 1); L = float(np.hypot(np.diff(rx * np.cos(th)), np.diff(ry * np.sin(th))).sum())
    lum = 0.3 * spec["col"][0] + 0.5 * spec["col"][1] + 0.2 * spec["col"][2]
    gold = kind in ("leather", "vellum") or (kind == "cloth" and rnd.random() < 0.5)
    gv = rnd.uniform(0.62, 0.92); gilt = tuple(int(c * gv) for c in (212, 170, 80)) if gold else ((20, 18, 16) if lum > 110 else (214, 204, 170)); metal = gold
    if kind == "vellum": gilt, metal = (26, 20, 16), False
    if paper: gilt, metal = ((24, 22, 20) if lum > 110 else (238, 230, 208)), False
    if blind: gilt, metal = tuple(int(c * 0.72) for c in spec["col"]), False
    motif = rnd.choices(("diamond", "rules", "floral", "none"), (0.2, 0.25, 0.25, 0.3))[0]      # lozenge on at most ~25 % of the books
    sm = spine_mask(L, h, bz, entry, vol, style, motif); SANS[0] = False
    cr = (min(1.0, rnd.uniform(0.3, 1.0) * read * 1.5) if read > 0.45 else 0.0) if kind != "paper" else 0.2 + 0.8 * read; fade = (0.92 if bleach else min(0.4, rnd.uniform(0.5, 0.9) * (0.5 + 0.5 * read) * sun * 0.32)) * (1.45 if paper else 1.0) * (0.06 if vivid else 1.0); dust = 0.08 + 0.45 * (1 - read) ** 1.5; wear = 0.12 + 0.88 * read
    lab = (rnd.choice([(96, 24, 26), (30, 60, 44), (20, 20, 22)]) if style == "label" and kind != "vellum" else ((226, 214, 184) if style == "label" else None)) if not paper else ((234, 226, 204) if lum < 140 else (40, 40, 44))
    spine = surface_mat("Book_spine", spec["col"], kind, load_img(sm), gilt, metal, label=lab, wear=wear, seed=seed, spine=True, crack=cr, read=read, fade=fade, dust=dust, fray=1.5 if rnd.random() < 0.4 else 0.45, fb=rnd.choice((0.0, 0.0, rnd.uniform(0.25, 0.75))), tone=rnd.choice((0, 0, 1)), vivid=vivid, fv=rnd.uniform(0.65, 0.8), creases=tuple(rnd.uniform(0.15, 0.85) for _ in range(3)) if paper else ())
    bmk = board_mask(dep - rx, h, rnd.choice(("double", "single"))) if (kind == "leather" and rnd.random() < 0.55 and not blind) else None
    cover = surface_mat("Book_cover", spec["col"], kind, load_img(bmk) if bmk else None, gilt, metal, wear=wear, seed=seed + 7, crack=cr * 0.5, read=read, fade=fade * 0.5, dust=dust)
    t_ = rnd.uniform(0.9, 1.08); tint = tuple(min(1.0, c * t_) for c in rnd.choice(shared["tints"]))
    pg = pages_mat("Book_pages", tint, False, read, seed)
    mats = [spine, cover, pg, shared["gilt_top"] if (kind == "leather" and shared["gilt"][0] > 0 and rnd.random() < 0.15 and not shared["gilt"].__setitem__(0, shared["gilt"][0] - 1)) else pg]
    o, co, L, bz2, xc = build_book(name, w, h, dep, spec, mats, rnd, sag, read, sm if kind != "paper" else None)
    if ribbon_on and not paper: ribbon(o, h, dep, xc, rx, rnd.choice([(150, 22, 26), (28, 74, 44), (196, 150, 40), (30, 40, 90)]), rnd)
    return o, co, L, bz2, xc


def place(o, co, loc, rz=0.0, rx_=0.0, pivot_y=None):
    """Rotate about x (lean / lie flat) then z; translate so the lowest point is at loc.z and the bbox min/max y at loc.y (pivot_y)."""
    R = Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(rx_, 4, "X"); w_ = (np.array(R)[:3, :3] @ co.T).T
    t = np.array([loc[0], loc[1] - (w_[:, 1].min() if pivot_y == "miny" else (w_[:, 1].max() if pivot_y == "maxy" else (w_[:, 1].min() + w_[:, 1].max()) / 2)), loc[2] - w_[:, 2].min()])
    o.matrix_basis = Matrix.Translation(t) @ R
    return w_ + t


MANZ = ("Quel ramo del lago di Como, che volge a mezzogiorno, tra due catene non interrotte di monti, tutto a seni e a golfi, a seconda dello sporgere e del rientrare di quelli, vien, quasi a un tratto, a ristringersi, "
        "e a prender corso e figura di fiume, tra un promontorio a destra, e un'ampia costiera dall'altra parte; e il ponte, che ivi congiunge le due rive, par che renda ancor più sensibile all'occhio questa trasformazione, "
        "e segni il punto in cui il lago cessa, e l'Adda rincomincia, per ripigliar poi nome di lago dove le rive, allontanandosi di nuovo, lascian l'acqua distendersi e rallentarsi in nuovi golfi e in nuovi seni. "
        "La costiera, formata dal deposito di tre grossi torrenti, scende appoggiata a due monti contigui, l'uno detto di san Martino, l'altro, con voce lombarda, il Resegone, dai molti suoi cocuzzoli in fila, che in vero lo fanno somigliare a una sega: "
        "talché non è chi, al primo vederlo, purché sia di fronte, come per esempio di su le mura di Milano che guardano a settentrione, non lo discerna tosto, in quella lunga e vasta giogaia, dagli altri monti di nome più oscuro e di forma più comune.")


def typeset_page(pxmm, wmm, hmm, left, head, folio, rnd, start):
    """One page of justified 10 pt Bodoni text: margins, paragraph indents, running head, folio. Returns an L image (ink density) and the next word index."""
    Wp, Hp = int(wmm * pxmm), int(hmm * pxmm); img = Image.new("L", (Wp, Hp), 0); d = ImageDraw.Draw(img)
    f = font(3.55 * pxmm, 400, 11); fh = font(2.6 * pxmm, 500, 11); inner, outer, top, bot = 14 * pxmm, 16 * pxmm, 20 * pxmm, 22 * pxmm
    x0 = outer if left else inner; tw = Wp - inner - outer; lh = 4.75 * pxmm; words = MANZ.split(); wi = start; y = top; para_left = rnd.randint(5, 9); first = True
    while y + lh <= Hp - bot:
        line, wlist = [], []; indent = 5 * pxmm if first else 0.0; avail = tw - indent
        while True:
            w_ = words[wi % len(words)]; tent = wlist + [w_]; wd = sum(f.getlength(t) for t in tent) + f.getlength(" ") * (len(tent) - 1)
            if wd > avail and wlist: break
            wlist = tent; wi += 1
        last = para_left <= 1; sp = f.getlength(" ") if last else (avail - sum(f.getlength(t) for t in wlist)) / max(1, len(wlist) - 1); x = x0 + indent; ink = rnd.randint(205, 245)
        for t in wlist: d.text((x, y), t, font=f, fill=ink); x += f.getlength(t) + sp
        first = False; y += lh; para_left -= 1
        if last: first = True; para_left = rnd.randint(5, 9); y += 0.0
    d.text((Wp / 2, 11 * pxmm), head, font=fh, fill=200, anchor="mm"); d.text((Wp / 2, Hp - 11 * pxmm), str(folio), font=fh, fill=210, anchor="mm")
    return img, wi


def open_book(name, rnd, shared, cover_spec, k=1.0):
    """An open book lying face-up: wedge-shaped block (thicker on the read side), S-curved pages rising from the gutter, fanned fore-edges, a lifted corner, typeset text pages
    (justified 10 pt Bodoni, margins, running head, folio). Local frame: u (x) across the spread, v (y) along the height, z up from the desk.
    Returns (object, None, (half-width u, half-height v), gutter height)."""
    pwid, H, T = 0.125 * k, 0.19 * k, 0.016 * (0.6 + 0.4 * k); du = 0.002 if FINE else 0.012; dv = du
    U = np.linspace(-pwid, pwid, int(2 * pwid / du) + 1); V = np.linspace(-H / 2, H / 2, int(H / dv) + 1); au = np.abs(U)
    ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
    Ts = T * np.where(U > 0, 1.0, 0.78); hg = 0.0035
    prof = 0.0025 + hg + (Ts - hg) * ss(au / (0.055 * k + 0.01)) - 0.0075 * k * np.clip((au - 0.055 * k) / max(pwid - 0.055 * k, 1e-3), 0, 1) ** 1.6      # two humps (8-15 mm above the sunk gutter) falling to the fore-edges
    rl = np.random.default_rng(int(rnd.random() * 1e9)); wav = 0.0003 * lf(rnd, 3, 55.0)(U[:, None], V[None, :])
    Uc, Vc = np.meshgrid(U, V, indexing="ij"); lift = 0.008 * k * ss((Uc - (pwid - 0.04 * k)) / (0.04 * k)) * ss((Vc - (H / 2 - 0.04 * k)) / (0.04 * k))     # one page corner lifted
    Zt = prof[:, None] + wav + lift
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UV")
    def grid(P, mi, flip=False, uvf=lambda p: (0.0, 0.0)):
        Vv = [[bm.verts.new(p) for p in row] for row in P]
        for i in range(len(Vv) - 1):
            for j in range(len(Vv[0]) - 1):
                q = (Vv[i][j], Vv[i + 1][j], Vv[i + 1][j + 1], Vv[i][j + 1]); f = bm.faces.new(q[::-1] if flip else q); f.material_index = mi
                for lp in f.loops: lp[uvl].uv = uvf(lp.vert.co)
    gp = lambda p: ((p.x + pwid) / (2 * pwid), (p.y + H / 2) / H)
    grid(np.array([[(U[i], V[j], Zt[i, j]) for j in range(len(V))] for i in range(len(U))]), 1, False, gp)
    zr = np.linspace(0.0025, 1, 14)
    for sgn, iu in ((-1, 0), (1, len(U) - 1)):                                                                       # fore-edges: fanned (upper leaves splay outward), uneven
        grid(np.array([[(U[iu] + sgn * (0.0022 * z ** 2 + 0.00035 * rl.normal() * (z > 0.2)), V[j], 0.0025 + (Zt[iu, j] - 0.0025) * z) for z in zr] for j in range(len(V))]), 2, sgn > 0)
    for jv, sgn in ((0, -1), (len(V) - 1, 1)):
        grid(np.array([[(U[i], V[jv], 0.0025 + (Zt[i, jv] - 0.0025) * z) for z in zr] for i in range(len(U))]), 2, sgn > 0)
    xs, ys, zs = pwid + 0.004, H / 2 + 0.004, 0.0025
    for P, fl in ((np.array([[(-xs, -ys, 0), (-xs, ys, 0)], [(xs, -ys, 0), (xs, ys, 0)]]), True), (np.array([[(-xs, -ys, zs), (-xs, ys, zs)], [(xs, -ys, zs), (xs, ys, zs)]]), False)): grid(P, 0, fl)
    for A, B_ in (((-xs, -ys), (xs, -ys)), ((xs, ys), (-xs, ys)), ((xs, -ys), (xs, ys)), ((-xs, ys), (-xs, -ys))): grid(np.array([[(A[0], A[1], 0), (A[0], A[1], zs)], [(B_[0], B_[1], 0), (B_[0], B_[1], zs)]]), 0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces: f.smooth = True
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    cv = surface_mat("Open_cover", cover_spec["col"], cover_spec["kind"], None, wear=0.8, seed=77, read=0.9, dust=0.1, crack=0.5); me.materials.append(cv)
    pxmm = 8 if FINE else 3; pl_, wi = typeset_page(pxmm, 125 * k * 1.0, 190 * k, True, "I PROMESSI SPOSI", 118, rnd, rnd.randint(0, 40)); pr_, _ = typeset_page(pxmm, 125 * k, 190 * k, False, "CAPITOLO PRIMO", 119, rnd, wi)
    sp = Image.new("L", (pl_.width + pr_.width, pl_.height)); sp.paste(pl_, (0, 0)); sp.paste(pr_, (pl_.width, 0)); tex = load_img(sp)
    pm = bpy.data.materials.new("OpenPages"); pm.use_nodes = True; nt = pm.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); P = tc.outputs["Object"]; sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(P, sep.inputs[0])
    im = nt.nodes.new("ShaderNodeTexImage"); im.image = tex; im.interpolation = "Cubic"; im.extension = "EXTEND"; nt.links.new(tc.outputs["UV"], im.inputs[0])
    ink = mr(nt, im.outputs["Color"], 0.0, 1.0, 0.0, 0.88)
    gut = mr(nt, M(nt, "ABSOLUTE", sep.outputs["X"]), 0.0, 0.030, 1.0, 0.0)                                       # soft gutter shadow
    c = mixc(nt, mr(nt, noise(nt, P, 20, 3), 0.4, 0.6, 0.0, 0.5), lin((228, 214, 180)), lin((192, 166, 116)))                     # paper, a little foxed
    c = mixc(nt, M(nt, "MULTIPLY", gut, 0.62), c, (0.05, 0.035, 0.02)); c = mixc(nt, ink, c, (0.03, 0.026, 0.022))
    nt.links.new(c, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.72
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.0001; nt.links.new(M(nt, "ADD", M(nt, "MULTIPLY", ink, -0.4), noise(nt, P, 300, 2)), bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    me.materials.append(pm); me.materials.append(pages_mat("Open_edges", lin((220, 204, 164)), False, 0.7, 5))
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o["read_amount"] = 0.9
    if not FINE: o["proxy"] = True
    return o, None, (xs, ys), (U, prof)


def M_(nt, vec, scale):
    n = nt.nodes.new("ShaderNodeMapping"); n.inputs["Scale"].default_value = scale; nt.links.new(vec, n.inputs[0]); return n.outputs[0]


def room_bbox(room, pat):
    """Room-local union bbox (lo, hi) of every mesh whose name matches one of the comma-separated fnmatch patterns; asserts at least one match."""
    import fnmatch
    from mathutils import Vector
    bpy.context.view_layer.update(); Ri = room.matrix_world.inverted(); obs = [o for o in bpy.data.objects if o.type == "MESH" and any(fnmatch.fnmatch(o.name, q) for q in pat.split(","))]
    assert obs, f"no object matches {pat}"
    pts = [Ri @ (o.matrix_world @ Vector(c)) for o in obs for c in o.bound_box]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)], obs


def desk_state(room, skip=()):
    """(desk-top objects, top z, x0, x1, y0, y1, AABBs of everything standing on the top) in room-local coordinates; furniture2 builds the top from Desk_Top0.. blocks."""
    from mathutils import Vector
    bpy.context.view_layer.update()                                       # matrix_world of freshly built objects is stale until the depsgraph runs
    lo, hi, tops = room_bbox(room, "Desk_Top*"); ztop = hi[2]; Ri = room.matrix_world.inverted()
    boxes = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o in tops or o.name.startswith(("Desk_", "Floor", "Ceiling", "Win", "Wall", "Panel", "Rail", "Board", "Frame", "Cork", "Note_", "NoteInk", "Pin", "Bk", "Room", "Rug", "Clock", "Chair", "Plaster", "Stone")) or o.name in skip: continue
        q = [Ri @ (o.matrix_world @ Vector(c)) for c in o.bound_box]
        if min(p.z for p in q) < ztop + 0.05 and max(p.z for p in q) > ztop + 0.002 and min(p.z for p in q) > ztop - 0.05:
            boxes.append((min(p.x for p in q), max(p.x for p in q), min(p.y for p in q), max(p.y for p in q)))
    return tops, ztop, lo[0], hi[0], lo[1], hi[1], boxes


def find_spot(room, tops, ztop, dom, boxes, eu, ev, prefer, margin=0.01, yaws=(0.0,), required=True):
    """Free footprint (half sizes eu, ev, optionally rotated 90 deg) on the desk top: every sample point must hit a Desk_Top* object when cast straight down; nearest to `prefer`."""
    from mathutils import Vector
    Ri_ = room.matrix_world.inverted(); dx0, dx1, dy0, dy1 = dom; dg = bpy.context.evaluated_depsgraph_get(); best = None; stat = [0]; names = {o.name for o in tops}
    def on_desk(x, y, a, b):
        for fx in (-1, -0.5, 0, 0.5, 1):
            for fy in (-1, -0.5, 0, 0.5, 1):
                hit, loc, n_, i_, ob_, mw = bpy.context.scene.ray_cast(dg, room.matrix_world @ Vector((x + fx * a, y + fy * b, ztop + 0.3)), room.matrix_world.to_3x3() @ Vector((0, 0, -1)))
                if not hit or abs((Ri_ @ loc).z - ztop) > 0.006 or not ob_.name.startswith("Desk_"): return False      # the surface hit must be a desk part at top height (inlay, leather, board)
        return True
    for yaw in yaws:
        a, b = (eu, ev) if yaw == 0 else (ev, eu)
        for x in np.arange(dx0 + a, dx1 - a, 0.01):
            for y in np.arange(dy0 + b, dy1 - b, 0.01):
                sc_ = (x - prefer[0]) ** 2 + (y - prefer[1]) ** 2
                if best is not None and sc_ >= best[0]: continue
                if all(x + a + margin < q[0] or x - a - margin > q[1] or y + b + margin < q[2] or y - b - margin > q[3] for q in boxes):
                    stat[0] += 1
                    if on_desk(x, y, a + margin, b + margin): best = (sc_, x, y, yaw)
    if best is None and not required: return None
    assert best, f"no free desk spot for {eu:.3f} x {ev:.3f}: desk x {dx0:.2f}..{dx1:.2f} y {dy0:.2f}..{dy1:.2f}, {len(boxes)} occupied boxes, {stat[0]} box-free candidates, none on the desk top"
    return best[1], best[2], best[3]


def shelf_boards(room, rnd):
    """Post-pass on the bookcase boards (furniture2's BkUnder_boardF/M/T): waxed walnut instead of plastic (roughness 0.5), a dust band in front of the book line,
    1-2 faint ring marks from glasses, a slightly worn, lighter front edge. Each board gets its own material copy. Asserts the three boards exist."""
    from mathutils import Vector
    names = ("BkUnder_boardF", "BkUnder_boardM", "BkUnder_boardT"); bo = [bpy.data.objects.get(n) for n in names]; assert all(bo), f"shelf boards missing: {names}"
    for o in bo:
        dims = o.dimensions; assert dims.x > 0.2, (o.name, dims[:])
        for i, m0 in enumerate(list(o.data.materials)):
            m = m0.copy(); m.name = f"{m0.name}_waxed"; nt = m.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
            for sk in ("Roughness", "Specular IOR Level", "Coat Weight"):
                for l in list(b.inputs[sk].links): nt.links.remove(l)
            b.inputs["Coat Weight"].default_value = min(b.inputs["Coat Weight"].default_value, 0.25)
            tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (dims.x, dims.y, dims.z); nt.links.new(tc.outputs["Generated"], mp.inputs[0])   # metres across the board
            sx = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(mp.outputs[0], sx.inputs[0]); gx = sx.outputs["X"]; P = mp.outputs[0]
            front = M(nt, "SUBTRACT", dims.x, gx)                                                    # distance from the board's front edge (max x)
            dust = M(nt, "MULTIPLY", M(nt, "MULTIPLY", mr(nt, front, 0.012, 0.03, 0.0, 1.0), mr(nt, front, 0.075, 0.045, 0.0, 1.0)), mr(nt, noise(nt, P, 40, 4), 0.3, 0.6, 0.45, 1.0), clamp=True)   # dust band 3-7 cm behind the lip, where books stop
            ring = 0.0
            for _ in range(rnd.choice((1, 2))):
                cx_, cy_ = rnd.uniform(0.35, 0.8) * dims.x, rnd.uniform(0.15, 0.85) * dims.y; vm = nt.nodes.new("ShaderNodeVectorMath"); vm.operation = "DISTANCE"; vm.inputs[1].default_value = (cx_, cy_, 0.0); nt.links.new(P, vm.inputs[0])
                ring = M(nt, "MAXIMUM", ring, M(nt, "MULTIPLY", mr(nt, M(nt, "ABSOLUTE", M(nt, "SUBTRACT", vm.outputs["Value"], 0.037)), 0.0, 0.0025, 1.0, 0.0), mr(nt, noise(nt, P, 80, 3), 0.3, 0.55, 0.3, 1.0)))
            edge = mr(nt, front, 0.004, 0.0, 0.0, 1.0)                                              # worn lip
            l = b.inputs["Base Color"].links; old = l[0].from_socket if l else tuple(b.inputs["Base Color"].default_value)[:3]
            c = mixc(nt, M(nt, "MULTIPLY", dust, 0.8), old, (0.30, 0.27, 0.22)); c = mixc(nt, M(nt, "MULTIPLY", ring, 0.35), c, (0.10, 0.06, 0.03)); c = mixc(nt, M(nt, "MULTIPLY", edge, 0.5), c, (0.42, 0.28, 0.16))
            nt.links.new(c, b.inputs["Base Color"]); nt.links.new(M(nt, "ADD", 0.48, M(nt, "ADD", M(nt, "MULTIPLY", dust, 0.3), M(nt, "MULTIPLY", edge, 0.15)), clamp=True), b.inputs["Roughness"]); b.inputs["Specular IOR Level"].default_value = 0.25
            o.data.materials[i] = m


def apply(B, room, el=None, az=None):
    rnd = random.Random(11)
    objs = bpy.data.objects
    lo_, hi_, backs = room_bbox(room, "BkUnder_back*"); x0 = lo_[0]; y0, y1 = lo_[1], hi_[1]      # furniture2 builds the back from BkUnder_back0..n shiplap boards
    T, D, PITCH = 0.03, 0.30, 0.33                                                                   # shelf board thickness, depth, pitch (identical in the old and new bookcase)
    from mathutils import Vector
    Ri = room.matrix_world.inverted(); old = [Ri @ (o.matrix_world @ Vector(c)) for o in objs if o.name.startswith("DeskBook_") for c in o.bound_box]
    assert old, "no DeskBook_* to replace"
    cx, cy = (min(p.x for p in old) + max(p.x for p in old)) / 2, (min(p.y for p in old) + max(p.y for p in old)) / 2
    for o in [o for o in objs if o.name.startswith("BkUnder_book") or o.name.startswith("DeskBook_")]: objs.remove(o, do_unlink=True)
    shared = {"tints": [lin((222, 214, 192)), lin((206, 198, 176)), lin((230, 222, 200)), lin((196, 190, 170)), lin((224, 208, 172))], "gilt_top": pages_mat("Book_gilttop", (0, 0, 0), True), "gilt": [2]}
    deck = []; used = {}
    def nxt():
        for _ in range(4 * len(CAT)):
            if not deck: deck.extend(rnd.sample(CAT, len(CAT)))
            e = deck.pop()
            if used.get(e[1], 0) < 2: used[e[1]] = used.get(e[1], 0) + 1; return e
        raise AssertionError("catalogue exhausted: not enough distinct titles")
    n_books = 0; GAP = 0.0032; rib = set(rnd.sample(range(4, 52), 2)); bleach = set(rnd.sample(range(3, 56), 8)); vivid = set(rnd.sample(range(1, 26), 3))     # two books get a ribbon marker
    for k in range(2):
        zs = k * PITCH + T; zmax = zs + (PITCH - T) - 0.004
        yy = y0 + T + 0.008; yend = y1 - T - 0.008
        tail = 0.20 if k == 0 else 0.13
        i = 0; stand_end = yend - tail; last = None
        while True:
            ent = nxt(); n_set = min(ent[4], 2, rnd.choice((1, 1, 2, 2))); used[ent[1]] += n_set - 1; assert used[ent[1]] <= 2; h = rnd.uniform(0.15, 0.28) * (1.0 if ent[3] != "vellum" else 1.05); w = rnd.uniform(0.022, 0.05); sp = new_spec(rnd, ent)
            if ent[3] == "paper": h = rnd.uniform(0.17, 0.20); w = rnd.uniform(0.014, 0.026); n_set = 1
            for v in range(n_set):
                hh = min(zmax - zs, h + rnd.uniform(-0.004, 0.004)); ww = w if (n_set > 1 or ent[3] == "paper") else rnd.uniform(0.022, 0.05); dep = hh * rnd.uniform(0.62, 0.7)
                if yy + ww > stand_end: break
                o, co, L, bz, xc = make_book(f"BkUnder_book{k}_{i}", ww, hh, dep, sp, ent, ROM[v] if n_set > 1 else None, rnd, shared, n_books, ribbon_on=n_books in rib, sun=0.85 + 0.4 * k + 0.45 * (1 - abs(yy + ww / 2 - (y0 + y1) / 2) / ((y1 - y0) / 2)), bleach=n_books in bleach and sp["kind"] in ("cloth", "vellum"), vivid=k == 0 and n_books in vivid, top=k == 1)
                xs = x0 + 0.262 - rnd.uniform(0.0, 0.025)                    # spine front 0-25 mm behind the shelf front
                ck = rnd.random() < 0.3                                           # a few spines slightly cocked
                place(o, co, (xs - dep, yy + ww / 2, zs), rnd.uniform(-0.03, 0.03) if ck else 0.0, rnd.uniform(-0.02, 0.02) if ck else 0.0); o.parent = room; yy += ww + GAP; i += 1; n_books += 1; last = (yy, hh)
            else:
                if rnd.random() < 0.07 and yy + 0.07 < stand_end - 0.08: yy += rnd.uniform(0.03, 0.07)      # a gap on the shelf (never eating the leaner space)
                continue
            break
        if k == 1:
            for lean in range(2):
                h = rnd.uniform(0.17, 0.24); w = rnd.uniform(0.025, 0.04); dep = h * 0.66; ent = nxt()
                if lean == 0: yn = yy - GAP
                a = math.radians(rnd.uniform(10, 17)); sp = new_spec(rnd, ent)
                if yn + min(last[1] if lean == 0 else h, h * 0.95) * math.tan(a) + w / math.cos(a) + 0.001 > yend: break      # the leaner must fit inside the case
                o, co, L, bz, xc = make_book(f"BkUnder_book{k}_{i}", w, h, dep, sp, ent, None, rnd, shared, n_books, sag=rnd.uniform(0.002, 0.006), sun=1.3)   # sagging leaner
                hn = last[1] if lean == 0 else h; xs = x0 + 0.252 - rnd.uniform(0.0, 0.02)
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
    # an open book on the desk with a pencil in the gutter: first free spot (room-local AABB test), keeping the glassware corner free
    tops, ztop, dx0, dx1, dy0, dy1, boxes = desk_state(room)
    if "Inkwell" in objs:                                                   # keep the dip pen (glass module, lies 0.19 m beside the inkwell) free
        ik = room_bbox(room, "Inkwell"); boxes.append((ik[0][0] - 0.06, ik[1][0] + 0.30, ik[0][1] - 0.10, ik[1][1] + 0.05))
    bpy.context.view_layer.update(); spot = None
    for kk in (1.0, 0.85, 0.7, 0.55):                                        # the desk is crowded: shrink the book (pocket editions) until it fits
        spot = find_spot(room, tops, ztop, (dx0, dx1, dy0, dy1), boxes, 0.125 * kk + 0.004, 0.095 * kk + 0.004, (-1.30, 1.15), 0.025, (0.0, math.pi / 2), required=kk == 0.55)
        if spot: break
    bx, by, byaw = spot; ob, pen, (hu, hv), zg = open_book("OpenBook", rnd, shared, dict(col=PAL["brown"][0], kind="leather"), kk)
    ob.parent = room; ob.location = (bx, by, ztop); ob.rotation_euler = (0, 0, byaw + rnd.uniform(-0.05, 0.05))
    Ug, Pg = zg; R_ = 0.0037; u0 = 0.0; zc = max(float(np.max(Pg[np.abs(Ug - u0) < R_] + np.sqrt(R_ ** 2 - (Ug[np.abs(Ug - u0) < R_] - u0) ** 2))), 0.0)
    assert abs(float(np.min(np.hypot(Ug - u0, zc - Pg))) - R_) <= 0.0005, "pencil does not touch the pages"
    src = objs["Pencil_2"]; assert src.type == "EMPTY", "furniture2 pencils missing"
    pe = src.copy(); pe.name = "BookPencil"; bpy.context.scene.collection.objects.link(pe)      # a linked duplicate of furniture2's red stub (the originals keep their desk positions and the dimension groups)
    for c in src.children:
        c2 = c.copy(); c2.name = c.name.replace("Pencil_2", "BookPencil"); c2.parent = pe; c2.matrix_parent_inverse = c.matrix_parent_inverse.copy(); bpy.context.scene.collection.objects.link(c2)   # keep the child's local transform (a fresh parent resets it to identity, which offset the tip)
    pe.parent = ob; pe.matrix_parent_inverse = Matrix.Identity(4); pe.location = (u0, 0.0, zc); pe.rotation_euler = (0, 0, math.pi / 2 + math.radians(rnd.uniform(-4, 4)))   # rests in the gutter on both pages (circle of 3.7 mm radius tangent to the two page profiles)
    tipc = objs["BookPencil_tip"]; bodyc = objs["BookPencil_body"]; leadc = objs["BookPencil_lead"]; mat_t = tipc.data.materials[0]              # re-cut the point: irregular knife sharpening, wood blending into the hex, paint scalloped back
    bv_ = np.array([tuple(v.co) for v in bodyc.data.vertices]); x1 = float(bv_[:, 0].max()); ring_ = bv_[bv_[:, 0] > x1 - 0.0006][:, 1:]; ring_ = ring_[np.argsort(np.arctan2(ring_[:, 1], ring_[:, 0]))]
    xe = float(max(v.co.x for v in leadc.data.vertices)) - 0.0016; rg = np.random.default_rng(int(rnd.random() * 1e9)); apo = float(np.min(np.hypot(ring_[:, 0], ring_[:, 1])))
    def r_hex(th):
        rb = np.full(th.shape, 1e9); d_ = np.stack([np.cos(th), np.sin(th)], -1)
        for i_ in range(len(ring_)):
            p1, p2 = ring_[i_], ring_[(i_ + 1) % len(ring_)]; e_ = p2 - p1; cd = d_[..., 0] * e_[1] - d_[..., 1] * e_[0]
            with np.errstate(divide="ignore", invalid="ignore"):
                t_ = (p1[0] * e_[1] - p1[1] * e_[0]) / cd; u_ = (p1[0] * d_[..., 1] - p1[1] * d_[..., 0]) / cd
            rb = np.where((t_ > 0) & (u_ >= -1e-6) & (u_ <= 1 + 1e-6), np.minimum(rb, t_), rb)
        return rb
    nf = int(rg.integers(5, 7)); ph = np.sort(np.linspace(0, 2 * np.pi, nf, endpoint=False) + rg.normal(0, 0.22, nf) + rg.uniform(0, 6.28)); xb = x1 + rg.uniform(0.0, 0.005, nf)
    rho0 = apo * rg.uniform(0.90, 1.0, nf); tan_ = (rho0 - 0.0011) / (xe - xb) * rg.uniform(0.92, 1.12, nf); tan_[int(rg.integers(nf))] *= 1.25         # one facet cut deeper, unequal starts and tilts
    xs_ = np.linspace(x1, xe, 90); ths = np.linspace(0, 2 * np.pi, 144, endpoint=False); X, TH = np.meshgrid(xs_, ths, indexing="ij"); rh = r_hex(TH)
    cand = [rh] + [np.where(np.cos(TH - ph[k]) > 0.02, np.maximum(rho0[k] - np.clip(X - xb[k], 0, None) * tan_[k], 0.0008) / np.maximum(np.cos(TH - ph[k]), 0.02), 1e9) for k in range(nf)]
    C = np.sort(np.stack(cand, 0), 0); R = np.maximum(C[0], 0.0007); edge_ = np.clip(1 - (C[1] - C[0]) / 0.0006, 0, 1)
    V = np.stack([X, R * np.cos(TH), R * np.sin(TH)], -1).reshape(-1, 3); nx_, nt_ = X.shape
    F = [(i * nt_ + j, i * nt_ + (j + 1) % nt_, (i + 1) * nt_ + (j + 1) % nt_, (i + 1) * nt_ + j) for i in range(nx_ - 1) for j in range(nt_)] + [tuple((nx_ - 1) * nt_ + j for j in range(nt_))[::-1]]
    nm_ = bpy.data.meshes.new("BookPencil_tip"); nm_.from_pydata(V.tolist(), [], F); nm_.validate(); nm_.materials.append(mat_t)
    nm_.attributes.new("cutedge", "FLOAT", "POINT").data.foreach_set("value", edge_.reshape(-1).astype(np.float32)); tipc.data = nm_
    pm_ = bodyc.data.materials[0].copy(); pm_.name = "PencilPaintBook"; ntp = pm_.node_tree; pb_ = next(n for n in ntp.nodes if n.type == "BSDF_PRINCIPLED")      # paint scalloped back where it meets the cone: wood shows through at the facets
    tcn = ntp.nodes.new("ShaderNodeTexCoord"); sxp = ntp.nodes.new("ShaderNodeSeparateXYZ"); ntp.links.new(tcn.outputs["Object"], sxp.inputs[0])
    thp = ntp.nodes.new("ShaderNodeMath"); thp.operation = "ARCTAN2"; ntp.links.new(sxp.outputs["Z"], thp.inputs[0]); ntp.links.new(sxp.outputs["Y"], thp.inputs[1])
    scal = M(ntp, "ADD", x1 - 0.0045, M(ntp, "MULTIPLY", M(ntp, "SINE", M(ntp, "ADD", M(ntp, "MULTIPLY", thp.outputs[0], 3.0), rnd.uniform(0, 6.28))), 0.0035))
    wood = mr(ntp, M(ntp, "SUBTRACT", sxp.outputs["X"], scal), 0.0, 0.0012, 0.0, 1.0)
    l_ = pb_.inputs["Base Color"].links; oldc = l_[0].from_socket if l_ else tuple(pb_.inputs["Base Color"].default_value)[:3]
    ntp.links.new(mixc(ntp, wood, oldc, (0.62, 0.45, 0.28)), pb_.inputs["Base Color"]); bodyc.data = bodyc.data.copy(); bodyc.data.materials[0] = pm_
    chk = np.hypot(V[:, 1], V[:, 2]) - r_hex(np.arctan2(V[:, 2], V[:, 1])); assert float(chk.max()) <= 5e-5, float(chk.max())                      # nothing overhangs the hex body
    bpy.context.view_layer.update()
    def axis_of(o):
        P = np.array([tuple(o.matrix_world @ v.co) for v in o.data.vertices]); c_ = P.mean(0); d_ = np.linalg.svd(P - c_)[2][0]; return c_, d_ / np.linalg.norm(d_)
    for nm in ["BookPencil"] + [f"Pencil_{i}" for i in range(3)]:
        cb_, db_ = axis_of(objs[nm + "_body"])
        cl_, dl_ = axis_of(objs[f"{nm}_lead"]); dir_ = db_ if np.dot(db_, cl_ - cb_) > 0 else -db_
        off = np.linalg.norm(np.cross(cl_ - cb_, dir_)); ang = math.degrees(math.acos(min(1.0, abs(float(np.dot(dl_, db_))))))                        # the graphite cone is axisymmetric: it defines the tip axis
        T = np.array([tuple(objs[f"{nm}_tip"].matrix_world @ v.co) for v in objs[f"{nm}_tip"].data.vertices]); t_ = (T - cb_) @ dir_; ring = np.linalg.norm(np.cross(T[t_ < t_.min() + 0.0005].mean(0) - cb_, dir_))
        print(f"pencil axis {nm}: lead offset {off * 1000:.3f} mm, angle {ang:.3f} deg; (knife-cut cone base ring is {ring * 1000:.2f} mm off-centre by design: one side cut deeper)")
        assert off <= 0.0002 and ang <= 0.5, (nm, off, ang)
    bpy.context.view_layer.update(); obq = [Ri @ (ob.matrix_world @ Vector(c)) for c in ob.bound_box]; ob_lo = [min(p[i] for p in obq) for i in range(3)]; ob_hi = [max(p[i] for p in obq) for i in range(3)]
    for o in objs:
        if o.type != "MESH" or o.name.startswith(("OpenBook", "Desk_", "BookPencil")) or o.parent is ob or o.name.startswith(("Floor", "Ceiling", "Win", "Wall", "Panel", "Rail", "Room", "Rug", "Plaster", "Stone", "Bk", "Clock", "Chair")): continue
        q = [Ri @ (o.matrix_world @ Vector(c)) for c in o.bound_box]; lo = [min(p[i] for p in q) for i in range(3)]; hi = [max(p[i] for p in q) for i in range(3)]
        if hi[2] > ztop + 0.002 and lo[2] < ztop + 0.05: assert not all(lo[i] < ob_hi[i] and ob_lo[i] < hi[i] for i in range(3)), f"open book overlaps {o.name}: book {[round(v, 3) for v in ob_lo]} {[round(v, 3) for v in ob_hi]} vs {[round(v, 3) for v in lo]} {[round(v, 3) for v in hi]} (spot {bx:.2f},{by:.2f} k={kk})"
    bpy.context.view_layer.update(); print("open book at", round(bx, 2), round(by, 2), "yaw", round(byaw, 2))
    fs = sys.modules.get("furniture")                                          # furniture2's middle shelf board sags: books on it follow
    if fs is not None and "sag" in fs.S:
        for o in objs:
            if o.name.startswith("BkUnder_book1_") and o.parent == room: o.matrix_basis = Matrix.Translation((0, 0, -fs.S["sag"](o.matrix_basis.translation.y))) @ o.matrix_basis
    shelf_boards(room, random.Random(31))
    Ri2 = room.matrix_world.inverted()
    for o in objs:
        if o.name.startswith(("BkUnder_book", "DeskBook")) and o.parent == room:
            q = [Ri2 @ (o.matrix_world @ Vector(c)) for c in o.bound_box]; assert y0 - 0.002 <= min(p.y for p in q) and max(p.y for p in q) <= y1 + 0.002 or o.name.startswith("DeskBook"), (o.name, min(p.y for p in q), max(p.y for p in q), y0, y1)
    from collections import Counter
    cnt = Counter(o.get("title") for o in objs if o.name.startswith("BkUnder_book") and o.get("title"))
    assert cnt and max(cnt.values()) <= 2, cnt.most_common(3)
    print("books:", n_books, "bookcase + 3 desk; quality", "final" if FINE else "preview (proxy)")
