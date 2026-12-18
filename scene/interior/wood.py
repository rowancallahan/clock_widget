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


class G:
    """Tiny node-graph helper: G(nt).n(type, {input: value|socket}, **props), math/mix shortcuts. Sockets link, numbers set."""
    def __init__(s, nt):
        s.nt = nt

    def n(s, typ, ins=None, **props):
        nd = s.nt.nodes.new(typ)
        for k, v in props.items():
            setattr(nd, k, v)
        for k, v in (ins or {}).items():
            if hasattr(v, "node"):
                s.nt.links.new(v, nd.inputs[k])
            else:
                nd.inputs[k].default_value = v
        return nd

    def m(s, op, a, b=0.0, c=0.0, clamp=False):
        return s.n("ShaderNodeMath", {0: a, 1: b, 2: c}, operation=op, use_clamp=clamp).outputs[0]

    def rng(s, v, a, b, c=0.0, d=1.0):
        return s.n("ShaderNodeMapRange", {"Value": v, 1: a, 2: b, 3: c, 4: d}, clamp=True).outputs[0]

    def mul(s, col, f):   # colour * factor (factor socket/number or colour tuple); numbers via Vector Math (a colour socket default clamps to 1)
        if isinstance(f, (int, float)):
            return s.n("ShaderNodeVectorMath", {0: col, "Scale": f}, operation="SCALE").outputs[0]
        return s.n("ShaderNodeMix", {0: 1.0, 6: col, 7: (f if hasattr(f, "node") or isinstance(f, tuple) else (f, f, f, 1))}, data_type="RGBA", blend_type="MULTIPLY").outputs[2]

    def mix(s, fac, a, b):
        return s.n("ShaderNodeMix", {0: fac, 6: a, 7: b}, data_type="RGBA").outputs[2]

    def attr(s, name):
        return s.n("ShaderNodeAttribute", attribute_name=name, attribute_type="GEOMETRY").outputs["Fac"]

    def link(s, a, b):
        s.nt.links.new(a, b)


def _texlab():
    import sys, os
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "texlab")
    if p not in sys.path:
        sys.path.insert(0, p)
    import nodes
    return nodes


def wood_mats(name, tint, tile=0.5, coat=0.0, bare=(1.0, 0.8, 0.62), grain_gain=0.4, top=False):
    """(side_grain, end_grain) materials: matte waxed wood. Poly Haven black_walnut_veneer_01 (CC0) tinted, re-seeded per object
    (Object Info Random: UV offset, grain scale, 4D streak noise, hue/value), TL_WoodPores darkening the pores, AO-darkened
    corners, lighter rubbed arrises ("edge"), lighter polished "wear" zones (faint coat there only when coat > 0), darker oily
    "grime" zones. Layered old wax: base roughness 0.55..0.75, thin coat 0.15..0.25 (0.35..0.45 rough) driven by use,
    thinner at rubbed edges and capped at grazing by the facing ratio; faint sheen (dust adds sheen on low-use flats); anisotropy along U where hands rest. top=True adds water rings and scratches that raise roughness (desk top)."""
    TL = _texlab()
    maps = B.fetch.fetch_texture("black_walnut_veneer_01", B.A["quality"])
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; g = G(nt); bs = nt.nodes["Principled BSDF"]
    uv = g.n("ShaderNodeUVMap", uv_map="UV").outputs[0]
    r = g.n("ShaderNodeObjectInfo").outputs["Random"]
    r2, r3 = g.m("FRACT", g.m("MULTIPLY", r, 7.13)), g.m("FRACT", g.m("MULTIPLY", r, 13.7))
    uvr = g.n("ShaderNodeVectorMath", {0: uv, 1: g.n("ShaderNodeCombineXYZ", {0: g.m("MULTIPLY", r, 17.3), 1: g.m("MULTIPLY", r2, 9.1)}).outputs[0]}, operation="ADD").outputs[0]
    sc = g.m("DIVIDE", g.m("MULTIPLY_ADD", r3, 0.3, 0.85), tile)
    mp = g.n("ShaderNodeMapping", {"Vector": uvr, "Scale": g.n("ShaderNodeCombineXYZ", {0: sc, 1: sc, 2: 1.0}).outputs[0]}).outputs[0]
    d = B.img_node(nt, maps["Diffuse"]); rt = B.img_node(nt, maps["Rough"], True); nm = B.img_node(nt, maps["nor_gl"], True)
    for t in (d, rt, nm):
        t.projection = "FLAT"; g.link(mp, t.inputs["Vector"])
    W4 = g.m("MULTIPLY", r, 50.0)
    st = g.n("ShaderNodeTexNoise", {"Vector": g.n("ShaderNodeMapping", {"Vector": uv, "Scale": (6.0, 220.0, 1.0)}).outputs[0], "W": W4, "Scale": 1.0, "Detail": 5.0, "Roughness": 0.6}, noise_dimensions="4D").outputs["Fac"]
    dr = g.n("ShaderNodeTexNoise", {"Vector": g.n("ShaderNodeMapping", {"Vector": uv, "Scale": (1.2, 7.0, 1.0)}).outputs[0], "W": W4, "Scale": 1.0, "Detail": 2.0}, noise_dimensions="4D").outputs["Fac"]
    col = g.mul(g.n("ShaderNodeGamma", {"Color": d.outputs["Color"], "Gamma": 1.5}).outputs[0], (*tint, 1))
    col = g.mul(col, g.m("MULTIPLY_ADD", st, grain_gain * 2, 1 - grain_gain))
    col = g.mul(col, g.m("MULTIPLY_ADD", dr, 0.6, 0.7))
    col = g.mul(col, g.m("MULTIPLY_ADD", r2, 0.3, 0.85))                                    # board-to-board value
    col = g.n("ShaderNodeHueSaturation", {"Color": col, "Hue": g.m("MULTIPLY_ADD", r3, 0.04, 0.48), "Saturation": g.m("MULTIPLY_ADD", r, 0.25, 0.85)}).outputs[0]
    pores = TL.instance(nt, "TL_WoodPores", uv, Scale=700.0, Density=0.6, RingScale=45.0)
    col = g.mul(col, pores.outputs["Color"])
    fig = g.n("ShaderNodeTexWave", {"Vector": g.n("ShaderNodeMapping", {"Vector": uvr, "Scale": (2.5, 14.0, 1.0)}).outputs[0], "Scale": 1.0, "Distortion": 9.0, "Detail": 3.0, "Detail Scale": 1.5},
                wave_type="BANDS", bands_direction="Y", wave_profile="SIN").outputs["Fac"]   # broad cathedral / flame figure
    flat = g.rng(g.m("ABSOLUTE", g.n("ShaderNodeSeparateXYZ", {0: g.n("ShaderNodeNewGeometry").outputs["Normal"]}).outputs["Z"]), 0.75, 0.95)
    col = g.mul(col, g.m("ADD", 1.0, g.m("MULTIPLY", g.m("MULTIPLY_ADD", fig, 0.24, -0.12), flat)))   # figure only on broad flat faces: narrow edges fold it into chevrons
    ao = g.n("ShaderNodeAmbientOcclusion", {"Distance": 0.05}).outputs["AO"]
    col = g.mul(col, g.rng(ao, 0.0, 1.0, 0.45, 1.0))                                        # darker in corners / under rails
    patch = g.n("ShaderNodeTexNoise", {"Vector": g.n("ShaderNodeMapping", {"Vector": uvr, "Scale": (60.0, 60.0, 1.0)}).outputs[0], "Scale": 1.0, "Detail": 4.0}).outputs["Fac"]
    E = g.m("MULTIPLY", g.attr("edge"), g.m("MULTIPLY_ADD", patch, 2.0, -0.35), clamp=True)
    Wr, Gr = g.attr("wear"), g.attr("grime")
    light = g.mul(g.mul(d.outputs["Color"], (*bare, 1)), 0.85)
    col = g.mix(g.m("MULTIPLY", E, 0.55), col, light)                                       # rubbed arrises: lighter, bare wood
    col = g.mix(g.m("MULTIPLY", Wr, 0.3), col, g.mul(col, 1.35))                             # rubbed/polished zones a touch lighter
    col = g.mul(col, g.m("MULTIPLY_ADD", Gr, -0.5, 1.0))                                    # hand/foot grime darker
    rough = g.rng(rt.outputs["Color"], 0.0, 1.0, 0.55, 0.65)                                  # base wood under the wax: matte
    rough = g.m("MULTIPLY_ADD", pores.outputs["Roughness"], 0.3, rough)
    nrm = g.n("ShaderNodeNormalMap", {"Color": nm.outputs["Color"], "Strength": 0.11}).outputs[0]
    nrm = g.n("ShaderNodeBump", {"Height": pores.outputs["Height"], "Strength": 0.06, "Distance": 0.0005, "Normal": nrm}).outputs[0]
    if top:   # desk top: glass rings and scratches in Desk_Root-local coords (Object), all raise roughness
        ob = g.n("ShaderNodeTexCoord").outputs["Object"]
        wob = g.n("ShaderNodeTexNoise", {"Vector": ob, "Scale": 45.0, "Detail": 3.0}).outputs["Fac"]
        obxy = g.n("ShaderNodeVectorMath", {0: ob, 1: (1.0, 1.0, 0.0)}, operation="MULTIPLY").outputs[0]
        ring = None
        for cx, cy, rr, k in ((0.36, -0.13, 0.036, 1.0), (0.405, -0.075, 0.034, 0.18), (-0.47, 0.10, 0.041, 0.55), (0.12, 0.17, 0.030, 0.35)):   # one strong, one nearly gone
            dd = g.n("ShaderNodeVectorMath", {0: obxy, 1: (cx, cy, 0.0)}, operation="DISTANCE").outputs["Value"]
            dz = g.m("ADD", g.m("SUBTRACT", dd, rr), g.m("MULTIPLY_ADD", wob, 0.007, -0.0035))   # uneven, not a true circle
            band = g.m("MULTIPLY", g.m("MAXIMUM", g.rng(g.m("ABSOLUTE", dz), 0.0, 0.0045, k, 0.0), g.m("MULTIPLY", g.rng(dz, -0.024, -0.004, 0.0, 0.35 * k), g.rng(dz, -0.002, -0.004))), g.rng(g.n("ShaderNodeTexNoise", {"Vector": ob, "Scale": 30.0 + 7 * k, "Detail": 2.0}).outputs["Fac"], 0.47, 0.58, 0.0, 1.0))   # partial arcs: gaps where the noise is low
            halo = g.m("MULTIPLY", g.rng(g.m("ABSOLUTE", dz), 0.0, 0.012, k, 0.0), 0.5)   # wider low-gloss halo
            halos = halo if ring is None else g.m("MAXIMUM", halos, halo)
            ring = band if ring is None else g.m("MAXIMUM", ring, band)
        sc1 = TL.instance(nt, "TL_MicroScratches", ob, Scale=450.0, Density=0.12, Width=0.05, Direction=(1.0, 0.25, 0.0), Spread=1.9, Strength=1.0)
        sc2 = TL.instance(nt, "TL_MicroScratches", ob, Scale=300.0, Density=0.12, Width=0.03, Direction=(0.3, 0.95, 0.0), Spread=1.9, Strength=1.0)
        osx = g.n("ShaderNodeSeparateXYZ", {0: ob})
        zone = g.m("MULTIPLY", g.rng(osx.outputs["Y"], -0.02, -0.18), g.rng(g.m("ABSOLUTE", osx.outputs["X"]), 0.45, 0.25))   # use zone in front of the chair
        topf = g.rng(g.n("ShaderNodeSeparateXYZ", {0: g.n("ShaderNodeNewGeometry").outputs["Normal"]}).outputs["Z"], 0.8, 0.95)   # writing surface only, not the edge
        scr = g.m("MULTIPLY", g.m("MULTIPLY", g.m("MAXIMUM", sc1.outputs["Mask"], sc2.outputs["Mask"]), zone), topf)
        col = g.mix(g.m("MULTIPLY", ring, 0.2), col, (0.50, 0.42, 0.33, 1))                  # whitish water rings under the wax
        col = g.mix(g.m("MULTIPLY", scr, 0.35), col, light)
        rough = g.m("MULTIPLY_ADD", halos, 0.14, g.m("MULTIPLY_ADD", ring, 0.3, rough)); rough = g.m("MULTIPLY_ADD", scr, 0.25, rough)
        nrm = g.n("ShaderNodeBump", {"Height": g.m("SUBTRACT", 0.5, g.m("MULTIPLY", scr, 0.5)), "Strength": 0.25, "Distance": 0.0003, "Normal": nrm}).outputs[0]
    g.link(col, bs.inputs["Base Color"])
    g.link(g.m("MINIMUM", g.m("MAXIMUM", rough, 0.55), 0.75), bs.inputs["Roughness"])
    g.link(nrm, bs.inputs["Normal"])
    bs.inputs["Specular IOR Level"].default_value = 0.42
    # old wax, layered: thin coat (0.15..0.25) heavier where hands rest, thinner at rubbed edges, capped at grazing (facing ratio)
    facing = g.n("ShaderNodeLayerWeight", {"Blend": 0.5}).outputs["Facing"]
    use = g.m("MAXIMUM", Wr, Gr)
    cw = g.m("MULTIPLY", g.m("MULTIPLY_ADD", use, 0.05 + coat * 0.05, 0.15), g.m("SUBTRACT", 1.0, g.m("MULTIPLY", E, 0.8)))
    g.link(g.m("MULTIPLY", cw, g.rng(facing, 0.6, 1.0, 1.0, 0.45)), bs.inputs["Coat Weight"])
    g.link(g.m("MULTIPLY_ADD", use, -0.1, 0.45), bs.inputs["Coat Roughness"])
    # faint waxy/tacky sheen, plus sheen-borne dust on up-facing low-use areas
    nz = g.n("ShaderNodeSeparateXYZ", {0: g.n("ShaderNodeNewGeometry").outputs["Normal"]}).outputs["Z"]
    dust = g.m("MULTIPLY", g.m("MULTIPLY", g.rng(nz, 0.7, 0.95), g.m("SUBTRACT", 1.0, use)),
               g.rng(g.n("ShaderNodeTexNoise", {"Vector": g.n("ShaderNodeTexCoord").outputs["Object"], "Scale": 25.0, "Detail": 5.0}).outputs["Fac"], 0.4, 0.65), clamp=True)
    g.link(g.m("MULTIPLY_ADD", dust, 0.25, 0.14), bs.inputs["Sheen Weight"]); bs.inputs["Sheen Roughness"].default_value = 0.5
    g.link(g.mix(dust, (0.55, 0.45, 0.32, 1), (0.62, 0.58, 0.52, 1)), bs.inputs["Sheen Tint"])
    # micro-scratch anisotropy along the grain (UV U) where hands rest only
    g.link(g.m("MULTIPLY", Wr, 0.45), bs.inputs["Anisotropic"])
    g.link(g.n("ShaderNodeTangent", direction_type="UV_MAP", uv_map="UV").outputs[0], bs.inputs["Tangent"])
    # end grain: rings in the cross-section (re-seeded per object), darker, duller, no film
    e = bpy.data.materials.new(name + "_End"); e.use_nodes = True
    et = e.node_tree; ge = G(et); eb = et.nodes["Principled BSDF"]
    ev = ge.n("ShaderNodeVectorMath", {0: ge.n("ShaderNodeUVMap", uv_map="UV").outputs[0], 1: ge.m("MULTIPLY", ge.n("ShaderNodeObjectInfo").outputs["Random"], 3.1)}, operation="ADD").outputs[0]
    ew = ge.n("ShaderNodeTexWave", {"Vector": ev, "Scale": 90.0, "Distortion": 6.0, "Detail": 3.0, "Detail Scale": 2.5}, wave_type="RINGS", rings_direction="Z", wave_profile="SAW").outputs["Fac"]
    ec = ge.n("ShaderNodeValToRGB"); ge.link(ew, ec.inputs[0])
    ec.color_ramp.elements[0].color = (tint[0] * 0.20, tint[1] * 0.15, tint[2] * 0.13, 1)
    ec.color_ramp.elements[1].color = (tint[0] * 0.45, tint[1] * 0.34, tint[2] * 0.28, 1)
    ecol = ge.mul(ec.outputs[0], ge.rng(ge.n("ShaderNodeAmbientOcclusion", {"Distance": 0.03}).outputs["AO"], 0.0, 1.0, 0.5, 1.0))
    ge.link(ecol, eb.inputs["Base Color"])
    eb.inputs["Roughness"].default_value = 0.7; eb.inputs["Coat Weight"].default_value = 0.0
    ge.link(ge.n("ShaderNodeBump", {"Height": ew, "Strength": 0.35, "Distance": 0.0006}).outputs[0], eb.inputs["Normal"])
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

    def finish(self, name, parent, mats, edge_fn=None, wear_fn=None, deform=None, bevel=0.0015, seg=2, loc=(0, 0, 0), rot=(0, 0, 0), subsurf=0, flat=False, grime_fn=None):
        bm = self.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        we = bm.verts.layers.float.new("wear"); ee = bm.verts.layers.float.new("edge"); ge = bm.verts.layers.float.new("grime")
        for v in bm.verts:
            if grime_fn:
                v[ge] = grime_fn(v.co)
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


def block(name, parent, lo, hi, grain, mats, step=0.03, uvoff=None, wear_fn=None, deform=None, bevel=0.0015, seg=2, loc=(0, 0, 0), rot=(0, 0, 0), rnd=None, grime_fn=None):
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
    return M.finish(name, parent, mats, edge_fn, wear_fn, deform, bevel, seg, loc, rot, grime_fn=grime_fn)


def _sharp(poly):
    n = len(poly); out = []
    for i in range(n):
        a, b, c = Vector(poly[i - 1]), Vector(poly[i]), Vector(poly[(i + 1) % n])
        e1, e2 = (b - a), (c - b)
        out.append(1.0 if e1.length > 0 and e2.length > 0 and e1.angle(e2) > math.radians(28) else 0.0)
    return out


def prism(name, parent, poly, axis, t0, t1, mats, step=0.03, wear_fn=None, deform=None, bevel=0.0008, seg=1, loc=(0, 0, 0), rot=(0, 0, 0), rnd=None, grain_end=True, grime_fn=None):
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
    return M.finish(name, parent, mats, edge_fn, wear_fn, deform, bevel, seg, loc, rot, grime_fn=grime_fn)


def rect_poly(p0, p1, q0, q1):
    return [(p0, q0), (p1, q0), (p1, q1), (p0, q1)]


def arc_pts(cx, cz, r, a0, a1, n):
    """(x, z) points on a circle, angles in degrees (0 = +x axis, CCW)."""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def lathe(name, parent, prof, mats, seg=28, wear_fn=None, deform=None, bevel=0, loc=(0, 0, 0), rot=(0, 0, 0), rnd=None, subsurf=0, cap_bottom=True, cap_top=True, grain_axis_z=True, grime_fn=None):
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
    return M.finish(name, parent, mats, edge_fn, wear_fn, deform, bevel, 1, loc, rot, subsurf, grime_fn=grime_fn)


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


def sweep(name, parent, tubes, mats, seg=16, loc=(0, 0, 0), rot=(0, 0, 0), smooth=True):
    """Tubes along 3D polylines, built with numpy into one mesh. tubes: [dict(P=(K,3), R=(K,), up=(3,), fy=1 (cross-section squash
    along the binormal, i.e. `up`), shape=f(theta (seg,), s (K,)) -> (K,seg) radius factor, attrs={name: f(verts (n,3)) -> (n,)},
    side=slot, end=slot or None (no caps))]. UV "UV": U = arc length (grain/fibre direction), V = angle * mean radius (metres).
    Point attributes edge/wear/grime (+ any in attrs) default 0."""
    import numpy as np
    V, F, UV, MI, AT = [], [], [], [], {}
    nv = 0
    th = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    for t in tubes:
        P = np.asarray(t["P"], float); R = np.asarray(t["R"], float); K = len(P)
        assert K >= 2 and R.shape == (K,) and (R > 0).all(), name
        T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
        up = np.asarray(t.get("up", (0, 0, 1)), float)
        N = np.zeros_like(P); n0 = np.cross(up, T[0])
        if np.linalg.norm(n0) < 1e-6:
            n0 = np.cross((1, 0, 0), T[0])
        N[0] = n0 / np.linalg.norm(n0)
        for i in range(1, K):   # parallel transport
            n = N[i - 1] - T[i] * (N[i - 1] @ T[i]); N[i] = n / np.linalg.norm(n)
        Bn = np.cross(T, N)
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        rr = R[:, None] * (t["shape"](th, s) if "shape" in t else 1.0)
        fy = np.asarray(t.get("fy", 1.0), float)
        fy = fy[:, None, None] if fy.ndim else fy        # scalar or per-ring squash
        X = P[:, None, :] + rr[..., None] * (np.cos(th)[None, :, None] * N[:, None, :] + fy * np.sin(th)[None, :, None] * Bn[:, None, :])
        X = X.reshape(-1, 3); V.append(X)
        i, j = np.meshgrid(np.arange(K - 1), np.arange(seg), indexing="ij"); i, j = i.ravel(), j.ravel()
        q = np.stack([i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j], 1) + nv
        F += q.tolist()
        R0 = R.mean()
        u = np.stack([s[i], s[i], s[i + 1], s[i + 1]], 1)
        v = np.stack([j, j + 1, j + 1, j], 1) * (2 * np.pi / seg) * R0
        UV.append(np.stack([u, v], 2).reshape(-1, 2)); MI += [t.get("side", 0)] * len(q)
        if t.get("end") is not None:
            for k, rev in ((0, True), (K - 1, False)):
                ring = [nv + k * seg + jj for jj in range(seg)]
                F.append(ring[::-1] if rev else ring); MI.append(t["end"])
                UV.append(X[[r - nv for r in (ring[::-1] if rev else ring)]][:, :2])
        for a in set(["edge", "wear", "grime"]) | set(t.get("attrs", {})):
            AT.setdefault(a, []).append(t["attrs"][a](X) if a in t.get("attrs", {}) else np.zeros(len(X)))
        nv += len(X)
    import numpy as np
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.concatenate(V).tolist(), [], F)
    uvl = me.uv_layers.new(name="UV"); uvl.data.foreach_set("uv", np.concatenate(UV).ravel())
    me.polygons.foreach_set("material_index", MI)
    for a, arrs in AT.items():
        me.attributes.new(a, "FLOAT", "POINT").data.foreach_set("value", np.concatenate(arrs).astype(np.float32))
    if smooth:
        me.shade_smooth()
    for m in mats:
        me.materials.append(m)
    me.validate()
    return B.new_obj(name, me, parent, loc, rot)
