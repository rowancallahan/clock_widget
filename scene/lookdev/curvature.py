"""numpy-baked curvature -> edge wear + cavity dirt. apply(scene) is called by shading_fix.apply (build.py --shading).
1. Meshes of the target objects (clock case, desk, chair, bookcase, wainscot, beams, cornice) are subdivided in place (flat, no shape change)
   until no edge is longer than MAXLEN, so a vertex attribute can resolve a ~2.5 cm edge band.
2. Per-vertex signed curvature "curv" (point float attribute) = length-weighted mean of the signed dihedral angle of the incident edges,
   in radians: > 0 convex (ridges, arrises), < 0 concave (inner corners, grooves). Pure numpy (no python loops over faces).
3. Shader: edge = smoothstep(curv) lightens/roughens (finish rubbed off), cavity = smoothstep(-curv) darkens toward dirt and roughens.
Original algorithm (dihedral-angle vertex curvature); no third-party code adapted. Asserts, no error handling."""
import bpy, bmesh, math, re
import numpy as np
from mathutils import Vector
from materials import N, bsdf_of, src

MAXLEN = 0.025                       # m, max edge length after subdivision
CUTS_MAX = 24
TARGET = re.compile(r"^(Desk|Panel|Rail|RailVX|RailVY|FrameDark|vintage_grandfather_clock_01)$")
EDGE_GAIN, CAVITY_DARK = 0.55, 0.45  # strengths at full mask
DIRT = (0.16, 0.12, 0.085, 1)


def subdivide(me):
    bm = bmesh.new(); bm.from_mesh(me)
    longest = max((e.calc_length() for e in bm.edges), default=0.0)
    cuts = min(CUTS_MAX, int(math.ceil(longest / MAXLEN)) - 1)
    if cuts > 0:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    bm.to_mesh(me); bm.free(); me.update()
    return cuts


def curvature(me):
    """Per-vertex signed curvature, float32 [nverts]."""
    nv, ne, npoly = len(me.vertices), len(me.edges), len(me.polygons)
    v = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", v); v = v.reshape(nv, 3)
    ev = np.empty(ne * 2, np.int32); me.edges.foreach_get("vertices", ev); ev = ev.reshape(ne, 2)
    pn = np.empty(npoly * 3, np.float32); me.polygons.foreach_get("normal", pn); pn = pn.reshape(npoly, 3)
    pc = np.empty(npoly * 3, np.float32); me.polygons.foreach_get("center", pc); pc = pc.reshape(npoly, 3)
    nl = len(me.loops)
    le = np.empty(nl, np.int32); me.loops.foreach_get("edge_index", le)
    ls = np.empty(npoly, np.int32); me.polygons.foreach_get("loop_start", ls)
    lt = np.empty(npoly, np.int32); me.polygons.foreach_get("loop_total", lt)
    lp = np.repeat(np.arange(npoly, dtype=np.int32), lt)
    assert len(lp) == nl
    order = np.argsort(le, kind="stable"); le_s, lp_s = le[order], lp[order]
    cnt = np.bincount(le, minlength=ne)
    two = np.flatnonzero(cnt == 2)                                   # manifold interior edges; boundary/non-manifold edges get 0
    first = np.searchsorted(le_s, two)
    p1, p2 = lp_s[first], lp_s[first + 1]
    n1, n2 = pn[p1], pn[p2]
    ang = np.arccos(np.clip((n1 * n2).sum(1), -1, 1))
    convex = ((pc[p2] - pc[p1]) * n1).sum(1) < 0                     # the other face lies behind the first face's plane
    sgn = np.where(convex, 1.0, -1.0) * ang
    a, b = ev[two, 0], ev[two, 1]
    w = np.linalg.norm(v[a] - v[b], axis=1)
    num, den = np.zeros(nv), np.zeros(nv)
    np.add.at(num, a, sgn * w); np.add.at(num, b, sgn * w)
    np.add.at(den, a, w); np.add.at(den, b, w)
    c = (num / np.maximum(den, 1e-9)).astype(np.float32)
    assert np.isfinite(c).all()
    return c


def bake(scene):
    done, tris = {}, 0
    for o in scene.objects:
        if o.type != "MESH" or o.hide_render or not any(s.material and TARGET.match(s.material.name.split(".")[0]) for s in o.material_slots): continue
        me = o.data
        if me.name in done: continue
        assert not o.modifiers or all(m.type != "SUBSURF" for m in o.modifiers), o.name
        subdivide(me)
        c = curvature(me)
        at = me.attributes.get("curv") or me.attributes.new("curv", "FLOAT", "POINT")
        at.data.foreach_set("value", c)
        done[me.name] = (float(c.min()), float(c.max())); tris += len(me.loop_triangles)
    assert done, "no target meshes"
    return done, tris


def shade(m):
    """Wear on convex curvature, dirt in concave curvature. Works on the final Base Color / Roughness sources."""
    for b in bsdf_of(m):
        if b.inputs["Transmission Weight"].default_value > 0.5: continue
        t = N(m.node_tree)
        at = t.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="curv").outputs["Fac"]
        edge = t.rng(at, 0.25, 0.9)                                   # arrises: 15-50 deg average dihedral on the incident edges
        cav = t.rng(t.math("MULTIPLY", at, -1.0), 0.2, 0.8)
        col = src(t, b.inputs["Base Color"])
        col = t.mul(col, (1.9, 1.75, 1.55, 1), t.math("MULTIPLY", edge, EDGE_GAIN))
        col = t.mix(t.math("MULTIPLY", cav, CAVITY_DARK), col, DIRT)
        t.put(b.inputs["Base Color"], col)
        r = src(t, b.inputs["Roughness"])
        t.put(b.inputs["Roughness"], t.math("ADD", r, t.math("ADD", t.math("MULTIPLY", edge, 0.12), t.math("MULTIPLY", cav, 0.2)), clamp=True))


def apply(scene):
    done, tris = bake(scene)
    n = 0
    for m in {s.material for o in scene.objects if o.type == "MESH" and not o.hide_render for s in o.material_slots if s.material and TARGET.match(s.material.name.split(".")[0])}:
        shade(m); n += 1
    print(f"curvature: {len(done)} meshes baked, {tris} triangles, {n} materials")
