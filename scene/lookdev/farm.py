"""Farmhouse pass for LAYOUT=headon2 (docs/interior-style.md): travi e assi ceiling, hand-made cotto floor, wainscot variants
(WAINSCOT=a: limewash to the floor + painted dado band; b: panelling painted faded grey-green, chipped), old cylinder glass.
Called from build.py with B = the running build module. Geometry is high-poly and position-seeded; asserts, no error handling."""
import math, os, random, sys
import bpy, bmesh
from mathutils import Matrix, Vector, noise as N

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "texlab"))
import nodes as TL  # noqa: E402

PLANK_T = 0.03                       # plank (asse) thickness; planks rest on the beams
BEAM_W, BEAM_D = 0.18, 0.22          # main chestnut beams (trave), DIMENSIONS.md
BEAM_Y = (-1.38, -0.46, 0.46, 1.38)  # 4 beams spanning the 3.4 m depth, ~0.92 m centres
TILE_L, TILE_W, JOINT = 0.30, 0.15, 0.006
TILE_DEPTH = 0.02
WEAR_PATH = ((1.75, 0.55), (0.9, 0.75), (0.0, 0.95), (-0.55, 0.9), (-0.95, 1.05))   # door (east wall, behind camera) -> chair -> desk


class T:
    """Tiny node-tree helper on a material."""
    def __init__(s, m):
        s.m, s.nt = m, m.node_tree
        s.b = s.nt.nodes["Principled BSDF"]

    def n(s, typ, ins=(), **props):
        nd = s.nt.nodes.new(typ)
        for k, v in props.items(): setattr(nd, k, v)
        for k, v in dict(ins).items():
            if hasattr(v, "node"): s.nt.links.new(v, nd.inputs[k])
            else: nd.inputs[k].default_value = v
        return nd

    def m_(s, op, a, b=None, clamp=False):
        return s.n("ShaderNodeMath", {i: v for i, v in enumerate((a, b)) if v is not None}, operation=op, use_clamp=clamp).outputs[0]

    def rng(s, v, a, b, c=0.0, d=1.0):
        return s.n("ShaderNodeMapRange", {"Value": v, 1: a, 2: b, 3: c, 4: d}, clamp=True).outputs[0]

    def mix(s, fac, a, b, blend="MIX"):
        return s.n("ShaderNodeMix", {0: fac, 6: a, 7: b}, data_type="RGBA", blend_type=blend).outputs[2]

    def attr(s, name):
        return s.n("ShaderNodeAttribute", attribute_name=name).outputs["Fac"]

    def room_pos(s):
        tc = s.n("ShaderNodeTexCoord"); tc.object = bpy.data.objects["Room"]
        return tc.outputs["Object"]

    def noise(s, vec, scale, detail=4.0, rough=0.55):
        return s.n("ShaderNodeTexNoise", {"Vector": vec, "Scale": scale, "Detail": detail, "Roughness": rough}).outputs["Fac"]

    def src(s, name):
        i = s.b.inputs[name]
        if i.links: return i.links[0].from_socket
        return _rgb(s, tuple(i.default_value)) if name == "Base Color" else _val(s, i.default_value)

    def link(s, sock, name):
        s.nt.links.new(sock, s.b.inputs[name])


def _rgb(t, c):
    n_ = t.n("ShaderNodeRGB"); n_.outputs[0].default_value = c; return n_.outputs[0]


def _val(t, v):
    n_ = t.n("ShaderNodeValue"); n_.outputs[0].default_value = v; return n_.outputs[0]


def n3(x, y, z):
    return N.noise(Vector((x, y, z)))


# ----------------------------------------------------------------------------- ceiling: travi e assi
def wood_mat(name, base, axis, ring=40.0, rough=0.72):
    """Procedural aged chestnut (no image tiling): long streaks + rings along `axis` (room-local), TL_WoodPores grain, per-object tone."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    t = T(m); p = t.room_pos()
    oi = t.n("ShaderNodeObjectInfo")
    q = t.n("ShaderNodeVectorMath", {0: p, 1: t.n("ShaderNodeCombineXYZ", {0: t.m_("MULTIPLY", oi.outputs["Random"], 13.0)}).outputs[0]}, operation="ADD").outputs[0]
    sx = tuple(0.08 if a_ == axis else 1.0 for a_ in "XYZ")
    st = t.n("ShaderNodeVectorMath", {0: q, 1: sx}, operation="MULTIPLY").outputs[0]
    streak = t.rng(t.noise(st, 14.0, 6.0, 0.62), 0.25, 0.75, 0.72, 1.12)
    wave = t.n("ShaderNodeTexWave", {"Vector": st, "Scale": ring / 14.0, "Distortion": 6.0, "Detail": 4.0, "Detail Scale": 1.5}, wave_type="BANDS", bands_direction="X" if axis != "X" else "Y").outputs["Fac"]
    late = t.rng(wave, 0.3, 0.9, 1.0, 0.8)
    tone = t.rng(oi.outputs["Random"], 0.0, 1.0, 0.8, 1.15)
    col = t.mix(1.0, _rgb(t, (*base, 1)), t.m_("MULTIPLY", t.m_("MULTIPLY", streak, late), tone), "MULTIPLY")
    pores = TL.instance(t.nt, "TL_WoodPores", q, Scale=700.0, Grain=tuple(1.0 if a_ == axis else 0.0 for a_ in "XYZ"), Density=0.6, RingScale=ring)
    col = t.mix(1.0, col, pores.outputs["Color"], "MULTIPLY")
    t.link(col, "Base Color"); t.b.inputs["Roughness"].default_value = rough
    TL.hook(t.nt, t.b, pores, rough=0.6, bump=0.25)
    return m, t, p


def beam_mat(B):
    """Smoke-darkened hewn chestnut: darker toward the ceiling (soot), grey dust in hollows and on upward facets."""
    m, t, p = wood_mat("Beam", (0.12, 0.08, 0.052), "X", ring=25.0, rough=0.78)
    z = t.n("ShaderNodeSeparateXYZ", {0: p}).outputs["Z"]
    soot = t.rng(z, B.H - 0.25, B.H - 0.02, 1.0, 0.6)
    smudge = t.rng(t.noise(p, 1.7, 5.0), 0.35, 0.7, 0.7, 1.0)
    col = t.mix(1.0, t.src("Base Color"), t.m_("MULTIPLY", soot, smudge), "MULTIPLY")
    dust = TL.instance(t.nt, "TL_DustCrevice", p, Scale=30.0, Amount=1.2, CreviceDistance=0.05)
    col = t.mix(t.m_("MULTIPLY", dust.outputs["Mask"], 0.85), col, (0.30, 0.28, 0.24, 1))
    cr = TL.instance(t.nt, "TL_MicroScratches", p, Scale=26.0, Density=0.75, Width=0.045, Direction=(1.0, 0.0, 0.0), Spread=0.06, Strength=1.6)   # drying checks along the grain
    col = t.mix(t.m_("MULTIPLY", cr.outputs["Mask"], 0.9), col, (0.012, 0.008, 0.006, 1))
    t.link(col, "Base Color")
    TL.hook(t.nt, t.b, dust, rough=1.0, bump=0.2)
    TL.hook(t.nt, t.b, cr, rough=0.3, bump=0.6)
    st = t.n("ShaderNodeVectorMath", {0: p, 1: (0.3, 1.0, 1.0)}, operation="MULTIPLY").outputs[0]   # adze scoops: ~10 x 3 cm dished facets
    vo = t.n("ShaderNodeTexVoronoi", {"Vector": st, "Scale": 24.0, "Randomness": 0.9}, voronoi_dimensions="3D").outputs["Distance"]
    bp = t.n("ShaderNodeBump", {"Height": t.m_("POWER", vo, 0.7), "Strength": 0.35, "Distance": 0.004})
    t.nt.links.new(t.b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"]); t.link(bp.outputs[0], "Normal")
    return m


def plank_mat(B):
    m, t, p = wood_mat("Plank", (0.15, 0.10, 0.065), "Y", ring=45.0, rough=0.8)
    smoke = t.rng(t.noise(p, 0.9, 4.0), 0.3, 0.7, 0.6, 0.95)          # uneven soot film over the old boards
    t.link(t.mix(1.0, t.src("Base Color"), smoke, "MULTIPLY"), "Base Color")
    return m


def ceiling(B, room):
    import hifi
    hx, hy, H = B.RX / 2, B.RY / 2, B.H
    bm_, pm_ = beam_mat(B), plank_mat(B)
    zb = H - PLANK_T - BEAM_D / 2
    for i, y in enumerate(BEAM_Y):   # ends bury 0.08 in the walls; hifi.hewn_beam (Beam_*) adds bow, twist, adze facets, checks
        B.box(f"Beam_{i}", (0, y, zb), (B.RX + 0.16, BEAM_W, BEAM_D), bm_, room)
    rnd = random.Random(11)
    # planks run along y (perpendicular to the beams, which run along x); widths vary along x instead
    x, rows = -hx - 0.03, []
    while x < hx + 0.03:
        w = rnd.uniform(0.17, 0.29); rows.append((x, min(x + w, hx + 0.03))); x += w + rnd.uniform(0.003, 0.009)
    nails = bmesh.new()
    k = 0
    for x0, x1 in rows:
        cuts = [-hy - 0.04, hy + 0.04]
        if rnd.random() < 0.6: cuts.insert(1, rnd.choice(BEAM_Y) + rnd.uniform(-0.03, 0.03))   # butt joint over a beam
        for y0, y1 in zip(cuts, cuts[1:]):
            gap = 0.002 if y0 > -hy else 0.0
            o = B.box(f"Plank_{k}", ((x0 + x1) / 2, (y0 + y1) / 2 + gap / 2, H - PLANK_T / 2 - 0.001), (x1 - x0, y1 - y0 - gap, PLANK_T), pm_, room)
            ph, wx = k * 3.1, x1 - x0
            def fn(p, nrm, co, ph=ph, wx=wx, xc=(x0 + x1) / 2):
                yb = sorted(BEAM_Y + (-hy, hy))
                j = max(i for i in range(len(yb) - 1) if yb[i] <= max(min(p.y, hy - 1e-4), -hy)) if -hy <= p.y <= hy else 0
                f = (p.y - yb[j]) / (yb[j + 1] - yb[j]) if -hy <= p.y <= hy else 0.0
                sag = -0.004 * math.sin(math.pi * f) * (1.0 + 0.5 * n3(ph, 0, 0))
                u = (p.x - xc) / (wx / 2)
                cup = -0.0018 * u * u * (0.6 + 0.4 * n3(ph, 1, 0))
                twist = 0.002 * u * n3(p.y * 0.8 + ph, 2, 0)
                return Vector((0, 0, sag + cup + twist + 0.0006 * n3(p.x * 9, p.y * 3, ph)))
            hifi.process(o, 0.06, fn)
            for yb_ in BEAM_Y:   # two hand-forged nail heads per plank per beam
                if y0 + 0.03 < yb_ < y1 - 0.03:
                    for s_ in (-0.27, 0.27):
                        c = Vector(((x0 + x1) / 2 + s_ * wx + rnd.uniform(-0.01, 0.01), yb_ + rnd.uniform(-0.035, 0.035), H - PLANK_T - 0.001 - 0.004 * 0.5))
                        r = bmesh.ops.create_cone(nails, cap_ends=True, segments=6, radius1=0.0075, radius2=0.004, depth=0.003)
                        bmesh.ops.rotate(nails, verts=r["verts"], cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi + rnd.uniform(-0.2, 0.2), 3, "X"))
                        bmesh.ops.translate(nails, verts=r["verts"], vec=c)
            k += 1
    me = bpy.data.meshes.new("CeilNails"); nails.to_mesh(me); nails.free()
    no = B.new_obj("CeilNails", me, room); no.data.materials.append(B.plain("NailIron", (0.05, 0.045, 0.04), 0.55, metal=0.6))
    assert k >= 12 and len(me.polygons) > 100, (k, len(me.polygons))
    print(f"farm ceiling: {len(BEAM_Y)} beams, {k} planks, {len(me.polygons) // 8} nails")


# ----------------------------------------------------------------------------- cotto floor
def _seg_dist(p, a, b):
    ab = (b[0] - a[0], b[1] - a[1]); t = max(0.0, min(1.0, ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / (ab[0] ** 2 + ab[1] ** 2)))
    return math.hypot(p[0] - a[0] - t * ab[0], p[1] - a[1] - t * ab[1])


def wear_at(x, y):
    d = min(_seg_dist((x, y), a, b) for a, b in zip(WEAR_PATH, WEAR_PATH[1:]))
    return max(0.0, 1.0 - d / 0.55) ** 1.5


def cotto_mat():
    m = bpy.data.materials.new("Cotto"); m.use_nodes = True
    t = T(m); p = t.room_pos()
    r, rep, chip, wear = t.attr("tile_rand"), t.attr("repair"), t.attr("chip"), t.attr("wear")
    ramp = t.n("ShaderNodeValToRGB", {0: r}); el = ramp.color_ramp.elements
    el[0].color, el[1].color = (0.20, 0.07, 0.03, 1), (0.56, 0.28, 0.14, 1)
    for pos, c in ((0.25, (0.38, 0.13, 0.05, 1)), (0.5, (0.30, 0.13, 0.07, 1)), (0.7, (0.46, 0.19, 0.08, 1)), (0.88, (0.42, 0.22, 0.12, 1))):
        e = el.new(pos); e.color = c
    col = ramp.outputs[0]
    pt = t.n("ShaderNodeVectorMath", {0: p, 1: t.n("ShaderNodeCombineXYZ", {0: t.m_("MULTIPLY", r, 37.0), 1: t.m_("MULTIPLY", r, 11.0)}).outputs[0]}, operation="ADD").outputs[0]   # per-tile noise space
    fire = t.rng(t.noise(pt, 5.0, 6.0, 0.62), 0.25, 0.75, 0.62, 1.25)                       # firing clouds inside a tile
    col = t.mix(1.0, col, t.m_("MULTIPLY", fire, 1.0), "MULTIPLY")
    vo = t.n("ShaderNodeTexVoronoi", {"Vector": p, "Scale": 260.0}, voronoi_dimensions="3D")
    speck = t.rng(vo.outputs["Distance"], 0.06, 0.03, 0.0, 1.0)                         # lime / grog specks
    col = t.mix(t.m_("MULTIPLY", speck, t.rng(vo.outputs["Color"], 0.0, 1.0, 0.0, 0.7)), col, (0.62, 0.48, 0.36, 1))
    col = t.mix(t.m_("MULTIPLY", rep, 1.0), col, (0.56, 0.30, 0.17, 1))                 # repaired: newer, paler, more orange tile
    col = t.mix(t.m_("MULTIPLY", chip, 0.8), col, (0.58, 0.36, 0.24, 1))                # chipped: fresh body, lighter
    col = t.mix(t.m_("MULTIPLY", wear, 0.5), col, t.mix(1.0, col, (0.78, 0.72, 0.68, 1), "MULTIPLY"), "MIX")   # wax + feet: darker, richer
    dirt = t.rng(t.noise(p, 2.2, 5.0), 0.4, 0.75, 1.0, 0.8)
    ao = t.n("ShaderNodeAmbientOcclusion", {"Distance": 0.012}, only_local=True).outputs["AO"]
    dirt = t.m_("MULTIPLY", dirt, t.rng(ao, 0.5, 1.0, 0.55, 1.0))   # grime packed against the joints
    col = t.mix(1.0, col, dirt, "MULTIPLY")
    t.link(col, "Base Color")
    base_r = t.m_("ADD", 0.62, t.m_("MULTIPLY", t.m_("SUBTRACT", t.noise(p, 30.0, 3.0), 0.5), 0.25))
    rough = t.m_("SUBTRACT", base_r, t.m_("MULTIPLY", wear, 0.42))                      # waxed sheen where walked
    rough = t.m_("ADD", rough, t.m_("MULTIPLY", chip, 0.3), clamp=True)
    t.link(rough, "Roughness")
    t.b.inputs["Coat Weight"].default_value = 0.0
    pit = TL.instance(t.nt, "TL_StonePitting", p, Scale=320.0, Density=0.35, Depth=0.8)
    TL.hook(t.nt, t.b, pit, rough=0.6, bump=0.35)
    return m


def mortar_mat():
    m = bpy.data.materials.new("Mortar"); m.use_nodes = True
    t = T(m); p = t.room_pos()
    t.link(t.mix(t.rng(t.noise(p, 6.0, 5.0), 0.3, 0.7), (0.16, 0.135, 0.105, 1), (0.27, 0.23, 0.18, 1)), "Base Color")
    t.b.inputs["Roughness"].default_value = 0.95
    return m


def _tile(bm, x0, x1, y0, y1, rnd, attrs):
    """One hand-made tile: jittered outline, pillowed top (rounded arris), random height/tilt, optional corner chip."""
    e = (0.0, 0.003, 0.011)
    def axis(a, b):
        L = b - a; nmid = max(2, round(L / 0.04))
        inner = [a + e[2] + (L - 2 * e[2]) * i / nmid for i in range(nmid + 1)]
        return [a, a + e[1]] + inner + [b - e[1], b]
    xs, ys = axis(x0, x1), axis(y0, y1)
    z0 = rnd.uniform(0.0016, 0.0036); tx, ty = rnd.uniform(-0.004, 0.004), rnd.uniform(-0.004, 0.004)   # top above the mortar bed (Floor plane, z=0); tx, ty = rnd.uniform(-0.004, 0.004), rnd.uniform(-0.004, 0.004)
    seed = rnd.uniform(0, 100)
    chip = rnd.random() < 0.05; cc = (rnd.choice((x0, x1)), rnd.choice((y0, y1))); cr = rnd.uniform(0.018, 0.035)
    grid, cw = [], []
    for j, yv in enumerate(ys):
        row = []
        for i, xv in enumerate(xs):
            de = min(xv - x0, x1 - xv, yv - y0, y1 - yv)
            drop = 0.0042 if de < 1e-6 else (0.0016 if de < 0.004 else (0.0004 if de < 0.012 else 0.0))
            jx = 0.003 * n3(xv * 18 + seed, yv * 40, 1.0) if i in (0, len(xs) - 1) or j in (0, len(ys) - 1) else 0.0
            jy = 0.003 * n3(xv * 18, yv * 18 + seed, 2.0) if i in (0, len(xs) - 1) or j in (0, len(ys) - 1) else 0.0
            z = z0 + tx * ((xv - x0) / (x1 - x0) - 0.5) * 0.25 + ty * ((yv - y0) / (y1 - y0) - 0.5) * 0.25
            z += 0.0006 * n3(xv * 25 + seed, yv * 25, 3.0) - drop
            c = 0.0
            if chip:
                dc = math.hypot(xv - cc[0], yv - cc[1]) / (cr * (1 + 0.35 * n3(xv * 60, yv * 60, seed)))
                if dc < 1: c = 1.0 - dc; z -= 0.0035 * min(1.0, c * 3)
            row.append(bm.verts.new((xv + jx, yv + jy, z))); cw.append((row[-1], c))
        grid.append(row)
    faces = []
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            faces.append(bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])))
    ring = [grid[0][i] for i in range(len(xs))] + [grid[j][-1] for j in range(1, len(ys))] + [grid[-1][i] for i in range(len(xs) - 2, -1, -1)] + [grid[j][0] for j in range(len(ys) - 2, 0, -1)]
    low = [bm.verts.new((v.co.x, v.co.y, -TILE_DEPTH)) for v in ring]
    for k in range(len(ring)):
        faces.append(bm.faces.new((ring[k], low[k], low[(k + 1) % len(ring)], ring[(k + 1) % len(ring)])))
    rep = 1.0 if rnd.random() < 0.035 else 0.0
    attrs.append((faces, rnd.random(), rep, cw))


def floor(B, room):
    hx, hy = B.RX / 2, B.RY / 2
    rnd = random.Random(5)
    bm = bmesh.new(); attrs = []
    pitch_y, pitch_x = TILE_W + JOINT, TILE_L + JOINT
    y, row = -hy - 0.01, 0
    while y < hy + 0.01:
        off = (row % 2) * pitch_x / 2 + rnd.uniform(-0.01, 0.01)
        x = -hx - 0.01 - off
        yj = rnd.uniform(-0.0015, 0.0015)
        while x < hx + 0.01:
            a, b = max(x, -hx - 0.01), min(x + TILE_L + rnd.uniform(-0.003, 0.003), hx + 0.01)
            if b - a > 0.012:
                _tile(bm, a, b, y + yj, min(y + yj + TILE_W + rnd.uniform(-0.002, 0.002), hy + 0.01), rnd, attrs)
            x += pitch_x
        y += pitch_y; row += 1
    bm.verts.index_update(); bm.faces.index_update()
    me = bpy.data.meshes.new("Cotto"); bm.to_mesh(me)
    nf = len(me.polygons)
    fr, fp = [0.0] * nf, [0.0] * nf
    vc = [0.0] * len(me.vertices)
    for faces, r, rep, cw in attrs:
        for f in faces: fr[f.index], fp[f.index] = r, rep
        for v, c in cw: vc[v.index] = c
    bm.free()
    for nm, dom, vals in (("tile_rand", "FACE", fr), ("repair", "FACE", fp), ("chip", "POINT", vc),
                          ("wear", "POINT", [wear_at(v.co.x, v.co.y) for v in me.vertices])):
        at = me.attributes.new(nm, "FLOAT", dom); at.data.foreach_set("value", vals)
    for p in me.polygons: p.use_smooth = True
    o = B.new_obj("CottoFloor", me, room); o.data.materials.append(cotto_mat())
    es = o.modifiers.new("es", "EDGE_SPLIT"); es.split_angle = math.radians(50)
    nt_ = len(attrs)
    assert 250 < nt_ < 400 and sum(fp) > 0 and max(vc) > 0, (nt_, sum(fp), max(vc))
    print(f"farm floor: {nt_} tiles, {nf} faces, {int(sum(1 for a in attrs if a[2]))} repaired, chipped {sum(1 for a in attrs if any(c > 0 for _, c in a[3]))}")


# ----------------------------------------------------------------------------- wainscot variants
def dado_band(B, base):
    """WAINSCOT=a: limewashed plaster to the floor; below the dado a faded terra-rossa limewash band with a dark filet line, rubbed at the bottom and at edges."""
    m = base.copy(); m.name = "Limewash"
    t = T(m); p = t.room_pos()
    z = t.n("ShaderNodeSeparateXYZ", {0: p}).outputs["Z"]
    wob = t.m_("MULTIPLY", t.m_("SUBTRACT", t.noise(p, 3.0, 2.0), 0.5), 0.006)        # hand-painted edge wanders a few mm
    zz = t.m_("ADD", z, wob)
    band = t.rng(zz, B.DADO + 0.002, B.DADO - 0.002, 0.0, 1.0)
    filet = t.m_("MULTIPLY", t.rng(zz, B.DADO + 0.002, B.DADO - 0.002), t.rng(zz, B.DADO - 0.016, B.DADO - 0.020, 1.0, 0.0))
    rub = t.rng(t.noise(p, 7.0, 6.0, 0.65), 0.58, 0.72, 0.0, 1.0)                     # paint worn through to the white lime
    low = t.rng(z, 0.0, 0.35, 1.0, 0.0)
    worn = t.m_("MULTIPLY", rub, t.m_("ADD", 0.35, t.m_("MULTIPLY", low, 0.65)), clamp=True)
    pfac = t.m_("MULTIPLY", band, t.m_("SUBTRACT", 1.0, t.m_("MULTIPLY", worn, 0.85)))
    lum = t.n("ShaderNodeRGBToBW", {0: t.src("Base Color")}).outputs[0]
    paint = t.mix(1.0, (0.50, 0.25, 0.16, 1), t.m_("MULTIPLY", lum, 1.6), "MULTIPLY")
    col = t.mix(pfac, t.src("Base Color"), paint)
    col = t.mix(t.m_("MULTIPLY", filet, 0.85), col, (0.16, 0.08, 0.05, 1))
    t.link(col, "Base Color")
    return m


WAINSCOT_PARTS = ("PanSlab_", "Rail_", "Stile_", "PanRaised_", "PanMould_")


def paint_wainscot(B):
    """WAINSCOT=b: panelling in faded grey-green distemper, chipped to an older cream coat and to the dark wood at arrises and low knocks."""
    m = bpy.data.materials.new("PaintGreen"); m.use_nodes = True
    t = T(m); p = t.room_pos()
    tc = t.n("ShaderNodeTexCoord"); mp = t.n("ShaderNodeMapping", {"Vector": tc.outputs["Object"], "Scale": (0.6, 0.6, 0.6)})
    wi = B.img_node(t.nt, B.fetch.fetch_texture("dark_wood", B.A["quality"])["Diffuse"]); t.nt.links.new(mp.outputs[0], wi.inputs["Vector"])
    wcol = t.mix(1.0, wi.outputs["Color"], (2.0, 3.4, 3.8, 1), "MULTIPLY")
    geo = t.n("ShaderNodeNewGeometry")
    arris = t.rng(geo.outputs["Pointiness"], 0.52, 0.60)
    z = t.n("ShaderNodeSeparateXYZ", {0: p}).outputs["Z"]
    low = t.rng(z, 0.0, 0.25, 0.18, 0.0)
    n1, n2 = t.noise(p, 14.0, 6.0, 0.7), t.noise(p, 45.0, 4.0, 0.6)
    chipv = t.m_("ADD", t.m_("ADD", t.m_("MULTIPLY", n1, 0.7), t.m_("MULTIPLY", n2, 0.3)), t.m_("ADD", t.m_("MULTIPLY", arris, 0.22), low))
    chip_cream = t.rng(chipv, 0.70, 0.71)               # top coat gone -> older cream coat
    chip_wood = t.rng(chipv, 0.80, 0.81)                # both coats gone -> wood
    green = t.mix(t.rng(t.noise(p, 1.3, 3.0), 0.3, 0.7), (0.24, 0.28, 0.23, 1), (0.31, 0.35, 0.29, 1))   # faded, sun-bleached unevenly
    fade = t.rng(z, 0.2, 1.1, 0.95, 1.08)
    green = t.mix(1.0, green, t.m_("MULTIPLY", fade, 1.0), "MULTIPLY")
    col = t.mix(chip_cream, green, (0.62, 0.57, 0.45, 1))
    col = t.mix(chip_wood, col, wcol)
    t.link(col, "Base Color")
    t.link(t.m_("ADD", 0.62, t.m_("MULTIPLY", chip_wood, 0.15)), "Roughness")
    # chip edge relief: paint layers stand ~0.2 mm proud of the wood
    h = t.m_("ADD", t.m_("MULTIPLY", t.m_("SUBTRACT", 1.0, chip_cream), 0.5), t.m_("MULTIPLY", t.m_("SUBTRACT", 1.0, chip_wood), 0.5))
    bp = t.n("ShaderNodeBump", {"Height": h, "Strength": 0.25, "Distance": 0.0003})
    t.link(bp.outputs[0], "Normal")
    n = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith(WAINSCOT_PARTS):
            o.data.materials.clear(); o.data.materials.append(m); n += 1
    assert n > 50, n
    print(f"farm wainscot b: {n} parts painted")


# ----------------------------------------------------------------------------- cylinder glass
def glass_mats():
    """[inner face, outer face]: IOR 1.52 clear glass (F0 ~4 %); the outer face also carries dried rain spots and a faint dust film."""
    def clear(name):
        m = bpy.data.materials.new(name); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.96, 0.985, 0.965, 1); b.inputs["Roughness"].default_value = 0.0
        b.inputs["Transmission Weight"].default_value = 1.0; b.inputs["IOR"].default_value = 1.52
        return m
    inner, outer = clear("GlassCyl_In"), clear("GlassCyl_Out")
    t = T(outer); p = t.room_pos()
    nt = outer.node_tree; out = nt.nodes["Material Output"]
    vo = t.n("ShaderNodeTexVoronoi", {"Vector": p, "Scale": 140.0, "Randomness": 1.0}, voronoi_dimensions="3D")
    rr = t.rng(vo.outputs["Color"], 0.0, 1.0)
    rad = t.m_("MULTIPLY", rr, 0.32)
    keep = t.rng(t.n("ShaderNodeSeparateColor", {0: vo.outputs["Color"]}).outputs[1], 0.72, 0.77)   # ~25 % of cells hold a drop
    d = vo.outputs["Distance"]
    ring = t.m_("MULTIPLY", t.rng(d, t.m_("SUBTRACT", rad, 0.05), rad), t.rng(d, rad, t.m_("ADD", rad, 0.02), 1.0, 0.0))   # tide-mark rim
    inside = t.rng(d, rad, t.m_("SUBTRACT", rad, 0.03), 0.0, 0.25)
    spots = t.m_("MULTIPLY", t.m_("ADD", ring, inside), keep)
    z = t.n("ShaderNodeSeparateXYZ", {0: p}).outputs["Z"]
    lowmore = t.rng(t.m_("SUBTRACT", z, t.m_("MULTIPLY", t.noise(p, 2.0, 2.0), 0.3)), 0.8, 2.0, 1.0, 0.45)
    film = t.m_("MULTIPLY", t.rng(t.noise(p, 9.0, 5.0), 0.35, 0.75, 0.02, 0.10), lowmore)
    fac = t.m_("ADD", t.m_("MULTIPLY", spots, t.m_("MULTIPLY", lowmore, 0.55)), film, clamp=True)
    dust = t.n("ShaderNodeBsdfPrincipled", {"Base Color": (0.55, 0.50, 0.42, 1), "Roughness": 0.8})
    mx = t.n("ShaderNodeMixShader", {0: fac, 1: t.b.outputs[0], 2: dust.outputs[0]})
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    return inner, outer


def glass_panes(B, room, w, R, f, mw, zm, dmid, prefix):
    """Old cylinder glass: one 4 mm pane per opening of the 3 x 2 grid, both faces displaced by low-frequency waviness
    (0.5-1.5 mm amplitude, 5-15 cm wavelength, drawn streak direction, per-pane random) with slight thickness variation; putty fillet outside."""
    rnd = random.Random(hash(prefix) % 1000)
    gin, gout = glass_mats() if "GlassCyl_In" not in bpy.data.materials else (bpy.data.materials["GlassCyl_In"], bpy.data.materials["GlassCyl_Out"])
    putty = bpy.data.materials.get("Putty") or B.plain("Putty", (0.52, 0.49, 0.42), 0.85)
    wl = R[1] - R[0]
    tcs = [R[0] + wl * i / 3 for i in (1, 2)]
    ts = [(R[0] + f, tcs[0] - mw / 2), (tcs[0] + mw / 2, tcs[1] - mw / 2), (tcs[1] + mw / 2, R[1] - f)]
    zs = [(R[2] + f, zm - mw / 2), (zm + mw / 2, R[3] - f)]
    TH, REB, CELL = 0.004, 0.006, 0.008
    bm = bmesh.new(); pb = bmesh.new()
    amps = []
    for (t0, t1) in ts:
        for (z0, z1) in zs:
            A_, lam = rnd.uniform(0.0005, 0.0015), rnd.uniform(0.05, 0.15); amps.append((A_, lam))
            ang, ph = rnd.uniform(-0.25, 0.25), rnd.uniform(0, 100)
            def h(t, z, o=0.0):
                u = (t * math.cos(ang) + z * math.sin(ang)) / lam; v = (-t * math.sin(ang) + z * math.cos(ang)) / lam
                return A_ * (0.85 * n3(u * 0.35 + ph + o, v * 1.0, 0.0) + 0.15 * n3(u * 0.6, v * 1.6 + ph, o + 1.0))   # waves elongated (drawn cylinder)
            a0, a1, b0, b1 = t0 - REB, t1 + REB, z0 - REB, z1 + REB
            nu, nv = max(2, round((a1 - a0) / CELL)), max(2, round((b1 - b0) / CELL))
            layers = []
            for side, sg in ((0, -1), (1, 1)):          # side 0 = outer face (toward the outside), 1 = inner face
                g = [[None] * (nu + 1) for _ in range(nv + 1)]
                for j in range(nv + 1):
                    for i in range(nu + 1):
                        tt, zz = a0 + (a1 - a0) * i / nu, b0 + (b1 - b0) * j / nv
                        d = dmid + sg * TH / 2 + h(tt, zz) + (0.25 * A_ * n3(tt / lam * 0.3 + 7.7, zz / lam * 0.8, ph) if side == 0 else 0.0)   # outer face: +-0.25 A thickness swing -> ~0.3 deg wobble
                        g[j][i] = bm.verts.new(B._wall_pt(w, tt, zz, d))
                layers.append(g)
                for j in range(nv):
                    for i in range(nu):
                        q = (g[j][i], g[j][i + 1], g[j + 1][i + 1], g[j + 1][i])
                        fc = bm.faces.new(q); fc.material_index = side; fc.smooth = True
            go, gi = layers
            edge = [(j, i) for i in range(nu + 1) for j in (0,)] + [(j, nu) for j in range(1, nv + 1)] + [(nv, i) for i in range(nu - 1, -1, -1)] + [(j, 0) for j in range(nv - 1, 0, -1)]
            for k in range(len(edge)):
                (j0, i0), (j1, i1) = edge[k], edge[(k + 1) % len(edge)]
                fc = bm.faces.new((go[j0][i0], go[j1][i1], gi[j1][i1], gi[j0][i0])); fc.material_index = 0
            # putty: triangular fillet on the outer face against the frame/mullion edge, inside the pane opening
            dout = dmid - TH / 2
            for (pa, pb_, along) in (((t0, z0), (t1, z0), "t"), ((t0, z1), (t1, z1), "t"), ((t0, z0), (t0, z1), "z"), ((t1, z0), (t1, z1), "z")):
                inward = (0, 1) if (along == "t" and pa[1] == z0) else ((0, -1) if along == "t" else ((1, 0) if pa[0] == t0 else (-1, 0)))
                nseg = max(2, round(((pb_[0] - pa[0]) + (pb_[1] - pa[1])) / 0.03))
                rows = []
                for s in range(nseg + 1):
                    tt = pa[0] + (pb_[0] - pa[0]) * s / nseg; zz = pa[1] + (pb_[1] - pa[1]) * s / nseg
                    wv = 0.011 + 0.0015 * n3(tt * 40, zz * 40, ph)
                    hh = h(tt, zz)
                    rows.append([pb.verts.new(B._wall_pt(w, tt, zz, dout + hh - 0.0002)),
                                 pb.verts.new(B._wall_pt(w, tt + inward[0] * wv, zz + inward[1] * wv, dout + hh - 0.0002)),
                                 pb.verts.new(B._wall_pt(w, tt, zz, dout + hh - wv * 0.9))])
                for a, b_ in zip(rows, rows[1:]):
                    for k in range(3):
                        pb.faces.new((a[k], a[(k + 1) % 3], b_[(k + 1) % 3], b_[k]))
    bmesh.ops.recalc_face_normals(pb, faces=pb.faces); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)   # closed slab per pane -> outward normals
    me = bpy.data.meshes.new(f"{prefix}_Glass"); bm.to_mesh(me); bm.free()
    o = B.new_obj(f"{prefix}_Glass", me, room); o.data.materials.append(gin); o.data.materials.append(gout)
    o.visible_shadow = o.visible_diffuse = False     # sun and sky reach the room unfiltered (mullions still cast); camera/glossy/transmission see real refraction
    mp = bpy.data.meshes.new(f"{prefix}_Putty"); pb.to_mesh(mp); pb.free()
    po = B.new_obj(f"{prefix}_Putty", mp, room); po.data.materials.append(putty)
    for p_ in mp.polygons: p_.use_smooth = True
    assert len(amps) == 6 and all(0.0005 <= a <= 0.0015 and 0.05 <= l <= 0.15 for a, l in amps)
    return o
