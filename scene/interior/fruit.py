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
    vs = [(r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), z) for r, z in prof for k in range(seg)]
    fs, mi = [], []
    for i in range(len(prof) - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            fs.append((a, b, b + seg, a + seg)); mi.append(1 if i >= nglaze else 0)
    clay = D.M("Terracotta", (0.48, 0.22, 0.12), 0.85, patina=(0.36, 0.17, 0.10))
    glaze = D.M("HoneyGlaze", (0.55, 0.36, 0.10), 0.12, coat=0.8, patina=(0.42, 0.25, 0.06))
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
    dots = N("ShaderNodeMapRange"); dots.inputs[1].default_value, dots.inputs[2].default_value, dots.inputs[3].default_value, dots.inputs[4].default_value = 0.12, 0.06, 0.0, 0.7
    L(vo.outputs["Distance"], dots.inputs[0])
    c2 = N("ShaderNodeMix"); c2.data_type = "RGBA"; L(dots.outputs[0], c2.inputs[0]); L(c1.outputs[2], c2.inputs[6]); c2.inputs[7].default_value = (0.78, 0.66, 0.38, 1)
    # bruise: distance from a point on the skin in object space (on the side facing +x, slightly low)
    vm = N("ShaderNodeVectorMath"); vm.operation = "DISTANCE"; vm.inputs[1].default_value = (APPLE_R * 0.9, -APPLE_R * 0.25, -0.004)
    L(tc.outputs["Object"], vm.inputs[0])
    br = N("ShaderNodeMapRange"); br.inputs[1].default_value, br.inputs[2].default_value = 0.013, 0.006; L(vm.outputs["Value"], br.inputs[0])
    c3 = N("ShaderNodeMix"); c3.data_type = "RGBA"; L(br.outputs[0], c3.inputs[0]); L(c2.outputs[2], c3.inputs[6]); c3.inputs[7].default_value = (0.16, 0.07, 0.03, 1)
    L(c3.outputs[2], b.inputs["Base Color"])
    rr = N("ShaderNodeMapRange"); rr.inputs[3].default_value, rr.inputs[4].default_value = 0.38, 0.7; L(br.outputs[0], rr.inputs[0]); L(rr.outputs[0], b.inputs["Roughness"])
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
    h = 0.2; a = math.radians(20)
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
    sl.transform(Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Rotation(a, 4, "Z"))   # one cut face down onto z = 0
    zmin = min(v.co.z for v in sl.vertices); sl.transform(Matrix.Translation((0, 0, -zmin)))
    so = D.reg(D.B.new_obj("Det_AppleSlice", sl, g, (0.072, -0.052, 0.0), (0, 0, math.radians(-75))))
    av = [v.co for v in ap.data.vertices][::3]
    gap = min((so.matrix_basis @ v.co - a_).length for v in sl.vertices for a_ in av)
    assert gap > 0.002, f"slice touches the cut apple (gap {gap:.4f})"
    return ap, so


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
    flesh = D.M("AppleFlesh", (0.86, 0.78, 0.52), 0.45, patina=(0.80, 0.70, 0.45))
    flesh.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.25
    # apple in the bowl, resting on the glaze toward -y
    ar = 0.043; apos = Vector((0.0, -0.03, z_in(0.03) + 0.0015))
    a1 = D.reg(D.B.new_obj("Det_AppleBowl", apple_mesh("Det_AppleBowl", 5), g, tuple(apos), (0.06, -0.04, 0.6)))
    a1.data.materials.append(skin)
    stem(D, "Det_AppleBowlStem", tuple(Vector(apos) + Vector((0.003, 0.01, 0.052))), g, rnd)
    # grape bunch: berries sampled in a cone lying across the bowl toward +y, then settled under gravity one by one
    grape = D.M("GrapeWhite", (0.40, 0.50, 0.13), 0.5, coat=1.0, sheen=0.35)
    gb = grape.node_tree.nodes["Principled BSDF"]
    gb.inputs["Coat Roughness"].default_value = 0.08; gb.inputs["Sheen Tint"].default_value = (0.85, 0.9, 1.0, 1)
    gb.inputs["Subsurface Weight"].default_value = 0.35; gb.inputs["Subsurface Scale"].default_value = 0.004
    oi = grape.node_tree.nodes.new("ShaderNodeObjectInfo"); mx = grape.node_tree.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
    grape.node_tree.links.new(oi.outputs["Random"], mx.inputs[0]); mx.inputs[6].default_value = (0.38, 0.50, 0.12, 1); mx.inputs[7].default_value = (0.52, 0.53, 0.14, 1)
    grape.node_tree.links.new(mx.outputs[2], gb.inputs["Base Color"])
    def free(p, r, placed):
        rho = math.hypot(p.x, p.y)
        if rho > BOWL_R - 0.006 - r * 0.6 and p.z < BOWL_H + r:
            return False
        if p.z - r < z_in(min(rho + r * 0.5, BOWL_R)) + 0.0006:   # conservative against the sloping glaze
            return False
        if (p - (apos + Vector((0, 0, 0.031)))).length < ar + r + 0.001:
            return False
        return all((p - q).length >= r + s + 0.0003 for q, s in placed)
    axis0, axis1 = Vector((-0.02, -0.02, 0.05)), Vector((0.03, 0.085, 0.04))
    cand = []
    for _ in range(4000):
        s = rnd.random() ** 0.8; rad = (1 - s) * 0.034 + 0.008
        th, rr = rnd.uniform(0, 6.283), rad * math.sqrt(rnd.random())
        ax = (axis1 - axis0).normalized(); u = ax.cross(Vector((0, 0, 1))).normalized(); w = u.cross(ax)
        cand.append((axis0 + (axis1 - axis0) * s + u * rr * math.cos(th) + w * rr * math.sin(th) + Vector((0, 0, 0.03)), rnd.uniform(0.0085, 0.0112) * 1.12))   # collision radius = elongated half-length
    cand.sort(key=lambda c: c[0].z)
    placed = []
    for p, r in cand:
        if len(placed) >= 64 or not free(p, r, placed):
            continue
        while free(p - Vector((0, 0, 0.0007)), r, placed):   # drop until it rests on the bowl, the apple or another berry
            p = p - Vector((0, 0, 0.0007))
        placed.append((p, r))
    assert len(placed) >= 32, f"only {len(placed)} grapes fit"
    for i, (p, r) in enumerate(placed):
        b = D.ball(f"Det_Grape{i}", tuple(p), r / 1.12, grape, g, sub=3, sz=1.12)   # fits inside its collision sphere at any tilt
        b.rotation_euler = (rnd.uniform(-0.5, 0.5), rnd.uniform(-0.5, 0.5), 0)
    top_ = min(placed, key=lambda q: (q[0] - axis0).dot(axis1 - axis0))[0]   # the shoulder of the bunch: the stalk leaves from here
    stalk = D.M("GrapeStalk", (0.22, 0.20, 0.08), 0.75)
    a = Vector(top_); D.tube("Det_GrapeStalk", [tuple(a), tuple(a + Vector((-0.012, -0.008, 0.012))), tuple(a + Vector((-0.022, -0.010, 0.016))), tuple(a + Vector((-0.030, -0.006, 0.014)))], 0.0016, stalk, g, res=1)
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
    print(f"fruit: bowl + {len(placed)} grapes + 2 apples + slice")
