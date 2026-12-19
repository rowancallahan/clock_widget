"""Farmhouse pass for LAYOUT=headon2 (docs/interior-style.md): travi e assi ceiling, hand-made cotto floor, wainscot variants
(WAINSCOT=a: limewash to the floor + painted dado band; b: panelling painted faded grey-green, chipped), old cylinder glass.
Called from build.py with B = the running build module. Geometry is high-poly and position-seeded; asserts, no error handling."""
import math, os, random, sys
import bpy, bmesh
from mathutils import Matrix, Vector, noise as N

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "texlab"))
import nodes as TL  # noqa: E402

BEAM_END, POCKET, FILLET, BED_GAP = 0.015, 0.03, 0.019, 0.0035   # beam end: in front of the wall plane; pocket margin round the section; fillet clearance to the beam
PLANK_CLR, PLASTER_TOP_GAP = 0.002, 0.010   # plank ends short of the wall planes; plaster top under the plank soffit (the wall-side rows sag <= 6 mm between beams)
PLANK_T = 0.03                       # plank (asse) thickness; planks rest on the beams
BEAM_W, BEAM_D = 0.18, 0.22          # main chestnut beams (trave), DIMENSIONS.md
BEAM_Y = (-1.38, -0.46, 0.46, 1.38)  # 4 beams spanning the 3.4 m depth, ~0.92 m centres
TILE_L, TILE_W, JOINT = 0.30, 0.15, 0.006
TILE_DEPTH = 0.02
DOOR = (1.75, 0.55)   # door in the east wall, behind the camera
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
        B.box(f"Beam_{i}", (0, y, zb), (B.RX - 2 * BEAM_END, BEAM_W, BEAM_D), bm_, room)   # ends sit in plaster pockets, BEAM_END in front of the wall plane
    rnd = random.Random(11)
    # planks run along y (perpendicular to the beams, which run along x); widths vary along x instead
    x, rows = -hx + PLANK_CLR, []   # boards stop PLANK_CLR short of the wall planes; they bear on the wall over the lowered plaster
    while x < hx - PLANK_CLR:
        w = rnd.uniform(0.17, 0.29); rows.append((x, min(x + w, hx - PLANK_CLR))); x += w + rnd.uniform(0.003, 0.009)
    nails = bmesh.new()
    k = 0
    for x0, x1 in rows:
        cuts = [-hy + PLANK_CLR, hy - PLANK_CLR]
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
                        r = bmesh.ops.create_cone(nails, cap_ends=True, segments=6, radius1=0.0095, radius2=0.005, depth=0.0035)
                        bmesh.ops.rotate(nails, verts=r["verts"], cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi + rnd.uniform(-0.2, 0.2), 3, "X"))
                        bmesh.ops.translate(nails, verts=r["verts"], vec=c)
            k += 1
    me = bpy.data.meshes.new("CeilNails"); nails.to_mesh(me); nails.free()
    no = B.new_obj("CeilNails", me, room); no.data.materials.append(B.plain("NailIron", (0.10, 0.065, 0.045), 0.6, metal=0.45))
    zs_ = H - PLANK_T - BEAM_D   # beam soffit
    for i_, pts in enumerate(([(0.32, BEAM_Y[1], zs_ + 0.01), (0.32, BEAM_Y[1], zs_ - 0.055), (0.345, BEAM_Y[1], zs_ - 0.065), (0.36, BEAM_Y[1], zs_ - 0.045)],   # forged S-hook (for a lamp or herbs)
                              [(-0.55, BEAM_Y[2] - BEAM_W / 2 + 0.01, zs_ + 0.07), (-0.55, BEAM_Y[2] - BEAM_W / 2 - 0.025, zs_ + 0.075), (-0.55, BEAM_Y[2] - BEAM_W / 2 - 0.032, zs_ + 0.088)],   # bent old nails
                              [(0.95, BEAM_Y[0] + BEAM_W / 2 - 0.01, zs_ + 0.12), (0.95, BEAM_Y[0] + BEAM_W / 2 + 0.03, zs_ + 0.118)])):
        for j_, (a_, b_) in enumerate(zip(pts, pts[1:])):
            B.rod(f"HW_BeamIron{i_}{j_}", a_, b_, 0.004 if i_ == 0 else 0.0022, _iron(B), room, seg=8)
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
    el[0].color, el[1].color = (0.19, 0.08, 0.04, 1), (0.52, 0.30, 0.19, 1)   # brick red -> brown -> pale buff (not one orange)
    for pos, c in ((0.2, (0.33, 0.13, 0.06, 1)), (0.4, (0.27, 0.14, 0.08, 1)), (0.6, (0.42, 0.20, 0.10, 1)), (0.8, (0.40, 0.24, 0.15, 1))):
        e = el.new(pos); e.color = c
    val = t.m_("ADD", 0.85, t.m_("MULTIPLY", t.m_("FRACT", t.m_("MULTIPLY", r, 7.31)), 0.30))   # +-15 % value per tile, independent of hue
    col = t.mix(1.0, ramp.outputs[0], val, "MULTIPLY")
    pt = t.n("ShaderNodeVectorMath", {0: p, 1: t.n("ShaderNodeCombineXYZ", {0: t.m_("MULTIPLY", r, 37.0), 1: t.m_("MULTIPLY", r, 11.0)}).outputs[0]}, operation="ADD").outputs[0]   # per-tile noise space
    fire = t.rng(t.noise(pt, 5.0, 6.0, 0.62), 0.25, 0.75, 0.62, 1.25)                       # firing clouds inside a tile
    col = t.mix(1.0, col, t.m_("MULTIPLY", fire, 1.0), "MULTIPLY")
    vo = t.n("ShaderNodeTexVoronoi", {"Vector": p, "Scale": 260.0}, voronoi_dimensions="3D")
    speck = t.rng(vo.outputs["Distance"], 0.06, 0.03, 0.0, 1.0)                         # lime / grog specks
    col = t.mix(t.m_("MULTIPLY", speck, t.rng(vo.outputs["Color"], 0.0, 1.0, 0.0, 0.7)), col, (0.62, 0.48, 0.36, 1))
    col = t.mix(t.rng(rep, 0.75, 1.0), col, (0.58, 0.38, 0.25, 1))                     # replaced tile, paler (repair = 1)
    col = t.mix(t.m_("MULTIPLY", t.rng(rep, 0.25, 0.5), t.rng(rep, 0.75, 0.5)), col, (0.17, 0.08, 0.045, 1))   # replaced tile, darker (repair = 0.5)
    col = t.mix(t.m_("MULTIPLY", chip, 0.8), col, (0.58, 0.36, 0.24, 1))                # chipped: fresh body, lighter
    col = t.mix(t.m_("MULTIPLY", wear, 0.5), col, t.mix(1.0, col, (0.78, 0.72, 0.68, 1), "MULTIPLY"), "MIX")   # wax + feet: darker, richer
    haze = t.m_("MULTIPLY", t.m_("SUBTRACT", 1.0, wear), t.rng(t.noise(p, 1.1, 4.0), 0.4, 0.75, 0.0, 0.3))   # dry, faded, slightly chalky where nobody walks
    col = t.mix(haze, col, (0.56, 0.43, 0.34, 1))
    dirt = t.rng(t.noise(p, 2.2, 5.0), 0.35, 0.75, 1.0, 0.68)
    ao = t.n("ShaderNodeAmbientOcclusion", {"Distance": 0.012}, only_local=True).outputs["AO"]
    dirt = t.m_("MULTIPLY", dirt, t.rng(ao, 0.5, 1.0, 0.55, 1.0))   # grime packed against the joints
    col = t.mix(1.0, col, dirt, "MULTIPLY")
    t.link(col, "Base Color")
    base_r = t.m_("ADD", 0.62, t.m_("MULTIPLY", t.m_("SUBTRACT", t.noise(p, 30.0, 3.0), 0.5), 0.25))
    waxp = t.rng(t.noise(p, 1.4, 3.0), 0.3, 0.7, -0.12, 0.14)                          # old wax: patchy, some areas still sheeny
    rough = t.m_("SUBTRACT", t.m_("ADD", base_r, waxp), t.m_("MULTIPLY", wear, 0.5))   # waxed sheen where walked
    rough = t.m_("ADD", rough, t.m_("MULTIPLY", chip, 0.3), clamp=True)
    t.link(rough, "Roughness")
    t.b.inputs["Coat Weight"].default_value = 0.0
    pit = TL.instance(t.nt, "TL_StonePitting", p, Scale=320.0, Density=0.35, Depth=0.8)
    TL.hook(t.nt, t.b, pit, rough=0.6, bump=0.35)
    return m


def mortar_mat():
    m = bpy.data.materials.new("Mortar"); m.use_nodes = True
    t = T(m); p = t.room_pos()
    t.link(t.mix(t.rng(t.noise(p, 6.0, 5.0), 0.3, 0.7), (0.07, 0.06, 0.05, 1), (0.17, 0.145, 0.115, 1)), "Base Color")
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
            z -= 0.0012 * wear_at(xv, yv) + 0.0035 * max(0.0, 1.0 - math.hypot(xv - DOOR[0], yv - DOOR[1]) / 0.5) ** 2   # feet hollow the path, most at the threshold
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
    q = rnd.random(); rep = 1.0 if q < 0.03 else (0.5 if q < 0.06 else 0.0)   # replaced tiles: paler (1) or darker (0.5)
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


def chip_paint(B, name, c0, c1, under=(0.62, 0.57, 0.45), wood_tint=(2.0, 3.4, 3.8), cut=(0.70, 0.80), scale=14.0, low_h=0.25, chair=None, chalk=0.0, arris_w=0.30):
    """Chipped two-coat paint over wood: top coat c0..c1 (blotchy), chipped to an older `under` coat and to the wood at arrises and low knocks."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    t = T(m); p = t.room_pos()
    tc = t.n("ShaderNodeTexCoord"); mp = t.n("ShaderNodeMapping", {"Vector": tc.outputs["Object"], "Scale": (0.6, 0.6, 0.6)})
    wi = B.img_node(t.nt, B.fetch.fetch_texture("dark_wood", B.A["quality"])["Diffuse"]); t.nt.links.new(mp.outputs[0], wi.inputs["Vector"])
    wcol = t.mix(1.0, wi.outputs["Color"], (*wood_tint, 1), "MULTIPLY")
    geo = t.n("ShaderNodeNewGeometry")
    arris = t.rng(geo.outputs["Pointiness"], 0.52, 0.60)
    z = t.n("ShaderNodeSeparateXYZ", {0: p}).outputs["Z"]
    low = t.rng(z, 0.0, low_h, 0.22, 0.0)
    rail = t.m_("MULTIPLY", t.rng(t.m_("ABSOLUTE", t.m_("SUBTRACT", z, chair)), 0.06, 0.0), 0.16) if chair else 0.0   # knocks along the chair-height rail
    n1, n2 = t.noise(p, scale, 6.0, 0.7), t.noise(p, scale * 3.2, 4.0, 0.6)
    wear = t.m_("ADD", t.m_("ADD", t.m_("MULTIPLY", arris, arris_w), low), rail)        # where paint really goes: arrises, near the floor, the rail
    chipv = t.m_("ADD", t.m_("ADD", t.m_("MULTIPLY", n1, 0.55), t.m_("MULTIPLY", n2, 0.25)), wear)
    chip_under = t.rng(chipv, cut[0], cut[0] + 0.01)               # top coat gone -> older coat
    chip_wood = t.rng(chipv, cut[1], cut[1] + 0.01)                # both coats gone -> wood
    top = t.mix(t.rng(t.noise(p, 1.3, 3.0), 0.3, 0.7), (*c0, 1), (*c1, 1))
    if chalk:   # sun-faded distemper: soft patchy bloom toward chalk white, stronger high up
        bloom = t.m_("MULTIPLY", t.rng(t.noise(p, 0.8, 4.0, 0.6), 0.35, 0.75, 0.2, 1.0), t.rng(z, 0.2, 1.2, 0.6, 1.0))
        top = t.mix(t.m_("MULTIPLY", bloom, chalk), top, (0.80, 0.78, 0.70, 1))
    col = t.mix(chip_under, top, (*under, 1))
    col = t.mix(chip_wood, col, wcol)
    t.link(col, "Base Color")
    t.link(t.m_("ADD", 0.55 + 0.25 * chalk, t.m_("MULTIPLY", chip_wood, 0.2)), "Roughness")
    h = t.m_("ADD", t.m_("MULTIPLY", t.m_("SUBTRACT", 1.0, chip_under), 0.5), t.m_("MULTIPLY", t.m_("SUBTRACT", 1.0, chip_wood), 0.5))   # paint layers ~0.2 mm proud of the wood
    bp = t.n("ShaderNodeBump", {"Height": h, "Strength": 0.25, "Distance": 0.0003})
    t.link(bp.outputs[0], "Normal")
    return m


def paint_wainscot(B):
    """WAINSCOT=b: panelling in faded grey-green distemper, chipped to an older cream coat and to the dark wood at arrises and low knocks."""
    kw = dict(under=(0.66, 0.62, 0.50), cut=(0.74, 0.86), chair=B.DADO, chalk=0.35)   # faded 1960s-70s salvia distemper
    m = chip_paint(B, "PaintGreen", (0.30, 0.34, 0.29), (0.38, 0.41, 0.34), **kw)
    ms = chip_paint(B, "PaintGreenSlab", (0.30, 0.34, 0.29), (0.38, 0.41, 0.34), arris_w=0.0, **kw)   # backing slabs are 8-vertex boxes: their pointiness is
    n = 0                                                                                               # high over whole faces, which chipped them all over ("camo")
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith(WAINSCOT_PARTS):
            o.data.materials.clear(); o.data.materials.append(ms if o.name.startswith("PanSlab_") else m); n += 1
    assert n > 50, n
    print(f"farm wainscot b: {n} parts painted")


# ----------------------------------------------------------------------------- cylinder glass
def rag_wipes(m):
    """Old cleaning marks: broken, curved rag arcs (bands of distance to ~25 cm random centres, chopped by noise), roughness <= 0.024,
    weighted to grazing view (Layer Weight facing) so they only show where the glass reflects the low sun at an angle."""
    t = T(m); p = t.room_pos()
    vo = t.n("ShaderNodeTexVoronoi", {"Vector": p, "Scale": 4.0, "Randomness": 1.0}, voronoi_dimensions="3D").outputs["Distance"]
    arcs = t.rng(t.n("ShaderNodeMath", {0: t.m_("MULTIPLY", vo, 70.0)}, operation="SINE").outputs[0], 0.55, 1.0)
    broken = t.rng(t.noise(p, 9.0, 3.0), 0.5, 0.62)
    graze = t.rng(t.n("ShaderNodeLayerWeight", {"Blend": 0.5}).outputs["Facing"], 0.55, 0.9)
    t.link(t.m_("MULTIPLY", t.m_("MULTIPLY", arcs, broken), t.m_("MULTIPLY", graze, 0.024)), "Roughness")


B_LOW = (1.05, 1.5)   # glass height band (room z) over which the outside grime fades out


def glass_mats():
    """[inner face, outer face]: IOR 1.52 clear glass (F0 ~4 %); the outer face also carries dried rain spots and a faint dust film."""
    def clear(name):
        m = bpy.data.materials.new(name); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.96, 0.985, 0.965, 1); b.inputs["Roughness"].default_value = 0.0
        b.inputs["Transmission Weight"].default_value = 1.0; b.inputs["IOR"].default_value = 1.52
        return m
    inner, outer = clear("GlassCyl_In"), clear("GlassCyl_Out")
    for m in (inner, outer): rag_wipes(m)
    ti = T(inner); pi = ti.room_pos()   # paint slop: the glazier's brush crossed 0-3 mm past the bead in patches
    reach = ti.m_("ADD", 0.0112, ti.m_("MULTIPLY", ti.rng(ti.noise(pi, 9.0, 3.0), 0.45, 0.75), 0.003))
    slop = ti.rng(ti.m_("SUBTRACT", reach, ti.attr("edged")), 0.0, 0.0003)
    paint = ti.n("ShaderNodeBsdfPrincipled", {"Base Color": (0.74, 0.72, 0.65, 1), "Roughness": 0.45})
    mxi = ti.n("ShaderNodeMixShader", {0: slop, 1: ti.b.outputs[0], 2: paint.outputs[0]}); mxi.name = "GlassDirt"   # splitlib.make_matte blackens input 2 of every GlassDirt mix
    inner.node_tree.links.new(mxi.outputs[0], inner.node_tree.nodes["Material Output"].inputs["Surface"])
    t = T(outer); p = t.room_pos()
    nt = outer.node_tree; out = nt.nodes["Material Output"]
    z = t.n("ShaderNodeSeparateXYZ", {0: p}).outputs["Z"]
    low = t.rng(t.m_("SUBTRACT", z, t.m_("MULTIPLY", t.noise(p, 3.0, 2.0), 0.25)), B_LOW[0], B_LOW[1], 1.0, 0.08)   # mostly the lower third of the window
    marks = t.n("ShaderNodeTexNoise", {"Vector": p, "Scale": 55.0, "Detail": 8.0, "Roughness": 0.62, "Distortion": 1.6}, noise_dimensions="3D").outputs["Fac"]
    marks = t.rng(marks, 0.66, 0.76, 0.0, 1.0)                                      # irregular dried water marks, soft edges, no rims
    film = t.rng(t.noise(p, 9.0, 5.0), 0.35, 0.75, 0.0, 0.05)
    vo = t.n("ShaderNodeTexVoronoi", {"Vector": p, "Scale": 300.0, "Randomness": 1.0}, voronoi_dimensions="3D")   # one candidate drop per ~3 mm cell
    rgb = t.n("ShaderNodeSeparateColor", {0: vo.outputs["Color"]}).outputs
    rad = t.m_("ADD", 0.09, t.m_("MULTIPLY", t.m_("POWER", rgb[0], 3.0), 0.51))       # radius 0.3-2 mm (x300 cell units), skewed small: log-normal-like
    edge = t.m_("POWER", t.rng(t.attr("edged"), 0.06, 0.0), 1.5)                                           # clustered toward the pane edges ...
    corner = t.m_("MULTIPLY", edge, t.rng(z, B_LOW[0] - 0.25, B_LOW[0] - 0.55, 0.0, 1.0))   # ... and the lower corners
    dens = t.m_("ADD", 0.008, t.m_("ADD", t.m_("MULTIPLY", edge, 0.30), t.m_("MULTIPLY", corner, 0.30)))   # open pane nearly clean
    keep = t.rng(rgb[1], t.m_("SUBTRACT", 1.0, dens), t.m_("SUBTRACT", 1.005, dens))
    drop = t.m_("MULTIPLY", t.rng(vo.outputs["Distance"], rad, t.m_("MULTIPLY", rad, 0.55)), keep)   # soft disc, no rim
    fac = t.m_("ADD", t.m_("MULTIPLY", t.m_("ADD", t.m_("MULTIPLY", marks, 0.10), film), low), t.m_("MULTIPLY", drop, 0.22), clamp=True)
    dust = t.n("ShaderNodeBsdfPrincipled", {"Base Color": (0.55, 0.50, 0.42, 1), "Roughness": 0.8})
    mx = t.n("ShaderNodeMixShader", {0: fac, 1: t.b.outputs[0], 2: dust.outputs[0]}); mx.name = "GlassDirt"
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    return inner, outer


def glass_panes(B, room, w, lights, dmid, prefix, seed):
    """Old cylinder glass: one 4 mm pane per light rect (t0, t1, z0, z1), both faces displaced by low-frequency waviness
    (0.5-1.5 mm amplitude, 5-15 cm wavelength, drawn streak direction, per-pane random) with slight thickness variation,
    flattening to 0 in the last 3 cm (the edges sit in the rebate). Point attribute `edged` = distance to the pane edge (paint slop)."""
    rnd = random.Random(seed)
    gin, gout = glass_mats() if "GlassCyl_In" not in bpy.data.materials else (bpy.data.materials["GlassCyl_In"], bpy.data.materials["GlassCyl_Out"])
    TH, CELL = 0.004, 0.008
    bm = bmesh.new(); amps, ed = [], []
    for (a0, a1, b0, b1) in lights:
        A_, lam = rnd.uniform(0.0005, 0.0015), rnd.uniform(0.05, 0.15); amps.append((A_, lam))
        ang, ph = rnd.uniform(-0.25, 0.25), rnd.uniform(0, 100)
        def h(t, z, o=0.0):
            u = (t * math.cos(ang) + z * math.sin(ang)) / lam; v = (-t * math.sin(ang) + z * math.cos(ang)) / lam
            return A_ * (0.85 * n3(u * 0.35 + ph + o, v * 1.0, 0.0) + 0.15 * n3(u * 0.6, v * 1.6 + ph, o + 1.0))   # waves elongated (drawn cylinder)
        nu, nv = max(2, round((a1 - a0) / CELL)), max(2, round((b1 - b0) / CELL))
        layers = []
        for side, sg in ((0, -1), (1, 1)):          # side 0 = outer face (toward the outside), 1 = inner face
            g = [[None] * (nu + 1) for _ in range(nv + 1)]
            for j in range(nv + 1):
                for i in range(nu + 1):
                    tt, zz = a0 + (a1 - a0) * i / nu, b0 + (b1 - b0) * j / nv
                    de = min(tt - a0, a1 - tt, zz - b0, b1 - zz); fl = min(1.0, de / 0.03) ** 2
                    d = dmid + sg * TH / 2 + fl * (h(tt, zz) + (0.25 * A_ * n3(tt / lam * 0.3 + 7.7, zz / lam * 0.8, ph) if side == 0 else 0.0))   # outer face: +-0.25 A thickness swing -> ~0.3 deg wobble
                    g[j][i] = bm.verts.new(B._wall_pt(w, tt, zz, d)); ed.append(de)
            layers.append(g)
            for j in range(nv):
                for i in range(nu):
                    fc = bm.faces.new((g[j][i], g[j][i + 1], g[j + 1][i + 1], g[j + 1][i])); fc.material_index = side; fc.smooth = True
        go, gi = layers
        edge = [(0, i) for i in range(nu + 1)] + [(j, nu) for j in range(1, nv + 1)] + [(nv, i) for i in range(nu - 1, -1, -1)] + [(j, 0) for j in range(nv - 1, 0, -1)]
        for k in range(len(edge)):   # polished-ish cut edge, 4 mm
            (j0, i0), (j1, i1) = edge[k], edge[(k + 1) % len(edge)]
            bm.faces.new((go[j0][i0], go[j1][i1], gi[j1][i1], gi[j0][i0])).material_index = 2   # cut edge: own material (dark green, ground)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)   # closed slab per pane -> outward normals
    me = bpy.data.meshes.new(f"{prefix}_Glass"); bm.to_mesh(me); bm.free()
    at = me.attributes.new("edged", "FLOAT", "POINT"); at.data.foreach_set("value", ed)
    ge = bpy.data.materials.get("GlassCyl_Edge")
    if ge is None:   # seen edge-on, 4 mm of soda glass reads dark green and ground, not as a bright refracting line
        ge = bpy.data.materials.new("GlassCyl_Edge"); ge.use_nodes = True; bb = ge.node_tree.nodes["Principled BSDF"]
        bb.inputs["Base Color"].default_value = (0.16, 0.26, 0.20, 1); bb.inputs["Roughness"].default_value = 0.45
        bb.inputs["Transmission Weight"].default_value = 0.6; bb.inputs["IOR"].default_value = 1.52
    o = B.new_obj(f"{prefix}_Glass", me, room); o.data.materials.append(gin); o.data.materials.append(gout); o.data.materials.append(ge)
    o.visible_diffuse = False   # sky light reaches the room unscattered; shadow rays see each face as 0.958 transparent (2 faces ~ 0.92, Fresnel loss)
    for m in (gin, gout, ge): shadow_transmit(m)
    assert all(0.0005 <= a <= 0.0015 and 0.05 <= l <= 0.15 for a, l in amps)
    return o


# ----------------------------------------------------------------------------- sash joinery
FW, FD = 0.06, 0.07          # fixed frame (telaio): face width, depth
STEP = 0.015                 # sash inner face sits this far back from the frame inner face
SD = 0.045                   # sash depth (stiles, rails, glazing bars)
SW, BR, MW = 0.055, 0.075, 0.03   # sash stile/top rail width, bottom rail, glazing bar nose width
REB, GAP, GBACK, TH = 0.010, 0.002, 0.010, 0.004   # rebate width, glass-to-rebate gap, glass inner face back from the sash inner face, glass


def _prism(bm, w, pts, t0, t1, along):
    """Extrude a 2D profile pts [(u, d)] along t (along='t', u = z) or z (along='z', u = t) from t0 to t1."""
    ring = lambda s: [bm.verts.new(B_._wall_pt(w, s, u, d) if along == "t" else B_._wall_pt(w, u, s, d)) for u, d in pts]
    a, b = ring(t0), ring(t1)
    n = len(pts)
    for k in range(n): bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    bm.faces.new(a[::-1]); bm.faces.new(b)


def sash(B, room, w, R, dc, prefix, frame_mat):
    """Two-leaf casement in the deep reveal: fixed frame (FW x FD) inside the stone reveal; each leaf steps STEP back from the frame
    face and has 3 lights; every stile, rail and glazing bar is a rebated profile (wider core outside, narrower nose inside);
    the 4 mm pane rests on the core shoulder GBACK behind the sash face with a GAP shadow line, held by a 45-degree putty bead.
    Iron butt hinges on the outer stiles (the cremonese bolt is interior/details.py espagnolette, on Win_Sash1NoseL). Returns the sash light rects."""
    global B_
    B_ = B
    d_fi = dc + FD / 2; d_si = d_fi - STEP; d_so = d_si - SD
    g_in = d_si - GBACK; g_out = g_in - TH
    for nm, (a0, a1, b0, b1) in (("Top", (R[0], R[1], R[3] - FW, R[3])), ("Bot", (R[0], R[1], R[2], R[2] + FW)),
                                 ("L", (R[0], R[0] + FW, R[2], R[3])), ("R", (R[1] - FW, R[1], R[2], R[3]))):
        w.box(f"{prefix}_{nm}", a0, a1, b0, b1, dc - FD / 2, d_fi, frame_mat, room)
    S = (R[0] + FW + 0.003, R[1] - FW - 0.003, R[2] + FW + 0.003, R[3] - FW - 0.003)
    mid = (S[0] + S[1]) / 2
    lights = []
    putty = bpy.data.materials.get("Putty") or B.plain("Putty", (0.72, 0.70, 0.64), 0.5)
    bead = bmesh.new()
    for li, (l0, l1) in enumerate(((S[0], mid - 0.0015), (mid + 0.0015, S[1]))):
        G = (l0 + SW, l1 - SW, S[2] + BR, S[3] - SW)
        zk = [G[2] + (G[3] - G[2]) * k / 3 for k in (1, 2)]
        # perimeter: nose ring (G..leaf edge) on the room side, core ring (G inset REB..leaf edge) behind it
        for part, ins, d0, d1 in (("Nose", 0.0, g_out, d_si), ("Core", REB, d_so, g_out)):
            g = (G[0] + ins, G[1] - ins, G[2] + ins, G[3] - ins)
            for nm, (a0, a1, b0, b1) in (("T", (l0, l1, g[3], S[3])), ("B", (l0, l1, S[2], g[2])), ("L", (l0, g[0], g[2], g[3])), ("R", (g[1], l1, g[2], g[3]))):
                w.box(f"{prefix}_Sash{li}{part}{nm}", a0, a1, b0, b1, d0, d1, frame_mat, room)
            for k, z_ in enumerate(zk):   # glazing bars
                hw = MW / 2 + ins
                w.box(f"{prefix}_Sash{li}{part}Bar{k}", G[0], G[1], z_ - hw, z_ + hw, d0, d1, frame_mat, room)
        zb = [G[2]] + [v for z_ in zk for v in (z_ - MW / 2, z_ + MW / 2)] + [G[3]]
        for k in range(3):
            Ln = (G[0], G[1], zb[2 * k], zb[2 * k + 1])
            lights.append((Ln[0] + GAP, Ln[1] - GAP, Ln[2] + GAP, Ln[3] - GAP))
            bw, bh = 0.009, d_si - 0.0015 - g_in    # putty bead: 45-degree fillet in the nose corner, lifted 0.8 mm off the glass (dark seam)
            for side in range(4):
                if side < 2:   # bottom / top edge: profile in (z, d), run along t
                    zE, sg = (Ln[2], 1) if side == 0 else (Ln[3], -1)
                    _prism(bead, w, [(zE, g_in + 0.0008), (zE + sg * bw, g_in + 0.0008), (zE, g_in + bh)], Ln[0], Ln[1], "t")
                else:
                    tE, sg = (Ln[0], 1) if side == 2 else (Ln[1], -1)
                    _prism(bead, w, [(tE, g_in + 0.0008), (tE + sg * bw, g_in + 0.0008), (tE, g_in + bh)], Ln[2] + bw, Ln[3] - bw, "z")
        # iron butt hinges on the outer stile (2 per leaf) + handle on the meeting stile of the right leaf
        te = l0 if li == 0 else l1
        for zh in (S[2] + 0.14, S[3] - 0.14):
            B.cyl(f"HW_{prefix}_Hinge{li}{int(zh * 100)}", B._wall_pt(w, te, zh, d_fi + 0.004)[:2] + (zh,), 0.0065, 0.075, _iron(B), room)
    bmesh.ops.recalc_face_normals(bead, faces=bead.faces)
    me = bpy.data.meshes.new(f"Putty_{prefix}"); bead.to_mesh(me); bead.free()
    po = B.new_obj(f"Putty_{prefix}", me, room); po.data.materials.append(putty)
    glass_panes(B, room, w, lights, (g_in + g_out) / 2, prefix, seed=sum(map(ord, prefix)))
    assert len(lights) == 6 and g_out > d_so and d_si < d_fi, (g_out, d_so)
    return lights


def frame_paint(B):
    return bpy.data.materials.get("FramePaint") or chip_paint(B, "FramePaint", (0.66, 0.64, 0.57), (0.78, 0.76, 0.69), under=(0.50, 0.54, 0.49),
                                                              wood_tint=(2.6, 3.2, 3.4), cut=(0.82, 0.92), scale=30.0, low_h=0.01)


def _iron(B):
    return bpy.data.materials.get("Iron") or B.plain("Iron", (0.045, 0.04, 0.037), 0.5, metal=0.7)


def hex_plaster(*mats):
    """Replace pbr()'s two-sample anti-tiling mix of the plaster diffuse with histogram-preserving hex tiling (scene/lib/hextile.py),
    triplanar in room-local coordinates: no period anywhere on the walls."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib")); import hextile
    for m in mats:
        nt = m.node_tree
        mx = [n for n in nt.nodes if n.bl_idname == "ShaderNodeMix" and n.data_type == "RGBA" and n.inputs[6].links and n.inputs[7].links
              and n.inputs[6].links[0].from_node.type == "TEX_IMAGE" and n.inputs[7].links[0].from_node.type == "TEX_IMAGE"]
        assert len(mx) == 1, (m.name, len(mx))
        img = mx[0].inputs[6].links[0].from_node.image
        sc = mx[0].inputs[6].links[0].from_node.inputs["Vector"].links[0].from_node.inputs["Scale"].default_value[0]
        tc = nt.nodes.new("ShaderNodeTexCoord"); tc.object = bpy.data.objects["Room"]
        col = hextile.triplanar(nt, img, tc.outputs["Object"], tc.outputs["Normal"], scale=sc)
        for l in list(mx[0].outputs[2].links): nt.links.new(col, l.to_socket)
        nt.nodes.remove(mx[0])


def trowel(*mats):
    """Hand-trowelled lime: TL_PlasterTrowel sweeps (one stroke direction per ~17 cm patch, lap ridges) as bump + roughness."""
    for m in mats:
        t = T(m)
        p = t.room_pos()
        g = TL.instance(t.nt, "TL_PlasterTrowel", p, Scale=6.0, Strength=0.7)
        TL.hook(t.nt, t.b, g, rough=0.5, bump=0.18)
        fade = t.m_("MULTIPLY", t.rng(t.noise(p, 0.6, 5.0, 0.65), 0.38, 0.72, 0.0, 0.42), t.rng(t.noise(p, 3.5, 3.0), 0.3, 0.7, 0.7, 1.0))   # soft patchy sun-fading toward chalk
        t.link(t.mix(fade, t.src("Base Color"), (0.78, 0.70, 0.57, 1)), "Base Color")


def scuri(B, room):
    """Folded scuri: chestnut boards (grain vertical) instead of the veneer rail material, and a forged hook holding each folded pair to the reveal."""
    m = bpy.data.materials.get("ScuroWood") or scuro_mat()
    lv = [o for o in bpy.data.objects if o.name.startswith("Scuro")]
    for o in lv: o.data.materials.clear(); o.data.materials.append(m)
    n = 0
    for o in lv:
        if not o.name.endswith("1"): continue   # the outer (room-side) leaf of each folded pair carries the hook
        win = o.name.split("_")[0].replace("Scuro", "Win")
        ax = 0 if o.dimensions.x > o.dimensions.y else 1                       # leaf width axis (local)
        ends = [o.matrix_basis @ Vector([s_ * o.dimensions[ax] / 2 if i == ax else 0.0 for i in range(3)]) for s_ in (-1, 1)]
        into = (lambda v: v.x) if win == "Win" else (lambda v: v.y)           # W wall: +x is into the room; S wall: +y
        e = max(ends, key=into); zt = o.location.z + o.dimensions.z / 2 - 0.25
        p0 = Vector((e.x, e.y, zt)); dirn = Vector((1, 0, 0)) if win == "Win" else Vector((0, 1, 0))
        B.rod(f"HW_{o.name}_Hook", p0 - dirn * 0.01, p0 + dirn * 0.075, 0.0028, _iron(B), room, seg=8)
        B.rod(f"HW_{o.name}_Eye", p0 + dirn * 0.075 + Vector((0, 0, -0.008)), p0 + dirn * 0.075 + Vector((0, 0, 0.012)), 0.0045, _iron(B), room, seg=8)
        n += 1
    assert len(lv) == 8 and n == 4, (len(lv), n)


def scuro_mat():
    """Weathered chestnut boards for the scuri: dark grey-brown (not peach in low sun), crisp fibre streaks along Z at 1-3 mm,
    open pores (TL_WoodPores), V-groove board joints every ~12 cm."""
    m, t, p = wood_mat("ScuroWood", (0.095, 0.066, 0.046), "Z", ring=60.0, rough=0.74)
    fib = t.n("ShaderNodeVectorMath", {0: p, 1: (1.0, 1.0, 0.004)}, operation="MULTIPLY").outputs[0]
    f1 = t.rng(t.noise(fib, 420.0, 3.0, 0.5), 0.35, 0.65, 0.78, 1.18)               # fine fibre lines (~2 mm), sharp
    f2 = t.rng(t.noise(fib, 90.0, 4.0, 0.6), 0.3, 0.7, 0.85, 1.1)
    col = t.mix(1.0, t.src("Base Color"), t.m_("MULTIPLY", f1, f2), "MULTIPLY")
    grey = t.rng(t.noise(p, 2.0, 3.0), 0.3, 0.7, 0.15, 0.35)                        # silvered where the sun reaches
    col = t.mix(grey, col, (0.20, 0.18, 0.16, 1))
    t.link(col, "Base Color")
    ax = t.n("ShaderNodeSeparateXYZ", {0: p})
    g = t.n("ShaderNodeMath", {0: t.m_("ADD", ax.outputs["X"], ax.outputs["Y"]), 1: 0.12}, operation="PINGPONG").outputs[0]
    groove = t.rng(g, 0.0, 0.003, 0.0, 1.0)
    bp = t.n("ShaderNodeBump", {"Height": t.m_("ADD", groove, t.m_("MULTIPLY", f1, 0.15)), "Strength": 0.4, "Distance": 0.002})
    t.nt.links.new(t.b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"]); t.link(bp.outputs[0], "Normal")
    return m


def lintel_mat(axis):
    """Weathered chestnut lintel (axis = grain/long axis, "X" or "Y"): ~2 stops lighter than the smoked beams, grey-brown silvering,
    broad shallow adze facets (~35 x 9 cm) and lengthwise checks; no fine scoop/crackle pattern."""
    nm = f"LintelWood_{axis}"
    if nm in bpy.data.materials: return bpy.data.materials[nm]
    m, t, p = wood_mat(nm, (0.25, 0.185, 0.13), axis, ring=30.0, rough=0.8)   # warm grey-brown chestnut, 1 stop under the driftwood v2
    geo = t.n("ShaderNodeNewGeometry")
    front = t.rng(t.m_("ABSOLUTE", t.n("ShaderNodeSeparateXYZ", {0: geo.outputs["Normal"]}).outputs["X" if axis == "Y" else "Y"]), 0.6, 0.95)   # room-facing face
    arris = t.rng(geo.outputs["Pointiness"], 0.52, 0.6)
    silver = t.m_("MULTIPLY", t.m_("MAXIMUM", t.m_("MULTIPLY", front, 0.35), arris), t.rng(t.noise(p, 2.5, 4.0), 0.3, 0.65, 0.4, 1.0))
    col = t.mix(silver, t.src("Base Color"), (0.36, 0.33, 0.29, 1))   # silvering only on the exposed face and arrises
    ax = tuple(1.0 if a_ == axis else 0.0 for a_ in "XYZ")
    cr = TL.instance(t.nt, "TL_MicroScratches", p, Scale=11.0, Density=0.55, Width=0.035, Direction=ax, Spread=0.03, Strength=1.4)   # lengthwise checks
    col = t.mix(t.m_("MULTIPLY", cr.outputs["Mask"], 0.85), col, (0.05, 0.035, 0.025, 1))
    t.link(col, "Base Color")
    TL.hook(t.nt, t.b, cr, rough=0.3, bump=0.5)
    st = t.n("ShaderNodeVectorMath", {0: p, 1: tuple(0.25 if a_ == axis else 1.0 for a_ in "XYZ")}, operation="MULTIPLY").outputs[0]
    vo = t.n("ShaderNodeTexVoronoi", {"Vector": st, "Scale": 11.0, "Randomness": 0.8}, voronoi_dimensions="3D").outputs["Distance"]
    bp = t.n("ShaderNodeBump", {"Height": t.m_("MULTIPLY", vo, vo), "Strength": 0.22, "Distance": 0.01})   # dished adze facets
    t.nt.links.new(t.b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"]); t.link(bp.outputs[0], "Normal")
    return m


LUSERNA = ("MeadowSill", "MeadowSillIn", "MeadowSillDrip")


def luserna_sill():
    """Post-pass after the exterior: the outer sill (meadow.py) in worn Luserna gneiss: cool grey-green with mica glints, darker
    weathering, rounded/chipped arris via pointiness, lichen-free. Asserts the meadow sill objects exist."""
    m = bpy.data.materials.new("LusernaStone"); m.use_nodes = True
    t = T(m); p = t.room_pos()
    base = t.mix(t.rng(t.noise(p, 6.0, 6.0, 0.6), 0.3, 0.7), (0.30, 0.31, 0.29, 1), (0.44, 0.44, 0.41, 1))
    st = t.n("ShaderNodeVectorMath", {0: p, 1: (1.0, 1.0, 6.0)}, operation="MULTIPLY").outputs[0]   # foliation bands
    base = t.mix(1.0, base, t.rng(t.noise(st, 9.0, 4.0), 0.3, 0.7, 0.82, 1.1), "MULTIPLY")
    geo = t.n("ShaderNodeNewGeometry")
    edge = t.rng(geo.outputs["Pointiness"], 0.52, 0.6)
    chip = t.m_("MULTIPLY", edge, t.rng(t.noise(p, 30.0, 4.0), 0.55, 0.62))
    base = t.mix(chip, base, (0.55, 0.55, 0.52, 1))                                   # fresh stone in chips
    rain = t.m_("MULTIPLY", t.rng(t.n("ShaderNodeSeparateXYZ", {0: geo.outputs["Normal"]}).outputs["Z"], 0.3, -0.5, 0.0, 1.0), 0.35)
    base = t.mix(rain, base, (0.12, 0.12, 0.11, 1))                                   # dark run-off on the front and drip
    t.link(base, "Base Color")
    vm = t.n("ShaderNodeTexVoronoi", {"Vector": p, "Scale": 900.0}, voronoi_dimensions="3D")
    mica = t.rng(vm.outputs["Distance"], 0.08, 0.02)
    t.link(t.m_("SUBTRACT", 0.72, t.m_("MULTIPLY", mica, 0.45)), "Roughness")
    t.link(t.m_("MULTIPLY", mica, 0.5), "Metallic")
    bp = t.n("ShaderNodeBump", {"Height": t.m_("ADD", t.m_("MULTIPLY", chip, -1.0), t.m_("MULTIPLY", t.noise(p, 60.0, 5.0), 0.3)), "Strength": 0.4, "Distance": 0.004})
    t.link(bp.outputs[0], "Normal")
    n = 0
    for nm in LUSERNA:
        o = bpy.data.objects[nm]   # KeyError = meadow renamed its sill: fail loudly
        o.data.materials.clear(); o.data.materials.append(m); n += 1
    assert n == 3


AGE_MATS = ("BeamMortar", "Plaster", "PlasterUp", "Limewash", "PaintGreen", "PaintGreenSlab", "FramePaint", "LintelWood_X", "LintelWood_Y", "ScuroWood")


def age_pass():
    """Use-driven wear x curvature and two-radius accessibility dirt on walls and joinery (run once, after every material exists).
    dirt: 1 - AO at 1 cm (crevices, joints, bead lines) and at 8 cm (inside corners, under rails, behind furniture), broken by noise;
    wear: convex curvature (Pointiness) x use zones (hand height 0.7-1.25 m, kick zone < 0.15 m) -> slightly lighter, smoother arrises."""
    n = 0
    for nm in AGE_MATS:
        m = bpy.data.materials.get(nm)
        if m is None: continue
        t = T(m); p = t.room_pos()
        ao1 = t.n("ShaderNodeAmbientOcclusion", {"Distance": 0.01}, samples=8, only_local=False).outputs["AO"]
        ao8 = t.n("ShaderNodeAmbientOcclusion", {"Distance": 0.08}, samples=8, only_local=False).outputs["AO"]
        acc = t.m_("ADD", t.m_("MULTIPLY", t.rng(ao1, 0.85, 0.35), 0.6), t.m_("MULTIPLY", t.rng(ao8, 0.9, 0.45), 0.4))
        dirt = t.m_("MULTIPLY", acc, t.rng(t.noise(p, 11.0, 5.0, 0.6), 0.3, 0.7, 0.45, 1.0))
        z = t.n("ShaderNodeSeparateXYZ", {0: p}).outputs["Z"]
        use = t.m_("MAXIMUM", t.m_("MULTIPLY", t.rng(z, 0.6, 0.75), t.rng(z, 1.35, 1.2)), t.rng(z, 0.18, 0.05))
        flat = nm in ("Plaster", "PlasterUp", "Limewash", "PaintGreenSlab")   # coarse boxes: Pointiness is high over whole faces -> no curvature wear
        curv = 0.0 if flat else t.rng(t.n("ShaderNodeNewGeometry").outputs["Pointiness"], 0.53, 0.62)
        wear = t.m_("MULTIPLY", curv, t.m_("ADD", 0.25, t.m_("MULTIPLY", use, 0.75)))
        col = t.mix(t.m_("MULTIPLY", dirt, 0.55), t.src("Base Color"), (0.16, 0.135, 0.11, 1))
        col = t.mix(t.m_("MULTIPLY", wear, 0.5), col, t.mix(1.0, col, (1.15, 1.13, 1.1, 1), "MULTIPLY"))
        t.link(col, "Base Color")
        t.link(t.m_("ADD", t.m_("SUBTRACT", t.src("Roughness"), t.m_("MULTIPLY", wear, 0.15)), t.m_("MULTIPLY", dirt, 0.1)), "Roughness")
        n += 1
    assert n >= 5, n
    print(f"farm age_pass: {n} materials")


DECALS = ("Det_Crack", "Det_Patch", "Det_Hole", "Det_Ghost", "Det_FloorWear")


def flat_decals():
    """Flat alpha decals 0.5-1 mm in front of plaster/floor (interior/details.py): camera-visible only. Seen by shadow, diffuse and AO rays
    they darkened the surface behind them over the whole quad, alpha 0 included (measured: crack quad 56 vs 67 without it, 68.7 camera-only),
    which read as pasted grey rectangles above the window and clock."""
    def is_decal(o):   # a single quad whose material takes its coverage from an image alpha
        return len(o.data.vertices) == 4 and any(sl.material and sl.material.use_nodes and any(n.type == "BSDF_PRINCIPLED" and n.inputs["Alpha"].links for n in sl.material.node_tree.nodes) for sl in o.material_slots)
    ds = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Det_") and (o.name.startswith(DECALS) or is_decal(o))]
    assert any(o.name.startswith("Det_Crack") for o in ds), "details.py crack decals not found"
    for o in ds:
        o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_transmission = o.visible_volume_scatter = False
    print(f"farm flat_decals: {len(ds)} camera-only")


def beam_pockets():
    """Plaster pockets (t0, t1, z0, z1 in wall coords) round each beam end on the W and E walls: the beam section + POCKET, up to the ceiling."""
    import build as B
    zs = B.H - PLANK_T - BEAM_D
    return [(y - BEAM_W / 2 - POCKET, y + BEAM_W / 2 + POCKET, zs - POCKET, B.H) for y in BEAM_Y]


def beam_bearings(B, room):
    """Lime-mortar fillet in each beam pocket: a frame from the pocket edge to FILLET clear of the beam (hewn relief stays <= 10 mm),
    from the wall plane to 4 mm behind the plaster face, so the beam end reads as bedded in the wall without any mesh crossing another."""
    m = bpy.data.materials.get("BeamMortar") or B.plain("BeamMortar", (0.16, 0.135, 0.11), 0.95)   # old, sooty bedding mortar: reads as shadow, not outline
    zs = B.H - PLANK_T - BEAM_D; n = 0
    for k, w in (("W", B.Wall("x", -B.RX / 2, +1, B.RY / 2)), ("E", B.Wall("x", B.RX / 2, -1, B.RY / 2))):
        for i, (t0, t1, z0, z1) in enumerate(beam_pockets()):
            y = BEAM_Y[i]; it0, it1, iz0 = y - BEAM_W / 2 - FILLET, y + BEAM_W / 2 + FILLET, zs - FILLET
            t0, t1, z0 = t0 + BED_GAP, t1 - BED_GAP, z0 + BED_GAP   # shadow line to the wavy plaster edge
            for j, (a0, a1, b0, b1) in enumerate(((t0, it0, z0, z1), (it1, t1, z0, z1), (it0, it1, z0, iz0))):   # sides + under; planks above
                o = w.box(f"BeamBed_{k}{i}{j}", a0, a1, b0, b1 - 0.045 if j < 2 else b1, 0.001, B.PAN - 0.014, m, room); n += 1   # clear of plank sag; 14 mm behind the plaster face so the pocket reads as a recess
    assert n == 24, n


def shadow_transmit(m, t=0.958):
    """Shadow rays: a flat transparent filter of t per face instead of refracting (no caustics); camera/glossy rays keep the real glass."""
    nt = m.node_tree; out = nt.nodes["Material Output"]
    if any(n.name == "ShadowTransmit" for n in nt.nodes): return
    src = out.inputs["Surface"].links[0].from_socket
    lp = nt.nodes.new("ShaderNodeLightPath"); tr = nt.nodes.new("ShaderNodeBsdfTransparent"); tr.inputs["Color"].default_value = (t, t, t, 1)
    mx = nt.nodes.new("ShaderNodeMixShader"); mx.name = "ShadowTransmit"
    nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0]); nt.links.new(src, mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])


def _local_chips(o, near, push, sub=0.009, seed=0.0, depth=0.010, scale=26.0, thresh=0.3):
    """Subdivide only the faces whose verts are all `near(co)` down to `sub`, then move those verts by push(co) * chip depth
    (noise-thresholded, so chips are patchy). Object coords must be room-local (identity transform under Room)."""
    me = o.data; bm = bmesh.new(); bm.from_mesh(me)
    for _ in range(6):
        es = [e for e in bm.edges if all(near(v.co) for v in e.verts) and e.calc_length() > sub]
        if not es: break
        bmesh.ops.subdivide_edges(bm, edges=es, cuts=1, use_grid_fill=True)
    moved = 0
    for v in bm.verts:
        if not near(v.co): continue
        p = v.co
        n = n3(p.x * scale + seed, p.y * scale, p.z * scale)
        fine = n3(p.x * scale * 3.1, p.y * scale * 3.1 + seed, p.z * scale * 3.1)
        dep = depth * max(0.0, (n - thresh) / (1 - thresh)) + 0.0015 * max(0.0, fine)
        if dep > 0:
            v.co += push(p) * dep; moved += 1
    bm.to_mesh(me); bm.free(); me.update()
    return moved


def reveal_chips(B):
    """Backlit silhouettes of the deep reveals: knocked plaster along the room-face arris of each opening (jambs + head, 5-12 mm,
    within 3 cm of the face) and a worn, chipped front-top arris on each stone sill (ears included)."""
    hx, hy, R = B.RX / 2, B.RY / 2, B.REVEAL_R
    rep = 0
    for shell, ax, face, op in (("Shell_W", 0, -hx + B.PAN, (B.WIN_Y0, B.WIN_Y1, B.SILL, B.WIN_TOP)), ("Shell_S", 1, -hy + B.PAN, (B.WIN2_X0, B.WIN2_X1, B.SILL, B.WIN2_TOP))):
        o = bpy.data.objects[shell]; ta = 1 - ax
        def near(c, ax=ax, ta=ta, face=face, op=op):
            return face - 0.032 <= c[ax] <= face + 0.002 and op[0] - R - 0.012 <= c[ta] <= op[1] + R + 0.012 and op[2] + 0.02 <= c.z <= op[3] + R + 0.012 \
                and not (op[0] + 0.01 < c[ta] < op[1] - 0.01 and c.z < op[3] - 0.01)   # the ring round the opening, not the wall far from it
        def push(c, ax=ax, ta=ta, op=op):   # into the wall and away from the opening: plaster knocked off the arris
            d = Vector((0, 0, 0)); d[ax] = -1.0
            tc = (op[0] + op[1]) / 2
            d[ta] = -1.0 if c[ta] < tc and c.z < op[3] else (1.0 if c.z < op[3] else 0.0)
            if c.z >= op[3]: d.z = 1.0
            return d.normalized()
        rep += _local_chips(o, near, push, seed=3.0 if ax == 0 else 9.0, depth=0.016, scale=34.0, thresh=0.12)
    sil = 0
    for nm, ax in (("Win_Sill", 0), ("Win2_Sill", 1)):
        o = bpy.data.objects[nm]
        cs = [v.co for v in o.data.vertices]; fr = max(c[ax] for c in cs); tp = max(c.z for c in cs)
        def near(c, ax=ax, fr=fr, tp=tp):
            return c[ax] > fr - 0.03 and c.z > tp - 0.03
        def push(c, ax=ax):
            d = Vector((0, 0, -1.0)); d[ax] = -1.0
            return d.normalized()
        sil += _local_chips(o, near, push, seed=5.0 if ax == 0 else 11.0, depth=0.012, scale=40.0, thresh=0.15)
        for p in o.data.polygons: p.use_smooth = True
        if not any(m.type == "EDGE_SPLIT" for m in o.modifiers):
            es = o.modifiers.new("es", "EDGE_SPLIT"); es.split_angle = math.radians(40)
    assert rep > 100 and sil > 50, (rep, sil)
    print(f"farm reveal_chips: {rep} plaster verts, {sil} sill verts chipped")


def bounce_fills(room, dial_w=6.0, spine_w=8.0, note_w=(0.05, 0.04)):
    """Stand-ins for light the 20:30 window throws back off the sunlit sill, reveal and floor: two warm, soft, camera/glossy-invisible
    area lights aimed at the clock dial and into the bookcase under the window. No new visible source; they only lift what the
    real bounce would (the path tracer at preview sample counts under-resolves it). Placed from the scene objects, asserted."""
    Mi = room.matrix_world.inverted()
    def bbox(prefix):
        obs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(prefix) and not o.hide_render]
        assert obs, prefix
        pts = [Mi @ (o.matrix_world @ Vector(c)) for o in obs for c in o.bound_box]
        return Vector([min(p[k] for p in pts) for k in range(3)]), Vector([max(p[k] for p in pts) for k in range(3)])
    clo, chi = bbox("Clock_Body"); dial = Vector((chi.x, (clo.y + chi.y) / 2, 1.70))
    blo, bhi = bbox("BkUnder"); bk = Vector((bhi.x - 0.12, (blo.y + bhi.y) / 2, (blo.z + bhi.z) / 2))
    for nm, tgt, frm, size, w, spread in (("BounceDial", dial, dial + Vector((1.1, 0.12, 0.12)), (0.40, 0.30), dial_w, 30.0),
                                          ("BounceShelf", bk, bk + Vector((0.95, 0.0, -0.25)), (bhi.y - blo.y, 0.25), spine_w, 40.0)):
        ld = bpy.data.lights.new(nm, "AREA"); ld.shape, ld.size, ld.size_y = "RECTANGLE", size[0], size[1]
        ld.energy, ld.color, ld.spread = w, (1.0, 0.80, 0.62), __import__("math").radians(spread)
        o = bpy.data.objects.new(nm, ld); bpy.context.scene.collection.objects.link(o); o.parent = room
        o.location = frm; o.rotation_euler = (tgt - frm).to_track_quat("-Z", "Y").to_euler()
        o.visible_camera = o.visible_transmission = False
        o.visible_glossy = False   # a fill, not a source: on the dial it drew a specular sheet over the chapter ring
    # the two pinned to-do notes: sheet-sized frontal fills (20 x 26 cm, 12 deg) so the paper reads lit at every time of day, evenly, while the
    # cork around stays near its own light (cork <= 1.10x, paper >= 1.5x, corners >= 0.85x centre; scene/check_notes.py). Same at every key: static, like the fills above.
    notes = sorted((o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Note_") and not o.hide_render), key=lambda o: o.name)
    assert len(notes) == len(note_w), [o.name for o in notes]
    for o, w in zip(notes, note_w):
        c = sum((Mi @ (o.matrix_world @ Vector(v)) for v in o.bound_box), Vector()) / 8
        n = (Mi.to_3x3() @ o.matrix_world.to_3x3() @ sum((p.normal for p in o.data.polygons), Vector())).normalized()
        cam = Mi @ bpy.context.scene.camera.matrix_world.translation; n = n if n.dot(cam - c) > 0 else -n
        assert abs(n.z) < 0.2, n                                                    # a sheet on the wall: the fill faces it head-on, 1 m out
        frm = c + n * 1.0 + Vector((0.0, 0.0, 0.05))
        ld = bpy.data.lights.new(f"NoteFill_{o.name}", "AREA"); ld.shape, ld.size, ld.size_y = "RECTANGLE", 0.20, 0.26   # about the sheet (21.6 x 27.9 cm): even light, no centre pool
        ld.energy, ld.color, ld.spread = w, (1.0, 0.86, 0.72), math.radians(12.0)   # 20 deg spills onto the cork (x1.11)
        lo = bpy.data.objects.new(ld.name, ld); bpy.context.scene.collection.objects.link(lo); lo.parent = room
        lo.location = frm; lo.rotation_euler = (c - frm).to_track_quat("-Z", "Y").to_euler()
        lo.visible_camera = lo.visible_transmission = lo.visible_glossy = False
    print(f"farm bounce_fills: dial {dial_w} W, shelf {spine_w} W, notes {note_w} W")
