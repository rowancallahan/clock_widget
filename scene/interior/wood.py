"""Shared furniture toolkit: PBR walnut/chestnut with varnish + wear, and mesh builders (block, prism, lathe, ring_moulding).

Conventions: every mesh gets UV "UV" in metres with U along the grain (end faces: the cross-section), material slot 0 = long grain,
slot 1 = end grain, and two point attributes read by the shader: "edge" (1 on arrises) and "wear" (0..1, caller-defined).
No error handling on purpose: bad input asserts or raises.
"""
import bpy, bmesh, math, random
from mathutils import Vector

B = None   # build.py module, set by furniture.apply


# ----------------------------------------------------------------------------- materials
def _n(nt, typ, **kw):
    n = nt.nodes.new(typ)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def wood_mats(name, tint, tile=0.5, coat=0.85, bare=(1.0, 0.8, 0.62), grain_gain=0.4):
    """(side_grain, end_grain) materials. Poly Haven black_walnut_veneer_01 (CC0) tinted to walnut/chestnut, a varnish coat that wears
    through on arrises and where "wear" is painted, anisotropic streaks along U, rare pits."""
    maps = B.fetch.fetch_texture("black_walnut_veneer_01", B.A["quality"])
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links.new
    bs = N["Principled BSDF"]
    uv = _n(nt, "ShaderNodeUVMap", uv_map="UV")
    mp = _n(nt, "ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / tile, 1 / tile, 1)
    L(uv.outputs[0], mp.inputs["Vector"])
    d = B.img_node(nt, maps["Diffuse"]); r = B.img_node(nt, maps["Rough"], True); nm = B.img_node(nt, maps["nor_gl"], True)
    for t in (d, r, nm):
        t.projection = "FLAT"; L(mp.outputs[0], t.inputs["Vector"])
    # fine streaks along the grain (U) and a slow colour drift (heart/sap wood)
    ms = _n(nt, "ShaderNodeMapping"); ms.inputs["Scale"].default_value = (6.0, 220.0, 1.0)
    L(uv.outputs[0], ms.inputs["Vector"])
    st = _n(nt, "ShaderNodeTexNoise"); st.inputs["Scale"].default_value = 1.0; st.inputs["Detail"].default_value = 5.0; st.inputs["Roughness"].default_value = 0.6
    L(ms.outputs[0], st.inputs["Vector"])
    md = _n(nt, "ShaderNodeMapping"); md.inputs["Scale"].default_value = (1.2, 7.0, 1.0)
    L(uv.outputs[0], md.inputs["Vector"])
    dr = _n(nt, "ShaderNodeTexNoise"); dr.inputs["Scale"].default_value = 1.0; dr.inputs["Detail"].default_value = 2.0
    L(md.outputs[0], dr.inputs["Vector"])
    # colour = diffuse * tint * (1 + gain*(streak-.5)) * lerp(0.8, 1.15, drift)
    tn = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); tn.inputs[0].default_value = 1; tn.inputs[7].default_value = (*tint, 1)
    gm = _n(nt, "ShaderNodeGamma"); gm.inputs["Gamma"].default_value = 1.5; L(d.outputs["Color"], gm.inputs["Color"])
    L(gm.outputs[0], tn.inputs[6])
    sg = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD"); sg.inputs[1].default_value = grain_gain * 2; sg.inputs[2].default_value = 1 - grain_gain
    L(st.outputs["Fac"], sg.inputs[0])
    dg = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD"); dg.inputs[1].default_value = 0.7; dg.inputs[2].default_value = 0.7
    L(dr.outputs["Fac"], dg.inputs[0])
    mx1 = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mx1.inputs[0].default_value = 1
    L(tn.outputs[2], mx1.inputs[6]); L(sg.outputs[0], mx1.inputs[7])
    mx2 = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mx2.inputs[0].default_value = 1
    L(mx1.outputs[2], mx2.inputs[6]); L(dg.outputs[0], mx2.inputs[7])
    # wear mask = clamp(edge * patchy + wear)
    ed = _n(nt, "ShaderNodeAttribute", attribute_name="edge", attribute_type="GEOMETRY")
    we = _n(nt, "ShaderNodeAttribute", attribute_name="wear", attribute_type="GEOMETRY")
    mw = _n(nt, "ShaderNodeMapping"); mw.inputs["Scale"].default_value = (60.0, 60.0, 1.0)
    L(uv.outputs[0], mw.inputs["Vector"])
    pn = _n(nt, "ShaderNodeTexNoise"); pn.inputs["Scale"].default_value = 1.0; pn.inputs["Detail"].default_value = 4.0
    L(mw.outputs[0], pn.inputs["Vector"])
    pr = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD"); pr.inputs[1].default_value = 2.0; pr.inputs[2].default_value = -0.35
    L(pn.outputs["Fac"], pr.inputs[0])
    em = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); L(ed.outputs["Fac"], em.inputs[0]); L(pr.outputs[0], em.inputs[1])
    ws = _n(nt, "ShaderNodeMath", operation="ADD", use_clamp=True); L(em.outputs[0], ws.inputs[0]); L(we.outputs["Fac"], ws.inputs[1])
    W = ws.outputs[0]
    # worn colour: bare, greyed wood
    wc = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MIX"); L(W, wc.inputs[0]); L(mx2.outputs[2], wc.inputs[6])
    bw = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); bw.inputs[0].default_value = 1; bw.inputs[7].default_value = (*bare, 1)
    L(d.outputs["Color"], bw.inputs[6]); L(bw.outputs[2], wc.inputs[7])
    L(wc.outputs[2], bs.inputs["Base Color"])
    # roughness: texture under the finish; worn areas matte
    rr = _n(nt, "ShaderNodeMapRange"); rr.inputs["From Min"].default_value = 0; rr.inputs["From Max"].default_value = 1
    rr.inputs["To Min"].default_value = 0.35; rr.inputs["To Max"].default_value = 0.75
    L(r.outputs["Color"], rr.inputs["Value"])
    rw = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD"); rw.inputs[1].default_value = 0.3; L(W, rw.inputs[0]); L(rr.outputs[0], rw.inputs[2])
    L(rw.outputs[0], bs.inputs["Roughness"])
    # varnish coat: weight fades with wear and with a patchy mask; coat roughness rises with wear
    cw = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD", use_clamp=True); cw.inputs[1].default_value = -0.35; cw.inputs[2].default_value = 1.0
    L(pn.outputs["Fac"], cw.inputs[0])
    cw2 = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); cw2.inputs[1].default_value = coat; L(cw.outputs[0], cw2.inputs[0])
    iw = _n(nt, "ShaderNodeMath", operation="SUBTRACT", use_clamp=True); iw.inputs[0].default_value = 1.0; L(W, iw.inputs[1])
    cw3 = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); L(cw2.outputs[0], cw3.inputs[0]); L(iw.outputs[0], cw3.inputs[1])
    L(cw3.outputs[0], bs.inputs["Coat Weight"])
    cr = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD"); cr.inputs[1].default_value = 0.35; cr.inputs[2].default_value = 0.10; L(W, cr.inputs[0])
    L(cr.outputs[0], bs.inputs["Coat Roughness"])
    bs.inputs["Coat IOR"].default_value = 1.5
    # normal: texture normal + bump from wear grain and rare pits
    nmn = _n(nt, "ShaderNodeNormalMap"); nmn.inputs["Strength"].default_value = 0.6; L(nm.outputs["Color"], nmn.inputs["Color"])
    pit = _n(nt, "ShaderNodeTexNoise"); pit.inputs["Scale"].default_value = 90.0; pit.inputs["Detail"].default_value = 2.0
    L(uv.outputs[0], pit.inputs["Vector"])
    pt = _n(nt, "ShaderNodeMapRange"); pt.inputs["From Min"].default_value = 0.66; pt.inputs["From Max"].default_value = 0.72
    L(pit.outputs["Fac"], pt.inputs["Value"])
    hh = _n(nt, "ShaderNodeMath", operation="SUBTRACT"); L(pn.outputs["Fac"], hh.inputs[0]); L(pt.outputs[0], hh.inputs[1])
    bp = _n(nt, "ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.25; bp.inputs["Distance"].default_value = 0.0008
    L(hh.outputs[0], bp.inputs["Height"]); L(nmn.outputs["Normal"], bp.inputs["Normal"])
    L(bp.outputs["Normal"], bs.inputs["Normal"])
    # end grain: growth rings in the cross-section, darker, duller, finish soaked in
    e = bpy.data.materials.new(name + "_End"); e.use_nodes = True
    et = e.node_tree; eb = et.nodes["Principled BSDF"]
    eu = _n(et, "ShaderNodeUVMap", uv_map="UV")
    ew = _n(et, "ShaderNodeTexWave", wave_type="RINGS", rings_direction="Z", wave_profile="SAW")
    ew.inputs["Scale"].default_value = 90.0; ew.inputs["Distortion"].default_value = 6.0; ew.inputs["Detail"].default_value = 3.0
    ew.inputs["Detail Scale"].default_value = 2.5
    et.links.new(eu.outputs[0], ew.inputs["Vector"])
    ec = _n(et, "ShaderNodeValToRGB")
    ec.color_ramp.elements[0].color = (tint[0] * 0.20, tint[1] * 0.15, tint[2] * 0.13, 1)
    ec.color_ramp.elements[1].color = (tint[0] * 0.45, tint[1] * 0.34, tint[2] * 0.28, 1)
    et.links.new(ew.outputs["Fac"], ec.inputs[0]); et.links.new(ec.outputs[0], eb.inputs["Base Color"])
    eb.inputs["Roughness"].default_value = 0.72; eb.inputs["Coat Weight"].default_value = 0.15; eb.inputs["Coat Roughness"].default_value = 0.35
    eb2 = _n(et, "ShaderNodeBump"); eb2.inputs["Strength"].default_value = 0.35; eb2.inputs["Distance"].default_value = 0.0006
    et.links.new(ew.outputs["Fac"], eb2.inputs["Height"]); et.links.new(eb2.outputs["Normal"], eb.inputs["Normal"])
    m.diffuse_color = (*[c * 0.4 for c in tint], 1)
    return m, e


# ----------------------------------------------------------------------------- mesh plumbing
class Mesh:
    def __init__(self, uvoff=(0.0, 0.0)):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UV")
        self.uvoff = uvoff

    def face(self, pts, mat, uvf):
        vs = [self.bm.verts.new(p) for p in pts]
        f = self.bm.faces.new(vs); f.material_index = mat
        for lp in f.loops:
            u, v = uvf(lp.vert.co)
            lp[self.uv].uv = (u + self.uvoff[0], v + self.uvoff[1])
        return f

    def finish(self, name, parent, mats, edge_fn=None, wear_fn=None, deform=None, bevel=0.0015, seg=2, loc=(0, 0, 0), rot=(0, 0, 0), subsurf=0, flat=False):
        bm = self.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        we = bm.verts.layers.float.new("wear"); ee = bm.verts.layers.float.new("edge")
        for v in bm.verts:
            if edge_fn:
                v[ee] = edge_fn(v.co)
            if wear_fn:
                v[we] = wear_fn(v.co)
        if deform:
            for v in bm.verts:
                v.co += Vector(deform(v.co))
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for p in me.polygons:
            p.use_smooth = not flat
        for m in mats:
            me.materials.append(m)
        o = B.new_obj(name, me, parent, loc, rot)
        if bevel:
            md = o.modifiers.new("bev", "BEVEL"); md.width = bevel; md.segments = seg; md.limit_method = "ANGLE"; md.angle_limit = math.radians(30)
        if subsurf:
            md = o.modifiers.new("sub", "SUBSURF"); md.levels = subsurf; md.render_levels = subsurf + 1
        return o


def _coords(a, b, step, inset):
    L = b - a
    if L <= 3 * inset:
        return [a, b]
    n = max(1, min(220, round((L - 2 * inset) / step)))
    return [a] + [a + inset + (L - 2 * inset) * i / n for i in range(n + 1)] + [b]


def block(name, parent, lo, hi, grain, mats, step=0.03, uvoff=None, wear_fn=None, deform=None, bevel=0.0015, seg=2, loc=(0, 0, 0), rot=(0, 0, 0), rnd=None):
    """Axis-aligned board lo..hi (parent-local). grain = axis index 0/1/2 the grain runs along. Faces normal to it are end grain (slot 1)."""
    lo, hi = Vector(lo), Vector(hi)
    assert all(hi[i] > lo[i] for i in range(3)), (name, lo, hi)
    uvoff = uvoff or ((rnd.random() * 3, rnd.random() * 3) if rnd else (0, 0))
    M = Mesh(uvoff)
    other = {0: (1, 2), 1: (0, 2), 2: (0, 1)}[grain]
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        cb, cc = _coords(lo[b], hi[b], step, 0.0025), _coords(lo[c], hi[c], step, 0.0025)
        for side in (0, 1):
            fixed = hi[a] if side else lo[a]
            def uvf(co, a=a):
                if a == grain:
                    return co[other[0]], co[other[1]]
                oth = [i for i in range(3) if i not in (a, grain)][0]
                return co[grain], co[oth]
            for i in range(len(cb) - 1):
                for j in range(len(cc) - 1):
                    q = [(cb[i], cc[j]), (cb[i + 1], cc[j]), (cb[i + 1], cc[j + 1]), (cb[i], cc[j + 1])]
                    if not side:
                        q = q[::-1]
                    pts = []
                    for (pb, pc) in q:
                        p = [0, 0, 0]; p[a], p[b], p[c] = fixed, pb, pc; pts.append(tuple(p))
                    M.face(pts, 1 if a == grain else 0, uvf)
    def edge_fn(co):
        k = sum(1 for i in range(3) if abs(co[i] - lo[i]) < 1e-7 or abs(co[i] - hi[i]) < 1e-7)
        return 1.0 if k >= 2 else 0.0
    return M.finish(name, parent, mats, edge_fn, wear_fn, deform, bevel, seg, loc, rot)


def _sharp(poly):
    n = len(poly); out = []
    for i in range(n):
        a, b, c = Vector(poly[i - 1]), Vector(poly[i]), Vector(poly[(i + 1) % n])
        e1, e2 = (b - a), (c - b)
        out.append(1.0 if e1.length > 0 and e2.length > 0 and e1.angle(e2) > math.radians(28) else 0.0)
    return out


def prism(name, parent, poly, axis, t0, t1, mats, step=0.03, wear_fn=None, deform=None, bevel=0.0008, seg=1, loc=(0, 0, 0), rot=(0, 0, 0), rnd=None, grain_end=True):
    """Extrude polygon `poly` [(p,q)...] (axes (axis+1, axis+2), CCW) from t0 to t1 along `axis`. Grain runs along the axis; caps are end grain."""
    a = axis; b, c = (a + 1) % 3, (a + 2) % 3
    uvoff = (rnd.random() * 3, rnd.random() * 3) if rnd else (0, 0)
    M = Mesh(uvoff)
    n = len(poly); sharp = _sharp(poly)
    cum = [0.0]
    for i in range(n):
        cum.append(cum[-1] + (Vector(poly[(i + 1) % n]) - Vector(poly[i])).length)
    ts = _coords(t0, t1, step, 0.0)
    sh = {}
    def P(i, t):
        p = [0, 0, 0]; p[a], p[b], p[c] = t, poly[i % n][0], poly[i % n][1]; return tuple(p)
    for i in range(n):
        for j in range(len(ts) - 1):
            q = [P(i, ts[j]), P(i + 1, ts[j]), P(i + 1, ts[j + 1]), P(i, ts[j + 1])]
            def uvf(co, i=i):
                pq = Vector((co[b], co[c])) - Vector(poly[i])
                return co[a], cum[i] + pq.length
            M.face(q, 0, uvf)
    for t, flip in ((t1, False), (t0, True)):
        pts = [P(i, t) for i in range(n)]
        M.face(pts[::-1] if flip else pts, 1, lambda co: (co[b], co[c]))
    pe = {(round(poly[i][0], 7), round(poly[i][1], 7)): sharp[i] for i in range(n)}
    edge_fn = lambda co: pe.get((round(co[b], 7), round(co[c], 7)), 0.0)
    return M.finish(name, parent, mats, edge_fn, wear_fn, deform, bevel, seg, loc, rot)


def rect_poly(p0, p1, q0, q1):
    return [(p0, q0), (p1, q0), (p1, q1), (p0, q1)]


def arc_pts(cx, cz, r, a0, a1, n):
    """(x, z) points on a circle, angles in degrees (0 = +x axis, CCW)."""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def lathe(name, parent, prof, mats, seg=28, wear_fn=None, deform=None, bevel=0, loc=(0, 0, 0), rot=(0, 0, 0), rnd=None, subsurf=0, cap_bottom=True, cap_top=True, grain_axis_z=True):
    """Solid of revolution about local Z. prof = [(r, z)...] bottom to top (r >= 0). Grain runs along Z, caps are end grain."""
    uvoff = (rnd.random() * 3, rnd.random() * 3) if rnd else (0, 0)
    M = Mesh(uvoff)
    prof = [(max(r, 1e-4), z) for r, z in prof]
    R0 = max(r for r, z in prof)
    K = len(prof)
    def vert(i, j):
        r, z = prof[i]; th = 2 * math.pi * (j % seg) / seg
        return (r * math.cos(th), r * math.sin(th), z)
    for i in range(K - 1):
        for j in range(seg):
            q = [vert(i, j), vert(i, j + 1), vert(i + 1, j + 1), vert(i + 1, j)]
            def uvf(co, j=j):
                th = math.atan2(co[1], co[0]); th = th if th >= 0 else th + 2 * math.pi
                return co[2], th * R0
            f = M.face(q, 0, lambda co: (co[2], 0))
            # per-loop v continuous across the seam
            for lp, jj in zip(f.loops, (j, j + 1, j + 1, j)):
                lp[M.uv].uv = (lp.vert.co.z + uvoff[0], 2 * math.pi * jj / seg * R0 + uvoff[1])
    if cap_bottom:
        M.face([vert(0, j) for j in range(seg)][::-1], 1, lambda co: (co[0], co[1]))
    if cap_top:
        M.face([vert(K - 1, j) for j in range(seg)], 1, lambda co: (co[0], co[1]))
    sharp = {round(prof[i][1], 7): 0 for i in range(K)}
    for i in range(K):
        a, b, c = Vector(prof[max(i - 1, 0)]), Vector(prof[i]), Vector(prof[min(i + 1, K - 1)])
        e1, e2 = b - a, c - b
        if i in (0, K - 1) or (e1.length > 0 and e2.length > 0 and e1.angle(e2) > math.radians(35)):
            sharp[round(prof[i][1], 7)] = 1.0
    edge_fn = lambda co: sharp.get(round(co[2], 7), 0.0)
    return M.finish(name, parent, mats, edge_fn, wear_fn, deform, bevel, 1, loc, rot, subsurf)


def offset_loop(pts, d):
    """Offset a closed CCW 2D polygon outward by d (mitred)."""
    n = len(pts); out = []
    for i in range(n):
        p0, p1, p2 = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[(i + 1) % n])
        e1, e2 = (p1 - p0).normalized(), (p2 - p1).normalized()
        n1, n2 = Vector((e1.y, -e1.x)), Vector((e2.y, -e2.x))
        m = (n1 + n2).normalized(); k = m.dot(n2)
        q = p1 + m * (d / max(k, 0.2))
        out.append((q.x, q.y))
    return out


def ring_moulding(name, parent, loop, axis, n0, prof, mats, wear_fn=None, bevel=0.0004, rnd=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Sweep the closed profile `prof` [(d, h)...] (d outward from `loop`, h along `axis` from n0) round the closed CCW 2D `loop`
    in axes (axis+1, axis+2), mitred at the corners. A rectangle profile on an arch/rectangle loop is a frame."""
    a = axis; b, c = (a + 1) % 3, (a + 2) % 3
    uvoff = (rnd.random() * 3, rnd.random() * 3) if rnd else (0, 0)
    M = Mesh(uvoff)
    K, N = len(prof), len(loop)
    rings = [offset_loop(loop, d) for d, h in prof]
    pv = [0.0]
    for k in range(K):
        pv.append(pv[-1] + (Vector(prof[(k + 1) % K]) - Vector(prof[k])).length)
    cu = []
    for k in range(K):
        cc_ = [0.0]
        for i in range(N):
            cc_.append(cc_[-1] + (Vector(rings[k][(i + 1) % N]) - Vector(rings[k][i])).length)
        cu.append(cc_)
    def P(k, i):
        p = [0, 0, 0]; p[a] = n0 + prof[k % K][1]; p[b], p[c] = rings[k % K][i % N]; return tuple(p)
    for k in range(K):
        for i in range(N):
            q = [P(k, i), P(k, i + 1), P(k + 1, i + 1), P(k + 1, i)]
            f = M.face(q, 0, lambda co: (0, 0))
            for lp, (kk, ii) in zip(f.loops, ((k, i), (k, i + 1), (k + 1, i + 1), (k + 1, i))):
                lp[M.uv].uv = (cu[kk % K][ii] + uvoff[0], pv[kk] + uvoff[1])
    sharp = _sharp(prof)
    pe = {(round(prof[k][1], 7)): sharp[k] for k in range(K)}
    edge_fn = lambda co: pe.get(round(co[a] - n0, 7), 0.0)
    return M.finish(name, parent, mats, edge_fn, wear_fn, None, bevel, 1, loc, rot)


def jitter(o, rnd, deg=0.1, mm=0.3, axes=(1, 1, 1)):
    """Slightly out of square: tiny random tilt and shift (applied on top of the existing transform)."""
    o.rotation_euler = tuple(o.rotation_euler[i] + math.radians(rnd.uniform(-deg, deg)) * axes[i] for i in range(3))
    o.location = tuple(o.location[i] + rnd.uniform(-mm, mm) * 1e-3 for i in range(3))
    return o


def bake_join(name, parent, objs, mats):
    """Evaluate modifiers on objs (transforms relative to `parent` kept) and merge into one mesh using the shared slot list `mats`."""
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    for o in objs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        me.transform(o.matrix_basis)
        remap = [mats.index(m) for m in me.materials]
        n0 = len(bm.faces)
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        for k in range(n0, len(bm.faces)):
            bm.faces[k].material_index = remap[bm.faces[k].material_index]
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    for m in mats:
        me.materials.append(m)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    return B.new_obj(name, me, parent)
