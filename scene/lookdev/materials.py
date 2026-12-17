"""Photographic material pass: apply(scene) rewires existing materials by name (see MATERIALS.md for assets + licences).
Run after the scene is built and BEFORE build.finish_materials / lookdev/grime.py (both read Principled sockets, so keep Sheen Weight unlinked).
Textures: 2k per material; 4k for walnut wainscot + oak floor when the render width is >= 2000. Asserts, no error handling."""
import bpy, os, sys, math, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import fetch
from grime import _T

PH = {"walnut": "black_walnut_veneer_02", "floor": "oak_veneer_01"}   # Poly Haven, CC0
ACG = {"cork": "Cork001", "paper": "Paper001"}                      # ambientCG, CC0
WALNUT = {"Panel": (0.24, 0.115, 0.048), "Rail": (0.27, 0.13, 0.055), "RailVX": (0.27, 0.13, 0.055), "RailVY": (0.27, 0.13, 0.055)}   # mean linear albedo targets
VENEER_MEAN = (0.34, 0.20, 0.12)                                                                  # linear mean of black_walnut_veneer_02 diffuse
BRASS = ("Brass", "Clock_Brass")
GLASS = ("Win_Glass", "Win2_Glass", "Clock_WaistGlass")
FP_HANDLES = ("Joint", "BaseTop", "Weight", "Knob", "Handle")   # brass parts that get touched
TEX = os.path.join(fetch.CACHE, "textures")


# ----------------------------------------------------------------------------- assets
def ph(asset, res):
    d = os.path.join(TEX, asset); out = {}
    for m in ("Diffuse", "Rough", "nor_gl"):
        fn = os.path.join(d, f"{asset}_{m}_{res}.jpg")
        if not os.path.exists(fn):
            fetch._get(fetch._files(asset)[m][res]["jpg"]["url"], fn)
        out[m] = fn
    return out


def acg(asset, res="2K"):
    d = os.path.join(TEX, asset); z = os.path.join(d, f"{asset}_{res}-JPG.zip"); out = {}
    for k, suf in (("Diffuse", "Color"), ("Rough", "Roughness"), ("nor_gl", "NormalGL")):
        fn = os.path.join(d, f"{asset}_{res}-JPG_{suf}.jpg")
        if not os.path.exists(fn):
            if not os.path.exists(z):
                fetch._get(f"https://ambientcg.com/get?file={asset}_{res}-JPG.zip", z)
            with zipfile.ZipFile(z) as zf:
                assert os.path.basename(fn) in zf.namelist()
                open(fn, "wb").write(zf.read(os.path.basename(fn)))
        out[k] = fn
    return out


# ----------------------------------------------------------------------------- node helpers
class N(_T):
    def img(s, path, vec, noncolor=False):
        n = s.node("ShaderNodeTexImage", projection="BOX", projection_blend=0.25)
        n.image = bpy.data.images.load(path, check_existing=True)
        if noncolor: n.image.colorspace_settings.name = "Non-Color"
        s.put(n.inputs["Vector"], vec)
        return n.outputs["Color"]
    def noise(s, vec, scale, detail=4, rough=0.5):
        n = s.node("ShaderNodeTexNoise", noise_dimensions="3D")
        s.nt.links.new(vec, n.inputs["Vector"])
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = scale, detail, rough
        return n.outputs["Fac"]
    def vec(s, op, a, b=None):
        n = s.node("ShaderNodeVectorMath", operation=op)
        s.nt.links.new(a, n.inputs[0])
        if b is not None: s.put(n.inputs[1], (b, b, b) if isinstance(b, (int, float)) else b)
        return n.outputs[0] if op not in ("DISTANCE", "LENGTH") else n.outputs["Value"]
    def comb(s, x, y, z):
        n = s.node("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)): s.put(n.inputs[i], v)
        return n.outputs[0]
    def sep(s, v):
        n = s.node("ShaderNodeSeparateXYZ"); s.nt.links.new(v, n.inputs[0])
        return n.outputs
    def coord(s, name="Object"): return s.node("ShaderNodeTexCoord").outputs[name]
    def mul(s, a, b, fac=1.0):
        n = s.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        s.put(n.inputs[0], fac); s.put(n.inputs[6], a); s.put(n.inputs[7], b)
        return n.outputs[2]
    def smooth(s, x, a, b): return s.rng(x, a, b)
    def bump(s, height, strength, dist, normal=None):
        n = s.node("ShaderNodeBump")
        n.inputs["Strength"].default_value, n.inputs["Distance"].default_value = strength, dist
        s.nt.links.new(height, n.inputs["Height"])
        if normal is not None: s.nt.links.new(normal, n.inputs["Normal"])
        return n.outputs[0]
    def nmap(s, col, strength=1.0):
        n = s.node("ShaderNodeNormalMap"); n.inputs["Strength"].default_value = strength
        s.nt.links.new(col, n.inputs["Color"])
        return n.outputs[0]
    def white(s, v, dim="3D"):
        n = s.node("ShaderNodeTexWhiteNoise", noise_dimensions=dim)
        s.put(n.inputs["W" if dim == "1D" else "Vector"], v)
        return n.outputs["Value"] if dim == "1D" else n.outputs["Color"]
    def ao(s, dist, local=False, samples=4):
        n = s.node("ShaderNodeAmbientOcclusion", only_local=local, samples=samples)
        n.inputs["Distance"].default_value = dist
        return n.outputs["AO"]


def reset(m, **bsdf):
    """Empty the node tree down to Output + a fresh Principled named 'Principled BSDF'. Returns (N, bsdf)."""
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.bl_idname != "ShaderNodeOutputMaterial": nt.nodes.remove(n)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled"); b.name = "Principled BSDF"
    nt.links.new(b.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    for k, v in bsdf.items(): b.inputs[k.replace("_", " ")].default_value = v
    return N(nt), b


def bsdf_of(m):
    b = [n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]
    assert len(b) >= 1, m.name
    return b


def src(t, sock):
    return sock.links[0].from_socket if sock.links else (tuple(sock.default_value) if sock.type == "RGBA" else sock.default_value)


def normal_src(sock):
    return sock.links[0].from_socket if sock.links else None


# ----------------------------------------------------------------------------- walnut wainscot + clock
def walnut(m, res):
    old = next(n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeMapping")
    rot = tuple(old.inputs["Rotation"].default_value)
    target = WALNUT[m.name.split(".")[0]]
    tx = ph(PH["walnut"], res)
    t, b = reset(m, Coat_Weight=0.18, Coat_Roughness=0.3, Sheen_Weight=0.06, Sheen_Roughness=0.4, Specular_IOR_Level=0.45)
    b.inputs["Sheen Tint"].default_value = (0.85, 0.6, 0.4, 1)
    r = t.node("ShaderNodeObjectInfo").outputs["Random"]
    fr = lambda k: t.math("FRACT", t.math("MULTIPLY", r, k))
    flip = t.math("SUBTRACT", t.math("MULTIPLY", t.math("GREATER_THAN", fr(9.7), 0.5), 2.0), 1.0)   # mirror the figure on half the boards
    mp = t.node("ShaderNodeMapping")
    t.put(mp.inputs["Scale"], t.comb(t.math("MULTIPLY", flip, 1.3), 1.3, 1.3))
    t.put(mp.inputs["Location"], t.comb(fr(13.7), fr(7.3), fr(3.1)))                                  # per-board figure offset
    t.put(mp.inputs["Rotation"], t.comb(rot[0], rot[1], t.math("ADD", rot[2], t.math("MULTIPLY", t.math("SUBTRACT", fr(5.1), 0.5), 0.14))))   # +-4 deg
    t.put(mp.inputs["Vector"], t.coord())
    d = t.img(tx["Diffuse"], mp.outputs[0])
    mean = VENEER_MEAN
    d = t.vec("ADD", t.vec("MULTIPLY", t.vec("SUBTRACT", d, mean), 2.0), mean)                       # the veneer is very even: stretch the figure about its mean
    tone = t.math("ADD", 0.9, t.math("MULTIPLY", fr(23.1), 0.2))                                    # per-board brightness
    hue = t.math("SUBTRACT", fr(3.7), 0.5)
    tint = t.comb(t.math("MULTIPLY", tone, target[0] / mean[0]), t.math("MULTIPLY", t.math("MULTIPLY", tone, t.math("ADD", 1.0, t.math("MULTIPLY", hue, 0.12))), target[1] / mean[1]),
                  t.math("MULTIPLY", t.math("MULTIPLY", tone, t.math("ADD", 1.0, t.math("MULTIPLY", hue, 0.3))), target[2] / mean[2]))
    t.put(b.inputs["Base Color"], t.mul(d, tint))
    rr = t.img(tx["Rough"], mp.outputs[0], True)
    t.put(b.inputs["Roughness"], t.rng(t.sep(rr)[0], 0.2, 0.8, 0.32, 0.6))
    t.put(b.inputs["Normal"], t.nmap(t.img(tx["nor_gl"], mp.outputs[0], True), 0.8))


def clock(m):
    """Grandfather-clock atlas material: keep its maps; add figure contrast on the brown wood regions only (not metal, not the dial), satin clearcoat, slight sheen."""
    tx = ph(PH["walnut"], "2k")
    (b,) = bsdf_of(m)
    t = N(m.node_tree)
    base = src(t, b.inputs["Base Color"])
    metal = src(t, b.inputs["Metallic"])
    cs = t.sep(base)
    brown = t.rng(t.math("SUBTRACT", cs[0], cs[2]), 0.04, 0.12)                      # R - B: warm browns only
    dark = t.rng(cs[0], 0.35, 0.18, 0.0, 1.0)                                                         # not the pale dial / enamel
    mask = t.math("MULTIPLY", t.math("MULTIPLY", brown, dark), t.math("SUBTRACT", 1.0, metal))
    mp = t.node("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.6, 1.6, 1.6)
    t.put(mp.inputs["Vector"], t.coord())
    g = t.img(tx["Diffuse"], mp.outputs[0])
    lum = t.rng(t.sep(g)[0], 0.22, 0.46, 0.2, 0.8)                                                    # figure as a contrast overlay
    ov = t.node("ShaderNodeMix", data_type="RGBA", blend_type="OVERLAY")
    t.put(ov.inputs[0], t.math("MULTIPLY", mask, 0.6)); t.put(ov.inputs[6], base); t.put(ov.inputs[7], t.comb(lum, lum, lum))
    t.put(b.inputs["Base Color"], ov.outputs[2])
    b.inputs["Coat Weight"].default_value = 0.0
    t.put(b.inputs["Coat Weight"], t.math("MULTIPLY", mask, 0.35)); b.inputs["Coat Roughness"].default_value = 0.22
    b.inputs["Sheen Weight"].default_value = 0.1; b.inputs["Sheen Roughness"].default_value = 0.4


# ----------------------------------------------------------------------------- plaster
def plaster(m):
    (b,) = bsdf_of(m)
    t = N(m.node_tree)
    tcn = t.node("ShaderNodeTexCoord"); tcn.object = bpy.data.objects["Room"]
    P = tcn.outputs["Object"]                                                                           # room-local space: continuous across all wall pieces and corners
    lo, mid = t.noise(P, 1.4, 3), t.noise(P, 5.0, 5)
    trowel = t.noise(t.vec("MULTIPLY", P, (2.5, 2.5, 0.5)), 9.0, 4)                                     # smeared patches
    f = t.math("ADD", 0.9, t.math("MULTIPLY", lo, 0.22))                                                 # low-frequency tone
    warm = t.math("MULTIPLY", t.math("SUBTRACT", t.noise(P, 0.8, 2), 0.5), 0.07)
    tone = t.comb(t.math("ADD", f, warm), f, t.math("SUBTRACT", f, warm))
    col = t.mul(src(t, b.inputs["Base Color"]), tone)
    z = t.sep(P)[2]
    rag = t.math("MULTIPLY", t.math("SUBTRACT", t.noise(P, 18.0, 4), 0.5), 0.25)                          # ragged top edge of the damp band
    band = t.rng(t.math("ADD", z, rag), 0.0, 0.6, 1.0, 0.0)
    col = t.mul(col, (0.8, 0.77, 0.72, 1), t.math("MULTIPLY", band, 0.85))                              # darker toward the floor
    col = t.mul(col, (0.72, 0.69, 0.64, 1), t.math("SUBTRACT", 1.0, t.ao(0.45)))   # soft corner AO
    # large-scale variation: tonal drift, repaired patches (different tone + smoother), damp stains running down from the ceiling
    drift = t.noise(P, 0.35, 3)                                                                          # metre-scale cloud
    col = t.mul(col, t.comb(t.math("ADD", 0.84, t.math("MULTIPLY", drift, 0.34)), t.math("ADD", 0.86, t.math("MULTIPLY", drift, 0.28)), t.math("ADD", 0.9, t.math("MULTIPLY", drift, 0.2))))
    pm = t.rng(t.noise(P, 0.9, 4, 0.6), 0.52, 0.58, 0.0, 1.0)                                            # hard-edged patch mask (~1 m blobs)
    col = t.mul(col, (1.12, 1.06, 0.92, 1), pm)                                                          # fresh lime patch: lighter, warmer
    zz = t.sep(P)[2]
    streak = t.noise(t.vec("MULTIPLY", P, (3.0, 3.0, 0.25)), 2.0, 3)                                     # vertical streaks
    stain = t.math("MULTIPLY", t.rng(streak, 0.55, 0.75, 0.0, 1.0), t.rng(zz, 1.8, 3.1, 0.0, 1.0))
    col = t.mul(col, (0.7, 0.62, 0.5, 1), t.math("MULTIPLY", stain, 0.6))
    t.put(b.inputs["Base Color"], col)
    h = t.math("ADD", t.math("MULTIPLY", lo, 0.5), t.math("ADD", t.math("MULTIPLY", mid, 0.3), t.math("MULTIPLY", trowel, 0.5)))
    h = t.math("SUBTRACT", h, t.math("MULTIPLY", pm, 0.35))                                           # patches sit slightly proud and flatter
    t.put(b.inputs["Normal"], t.bump(h, 0.35, 0.006, normal_src(b.inputs["Normal"])))
    t.put(b.inputs["Roughness"], t.math("ADD", src(t, b.inputs["Roughness"]), t.math("MULTIPLY", t.math("SUBTRACT", trowel, 0.5), 0.2), clamp=True))


# ----------------------------------------------------------------------------- brass
def brass(m):
    (b,) = bsdf_of(m)
    t = N(m.node_tree)
    P = t.coord()
    attr = t.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name='["fp"]').outputs["Fac"]   # 1 on touched parts, 0.3 elsewhere
    blotch = t.rng(t.noise(P, 28.0, 6), 0.42, 0.72)
    crev = t.math("SUBTRACT", 1.0, t.ao(0.02, local=True))
    tarnish = t.math("MULTIPLY", t.math("ADD", t.math("MULTIPLY", blotch, 0.6), t.math("MULTIPLY", crev, 0.9)), 0.7, clamp=True)
    # fingerprints: sparse voronoi blobs, concentric (distorted) wave ridges around each blob centre
    vo = t.node("ShaderNodeTexVoronoi", voronoi_dimensions="3D"); vo.inputs["Scale"].default_value = 90.0
    t.nt.links.new(P, vo.inputs["Vector"])
    blob = t.rng(vo.outputs["Distance"], 0.5, 0.15)
    sel = t.rng(t.sep(vo.outputs["Color"])[0], 0.7, 0.72)
    wv = t.node("ShaderNodeTexWave", wave_type="RINGS"); wv.inputs["Scale"].default_value = 14.0; wv.inputs["Distortion"].default_value = 2.0
    t.nt.links.new(t.vec("SUBTRACT", t.vec("MULTIPLY", P, 90.0), vo.outputs["Position"]), wv.inputs["Vector"])
    ridge = t.rng(wv.outputs["Fac"], 0.3, 0.8)
    fp = t.math("MULTIPLY", t.math("MULTIPLY", blob, sel), attr)
    col = t.mix(t.math("MULTIPLY", tarnish, 0.8), src(t, b.inputs["Base Color"]), (0.17, 0.095, 0.04, 1))
    col = t.mix(t.math("MULTIPLY", t.math("MULTIPLY", crev, blotch), 0.5), col, (0.07, 0.12, 0.08, 1))   # verdigris only in crevices
    col = t.mul(col, (0.78, 0.68, 0.6, 1), t.math("MULTIPLY", fp, 0.7))
    t.put(b.inputs["Base Color"], col)
    rv = t.math("SUBTRACT", t.noise(P, 6.0, 4), 0.5)
    r = t.math("ADD", src(t, b.inputs["Roughness"]), t.math("ADD", t.math("MULTIPLY", rv, 0.3), t.math("ADD", t.math("MULTIPLY", tarnish, 0.25), t.math("MULTIPLY", t.math("MULTIPLY", fp, t.math("ADD", 0.3, ridge)), 0.3))), clamp=True)
    t.put(b.inputs["Roughness"], r)
    t.put(b.inputs["Metallic"], t.math("SUBTRACT", 1.0, t.math("MULTIPLY", tarnish, 0.3)))


# ----------------------------------------------------------------------------- glass
def glass(m):
    g = [b for b in bsdf_of(m) if b.inputs["Transmission Weight"].default_value > 0.5]
    assert g, m.name
    t = N(m.node_tree)
    G = t.coord("Generated")
    wipe = t.rng(t.noise(t.vec("MULTIPLY", G, (2.0, 2.0, 7.0)), 6.0, 5), 0.45, 0.75)
    blob = t.rng(t.noise(G, 11.0, 3), 0.55, 0.8)
    rough = t.math("MULTIPLY", t.math("ADD", t.math("MULTIPLY", wipe, 0.6), t.math("MULTIPLY", blob, 0.4)), 0.045)   # <= 0.045: barely there
    for b in g: t.put(b.inputs["Roughness"], t.math("ADD", src(t, b.inputs["Roughness"]), rough, clamp=True))


# ----------------------------------------------------------------------------- cork + notes
def cork(m):
    tx = acg(ACG["cork"])
    t, b = reset(m, Specular_IOR_Level=0.2)
    P = t.coord()
    mp = t.node("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.1, 1.1, 1.1); t.put(mp.inputs["Vector"], P)
    col = t.mul(t.img(tx["Diffuse"], mp.outputs[0]), (0.9, 1.45, 1.35, 1))   # Cork001 is orange: pull it to tan
    # pin holes: sparse dents on the board face (x, z plane), ~2 mm radius
    s = t.sep(P)
    vo = t.node("ShaderNodeTexVoronoi", voronoi_dimensions="2D"); vo.inputs["Scale"].default_value = 9.0
    t.nt.links.new(t.comb(s[0], s[2], 0.0), vo.inputs["Vector"])
    has = t.math("GREATER_THAN", t.sep(vo.outputs["Color"])[0], 0.55)
    hole = t.math("MULTIPLY", has, t.rng(vo.outputs["Distance"], 0.032, 0.012))                           # 1 inside the hole (distance in 1/9 m)
    t.put(b.inputs["Base Color"], t.mix(t.math("MULTIPLY", hole, 0.5), col, (0.08, 0.04, 0.02, 1)))
    t.put(b.inputs["Roughness"], t.img(tx["Rough"], mp.outputs[0], True))
    nm = t.nmap(t.img(tx["nor_gl"], mp.outputs[0], True), 1.0)
    t.put(b.inputs["Normal"], t.bump(hole, 1.0, 0.003, nm))


def paper(m, tx):
    """Fibre normal + roughness from the paper scan over the existing colour (NoteInk keeps its text texture)."""
    (b,) = bsdf_of(m)
    t = N(m.node_tree)
    mp = t.node("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (3.5, 3.5, 3.5); t.put(mp.inputs["Vector"], t.coord())
    nm = t.nmap(t.img(tx["nor_gl"], mp.outputs[0], True), 0.9)
    old = normal_src(b.inputs["Normal"])                                                                # NoteInk: noise bump -> chain after the fibre normal
    bp = old.node if old is not None else None
    if bp is not None and bp.bl_idname == "ShaderNodeBump": t.nt.links.new(nm, bp.inputs["Normal"])
    else: t.put(b.inputs["Normal"], nm)
    t.put(b.inputs["Roughness"], t.rng(t.sep(t.img(tx["Rough"], mp.outputs[0], True))[0], 0.0, 1.0, 0.78, 0.95))
    if not b.inputs["Base Color"].links:                                                                 # plain desk paper: add the sheet's fibre tone
        t.put(b.inputs["Base Color"], t.mul(tuple(b.inputs["Base Color"].default_value), t.img(tx["Diffuse"], mp.outputs[0]), 0.35))


def curl(scene):
    """Slight bowl-curl on the loose desk sheets (flat 1 mm boxes): simple subdivision + a few degrees of bend. Notes are already curled meshes."""
    import random
    rnd = random.Random(3)
    for o in scene.objects:
        if o.type == "MESH" and o.name.startswith("Paper_") and not o.modifiers:
            s = o.modifiers.new("curl_sub", "SUBSURF"); s.subdivision_type = "SIMPLE"; s.levels = s.render_levels = 5
            d = o.modifiers.new("curl", "SIMPLE_DEFORM"); d.deform_method = "BEND"; d.deform_axis = "Y"; d.angle = math.radians(4.0 + rnd.uniform(-0.3, 0.3))   # same bowl on every sheet so the stack nests
    rest_papers(scene)


def rest_papers(scene):
    """Drop each curled sheet (in name order) onto whatever is under it: desk top, then the sheets already placed. 0.3 mm gap, asserted."""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    dg = bpy.context.evaluated_depsgraph_get()
    def tri(o):
        e = o.evaluated_get(dg); m = e.to_mesh(); mw = o.matrix_world
        vs = [mw @ v.co for v in m.vertices]; fs = [tuple(p.vertices) for p in m.polygons]; e.to_mesh_clear(); return vs, fs
    support = [o for o in scene.objects if o.type == "MESH" and o.name.startswith("Desk_Top")]
    assert support, "no Desk_Top* to rest papers on"
    papers = sorted((o for o in scene.objects if o.type == "MESH" and o.name.startswith("Paper_")), key=lambda o: o.name)
    for o in papers:
        assert o.parent is None or abs(o.parent.matrix_world.to_3x3().determinant() - 1) < 1e-4, f"{o.name}: scaled parent"
        V, F = [], []
        for s in support:
            vs, fs = tri(s); k = len(V); V += vs; F += [tuple(i + k for i in f) for f in fs]
        bvh = BVHTree.FromPolygons(V, F)
        dg.update(); vs, _ = tri(o)
        lift = -1.0
        for v in vs:
            hit = bvh.ray_cast(v + Vector((0, 0, 0.08)), Vector((0, 0, -1)), 0.3)
            assert hit[0] is not None, f"{o.name}: nothing under {tuple(round(c, 3) for c in v)}"
            lift = max(lift, hit[0].z + 0.0003 - v.z)
        o.location.z += lift
        bpy.context.view_layer.update()   # matrix_world is stale until this; the next sheet reads it
        support.append(o)
    dg.update()


# ----------------------------------------------------------------------------- rug
def rug(m):
    (b,) = bsdf_of(m)
    t = N(m.node_tree)
    base = src(t, b.inputs["Base Color"])
    t.put(b.inputs["Sheen Tint"], t.mix(0.2, base, (0.9, 0.82, 0.7, 1)))                                # pale, wool-tinted rim light
    b.inputs["Sheen Weight"].default_value, b.inputs["Sheen Roughness"].default_value = 0.5, 0.35       # constant: grime.py adds to it
    P = t.coord()
    fz = t.noise(t.vec("MULTIPLY", P, (900.0, 300.0, 900.0)), 1.0, 2)                                    # pile directional fuzz
    old = normal_src(b.inputs["Normal"])
    t.put(b.inputs["Normal"], t.bump(fz, 0.35, 0.002, old))
    lw = t.node("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
    fuzz = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, lw.outputs["Facing"]), 0.12)
    t.put(b.inputs["Base Color"], t.mix(fuzz, base, (0.35, 0.22, 0.18, 1)))   # fuzz tips catch light at grazing angles


# ----------------------------------------------------------------------------- floor
def floor(m, res):
    tx = ph(PH["floor"], res)
    t, b = reset(m, Coat_Weight=0.2, Coat_Roughness=0.3, Specular_IOR_Level=0.4)
    W, L = 0.19, 1.7                                                                                    # plank width, board length (staggered butt joints)
    s = t.sep(t.coord())
    i = t.math("FLOOR", t.math("DIVIDE", t.math("ADD", s[0], 1.7), W))
    ri = t.white(i, "1D")
    yy = t.math("ADD", s[1], t.math("MULTIPLY", ri, 3.0))
    j = t.math("FLOOR", t.math("DIVIDE", yy, L))
    rs = t.sep(t.white(t.comb(i, j, 0.0)))                                                              # one random triple per plank
    mp = t.node("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.8, 0.8, 0.8)
    t.put(mp.inputs["Location"], t.comb(rs[0], rs[1], 0.0))
    t.put(mp.inputs["Vector"], t.comb(s[1], s[0], 0.0))                                                  # image u runs along the plank
    d = t.img(tx["Diffuse"], mp.outputs[0])
    tone = t.math("ADD", 0.75, t.math("MULTIPLY", rs[2], 0.5))
    hue = t.math("SUBTRACT", rs[0], 0.5)
    tint = t.comb(t.math("MULTIPLY", tone, 0.78), t.math("MULTIPLY", t.math("MULTIPLY", tone, 0.6), t.math("ADD", 1.0, t.math("MULTIPLY", hue, 0.18))), t.math("MULTIPLY", t.math("MULTIPLY", tone, 0.42), t.math("ADD", 1.0, t.math("MULTIPLY", hue, 0.4))))
    fx = t.math("FRACT", t.math("DIVIDE", t.math("ADD", s[0], 1.7), W))
    fy = t.math("FRACT", t.math("DIVIDE", yy, L))
    dx = t.math("MULTIPLY", t.math("MINIMUM", fx, t.math("SUBTRACT", 1.0, fx)), W)
    dy = t.math("MULTIPLY", t.math("MINIMUM", fy, t.math("SUBTRACT", 1.0, fy)), L)
    gap = t.math("MAXIMUM", t.rng(dx, 0.0015, 0.0003), t.rng(dy, 0.0015, 0.0003))                          # 1 in the seam
    col = t.mul(t.mul(d, tint), (0.15, 0.12, 0.1, 1), t.math("MULTIPLY", gap, 0.9))
    t.put(b.inputs["Base Color"], col)
    rr = t.rng(t.sep(t.img(tx["Rough"], mp.outputs[0], True))[0], 0.2, 0.8, 0.4, 0.62)
    t.put(b.inputs["Roughness"], t.math("ADD", t.math("ADD", rr, t.math("MULTIPLY", t.math("SUBTRACT", rs[1], 0.5), 0.14)), t.math("MULTIPLY", gap, 0.4), clamp=True))
    nm = t.nmap(t.img(tx["nor_gl"], mp.outputs[0], True), 1.0)
    t.put(b.inputs["Normal"], t.bump(t.math("SUBTRACT", 1.0, gap), 0.8, 0.003, nm))


# ----------------------------------------------------------------------------- entry
def apply(scene):
    assert scene.render.engine == "CYCLES", "AO nodes need Cycles"
    res = "4k" if scene.render.resolution_x >= 2000 else "2k"
    M = bpy.data.materials
    base = lambda n: n.split(".")[0]
    used = {s.material.name for o in scene.objects if o.type == "MESH" for s in o.material_slots if s.material}
    for name in sorted(used):
        m, k = M[name], base(name)
        if k in WALNUT: walnut(m, res)
        elif k == "vintage_grandfather_clock_01": clock(m)
        elif k in ("Plaster", "PlasterUp"): plaster(m)
        elif k in BRASS: brass(m)
        elif k in GLASS: glass(m)
        elif k == "Cork": cork(m)
        elif k == "Rug": rug(m)
        elif k == "Floor": floor(m, res)
        elif k == "Paper" or k.startswith("NoteInk"): paper(m, acg(ACG["paper"]))
        else: continue
        print("materials:", name)
    for o in scene.objects:
        if o.type == "MESH" and any(s.material and base(s.material.name) in BRASS for s in o.material_slots):
            o["fp"] = 1.0 if any(h in o.name for h in FP_HANDLES) else 0.3
    curl(scene)
