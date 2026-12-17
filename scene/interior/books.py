"""Procedural 19th/early-20th-century books replacing build.py's box books (same bounding boxes, so dimension checks hold).
apply(B, room) is called from build.py via --int books. Real geometry: rounded spine with raised bands (ribs), head caps and hinge grooves,
boards that overhang an inset page block with chamfered edges, gilt fillets and gilt extruded titles on a label panel.
Shading: leather grain / cloth weave bump, per-book colour+roughness variation (Object Info random), a per-vertex 'wear' attribute
(rubbed corners, head/tail, hinges), foxed page edges with page-line bump."""
import bpy, bmesh, math, random, re
from mathutils import Vector, Matrix

# linear base colours: antique palette
LEATHER = {"oxblood": (0.17, 0.018, 0.02), "bottle": (0.02, 0.085, 0.04), "calf": (0.34, 0.17, 0.065), "umber": (0.085, 0.04, 0.022), "morocco": (0.018, 0.016, 0.016)}
CLOTH = {"navy": (0.02, 0.032, 0.09), "brick": (0.20, 0.04, 0.025), "olive": (0.09, 0.10, 0.03), "slate": (0.05, 0.055, 0.06)}
VELLUM = (0.55, 0.46, 0.30)
TITLES = ["HISTORY OF ROME", "POEMS", "SERMONS", "THE WORKS OF SCOTT", "ODES & EPISTLES", "TRAVELS IN ITALY", "VIRGIL", "ANNALS", "ESSAYS", "FLORA", "LETTERS",
          "DANTE", "MEMOIRS", "LAW REPORTS", "GEOGRAPHY", "ATLAS", "OPERE", "STORIA", "LE POESIE", "DIZIONARIO", "HOMER", "BYRON", "PLINY", "ARCHAEOLOGIA"]
_M = {}


def _n(nt, typ, **kw):
    n = nt.nodes.new(typ)
    for k, v in kw.items():
        if k.startswith("i_"): n.inputs[k[2:]].default_value = v
        else: setattr(n, k, v)
    return n


def _mix(nt, a, b, fac, blend="MIX"):
    m = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type=blend)
    if isinstance(fac, (int, float)): m.inputs[0].default_value = fac
    else: nt.links.new(fac, m.inputs[0])
    for i, v in ((6, a), (7, b)):
        if isinstance(v, tuple): m.inputs[i].default_value = (*v, 1)
        else: nt.links.new(v, m.inputs[i])
    return m.outputs[2]


def _math(nt, op, a, b=None, clamp=False):
    m = _n(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    for k, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): m.inputs[k].default_value = v
        else: nt.links.new(v, m.inputs[k])
    return m.outputs[0]


def _ramp(nt, fac, stops):
    r = _n(nt, "ShaderNodeValToRGB")
    r.color_ramp.elements[0].position, r.color_ramp.elements[0].color = stops[0][0], (stops[0][1],) * 3 + (1,)
    r.color_ramp.elements[1].position, r.color_ramp.elements[1].color = stops[1][0], (stops[1][1],) * 3 + (1,)
    nt.links.new(fac, r.inputs[0])
    return r.outputs[0]


def cover_mat(kind, name):
    key = ("c", kind, name)
    if key in _M: return _M[key]
    col = {**LEATHER, **CLOTH, "vellum": VELLUM}[name]
    m = bpy.data.materials.new(f"HBook_{kind}_{name}"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = _n(nt, "ShaderNodeTexCoord"); oi = _n(nt, "ShaderNodeObjectInfo"); at = _n(nt, "ShaderNodeAttribute", attribute_name="wear")
    wear = at.outputs["Fac"]
    rnd = oi.outputs["Random"]
    # per-book value variation
    vary = _math(nt, "ADD", _math(nt, "MULTIPLY", rnd, 0.6), 0.7)
    sc = _n(nt, "ShaderNodeTexNoise", i_Scale=22.0, i_Detail=6.0); nt.links.new(tc.outputs["Object"], sc.inputs["Vector"])   # scuffs / mottling
    scuff = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", sc.outputs["Fac"], 0.42, True), 2.2, True)
    wr = _math(nt, "MAXIMUM", wear, _math(nt, "MULTIPLY", scuff, 0.55))
    colv = _n(nt, "ShaderNodeVectorMath", operation="SCALE"); colv.inputs[0].default_value = col; nt.links.new(vary, colv.inputs["Scale"])
    worn = (col[0] * 1.9 + 0.10, col[1] * 1.7 + 0.065, col[2] * 1.5 + 0.04) if kind != "vellum" else (0.42, 0.36, 0.25)
    final = _mix(nt, colv.outputs[0], worn, wr)
    nt.links.new(final, b.inputs["Base Color"])
    if kind == "leather":
        g = _n(nt, "ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", i_Scale=650.0, i_Randomness=1.0); nt.links.new(tc.outputs["Object"], g.inputs["Vector"])
        gn = _n(nt, "ShaderNodeTexNoise", i_Scale=2200.0, i_Detail=2.0); nt.links.new(tc.outputs["Object"], gn.inputs["Vector"])
        h = _math(nt, "ADD", _math(nt, "MULTIPLY", g.outputs["Distance"], 1.0), _math(nt, "MULTIPLY", gn.outputs["Fac"], 0.25))
        strength, dist, rbase = 0.8, 0.0006, 0.42
    elif kind == "cloth":
        w1 = _n(nt, "ShaderNodeTexWave", wave_type="BANDS", bands_direction="X", i_Scale=1000.0, i_Distortion=1.5, i_Detail=2.0); nt.links.new(tc.outputs["Object"], w1.inputs["Vector"])
        w2 = _n(nt, "ShaderNodeTexWave", wave_type="BANDS", bands_direction="Z", i_Scale=1000.0, i_Distortion=1.5, i_Detail=2.0); nt.links.new(tc.outputs["Object"], w2.inputs["Vector"])
        h = _math(nt, "ADD", w1.outputs["Fac"], w2.outputs["Fac"])
        strength, dist, rbase = 0.9, 0.0005, 0.72
        b.inputs["Sheen Weight"].default_value = 0.35
    else:   # vellum
        g = _n(nt, "ShaderNodeTexNoise", i_Scale=300.0, i_Detail=5.0); nt.links.new(tc.outputs["Object"], g.inputs["Vector"]); h = g.outputs["Fac"]
        strength, dist, rbase = 0.25, 0.0005, 0.38
    # worn areas flatten the grain, roughen the surface
    hh = _math(nt, "MULTIPLY", h, _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", wr, 0.6)))
    bp = _n(nt, "ShaderNodeBump", i_Strength=strength, i_Distance=dist); nt.links.new(hh, bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    rn = _n(nt, "ShaderNodeTexNoise", i_Scale=9.0, i_Detail=3.0); nt.links.new(tc.outputs["Object"], rn.inputs["Vector"])
    rough = _math(nt, "ADD", _math(nt, "ADD", rbase - 0.1, _math(nt, "MULTIPLY", rn.outputs["Fac"], 0.3)), _math(nt, "MULTIPLY", wr, 0.35), True)
    nt.links.new(rough, b.inputs["Roughness"])
    m.diffuse_color = (*col, 1)
    _M[key] = m
    return m


def gilt_mat():
    if "g" in _M: return _M["g"]
    m = bpy.data.materials.new("HBook_Gilt"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.80, 0.50, 0.12, 1); b.inputs["Metallic"].default_value = 1.0
    tc = _n(nt, "ShaderNodeTexCoord"); nz = _n(nt, "ShaderNodeTexNoise", i_Scale=1500.0, i_Detail=3.0); nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(_math(nt, "ADD", 0.22, _math(nt, "MULTIPLY", nz.outputs["Fac"], 0.25)), b.inputs["Roughness"])
    bp = _n(nt, "ShaderNodeBump", i_Strength=0.4, i_Distance=0.0003); nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    _M["g"] = m
    return m


def pages_mat():
    if "p" in _M: return _M["p"]
    m = bpy.data.materials.new("HBook_Pages"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = _n(nt, "ShaderNodeTexCoord"); oi = _n(nt, "ShaderNodeObjectInfo")
    fx = _n(nt, "ShaderNodeTexNoise", i_Scale=30.0, i_Detail=5.0); nt.links.new(tc.outputs["Object"], fx.inputs["Vector"])   # foxing
    fox = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", fx.outputs["Fac"], 0.45, True), _math(nt, "ADD", 1.0, _math(nt, "MULTIPLY", oi.outputs["Random"], 3.0)), True)
    page = _mix(nt, (0.50, 0.42, 0.26), (0.22, 0.11, 0.045), _math(nt, "MULTIPLY", fox, 1.6, True))
    nt.links.new(page, b.inputs["Base Color"])
    w = _n(nt, "ShaderNodeTexWave", wave_type="BANDS", bands_direction="Y", i_Scale=1300.0, i_Distortion=3.0, i_Detail=3.0); nt.links.new(tc.outputs["Object"], w.inputs["Vector"])
    bp = _n(nt, "ShaderNodeBump", i_Strength=0.9, i_Distance=0.0004); nt.links.new(w.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.85
    _M["p"] = m
    return m


def label_mat(name):
    key = ("l", name)
    if key in _M: return _M[key]
    col = LEATHER[name]
    m = bpy.data.materials.new(f"HBook_Label_{name}"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (col[0] * 0.55, col[1] * 0.55, col[2] * 0.55, 1); b.inputs["Roughness"].default_value = 0.4
    tc = _n(nt, "ShaderNodeTexCoord"); g = _n(nt, "ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", i_Scale=650.0); nt.links.new(tc.outputs["Object"], g.inputs["Vector"])
    bp = _n(nt, "ShaderNodeBump", i_Strength=0.7, i_Distance=0.0005); nt.links.new(g.outputs["Distance"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    _M[key] = m
    return m


# ------------------------------------------------------------------------------------------------ geometry
class Builder:
    def __init__(self, D, T, H, rnd):
        self.D, self.T, self.H, self.rnd = D, T, H, rnd
        self.bm = bmesh.new(); self.wl = self.bm.verts.layers.float.new("wear"); self.cache = {}

    def v(self, p, wear=0.0):
        key = (round(p[0], 6), round(p[1], 6), round(p[2], 6), round(wear, 3))
        if key not in self.cache:
            vv = self.bm.verts.new(p); vv[self.wl] = wear; self.cache[key] = vv
        return self.cache[key]

    def quad(self, pts, mat, wears=None):
        wears = wears or [0.0] * 4
        f = self.bm.faces.new([self.v(p, w) for p, w in zip(pts, wears)]); f.material_index = mat; f.smooth = True
        return f

    def grid(self, o, u, v_, nu, nv, mat, wearf=None):
        """quads over o + s*u + t*v_ (u, v_ full-length vectors); winding so the normal is u x v_."""
        pts = [[o + u * (i / nu) + v_ * (j / nv) for j in range(nv + 1)] for i in range(nu + 1)]
        for i in range(nu):
            for j in range(nv):
                q = [pts[i][j], pts[i + 1][j], pts[i + 1][j + 1], pts[i][j + 1]]
                self.quad(q, mat, [wearf(p) for p in q] if wearf else None)


def wear_board(D, H, rnd, ox, oz):
    def f(p):
        x, z = p[0], p[2]
        d = min(x, z, H - z, D - 0.006 - x)
        dx = min(x, D - 0.006 - x); dz = min(z, H - z)
        e = max(0.0, 1 - d / 0.011) ** 1.6
        c = max(0.0, 1 - math.hypot(dx, dz) / 0.028) ** 1.3
        n = 0.5 + 0.5 * math.sin(41.0 * x + ox) * math.sin(57.0 * z + oz)
        return min(1.0, (0.55 * e + 0.9 * c) * (0.35 + 0.65 * n))
    return f


def build_book(name, D, T, H, rnd, kind, pal, lab, nb):
    """Canonical frame: depth along +x (spine at x = D), thickness y in [0, T], height z in [0, H]. Returns (mesh, title_job)."""
    B = Builder(D, T, H, rnd)
    bt, ch = 0.003, 0.0009            # board thickness, edge chamfer
    xs = D - 0.006                    # boards end here; the spine arc covers [xs, D]
    ox, oz = rnd.uniform(0, 99), rnd.uniform(0, 99)
    wf = wear_board(D, H, rnd, ox, oz)
    V = Vector
    nx, nz = max(3, int(xs / 0.008)), max(3, int(H / 0.008))
    # --- boards: outer grid (inset by the chamfer), chamfer strip, rim
    for side in (0, 1):
        y0 = 0.0 if side == 0 else T            # outer surface plane
        s = 1.0 if side == 0 else -1.0           # into the book
        flip = side == 0
        yo, yi = y0, y0 + s * ch
        # outer face normal must point away from the page block: -y for side 0, +y for side 1
        if flip:
            B.grid(V((ch, yo, ch)), V((0, 0, H - 2 * ch)), V((xs - ch, 0, 0)), nz, nx, 0, wf)
        else:
            B.grid(V((ch, yo, ch)), V((xs - ch, 0, 0)), V((0, 0, H - 2 * ch)), nx, nz, 0, wf)
        # chamfer ring + rim (fore-edge x=0, head z=H, tail z=0)
        for (a, b_, c, d) in (
                (V((ch, yo, ch)), V((ch, yo, H - ch)), V((0, yi, H)), V((0, yi, 0))),            # fore-edge chamfer
                (V((ch, yo, H - ch)), V((xs, yo, H - ch)), V((xs, yi, H)), V((0, yi, H))),       # head chamfer
                (V((xs, yo, ch)), V((ch, yo, ch)), V((0, yi, 0)), V((xs, yi, 0)))):              # tail chamfer
            pts = [a, b_, c, d] if flip else [d, c, b_, a]
            B.quad(pts, 0, [wf(p) + 0.15 for p in pts])
        yb = y0 + s * bt
        for (a, b_, c, d) in ((V((0, yi, 0)), V((0, yi, H)), V((0, yb, H)), V((0, yb, 0))),
                              (V((0, yi, H)), V((xs, yi, H)), V((xs, yb, H)), V((0, yb, H))),
                              (V((xs, yi, 0)), V((0, yi, 0)), V((0, yb, 0)), V((xs, yb, 0)))):
            pts = [a, b_, c, d] if flip else [d, c, b_, a]
            B.quad(pts, 0, [wf(p) + 0.1 for p in pts])
    # --- page block, inset 3 mm: fore-edge, head, tail faces (page lines come from the material)
    pi, py0, py1 = 0.003, bt + 0.0003, T - bt - 0.0003
    B.grid(V((pi, py0, pi)), V((0, 0, H - 2 * pi)), V((0, py1 - py0, 0)), 1, 1, 1)                      # fore-edge, normal -x
    B.grid(V((pi, py0, H - pi)), V((0, py1 - py0, 0)), V((xs - pi, 0, 0)), 1, 1, 1)                     # head, normal +z
    B.grid(V((pi, py0, pi)), V((xs - pi, 0, 0)), V((0, py1 - py0, 0)), 1, 1, 1)                         # tail, normal -z
    # --- spine
    rib = 0.0016 if nb else 0.0006
    bulge = 0.0045
    apex = D - rib
    zb, ze = 0.003, H - 0.003
    bands = [ze - (i + 1) * (ze - zb) / (nb + 1) for i in range(nb)] if nb else []
    edges = [H] + bands + [0.0]
    def ofs(z, ph):
        o = 0.0
        for zc in bands: o += rib * max(0.0, math.cos(min(1.0, abs(z - zc) / 0.0033) * math.pi / 2)) ** 2
        for zc in ((H - 0.0035, 0.0035) if nb else ()): o += rib * 0.9 * max(0.0, math.cos(min(1.0, abs(z - zc) / 0.0035) * math.pi / 2)) ** 2
        o -= 0.0008 * math.exp(-((abs(ph) - math.pi / 2) / 0.22) ** 2)                      # hinge groove
        return o
    def spine_pt(z, ph, extra=0.0):
        cx = apex - bulge + bulge * math.cos(ph); cy = T / 2 + (T / 2) * math.sin(ph)
        nxy = V((math.cos(ph) / bulge, math.sin(ph) / (T / 2), 0)); nxy.normalize()
        o = ofs(z, ph) + extra
        return V((cx + nxy.x * o, cy + nxy.y * o, z))
    NP = 14
    phs = [-math.pi / 2 + math.pi * i / NP for i in range(NP + 1)]
    def spine_wear(z, ph):
        w = max(0.0, 1 - z / 0.014) ** 1.5 * 0.7 + max(0.0, 1 - (H - z) / 0.012) ** 1.5 * 0.9 + 0.5 * math.exp(-((abs(ph) - math.pi / 2) / 0.3) ** 2)
        return min(1.0, w * (0.4 + 0.6 * (0.5 + 0.5 * math.sin(33.0 * z + ox) * math.cos(9.0 * ph + oz))))
    def spine_patch(z0, z1, mat, extra=0.0, step=0.0013, worn=True):
        n = max(1, int(round((z1 - z0) / step)))
        zs = [z0 + (z1 - z0) * j / n for j in range(n + 1)]
        for j in range(n):
            for i in range(NP):
                q = [spine_pt(zs[j], phs[i], extra), spine_pt(zs[j], phs[i + 1], extra), spine_pt(zs[j + 1], phs[i + 1], extra), spine_pt(zs[j + 1], phs[i], extra)]
                B.quad(q, mat, [spine_wear(p.z, ph) if worn else 0.0 for p, ph in zip(q, (phs[i], phs[i + 1], phs[i + 1], phs[i]))])
    spine_patch(0.0, H, 0)
    # --- gilt fillets either side of every band (and head/tail), a label panel, gilt title
    gilt_zs = []
    for zc in bands: gilt_zs += [zc + 0.0052, zc - 0.0052]
    gilt_zs += [H - 0.0075, 0.0075] if nb else [H - 0.012, H - 0.016, 0.012, 0.016]
    for zc in gilt_zs:
        spine_patch(zc - 0.0004, zc + 0.0004, 2, extra=0.00035, step=0.0004, worn=False)
    job = None
    if nb:
        ci = 1 if nb >= 3 else 0
        z_hi, z_lo = edges[ci] - 0.0075, edges[ci + 1] + 0.0075
        if nb >= 3 and z_hi - z_lo > 0.012 and T > 0.016:
            spine_patch(z_lo, z_hi, 3, extra=0.0005, step=0.002, worn=False)
            for zc in (z_hi, z_lo): spine_patch(zc - 0.0003, zc + 0.0003, 2, extra=0.0009, step=0.0003, worn=False)
            job = ((z_hi + z_lo) / 2, z_hi - z_lo - 0.004, apex + 0.0009)
        else:
            job = (edges[ci] / 2 + edges[ci + 1] / 2, edges[ci] - edges[ci + 1] - 0.008, apex + 0.0002)
    else:
        job = (H * 0.62, H * 0.34, apex + 0.0004)
    me = bpy.data.meshes.new(name)
    bm = B.bm
    for e in bm.edges: e.smooth = True
    bm.normal_update()
    # centre on the bounding box
    bmesh.ops.translate(bm, vec=(-D / 2, -T / 2, -H / 2), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    me.materials.append(cover_mat(kind, pal)); me.materials.append(pages_mat()); me.materials.append(gilt_mat()); me.materials.append(label_mat(lab))
    assert "wear" in me.attributes
    return me, job


def lean_info(victims, B):
    """{name: lean angle (rad)} for the last book of a shelf that has room to tilt into a gap (bookcase under the window)."""
    out = {}
    y_end = getattr(B, "WIN_Y1", None)
    if y_end is None: return out
    shelves = {}
    for o, (c, d) in victims.items():
        m = re.match(r"(BkUnder_book\d+)_", o.name)
        if m: shelves.setdefault(m.group(1), []).append((c.y, o, c, d))
    for k, lst in shelves.items():
        lst.sort(key=lambda t: t[0])
        y, o, c, d = lst[-1]
        gap = (y_end - B.SHELF_T - 0.01) - (c.y + d.y / 2)
        if gap > 0.07:
            out[o.name] = math.atan(min(gap * 0.75, 0.13) / d.z)
    return out


def apply(B, room):
    rnd = random.Random(1887)
    bpy.context.view_layer.update()   # matrix_world of the freshly built boxes
    inv = room.matrix_world.inverted()
    victims = {}
    for o in list(bpy.data.objects):
        if o.type == "MESH" and not o.hide_render and (re.match(r"Bk\w+_book\d+_-?\d+$", o.name) or o.name.startswith(("SmallBook_", "DeskBook_"))):
            pts = [inv @ (o.matrix_world @ Vector(c)) for c in o.bound_box]
            lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
            victims[o] = ((lo + hi) / 2, hi - lo)
    assert victims, "no books found to replace"
    leans = lean_info(victims, B)
    texts = []
    for o, (c, d) in sorted(victims.items(), key=lambda kv: kv[0].name):
        name = o.name
        flat = name.startswith("DeskBook_")
        D, T, H = (d.x, d.z, d.y) if flat else (d.x, d.y, d.z)
        assert T >= 0.008 and D >= 0.1 and H >= 0.1, (name, d)
        r = rnd.random()
        if flat or r < 0.45: kind, pal, nb = "leather", rnd.choice(list(LEATHER)), rnd.choice((4, 5) if H > 0.21 else (3, 4))
        elif r < 0.72: kind, pal, nb = "cloth", rnd.choice(list(CLOTH)), 0
        elif r < 0.88: kind, pal, nb = "leather", rnd.choice(list(LEATHER)), 0
        else: kind, pal, nb = "vellum", "vellum", 0
        if T < 0.022 and nb > 3: nb = 3
        lab = rnd.choice(["oxblood", "bottle", "morocco", "umber"])
        me, job = build_book(name, D, T, H, rnd, kind, pal, lab, nb)
        parent, mw = o.parent, o.matrix_basis.copy()
        bpy.data.objects.remove(o, do_unlink=True)
        nb_ = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(nb_)
        nb_.parent = parent
        nb_.location = c
        if flat:
            nb_.rotation_euler = (math.radians(90), 0, 0)
        a = leans.get(name)
        if a:
            shelf_z = c.z - H / 2
            nb_.rotation_euler = (-a, 0, 0)
            nb_.location = (c.x, c.y + (H / 2) * math.sin(a), shelf_z + (T / 2) * math.sin(a) + (H / 2) * math.cos(a))
        if job:
            texts.append((nb_, job, D, T, H, rnd.choice(TITLES), kind == "cloth" or nb == 0))
    # titles: convert all text curves at once (one depsgraph update)
    cur = []
    for nb_, (zc, zlen, xs_), D, T, H, txt, direct in texts:
        cv = bpy.data.curves.new("t", "FONT"); cv.body = txt; cv.size = 1.0; cv.extrude = 0.02; cv.align_x = "CENTER"; cv.align_y = "CENTER"
        to = bpy.data.objects.new("tt", cv); bpy.context.scene.collection.objects.link(to); cur.append((to, nb_, zc, zlen, xs_, D, T, H))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    rot = Matrix(((0, 0, 1), (0, 1, 0), (-1, 0, 0))).to_4x4()          # text x -> down the spine, letter-up -> +y, normal -> +x
    for to, nb_, zc, zlen, xs_, D, T, H in cur:
        me = bpy.data.meshes.new_from_object(to.evaluated_get(dg))
        xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        s = min(zlen / w, (T - 0.008) / h, 0.0075 / h * 1.0)
        me.transform(Matrix.Diagonal((s, s, s, 1)))
        me.transform(Matrix.Translation((-(max(xs) + min(xs)) / 2 * s, -(max(ys) + min(ys)) / 2 * s, 0)))
        me.transform(rot)
        # extrusion thickness: scale the x (normal) direction down to 0.5 mm
        zspan = (max(zs) - min(zs)) * s
        me.transform(Matrix.Diagonal((0.0005 / max(zspan, 1e-9), 1, 1, 1)))
        me.transform(Matrix.Translation((xs_ - D / 2, 0, zc - H / 2)))
        me.materials.append(gilt_mat())
        t = bpy.data.objects.new(nb_.name + "_title", me); bpy.context.scene.collection.objects.link(t); t.parent = nb_
        bpy.data.objects.remove(to, do_unlink=True)
    print(f"books: replaced {len(victims)} (leaning {len(leans)}, titles {len(cur)})", flush=True)
    bpy.context.view_layer.update()
    for o in bpy.data.objects:   # every title / book must stay inside the original box (leaning books excepted)
        if o.type == "MESH" and (o.name.endswith("_title")):
            pts = [inv @ (o.matrix_world @ Vector(c)) for c in o.bound_box]
            top = max(p.z for p in pts); bot = min(p.z for p in pts)
            par = o.parent; pp = [inv @ (par.matrix_world @ Vector(c)) for c in par.bound_box]
            assert bot >= min(p.z for p in pp) - 0.002 and top <= max(p.z for p in pp) + 0.002, (o.name, bot, top, [round(p.z, 3) for p in pp[:2]], par.rotation_euler[:])
    for o in bpy.data.objects:
        if o.name.startswith("BkUnder_book") and o.type == "MESH" and not o.name.endswith("_title"):
            pts = [inv @ (o.matrix_world @ Vector(c)) for c in o.bound_box]
            assert max(p.z for p in pts) <= 0.69 + 0.001, (o.name, [round(c, 3) for c in o.location], [round(math.degrees(r)) for r in o.rotation_euler], max(p.z for p in pts), len(o.data.vertices))
