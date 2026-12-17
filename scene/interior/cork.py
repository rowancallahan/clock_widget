"""Cork board for furniture.py: granulated cork, pin holes, mitred worn frame with visible joints, brass tacks, note paper.

Notes (Note_*) keep their mesh exactly (the app overlays text on their vertices): only their material gains paper fibre and
translucency, and modifiers add 0.15 mm paper thickness (+ subdivision at final) without touching the mesh data.
INT_QUALITY=final: the cork face is a 1 mm micro-mesh displaced into 2-5 mm granules (domed, tilted, crevices between them,
~4 % pitted) with real pin holes. preview: the original flat CorkBoard box with a procedural granule shader (proxy=True).
"""
import bpy, math, random
import numpy as np
from mathutils import Vector, Matrix
import wood

B = None


def cork_mat(final):
    m = bpy.data.materials.new("CorkFine"); m.use_nodes = True
    g = wood.G(m.node_tree); bs = m.node_tree.nodes["Principled BSDF"]
    pos = g.n("ShaderNodeTexCoord").outputs["Object"]
    if final:
        gran, cav, hole = g.attr("gran"), g.attr("cav"), g.attr("hole")
    else:
        vo = g.n("ShaderNodeTexVoronoi", {"Vector": pos, "Scale": 320.0})
        gran = g.n("ShaderNodeSeparateColor", {0: vo.outputs["Color"]}).outputs[0]
        cav = g.rng(vo.outputs["Distance"], 0.25, 0.6); hole = g.rng(g.n("ShaderNodeTexNoise", {"Vector": pos, "Scale": 400.0}).outputs["Fac"], 0.74, 0.78)
    ramp = g.n("ShaderNodeValToRGB"); g.link(gran, ramp.inputs[0])
    el = ramp.color_ramp.elements
    el[0].color = (0.14, 0.07, 0.03, 1); el[0].position = 0.0
    el[1].color = (0.46, 0.29, 0.14, 1); el[1].position = 1.0
    el.new(0.35).color = (0.26, 0.14, 0.06, 1); el.new(0.7).color = (0.36, 0.22, 0.10, 1)
    fine = g.n("ShaderNodeTexVoronoi", {"Vector": pos, "Scale": 2500.0}).outputs["Distance"]
    col = g.mul(ramp.outputs[0], g.m("MULTIPLY_ADD", fine, 0.35, 0.82))
    col = g.mul(col, g.m("MULTIPLY_ADD", cav, -0.6, 1.0))
    col = g.mul(col, g.m("MULTIPLY_ADD", hole, -0.85, 1.0))
    col = g.mul(col, g.rng(g.n("ShaderNodeAmbientOcclusion", {"Distance": 0.003}).outputs["AO"], 0.0, 1.0, 0.4, 1.0))
    g.link(col, bs.inputs["Base Color"])
    g.link(g.m("MULTIPLY_ADD", fine, 0.1, 0.82), bs.inputs["Roughness"])
    g.link(g.n("ShaderNodeBump", {"Height": fine, "Strength": 0.35, "Distance": 0.00025}).outputs[0], bs.inputs["Normal"])
    m.diffuse_color = (0.45, 0.3, 0.15, 1)
    return m


def cork_micro(room, lo, hi, holes, mat, step=0.001):
    """Front face of the cork (room-local, faces +x) as a displaced grid. holes: [(y, z)] pin-hole centres."""
    from scipy.spatial import cKDTree
    rng = np.random.default_rng(7)
    y = np.arange(lo.y, hi.y + 1e-9, step); z = np.arange(lo.z, hi.z + 1e-9, step)
    Y, Z = np.meshgrid(y, z, indexing="ij"); P = np.stack([Y.ravel(), Z.ravel()], 1)
    sp = 0.0032                                                     # granule spacing -> cells of ~2-5 mm
    gy, gz = np.meshgrid(np.arange(lo.y - sp, hi.y + sp, sp), np.arange(lo.z - sp, hi.z + sp, sp), indexing="ij")
    S = np.stack([gy.ravel(), gz.ravel()], 1) + rng.uniform(-0.45, 0.45, (gy.size, 2)) * sp
    ns = len(S)
    rad = sp * rng.uniform(0.45, 0.8, ns); hgt = rng.uniform(0.00015, 0.00045, ns); tilt = rng.normal(0, 0.12, (ns, 2))
    pit = rng.random(ns) < 0.04; col = rng.random(ns)
    d, i = cKDTree(S).query(P, k=2)
    f1, f2, c = d[:, 0], d[:, 1], i[:, 0]
    q = np.clip(1 - (f1 / rad[c]) ** 2, 0, 1)
    h = hgt[c] * np.sqrt(q) + ((P - S[c]) * tilt[c]).sum(1)
    h = np.where(pit[c], -0.0007 * q, h)
    crev = np.clip((f2 - f1) / 0.0007, 0, 1)                        # crevice between granules
    h = h * crev - 0.00035 * (1 - crev)
    hole = np.zeros(len(P))
    if holes:
        hd, _ = cKDTree(np.array(holes)).query(P)
        hole = np.clip(1 - (hd - 0.00045) / 0.0003, 0, 1)
        h = np.where(hole > 0, -0.0015 * hole + h * (1 - hole), h) + 0.00015 * np.exp(-((hd - 0.0011) / 0.0003) ** 2)
    cav = np.clip(-h / 0.0007, 0, 1) * 0.8 + 0.2 * (1 - crev)
    co = np.stack([np.full(len(P), hi.x) + h, P[:, 0], P[:, 1]], 1).astype(np.float32)
    ny, nz = len(y), len(z)
    a, b = np.meshgrid(np.arange(ny - 1), np.arange(nz - 1), indexing="ij"); a, b = a.ravel(), b.ravel()
    k = a * nz + b
    quads = np.stack([k, k + nz, k + nz + 1, k + 1], 1)            # CCW seen from +x
    me = bpy.data.meshes.new("CorkBoard")
    me.vertices.add(len(co)); me.vertices.foreach_set("co", co.ravel())
    me.loops.add(quads.size); me.loops.foreach_set("vertex_index", quads.ravel().astype(np.int32))
    me.polygons.add(len(quads)); me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    me.update(calc_edges=True)
    for nm, arr in (("gran", col[c]), ("cav", cav), ("hole", hole)):
        me.attributes.new(nm, "FLOAT", "POINT").data.foreach_set("value", arr.astype(np.float32))
    me.materials.append(mat)
    me.validate()
    print("cork: micro-mesh", len(co), "verts", flush=True)
    return B.new_obj("CorkBoard", me, room)


def frame(room, lo, M, rnd, yc, zc, hw, hh):
    """Four mitred moulding sticks (0.4 mm open mitres, one stick 0.3 mm proud), worn: rubbed arrises, handled bottom rail."""
    wm, we = M["walnut"]
    prof = [(0.003, 0.0), (0.033, 0.0), (0.033, 0.012), (0.0325, 0.0145), (0.031, 0.019), (0.027, 0.0235), (0.022, 0.0275), (0.016, 0.0292), (0.010, 0.0300),
            (0.006, 0.0290), (0.0035, 0.0272), (0.0, 0.0262), (0.0, 0.025), (0.003, 0.025)]
    sharp = wood._sharp(prof)
    sides = {  # name: (along-axis, centre of the opening edge, outward dir (axis, sign), half length)
        "T": (1, (yc, zc + hh), (2, 1), hw), "B": (1, (yc, zc - hh), (2, -1), hw),
        "L": (2, (yc - hw, zc), (1, -1), hh), "R": (2, (yc + hw, zc), (1, 1), hh)}
    for nm, (ax, c, (oa, osg), half) in sides.items():
        proud = 0.0003 if nm == "L" else 0.0
        msh = wood.Mesh((rnd.random() * 3, rnd.random() * 3))
        def P(k, sgn):
            d, h = prof[k % len(prof)]
            p = [lo.x + h + proud, c[0], c[1]]
            p[oa] = (c[0] if oa == 1 else c[1]) + osg * d
            p[ax] = (c[0] if ax == 1 else c[1]) + sgn * (half + d - 0.0002)
            return Vector(p)
        n = len(prof)
        for k in range(n):
            ts = np.linspace(-1, 1, 25)
            for t0, t1 in zip(ts[:-1], ts[1:]):
                a0, a1, b0, b1 = P(k, -1), P(k, 1), P(k + 1, -1), P(k + 1, 1)
                q = [a0.lerp(a1, (t0 + 1) / 2), a0.lerp(a1, (t1 + 1) / 2), b0.lerp(b1, (t1 + 1) / 2), b0.lerp(b1, (t0 + 1) / 2)]
                msh.face(q, 0, lambda co, k=k: (co[ax], k * 0.004 + 0.0))
        for sgn in (-1, 1):   # mitre faces: end grain
            pts = [P(k, sgn) for k in range(n)]
            msh.face(pts if sgn > 0 else pts[::-1], 1, lambda co: (co[oa], co[0]))
        pe = {(round(prof[k][1] + proud, 6)): sharp[k] for k in range(n)}
        wear = (lambda p: 0.5 * math.exp(-((p.x - lo.x - 0.03) / 0.006) ** 2) * math.exp(-((p.y - yc) / 0.3) ** 2)) if nm == "B" else None
        grime = (lambda p: 0.35 * math.exp(-((p.x - lo.x - 0.03) / 0.008) ** 2) * math.exp(-((p.y - yc) / 0.2) ** 2)) if nm == "B" else None
        o = msh.finish(f"BoardFrame_{nm}", room, [wm, we], lambda co: pe.get(round(co[0] - lo.x, 6), 0.0), wear, None, 0.0006, 2, grime_fn=grime)
        o.modifiers["bev"].angle_limit = math.radians(25)


def brass_tacks(room, brass):
    """Replace the plastic push-pin heads (Pin_*, not *_shaft) by 10.5 mm domed brass tacks at the same place and axis."""
    prof = [(0.0053, 0.0), (0.00535, 0.0003), (0.0051, 0.0007), (0.0044, 0.00115), (0.0030, 0.0016), (0.0012, 0.00185), (0.0001, 0.0019)]
    olds = [o for o in bpy.data.objects if o.name.startswith("Pin_") and not o.name.endswith("_shaft") and o.parent == room]
    assert len(olds) >= 8, len(olds)
    out = []
    for o in olds:
        mb = o.matrix_basis.copy() @ Matrix.Translation((0, 0, -0.002))   # cylinder centre -> the surface it sits on, local +z out of the board
        nm = o.name
        bpy.data.objects.remove(o, do_unlink=True)
        t = wood.lathe(nm, room, prof, [brass, brass], seg=32, bevel=0, cap_bottom=True, cap_top=False)
        t.matrix_basis = mb @ Matrix.Rotation(random.Random(nm).uniform(0, 6.28), 4, "Z")
        out.append(t)
    return out


def paper(final):
    """Note sheets: fibre bump + 0.15 mm thickness, mesh untouched."""
    import sys
    nodes = wood._texlab()
    for o in [o for o in bpy.data.objects if o.name.startswith("Note_")]:
        m = o.data.materials[0]; nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
        f = nodes.instance(nt, "TL_PaperFibre", nt.nodes.new("ShaderNodeTexCoord").outputs["Object"], Scale=1500.0, Density=0.6, Strength=0.7)
        nodes.hook(nt, bs, f, rough=1.0, bump=0.12)
        bs.inputs["Subsurface Weight"].default_value = 0.15; bs.inputs["Subsurface Radius"].default_value = (0.002, 0.0015, 0.001)
        sd = o.modifiers.new("paper", "SOLIDIFY"); sd.thickness = 0.00015; sd.offset = 0.0
        if final:
            ss = o.modifiers.new("sub", "SUBSURF"); ss.levels = 1; ss.render_levels = 2; ss.boundary_smooth = "PRESERVE_CORNERS"
            o.modifiers.move(1, 0)


def build_board(room, M, rnd, old_frame, old_cork, brass, final):
    lo, hi = old_frame
    yc, zc = (lo.y + hi.y) / 2, (lo.z + hi.z) / 2
    hw, hh = 0.567, 0.417
    frame(room, lo, M, rnd, yc, zc, hw, hh)
    cork = bpy.data.objects["CorkBoard"]
    holes_obj = [o for o in bpy.data.objects if o.name.startswith("PinHole_")]
    tacks = brass_tacks(room, brass)
    clo, chi = old_cork
    inv = room.matrix_world.inverted()
    holes = [((inv @ o.matrix_world.translation).y, (inv @ o.matrix_world.translation).z) for o in holes_obj + tacks]
    rp = np.random.default_rng(3)
    holes += [(rp.uniform(clo.y + 0.03, chi.y - 0.03), rp.uniform(clo.z + 0.03, chi.z - 0.03)) for _ in range(45)]
    if final:
        mat = cork_mat(True)
        me_old = cork.data
        bpy.data.objects.remove(cork, do_unlink=True); bpy.data.meshes.remove(me_old)
        for o in holes_obj:
            bpy.data.objects.remove(o, do_unlink=True)
        back = cork_micro(room, Vector((clo.x, yc - hw - 0.002, zc - hh - 0.002)), Vector((chi.x, yc + hw + 0.002, zc + hh + 0.002)), holes, mat)
    else:
        cork.data.materials.clear(); cork.data.materials.append(cork_mat(False)); cork["proxy"] = True
    paper(final)
