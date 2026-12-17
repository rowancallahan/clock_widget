"""Fruit on the under-window bookcase top (called by details.apply; D = the details module, its helpers are reused):
a shallow terracotta bowl glazed inside, holding a bunch of white table grapes (bought, July) and one apple; beside it a second apple
with a wedge cut out and the slice lying cut-face-down. Grape berries are settled one by one under gravity against the bowl, the apple
and each other, so nothing interpenetrates (asserted). Asserts only."""
import bmesh, bpy, math, random
from mathutils import Matrix, Vector

BOWL_R, BOWL_H = 0.105, 0.052
APPLE_R = 0.036


def z_in(r):
    """Inner glaze surface height above the bowl foot at radius r."""
    return 0.007 + (BOWL_H - 0.007) * max(0.0, (r - 0.045) / (BOWL_R - 0.006 - 0.045)) ** 1.6


def bowl(D, g):
    """One closed lathe: foot ring, unglazed outside, rounded rim, glazed inside (material by profile segment)."""
    out = [(0.0, 0.0), (0.045, 0.0), (0.047, 0.004), (0.043, 0.006), (0.060, 0.012), (0.085, 0.028), (0.100, 0.044), (BOWL_R, BOWL_H)]
    rim = [(BOWL_R - 0.002, BOWL_H + 0.002), (BOWL_R - 0.005, BOWL_H)]
    inner = [(r, z_in(r)) for r in (0.097, 0.090, 0.080, 0.070, 0.060, 0.050, 0.040, 0.020, 0.0)]
    prof = out + rim + inner
    nglaze = len(out) + 1                       # segments from here on are glazed (rim top onwards)
    seg = 48
    chip = {2: 0.6, 3: 1.0, 4: 0.8}                     # rim chip toward the camera: rim rings lowered and pulled in, bare clay
    rim_i = range(len(out) - 1, len(out) + 3)
    vs = []
    for i, (r, z) in enumerate(prof):
        for k in range(seg):
            c = chip.get(k, 0.0) if i in rim_i else 0.0
            rr, zz = r - 0.0015 * c, z - 0.0035 * c
            vs.append((rr * math.cos(2 * math.pi * k / seg), rr * math.sin(2 * math.pi * k / seg), zz))
    fs, mi = [], []
    for i in range(len(prof) - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            bare = i in rim_i and (k in chip or (k + 1) % seg in chip)
            fs.append((a, b, b + seg, a + seg)); mi.append(1 if i >= nglaze and not bare else 0)
    clay = D.M("Terracotta", (0.48, 0.22, 0.12), 0.85, patina=(0.36, 0.17, 0.10))
    glaze = D.M("HoneyGlaze", (0.55, 0.36, 0.10), 0.3, coat=0.4, patina=(0.42, 0.25, 0.06))
    gn = glaze.node_tree; gb = gn.nodes["Principled BSDF"]; gb.inputs["Coat Roughness"].default_value = 0.2
    tcg = gn.nodes.new("ShaderNodeTexCoord"); spg = gn.nodes.new("ShaderNodeSeparateXYZ"); gn.links.new(tcg.outputs["Object"], spg.inputs[0])
    pool = gn.nodes.new("ShaderNodeMapRange"); pool.inputs[1].default_value, pool.inputs[2].default_value = 0.032, 0.004; gn.links.new(spg.outputs["Z"], pool.inputs[0])
    pm = gn.nodes.new("ShaderNodeMix"); pm.data_type = "RGBA"; gn.links.new(pool.outputs[0], pm.inputs[0])
    gn.links.new(gb.inputs["Base Color"].links[0].from_socket, pm.inputs[6]); pm.inputs[7].default_value = (0.36, 0.19, 0.04, 1)   # glaze pooled deep in the well
    gn.links.new(pm.outputs[2], gb.inputs["Base Color"])
    o = D.mesh("Det_FruitBowl", vs, fs, clay, g, smooth=True)
    o.data.materials.append(glaze)
    for p, m in zip(o.data.polygons, mi):
        p.material_index = m
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free()
    return o


def skin_mat(D):
    """Apple skin: yellow-green ground, red blush in vertical streaks, pale lenticel dots, waxy coat; a soft brown bruise patch."""
    m = D.M("AppleSkin", (0.55, 0.48, 0.12), 0.38, coat=0.35)
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]; L = nt.links.new; N = nt.nodes.new
    tc = N("ShaderNodeTexCoord")
    mp = N("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (22.0, 22.0, 3.0); L(tc.outputs["Object"], mp.inputs[0])
    st = N("ShaderNodeTexNoise"); st.inputs["Scale"].default_value = 3.0; st.inputs["Detail"].default_value = 6; L(mp.outputs[0], st.inputs["Vector"])
    blush = N("ShaderNodeTexNoise"); blush.inputs["Scale"].default_value = 18.0; L(tc.outputs["Object"], blush.inputs["Vector"])
    mx = N("ShaderNodeMath"); mx.operation = "MULTIPLY"; L(st.outputs["Fac"], mx.inputs[0]); L(blush.outputs["Fac"], mx.inputs[1])
    mr = N("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = 0.16, 0.34; L(mx.outputs[0], mr.inputs[0])
    c1 = N("ShaderNodeMix"); c1.data_type = "RGBA"; L(mr.outputs[0], c1.inputs[0])
    c1.inputs[6].default_value = (0.55, 0.48, 0.12, 1); c1.inputs[7].default_value = (0.42, 0.05, 0.035, 1)
    vo = N("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 260.0; L(tc.outputs["Object"], vo.inputs["Vector"])
    dots = N("ShaderNodeMapRange"); dots.inputs[1].default_value, dots.inputs[2].default_value, dots.inputs[3].default_value, dots.inputs[4].default_value = 0.10, 0.07, 0.0, 1.0   # 0.3-0.5 mm
    L(vo.outputs["Distance"], dots.inputs[0])
    c2 = N("ShaderNodeMix"); c2.data_type = "RGBA"; L(dots.outputs[0], c2.inputs[0]); L(c1.outputs[2], c2.inputs[6]); c2.inputs[7].default_value = (0.60, 0.48, 0.28, 1)   # matte tan lenticels
    # bruise: distance from a point on the skin in object space (on the side facing +x, slightly low)
    vm = N("ShaderNodeVectorMath"); vm.operation = "DISTANCE"; vm.inputs[1].default_value = (APPLE_R * 0.9, -APPLE_R * 0.25, -0.004)
    L(tc.outputs["Object"], vm.inputs[0])
    br = N("ShaderNodeMapRange"); br.inputs[1].default_value, br.inputs[2].default_value = 0.013, 0.006; L(vm.outputs["Value"], br.inputs[0])
    c3 = N("ShaderNodeMix"); c3.data_type = "RGBA"; L(br.outputs[0], c3.inputs[0]); L(c2.outputs[2], c3.inputs[6]); c3.inputs[7].default_value = (0.16, 0.07, 0.03, 1)
    L(c3.outputs[2], b.inputs["Base Color"])
    rr = N("ShaderNodeMapRange"); rr.inputs[3].default_value, rr.inputs[4].default_value = 0.38, 0.7; L(br.outputs[0], rr.inputs[0])
    dr = N("ShaderNodeMapRange"); dr.inputs[3].default_value, dr.inputs[4].default_value = 0.0, 0.95; L(dots.outputs[0], dr.inputs[0])
    mxr = N("ShaderNodeMath"); mxr.operation = "MAXIMUM"; L(rr.outputs[0], mxr.inputs[0]); L(dr.outputs[0], mxr.inputs[1]); L(mxr.outputs[0], b.inputs["Roughness"])
    cw = N("ShaderNodeMapRange"); cw.inputs[3].default_value, cw.inputs[4].default_value = 0.35, 0.0; L(dots.outputs[0], cw.inputs[0]); L(cw.outputs[0], b.inputs["Coat Weight"])   # no waxy gloss on a lenticel
    return m


def apple_mesh(name, seed):
    """Imperfect apple: squashed sphere, 5 faint lobes toward the calyx, a stem cavity, a calyx dimple, ±4 % asymmetry."""
    rnd = random.Random(seed)
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=APPLE_R)
    ph0 = rnd.uniform(0, 6.28)
    for v in bm.verts:
        x, y, z = v.co; r = math.hypot(x, y); th = math.atan2(y, x); t = z / APPLE_R   # -1 bottom .. 1 top
        k = 1.0 + 0.04 * math.cos(th - ph0) + 0.025 * math.cos(5 * th) * max(0.0, -t) + 0.06 * (1 - t * t)
        v.co.x, v.co.y = x * k, y * k
        v.co.z = z * 0.86 - 0.011 * math.exp(-(r / 0.012) ** 2) * (1 if t > 0 else 0.45)   # cavity top, calyx dimple below
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    zmin = min(v.co.z for v in me.vertices)
    me.transform(Matrix.Translation((0, 0, -zmin)))   # sits on z = 0
    return me


def stem(D, name, base, g, rnd):
    wood = D.M("AppleStem", (0.18, 0.11, 0.05), 0.7)
    a = Vector(base)
    pts = [tuple(a + Vector((0.002 * t * t + rnd.uniform(-0.0003, 0.0003), 0.001 * t, 0.018 * t))) for t in [i / 6 for i in range(7)]]
    D.tube(name, pts, 0.0014, wood, g, res=1)


def cut_apple(D, g, skin, flesh, rnd):
    """Apple with a 40-degree wedge removed toward +x (the camera) and the wedge lying beside it, cut face down."""
    me = apple_mesh("Det_AppleCut", 11)
    ztop = max(v.co.z for v in me.vertices)
    ap = D.reg(D.B.new_obj("Det_AppleCut", me, g)); ap.data.materials.append(skin)
    h = 0.2; a = math.radians(22.5)   # a 1/8 wedge (45 deg); the gap in the apple is the same cutter
    cv = [(-0.004, 0, -h), (0.2 * math.cos(a), 0.2 * math.sin(a), -h), (0.2 * math.cos(a), -0.2 * math.sin(a), -h),
          (-0.004, 0, h), (0.2 * math.cos(a), 0.2 * math.sin(a), h), (0.2 * math.cos(a), -0.2 * math.sin(a), h)]
    cf = [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)]
    cut = D.B.new_obj("Det_Cutter", D.B.mesh_from("Det_Cutter", cv, cf), g); cut.data.materials.append(flesh)
    bm = bmesh.new(); bm.from_mesh(cut.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(cut.data); bm.free()
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for op, obj in (("INTERSECT", "slice"), ("DIFFERENCE", "apple")):
        tmp = D.B.new_obj("Det_Tmp", ap.data.copy(), g)
        md = tmp.modifiers.new("b", "BOOLEAN"); md.object = cut; md.operation = op; md.solver = "EXACT"; md.material_mode = "TRANSFER"
        dg.update()
        out[obj] = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
        bpy.data.objects.remove(tmp)
    bpy.data.objects.remove(cut)
    assert len(out["slice"].polygons) > 20 and len(out["apple"].polygons) > len(me.polygons) // 2, "boolean failed"
    ap.data = out["apple"]
    stem(D, "Det_AppleCutStem", (0, 0, ztop - 0.012), g, rnd)
    sl = out["slice"]
    Tr = Matrix.Rotation(math.radians(90), 4, "Y")   # skin (+x) down, core edge up: lying on its skin, both cut faces showing
    zmin = min((Tr @ v.co).z for v in sl.vertices)
    so = D.reg(D.B.new_obj("Det_AppleSlice", sl, g))
    so.matrix_basis = Matrix.Translation((0.075, -0.06, 0.0)) @ Matrix.Rotation(math.radians(70), 4, "Z") @ Matrix.Translation((0, 0, -zmin)) @ Tr
    zc = 0.031
    pl = lambda ang, rs, dz_: Vector((rs * math.cos(ang), rs * math.sin(ang), zc + dz_))
    seeds(D, ap, [(pl(-a, 0.0062, -0.004), -a)], "Det_AppleSeed")   # one pip per face: two side by side read as eyes
    seeds(D, so, [(pl(a, 0.0066, -0.001), a)], "Det_SliceSeed")
    av = [v.co for v in ap.data.vertices][::3]
    gap = min((so.matrix_basis @ v.co - a_).length for v in sl.vertices for a_ in av)
    assert gap > 0.002, f"slice touches the cut apple (gap {gap:.4f})"
    return ap, so


def _seg_dist(p, a, b):
    ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-12)))
    return (p - (a + ab * t)).length


def _support_free(p, r, apos, ar):
    """Berry sphere (centre p, radius r) clear of the bowl (glaze + rim wall) and the bowl apple."""
    rho = math.hypot(p.x, p.y)
    if rho > BOWL_R - 0.006 - r * 0.6 and p.z < BOWL_H + r:
        return False
    if p.z - r < z_in(min(rho + r * 0.5, BOWL_R)) + 0.0006:
        return False
    return (p - (apos + Vector((0, 0, 0.031)))).length >= ar + r + 0.001


def _curves(D, name, polys, mat, parent):
    """One curve object, one spline per (points, r0, r1) with radius tapering r0 -> r1."""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.001; cu.bevel_resolution = 1; cu.use_fill_caps = True
    for pts, r0, r1 in polys:
        sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
        for i, (pt, q) in enumerate(zip(sp.points, pts)):
            pt.co = (*q, 1.0); pt.radius = (r0 + (r1 - r0) * i / max(1, len(pts) - 1)) / 0.001
    o = D.reg(D.B.new_obj(name, cu, parent)); cu.materials.append(mat)
    return o


def grape_mat(D):
    """White table grape: translucent (SSS 6/4.5/2.5 mm + a little transmission) so the backlit side glows; whitish bloom at grazing
    angles (sheen + soft coat); per-berry roughness 0.35-0.5 and tint from green-yellow through yellow to a few amber berries."""
    m = D.M("GrapeWhite", (0.58, 0.66, 0.28), 0.42, coat=0.35, sheen=0.7, trans=0.12)
    b = m.node_tree.nodes["Principled BSDF"]; nt = m.node_tree; L = nt.links.new
    b.inputs["Coat Roughness"].default_value = 0.3; b.inputs["Sheen Tint"].default_value = (0.95, 0.97, 1.0, 1); b.inputs["Sheen Roughness"].default_value = 0.35
    b.inputs["Subsurface Weight"].default_value = 1.0; b.inputs["Subsurface Radius"].default_value = (0.006, 0.0045, 0.0025); b.inputs["Subsurface Scale"].default_value = 1.0
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    ramp = nt.nodes.new("ShaderNodeValToRGB"); L(oi.outputs["Random"], ramp.inputs[0]); el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (0.54, 0.66, 0.24, 1); el[1].position, el[1].color = 0.62, (0.72, 0.68, 0.24, 1)
    e = el.new(0.86); e.color = (0.76, 0.62, 0.20, 1); e = el.new(0.97); e.color = (0.74, 0.50, 0.14, 1)   # a few amber
    L(ramp.outputs["Color"], b.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMapRange"); rr.inputs[3].default_value, rr.inputs[4].default_value = 0.35, 0.5; L(oi.outputs["Random"], rr.inputs[0]); L(rr.outputs[0], b.inputs["Roughness"])
    return m


def _rdir(a, b, d, n):
    """Ellipsoid (half-length a along d, half-width b) 'radius' toward unit direction n (near-spherical approximation)."""
    c = min(1.0, abs(d.dot(n)))
    return 1.0 / math.sqrt(c * c / (a * a) + (1 - c * c) / (b * b))


def _gap(p, q):
    v = q["c"] - p["c"]; L = v.length; n = v / L
    return L - _rdir(p["a"], p["b"], p["d"], n) - _rdir(q["a"], q["b"], q["d"], -n)


def grape_bunch(D, g, rnd, apos, ar):
    """Compact conical bunch of white table grapes lying on its side in the bowl.
    Structure: tapered main rachis + short shoulder laterals; every berry hangs on a 4-8 mm pedicel. Berries are packed best-of-K so
    neighbours touch; the bunch is dropped, then slumps section by section to follow the bowl, then each berry swings on its pedicel.
    Asserted: no interpenetration (berries, rachis, bowl, apple), >= 70 % of berries have a neighbour within 1 mm, >= 8 berries rest on
    the bowl/apple, envelope <= 1.6x the berry cluster box, peduncle <= 25 mm and resting on the rim."""
    Z = Vector((0, 0, 1)); APC = apos + Vector((0, 0, 0.031))
    S, E = Vector((-0.024, 0.084, 0.10)), Vector((-0.036, -0.044, 0.10))   # shoulder near the +y rim, tip toward the bowl centre
    ax = (E - S).normalized(); u = ax.cross(Z).normalized(); w = u.cross(ax)

    def attempt(rnd):
        NM = 13
        main = [S + (E - S) * (i / (NM - 1)) for i in range(NM)]
        for i, q in enumerate(main):   # the stalk follows the bowl curve at a constant height so the bunch underside conforms to it
            main[i] = Vector((q.x, q.y, z_in(min(math.hypot(q.x, q.y), BOWL_R)) + 0.026))
        rad_main = [0.0018 - 0.001 * i / (NM - 1) for i in range(NM)]
        segs = [(main[i], main[i + 1], i) for i in range(NM - 1)]            # (p, q, section = main point index)
        lats = []
        pc = (main[0], main[0] - ax * 0.022 + Z * 0.006, 0)                          # corridor kept free for the peduncle
        segs.append(pc)
        for i in range(1, 6):                                                      # shoulder laterals, 2-8 mm
            t = i / (NM - 1)
            for k in range(3):
                th = rnd.uniform(0, 6.283) + k * 2.09
                dl = (u * math.cos(th) + w * math.sin(th) + ax * 0.5).normalized()
                L = 0.008 * (1 - t / 0.45) + 0.002
                lats.append((main[i], main[i] + dl * L, i)); segs.append(lats[-1])
        bases = [(main[i] + (main[i + 1] - main[i]) * f, (main[i + 1] - main[i]).normalized(), i, i / (NM - 1)) for i in range(NM - 1) for f in (0.0, 0.3)]
        bases += [(q, (q - p).normalized(), sec, 0.2) for p, q, sec in lats] + [((p + q) / 2, (q - p).normalized(), sec, 0.2) for p, q, sec in lats]
        berries = []
        def valid(nb, own=None):
            if not _support_free(nb["c"], nb["a"], apos, ar):
                return False
            for q in berries:
                if q is not own and _gap(nb, q) < 0.0002:
                    return False
            for p0, p1, _ in segs:
                if _seg_dist(nb["c"], p0, p1) < nb["a"] + 0.0012 and _seg_dist(nb["base"], p0, p1) > 1e-6:
                    return False
            att = nb["c"] - nb["d"] * nb["a"]
            for s_ in (0.25, 0.5, 0.75):                                          # pedicel clear of other berries
                m = nb["base"] + (att - nb["base"]) * s_
                if any(q is not own and (m - q["c"]).length < q["b"] + 0.0006 for q in berries):
                    return False
            return True
        fails = 0
        while fails < 60 and len(berries) < 70:
            best = None
            for _ in range(40):
                base, tan, sec, t = bases[rnd.randrange(len(bases))]
                d = Vector([rnd.gauss(0, 1) for _ in range(3)]); d -= tan * d.dot(tan) * 0.7; d.normalize()
                a = rnd.uniform(0.0078, 0.0105) * (1 - 0.15 * t); shr = rnd.random() < 0.05
                if shr: a *= 0.62
                p = rnd.uniform(0.004, 0.008)
                nb = dict(c=base + d * (p + a), a=a, b=a * (0.85 if not shr else 0.75), d=d, base=base.copy(), sec=sec, shr=shr)
                if not valid(nb):
                    continue
                gmin = min((_gap(nb, q) for q in berries), default=0.0)
                score = gmin + 0.15 * (nb["c"] - (base - tan * tan.dot(base - main[0]))).length * 0   # tightest fit to a neighbour
                if best is None or score < best[0]:
                    best = (score, nb)
            if best is None:
                fails += 1; continue
            berries.append(best[1]); fails = 0
        # rigid drop, then section-wise slump (rachis bends at most 6 mm per segment), then per-berry swing on the pedicel
        def sup_ok(nb):
            return _support_free(nb["c"], nb["a"], apos, ar)
        def pt_ok(q):
            return q.z > z_in(min(math.hypot(q.x, q.y), BOWL_R)) + 0.0025 and (q - APC).length > ar + 0.003
        def shift(sec_set, dz):
            off = Vector((0, 0, dz))
            for i in range(NM):
                if i in sec_set: main[i] = main[i] + off   # never in place: vectors are shared with laterals and bases
            for j, (p, q, sec) in enumerate(lats):
                if sec in sec_set: lats[j] = (p + off, q + off, sec)
            for nb in berries:
                if nb["sec"] in sec_set: nb["c"] = nb["c"] + off; nb["base"] = nb["base"] + off
        def rebuild():
            segs[:] = [(main[i], main[i + 1], i) for i in range(NM - 1)] + lats + [(main[0], main[0] - ax * 0.022 + Z * 0.006, 0)]
            for nb in berries:   # bases ride with their section; re-anchor to the moved structure
                pass
        allsec = set(range(NM))
        def rach_ok():
            return all(_seg_dist(nb["c"], p0, p1) >= nb["a"] + 0.0009 for nb in berries for p0, p1, _ in segs if _seg_dist(nb["base"], p0, p1) > 0.0035)
        while True:
            shift(allsec, -0.001)
            rebuild()
            if all(sup_ok(nb) for nb in berries) and all(pt_ok(q) for q in main + [q for _, q, _ in lats]):
                continue
            shift(allsec, 0.001); rebuild(); break
        for _ in range(30):
            moved = False
            for sec in sorted(allsec):
                shift({sec}, -0.0005); rebuild()
                okk = all(sup_ok(nb) for nb in berries if nb["sec"] == sec) and all(pt_ok(q) for q in main + [q for _, q, _ in lats]) \
                      and all(abs(main[i + 1].z - main[i].z) < 0.005 for i in range(NM - 1)) \
                      and all(_gap(p, q) >= 0.0002 for p in berries if p["sec"] == sec for q in berries if q["sec"] != sec) and rach_ok()
                if okk:
                    moved = True
                else:
                    shift({sec}, 0.0005); rebuild()
            if not moved:
                break
        # main points moved by section; berry bases were moved with them; laterals too. Per-berry swing (pedicel 4-8 mm):
        steps = [Vector(v).normalized() * 0.0005 for v in ((0, 0, -1), (*(u * 0.8).xy, -1), (*(-u * 0.8).xy, -1), (*(ax * 0.6).xy, -1), (*(-ax * 0.6).xy, -1))]
        for _pass in range(3):   # berries swing (down, or down and sideways) on their 4-8 mm pedicels until they rest
            for nb in sorted(berries, key=lambda q: q["c"].z):
                for _ in range(40):
                    moved = False
                    for st_ in steps:
                        v = nb["c"] + st_ - nb["base"]
                        p = max(0.004, min(0.008, v.length - nb["a"])); d = v.normalized()
                        cand = dict(nb, c=nb["base"] + d * (p + nb["a"]), d=d)
                        if cand["c"].z < nb["c"].z - 1e-5 and sup_ok(cand) and valid(cand, own=nb):
                            nb.update(cand); moved = True; break
                    if not moved:
                        break
        rest = sum(1 for nb in berries if not _support_free(nb["c"] - Vector((0, 0, 0.0015)), nb["a"], apos, ar))
        near = [min(_gap(p, q) for q in berries if q is not p) for p in berries]
        tight = sum(1 for x in near if x <= 0.001) / len(berries)
        okall = rach_ok() and all(pt_ok(q) for q in main + [q for _, q, _ in lats])
        return (rest if okall else -1), tight, (main, rad_main, lats, berries), peduncle(main, berries)

    def peduncle(main, berries):
        """From the shoulder up onto the rim top (resting on it) and just past it: (ok, rim point, end point, length)."""
        s0 = main[0]; ang = math.atan2(s0.y, s0.x)
        rim = Vector(((BOWL_R - 0.002) * math.cos(ang), (BOWL_R - 0.002) * math.sin(ang), BOWL_H + 0.002 + 0.0021))
        out = rim + Vector((math.cos(ang), math.sin(ang), 0)) * 0.003 + Vector((0, 0, -0.0008))
        L = (rim - s0).length + (out - rim).length
        ok = L <= 0.025
        for t in [i / 10 for i in range(1, 10)]:
            q = s0 + (rim - s0) * t
            ok = ok and q.z > min(z_in(min(math.hypot(q.x, q.y), BOWL_R)), BOWL_H + 0.002) + 0.0022 and all((q - nb["c"]).length > nb["a"] + 0.0022 for nb in berries)
        return ok, rim, out, L

    best = None
    for k in range(20):
        rest, tight, st, pdn = attempt(random.Random(rnd.random()))
        print(f"fruit: bunch try {k}: {len(st[3])} berries, rest {rest}, tight {tight:.2f}, peduncle ok {pdn[0]} {pdn[3] * 1000:.0f} mm", flush=True)
        if rest >= 8 and tight >= 0.70 and pdn[0]:
            best = st; break
    assert best is not None, "no compact bunch layout met rest >= 8, tight >= 70 % and a <= 25 mm peduncle on the rim"
    main, rad_main, lats, berries = best
    _, rim, out, ped_len = pdn
    s0 = main[0]
    assert ped_len <= 0.025, f"peduncle {ped_len * 1000:.0f} mm > 25 mm"
    assert abs((rim.z - 0.0021) - (BOWL_H + 0.002)) < 0.0005, "peduncle not resting on the rim"
    for t in [i / 10 for i in range(1, 10)]:
        q = s0 + (rim - s0) * t
        assert q.z > min(z_in(min(math.hypot(q.x, q.y), BOWL_R)), BOWL_H + 0.002) + 0.0022, f"peduncle dips into the bowl at {tuple(round(c, 3) for c in q)}"
        assert all((q - nb["c"]).length > nb["a"] + 0.0022 for nb in berries), "peduncle runs through a berry"
    # envelope check
    bpts = [nb["c"] + Vector((sx, sy, sz)) * nb["a"] for nb in berries for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    apts = bpts + main + [q for _, q, _ in lats] + [rim, out]
    vol = lambda P: (max(p.x for p in P) - min(p.x for p in P)) * (max(p.y for p in P) - min(p.y for p in P)) * (max(p.z for p in P) - min(p.z for p in P))
    assert vol(apts) <= 1.6 * vol(bpts), f"bunch envelope {vol(apts) / vol(bpts):.2f}x the berry box"
    # final no-interpenetration check over the settled bunch
    for i, p in enumerate(berries):
        assert _support_free(p["c"], p["a"], apos, ar), "berry inside the bowl/apple"
        for q in berries[i + 1:]:
            assert _gap(p, q) >= 0.0001, f"berries overlap ({_gap(p, q) * 1000:.2f} mm)"
        segs_ = [(main[k], main[k + 1]) for k in range(len(main) - 1)] + [(a_, b_) for a_, b_, _ in lats]
        assert all(_seg_dist(p["c"], s0, s1) >= p["a"] + 0.0008 for s0, s1 in segs_ if _seg_dist(p["base"], s0, s1) > 0.0035), "rachis runs through a berry"
    top_b = max(nb["c"].z + nb["a"] for nb in berries)
    assert max(p.z for p in main + [q for _, q, _ in lats]) < top_b + 0.005, "rachis stands up"
    # build
    grape, dry = grape_mat(D), D.M("GrapeDry", (0.42, 0.32, 0.10), 0.6, sheen=0.2)
    stalk = D.M("GrapeStalk", (0.26, 0.24, 0.10), 0.7, patina=(0.22, 0.15, 0.07))
    polys = [([tuple(p) for p in [out, rim] + main], 0.0021, 0.0008)] + [([tuple(p), tuple(q)], 0.0010, 0.0007) for p, q, _ in lats]
    for i, nb in enumerate(berries):
        o = D.ball(f"Det_Grape{i}", tuple(nb["c"]), nb["b"], dry if nb["shr"] else grape, g, sub=3, sz=nb["a"] / nb["b"])
        o.rotation_euler = nb["d"].to_track_quat("Z", "Y").to_euler()
        att = nb["c"] - nb["d"] * nb["a"] * 0.97
        polys.append(([tuple(nb["base"]), tuple((nb["base"] + att) / 2), tuple(att)], 0.0006, 0.0011))
    _curves(D, "Det_GrapeRachis", polys, stalk, g)
    print(f"fruit: bunch {len(berries)} berries, peduncle {ped_len * 1000:.0f} mm", flush=True)
    return [(nb["c"], nb["a"]) for nb in berries]


def flesh_mat(D, zc=0.031):
    """Cut apple flesh (object coords: z = apple axis): cream, translucent; core outline + 5-lobed seed cavity (star in plan), faint
    vascular ring, tan oxidation toward the skin; moist (roughness 0.25)."""
    m = D.M("AppleFlesh", (0.88, 0.78, 0.50), 0.15, coat=0.4)   # wet cut face
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]; L = nt.links.new; N = nt.nodes.new
    b.inputs["Subsurface Weight"].default_value = 0.3; b.inputs["Subsurface Radius"].default_value = (0.003, 0.0025, 0.0015); b.inputs["Subsurface Scale"].default_value = 1.0
    tc = N("ShaderNodeTexCoord"); sp = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sp.inputs[0])
    def op(o, x, y=None, c=None):
        n = N("ShaderNodeMath"); n.operation = o
        for i, v in enumerate((x, y, c)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: L(v, n.inputs[i])
        return n.outputs[0]
    def mr(x, a, b_, c=0.0, d=1.0):
        n = N("ShaderNodeMapRange"); n.inputs[1].default_value, n.inputs[2].default_value, n.inputs[3].default_value, n.inputs[4].default_value = a, b_, c, d
        L(x, n.inputs[0]); return n.outputs[0]
    x, y, z = sp.outputs["X"], sp.outputs["Y"], sp.outputs["Z"]
    r = op("SQRT", op("ADD", op("MULTIPLY", x, x), op("MULTIPLY", y, y)))
    dz = op("SUBTRACT", z, zc)
    ell = lambda rx, rz: op("SQRT", op("ADD", op("POWER", op("DIVIDE", r, rx), 2.0), op("POWER", op("DIVIDE", dz, rz), 2.0)))
    e1, e2 = ell(0.010, 0.015), ell(0.021, 0.027)
    th = op("ARCTAN2", y, x)
    # seed cavities: 5 almond-shaped locules round the axis (a star in plan); a lengthwise cut shows them as almonds beside the core
    lob = op("MAXIMUM", op("COSINE", op("MULTIPLY", th, 5.0)), 0.0)
    loc = op("SQRT", op("ADD", op("POWER", op("DIVIDE", op("SUBTRACT", r, 0.0055), op("ADD", 0.0016, op("MULTIPLY", 0.0018, lob))), 2.0), op("POWER", op("DIVIDE", dz, 0.0095), 2.0)))
    star = mr(loc, 1.0, 0.85)
    core_line = mr(op("ABSOLUTE", op("SUBTRACT", e1, 1.0)), 0.10, 0.0)
    vasc = mr(op("ABSOLUTE", op("SUBTRACT", e2, 1.0)), 0.05, 0.0)
    tan = mr(r, 0.018, 0.038)
    col = (0.88, 0.78, 0.50, 1)
    wall = mr(op("ABSOLUTE", op("SUBTRACT", loc, 1.0)), 0.18, 0.0)   # locule wall: a dark brown rim round each cavity
    for f, c2, k in ((mr(e1, 1.0, 0.9), (0.74, 0.74, 0.44, 1), 0.9), (core_line, (0.40, 0.40, 0.18, 1), 0.95), (vasc, (0.58, 0.58, 0.30, 1), 0.85),
                     (star, (0.58, 0.46, 0.27, 1), 0.9), (wall, (0.36, 0.24, 0.12, 1), 0.9), (tan, (0.70, 0.52, 0.28, 1), 0.85)):
        mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; L(op("MULTIPLY", f, k), mx.inputs[0])
        if isinstance(col, tuple): mx.inputs[6].default_value = col
        else: L(col, mx.inputs[6])
        mx.inputs[7].default_value = c2; col = mx.outputs[2]
    L(col, b.inputs["Base Color"])
    return m


def seeds(D, parent, places, name):
    """Brown apple pips half-exposed on a cut face: places = [(point, plane angle)] in apple object coords."""
    sm = D.M("AppleSeed", (0.08, 0.035, 0.015), 0.3, coat=0.5)
    for i, (p, ang) in enumerate(places):
        o = D.ball(f"{name}{i}", tuple(p), 0.0022, sm, parent, sub=2, sz=1.6)   # 7 mm pip
        o.scale = (1.0, 0.62, 1.0); o.rotation_euler = (0.0, 0.25 if i % 2 else -0.2, ang)


def apply(D):
    rnd = random.Random(1974)
    # bowl on the bookcase top: all four rim points must sit on the same top board, with a clear 0.25 m above
    cx, cy = -1.465, -0.30
    z0, nm = D.top(cx, cy, 0.715)
    for dx, dy in ((BOWL_R, 0), (-BOWL_R, 0), (0, BOWL_R), (0, -BOWL_R), (0.01, 0.215), (0.06, 0.25), (-0.035, 0.24)):
        zz, nn = D.top(cx + dx, cy + dy, 0.715)
        assert abs(zz - z0) < 0.002, f"fruit spot not flat at ({dx}, {dy}): {nn} {zz:.3f} vs {nm} {z0:.3f}"
        up = D.cast((cx + dx, cy + dy, z0 + 0.01), (0, 0, 1))[0].z - z0
        assert up > 0.25, f"no headroom above the fruit at ({dx}, {dy}): {up:.3f}"
    g = D.group("Det_Fruit", (cx, cy, z0 + 0.0002))
    bowl(D, g)
    skin = skin_mat(D)
    flesh = flesh_mat(D)
    # apple in the bowl, resting on the glaze toward -y
    ar = 0.043; apos = Vector((0.030, -0.020, z_in(0.036) + 0.0015))
    a1 = D.reg(D.B.new_obj("Det_AppleBowl", apple_mesh("Det_AppleBowl", 5), g, tuple(apos), (0.06, -0.04, 0.6)))
    a1.data.materials.append(skin)
    stem(D, "Det_AppleBowlStem", tuple(Vector(apos) + Vector((0.003, 0.01, 0.052))), g, rnd)
    placed = grape_bunch(D, g, rnd, apos, ar)
    # the cut apple + slice beside the bowl, toward the window-wall end of the shelf
    ac = D.group("Det_AppleCutGrp", (cx + 0.01, cy + 0.215, z0), math.radians(-10))
    cut_apple(D, ac, skin, flesh, rnd)
    # exact no-interpenetration checks (bowl-group local): apple skin above the glaze, berries clear of the apple skin
    bm_ = a1.matrix_basis
    av = [bm_ @ v.co for v in a1.data.vertices]
    bad = [v for v in av if v.z < z_in(min(math.hypot(v.x, v.y), BOWL_R)) - 0.0005]
    assert not bad, f"bowl apple pokes through the glaze at {len(bad)} vertices"
    for p, r in placed:
        dmin = min((p - v).length for v in av)
        assert dmin > r * 0.98, f"grape at {tuple(round(c, 3) for c in p)} intersects the apple ({dmin:.4f} < {r:.4f})"
    print(f"fruit: grapes resting on bowl/apple: {sum(1 for p, r in placed if not _support_free(p - Vector((0, 0, 0.0015)), r, apos, ar))}")
    print(f"fruit: bowl + {len(placed)} grapes + 2 apples + slice")
