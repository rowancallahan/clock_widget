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


def grape_bunch(D, g, rnd, apos, ar):
    """Branched bunch lying in the bowl: main rachis (shoulder -> tip) with tapered laterals, every berry on its own pedicel.
    Berries are ovals 15-22 mm long (+-15 %, a few shrivelled). The whole bunch is dropped rigidly onto the bowl/apple, then each
    berry sags along gravity (up to 7 mm, its pedicel bending) until it rests. Collision spheres use the berry half-length."""
    def attempt(rnd):
        Z = Vector((0, 0, 1))
        A, T = Vector((-0.022, 0.068, 0.11)), Vector((-0.036, -0.066, 0.11))   # lies on its side across the camera view, shoulder toward the +y rim
        ax = (T - A).normalized(); u = ax.cross(Z).normalized(); w = u.cross(ax)
        main = [A + (T - A) * t + w * 0.004 * math.sin(t * 3) for t in [i / 12 for i in range(13)]]
        segs = [(main[i], main[i + 1]) for i in range(12)]
        lats, berries = [], []   # berries: [centre, half-length a, half-width b, lateral tip, shrivelled]
        def ok(c, a, own):
            return all((c - q[0]).length >= a + q[1] + 0.0004 for q in berries) and \
                   all(_seg_dist(c, s0, s1) >= a + 0.0012 for k, (s0, s1) in enumerate(segs) if k != own)
        for i in range(13):
            t = 0.04 + 0.9 * i / 12
            base = A + (T - A) * t + w * 0.004 * math.sin(t * 3)
            L = 0.022 * (1 - t) ** 0.9 + 0.004                       # shoulders wide, tip narrow
            for j in range(4 if t < 0.5 else 3):
                th = rnd.uniform(0, 6.283)
                d = (u * math.cos(th) + w * math.sin(th) * 0.8 - Z * 0.25 + ax * 0.45).normalized()   # laterals droop
                lt = base + d * L
                segs.append((base, lt)); own = len(segs) - 1; lats.append((base, lt))
                for k in range(rnd.randint(2, 4)):
                    a = rnd.uniform(0.0075, 0.011) * (1 - 0.12 * t); shr = rnd.random() < 0.07
                    if shr: a *= 0.62
                    for _ in range(8):   # a few pedicel directions until one has room
                        pd = (d + Vector([rnd.uniform(-0.9, 0.9) for _ in range(3)])).normalized()
                        c = lt + pd * (0.004 + a)
                        if ok(c, a, own):
                            berries.append([c, a, a * (0.80 if not shr else 0.70), lt, shr]); break
        assert len(berries) >= 30, len(berries)
        pts = [p for s0, s1 in segs for p in (s0, s1, (s0 + s1) / 2)]
        def rigid_ok(dz):
            off = Vector((0, 0, dz))
            if not all(_support_free(c + off, a, apos, ar) for c, a, _, _, _ in berries):
                return False
            return all(q.z + dz > z_in(min(math.hypot(q.x, q.y), BOWL_R)) + 0.002 and (q + off - (apos + Vector((0, 0, 0.031)))).length > ar + 0.003 for q in pts)
        dz = 0.0
        while rigid_ok(dz - 0.001):
            dz -= 0.001
        assert dz < -0.01, "bunch did not drop"
        off = Vector((0, 0, dz))
        main = [p + off for p in main]; lats = [(a_ + off, b_ + off) for a_, b_ in lats]; segs = [(a_ + off, b_ + off) for a_, b_ in segs]
        for bb in berries:
            bb[0] += off; bb[3] += off
        # per-berry sag along gravity: pedicels bend, berries settle onto the bowl/apple/each other
        for bb in sorted(berries, key=lambda q: q[0].z):
            c, a = bb[0], bb[1]
            Lp = (c - bb[3]).length
            for _ in range(40):   # swing on the pedicel (fixed length, may stretch 3 mm) until the berry rests
                n = c - Vector((0, 0, 0.0006))
                n = bb[3] + (n - bb[3]).normalized() * min(Lp + 0.003, (n - bb[3]).length)
                if (c - n).length < 1e-5 or not _support_free(n, a, apos, ar):
                    break
                if not all((n - q[0]).length >= a + q[1] + 0.0004 for q in berries if q is not bb):
                    break
                if not all(_seg_dist(n, s0, s1) >= a + 0.0012 for s0, s1 in segs if (s1 - bb[3]).length > 1e-9):
                    break
                c = n
            bb[0] = c
        rest = [bb for bb in berries if not _support_free(bb[0] - Vector((0, 0, 0.0015)), bb[1], apos, ar)]
        return len(rest), (Z, ax, main, segs, lats, berries)
    # several bunch layouts (seeds); keep the first that rests on >= 3 berries (a stable 3-point support on the bowl/apple)
    for k in range(16):
        nrest, st = attempt(random.Random(rnd.random()))
        if nrest >= 3:
            break
    assert nrest >= 3, f"no bunch layout rests on 3 berries (best try {nrest})"
    Z, ax, main, segs, lats, berries = st
    grape, dry = grape_mat(D), D.M("GrapeDry", (0.42, 0.32, 0.10), 0.6, sheen=0.2)
    stalk = D.M("GrapeStalk", (0.26, 0.24, 0.10), 0.7, patina=(0.22, 0.15, 0.07))
    peds = []
    for i, (c, a, b, lt, shr) in enumerate(berries):
        dirv = (c - lt).normalized()
        o = D.ball(f"Det_Grape{i}", tuple(c), b, dry if shr else grape, g, sub=3, sz=a / b)
        o.rotation_euler = dirv.to_track_quat("Z", "Y").to_euler()
        att = c - dirv * a * 0.97
        peds.append(([tuple(lt), tuple(lt + (att - lt) * 0.5 + Vector((0, 0, 0.0008))), tuple(att)], 0.0006, 0.0011))   # flared brown-green receptacle at the berry
    # peduncle lies from the shoulder over the bowl rim and droops outside it
    xr = main[0].x
    rim_in = Vector((xr, math.sqrt((BOWL_R - 0.003) ** 2 - xr * xr), BOWL_H + 0.002 + 0.0021 + 0.0015))   # rim top + stalk radius + 1.5 mm
    rim_out = Vector((xr - 0.004, math.sqrt((BOWL_R + 0.022) ** 2 - xr * xr), BOWL_H - 0.008))
    mid = (main[0] + rim_in) / 2 + Vector((0, 0, 0.004))
    peduncle = [rim_out, rim_in, mid, main[0]]
    for t in [i / 10 for i in range(11)]:
        q = main[0] + (mid - main[0]) * t if t < 0.5 else mid + (rim_in - mid) * (t * 2 - 1)
        assert q.z > min(z_in(min(math.hypot(q.x, q.y), BOWL_R)), BOWL_H + 0.002) + 0.0025, f"peduncle dips into the bowl at {tuple(round(c, 3) for c in q)}"
    top_b = max(c.z + a for c, a, _, _, _ in berries)
    hi = max(p.z for p in main + [q for l in lats for q in l])
    assert hi < top_b + 0.005, f"rachis stands up: {hi:.3f} vs top berry {top_b:.3f}"
    polys = [([tuple(p) for p in peduncle + main[1:]], 0.0021, 0.0008)] + [([tuple(a_), tuple(b_)], 0.0010, 0.0007) for a_, b_ in lats] + peds
    _curves(D, "Det_GrapeRachis", polys, stalk, g)
    return [(c, a) for c, a, _, _, _ in berries]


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
