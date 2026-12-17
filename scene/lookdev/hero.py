"""Hero rebuilds of the UNOWNED scene objects (see docs/object-audit.md). apply(B, room) runs after build.assert_dimensions and BEFORE
lookdev/materials.apply + grime.apply. B = the scene/build.py module. Asserts only.
  floor boards (individual chestnut boards, gaps, cupping, height steps, wear path)   skirting (profiled, mitred, 4 walls)
  door + brass hardware (N wall)   switch + socket (S wall)   pencils/pen   notebook   lamp cable   sills + left jambs (both windows)"""
import bpy, bmesh, math, os, random, sys
import numpy as np
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import palette
from grime import _T
from PIL import Image


# ----------------------------------------------------------------------------- helpers
def mk(name, verts, faces, mat, parent, smooth=False, loc=(0, 0, 0), rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
    for p in me.polygons: p.use_smooth = smooth
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    o.parent, o.location, o.rotation_euler = parent, loc, rot
    if mat: me.materials.append(mat)
    return o


def from_bm(name, bm, mat, parent, smooth=True, loc=(0, 0, 0), rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = smooth
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    o.parent, o.location, o.rotation_euler = parent, loc, rot
    if mat: me.materials.append(mat)
    return o


def bevelled_box(name, size, r, mat, parent, loc=(0, 0, 0), rot=(0, 0, 0), seg=2, smooth=True):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co.x *= size[0]; v.co.y *= size[1]; v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=r, segments=seg, affect="EDGES")
    return from_bm(name, bm, mat, parent, smooth, loc, rot)


def lathe(name, prof, mat, parent, seg=32, loc=(0, 0, 0), rot=(0, 0, 0), smooth=True):
    """Revolve [(radius, z), ...] about Z. Radius 0 allowed at the ends."""
    bm = bmesh.new(); rings = []
    for r, z in prof:
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)] if r > 1e-9 else [bm.verts.new((0, 0, z))])
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            if len(a) == 1: bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1: bm.faces.new((a[i], a[j], b[0]))
            else: bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return from_bm(name, bm, mat, parent, smooth, loc, rot)


def tube(name, pts, r, mat, parent, seg=10):
    """Smooth tube along a polyline (parent-local points), r constant or callable(i)->radius."""
    bm = bmesh.new(); ring = []
    P = [Vector(p) for p in pts]
    for i, p in enumerate(P):
        d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        a = d.cross(Vector((0, 0, 1)))
        if a.length < 1e-4: a = d.cross(Vector((1, 0, 0)))
        a.normalize(); b = d.cross(a)
        rr = r(i) if callable(r) else r
        ring.append([bm.verts.new(p + (a * math.cos(2 * math.pi * k / seg) + b * math.sin(2 * math.pi * k / seg)) * rr) for k in range(seg)])
    for ra, rb in zip(ring[:-1], ring[1:]):
        for k in range(seg): bm.faces.new((ra[k], ra[(k + 1) % seg], rb[(k + 1) % seg], rb[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return from_bm(name, bm, mat, parent, True)


class M:
    """Principled material builder on top of _T."""
    def __init__(s, name):
        s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.nt = s.m.node_tree
        s.nt.nodes.clear(); s.t = _T(s.nt)
        s.b = s.t.node("ShaderNodeBsdfPrincipled"); out = s.t.node("ShaderNodeOutputMaterial")
        s.nt.links.new(s.b.outputs[0], out.inputs[0])
        s.geo = s.t.node("ShaderNodeNewGeometry"); s.oi = s.t.node("ShaderNodeObjectInfo"); s.tc = s.t.node("ShaderNodeTexCoord")
    def set(s, **kw):
        for k, v in kw.items(): s.t.put(s.b.inputs[k.replace("_", " ")], v)
        return s
    def bump(s, h, strength=0.3, dist=0.002):
        n = s.t.node("ShaderNodeBump"); n.inputs["Strength"].default_value, n.inputs["Distance"].default_value = strength, dist
        s.nt.links.new(h, n.inputs["Height"]); s.nt.links.new(n.outputs["Normal"], s.b.inputs["Normal"]); return n


def painted(name, layers, rough=0.55, chip=0.5, seed=0.0, scale=1.0):
    """Layered old paint: raw wood under 2-3 coats, worn through at convex edges (AO inside) and by noise; craquelure via voronoi bump.
    layers = [top, mid, wood] sRGB hex, top coat first."""
    m = M(name); t = m.t
    top, mid, wood = (palette.lin(c) for c in layers)
    pos = m.tc.outputs["Object"]
    ao = t.node("ShaderNodeAmbientOcclusion", inside=True, only_local=True, samples=4); ao.inputs["Distance"].default_value = 0.01
    lo, hi = t.noise(pos, 6 * scale, seed, 6), t.noise(pos, 90 * scale, seed + 3, 4)
    edge = t.rng(t.math("SUBTRACT", 1.0, ao.outputs["AO"]), 0.25, 0.7)
    chipm = t.math("MULTIPLY", edge, t.rng(t.math("ADD", t.math("MULTIPLY", lo, 0.6), t.math("MULTIPLY", hi, 0.4)), 0.35, 0.55))
    rubbed = t.rng(t.math("ADD", t.math("MULTIPLY", chipm, 1.4), t.math("MULTIPLY", t.rng(lo, 0.62, 0.8), 0.25)), 0.35, 0.7)   # through top coat
    bare = t.rng(chipm, 0.55, 0.9)                                                                                          # through all coats
    tone = t.mix(t.math("MULTIPLY", t.rng(hi, 0.3, 0.7), 0.35), top, tuple(c * 0.9 for c in top[:3]) + (1,))
    col = t.mix(rubbed, tone, mid)
    col = t.mix(bare, col, wood)
    vor = t.node("ShaderNodeTexVoronoi", feature="F1"); vor.inputs["Scale"].default_value = 140 * scale
    t.nt.links.new(pos, vor.inputs["Vector"])
    m.set(Base_Color=col, Roughness=t.math("SUBTRACT", t.math("ADD", rough, t.math("MULTIPLY", bare, 0.2)), t.math("MULTIPLY", t.rng(lo, 0.4, 0.6), 0.1)), Coat_Weight=0.15, Coat_Roughness=0.3)
    m.bump(t.math("SUBTRACT", t.math("ADD", t.math("MULTIPLY", hi, 0.4), t.math("MULTIPLY", t.rng(vor.outputs["Distance"], 0.0, 0.3), 0.25)), t.math("MULTIPLY", rubbed, 0.6)), 0.5, 0.0015)
    return m.m


def brass_hw(B):
    return B.brass_mat()


# ----------------------------------------------------------------------------- floor
FLOOR_TEX = "oak_veneer_01"
BOARD_T = 0.020          # board thickness below the top
GAP = 0.0012


def floor_boards(B, room):
    import materials as MT
    rnd = random.Random(11); nrnd = np.random.RandomState(11)
    hx, hy = B.RX / 2, B.RY / 2
    # layout: boards run along x (toward the window), random widths 0.12-0.17, staggered butt joints
    rows, y = [], -hy
    while y < hy - 0.02:
        w = rnd.uniform(0.12, 0.17); w = min(w, hy - y); rows.append((y, y + w)); y += w
    # wear path: door -> chair -> window, plus desk front (room-local polylines)
    path = [(-0.4, 1.85), (-0.55, 1.0), (-0.1, 0.2), (-1.0, -0.35), (-1.5, -0.35)]
    def wear_at(x, yy):
        d = 9.0
        for (ax, ay), (bx, by) in zip(path[:-1], path[1:]):
            ab = np.array([bx - ax, by - ay]); ap = np.stack([x - ax, yy - ay], -1)
            tt = np.clip((ap @ ab) / (ab @ ab), 0, 1); q = np.array([ax, ay]) + tt[..., None] * ab
            d = np.minimum(d, np.linalg.norm(np.stack([x, yy], -1) - q, axis=-1))
        return np.exp(-(d / 0.30) ** 2)
    V, F, UV, BID, WEAR = [], [], [], [], []
    def vert(x, yy, z, bid, u, v):
        V.append((x, yy, z)); BID.append(bid); WEAR.append(float(wear_at(np.array(x), np.array(yy)))); UV.append((u, v)); return len(V) - 1
    nb = 0
    for ri, (y0, y1) in enumerate(rows):
        x = -hx - rnd.uniform(0, 0.5)
        while x < hx:
            L = rnd.uniform(0.7, 2.1); x0, x1 = max(x, -hx), min(x + L, hx); x = x + L
            if x1 - x0 < 0.25: continue
            bid = rnd.random(); zb = rnd.gauss(0, 0.00025); tilt = rnd.gauss(0, 0.0002); cup = rnd.uniform(0.0002, 0.0007)
            uo, vo = rnd.random() * 7, rnd.random() * 7
            g0, g1 = GAP / 2, GAP / 2
            xa, xb, ya, yb = x0 + g0 + 0.0013, x1 - g1 - 0.0013, y0 + g0 + 0.0013, y1 - g1 - 0.0013
            nx, ny = max(2, int((xb - xa) / 0.045)), 6
            xs, ys = np.linspace(xa, xb, nx + 1), np.linspace(ya, yb, ny + 1)
            def h(px, py):
                s = (py - (y0 + y1) / 2) / ((y1 - y0) / 2)
                return zb + tilt * (px - x0) / 1.0 + cup * (s * s - 0.33) + 0.00015 * math.sin(px * 37 + bid * 20) * math.sin(py * 61 + bid * 9)
            def uv(px, py): return ((px - x0) / 0.9 + uo, (py - y0) / 0.9 + vo)
            grid = [[vert(px, py, h(px, py), bid, *uv(px, py)) for px in xs] for py in ys]   # grid[j][i]
            for j in range(ny):
                for i in range(nx): F.append((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            # perimeter CCW from above: bottom edge (j=0, i->), right (i=nx, j->), top (j=ny, i<-), left (i=0, j<-)
            per = [(0, i) for i in range(nx)] + [(j, nx) for j in range(ny)] + [(ny, i) for i in range(nx, 0, -1)] + [(j, 0) for j in range(ny, 0, -1)]
            ring_b, ring_c = [], []
            for (j, i) in per:
                px, py = xs[i], ys[j]
                ox = -0.0013 if i == 0 else (0.0013 if i == nx else 0.0); oy = -0.0013 if j == 0 else (0.0013 if j == ny else 0.0)
                ring_b.append(vert(px + ox, py + oy, h(px, py) - 0.0009, bid, *uv(px + ox, py + oy)))
                ring_c.append(vert(px + ox, py + oy, -BOARD_T, bid, *uv(px + ox, py + oy)))
            n = len(per)
            for k in range(n):
                a, b = grid[per[k][0]][per[k][1]], grid[per[(k + 1) % n][0]][per[(k + 1) % n][1]]
                F.append((a, ring_b[k], ring_b[(k + 1) % n], b)); F.append((ring_b[k], ring_c[k], ring_c[(k + 1) % n], ring_b[(k + 1) % n]))
            nb += 1
    V = np.array(V, dtype=np.float32)
    mat = floor_mat(B, nb)
    o = mk("Hero_FloorBoards", V, F, mat, room, smooth=False)
    me = o.data
    # per-face / per-point attributes
    at = me.attributes.new("bid", "FLOAT", "POINT"); at.data.foreach_set("value", np.array(BID, dtype=np.float32))
    aw = me.attributes.new("wear", "FLOAT", "POINT"); aw.data.foreach_set("value", np.array(WEAR, dtype=np.float32))
    uvl = me.uv_layers.new(name="UVMap")
    loops_v = np.empty(len(me.loops), dtype=np.int32); me.loops.foreach_get("vertex_index", loops_v)
    uva = np.array(UV, dtype=np.float32)[loops_v]; uvl.data.foreach_set("uv", uva.ravel())
    # smooth-shade only the top grids by angle so chamfers stay crisp
    for p in me.polygons: p.use_smooth = True
    # subfloor in the gaps: dark dusty plane under the boards (the old Floor plane, lowered)
    fl = bpy.data.objects["Floor"]; fl.location.z = -BOARD_T + 0.002
    fm = M("FloorGap"); fm.set(Base_Color=palette.lin("#1d140d"), Roughness=0.95)
    fl.data.materials.clear(); fl.data.materials.append(fm.m)
    print(f"hero floor: {nb} boards, {len(me.polygons)} polys")
    return o


def floor_mat(B, nboards):
    import materials as MT
    tex = MT.ph(MT.PH["floor"], "2k")
    mean = float(np.asarray(Image.open(tex["Diffuse"]).convert("L").resize((64, 64))).mean() / 255.0) ** 2.2
    m = M("HFloor"); t = m.t
    uv = t.node("ShaderNodeUVMap"); uv.uv_map = "UVMap"
    bid = t.node("ShaderNodeAttribute", attribute_name="bid", attribute_type="GEOMETRY").outputs["Fac"]
    wear = t.node("ShaderNodeAttribute", attribute_name="wear", attribute_type="GEOMETRY").outputs["Fac"]
    mp = t.node("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0); t.nt.links.new(uv.outputs[0], mp.inputs["Vector"])
    def img(path, nc=False):
        n = t.node("ShaderNodeTexImage", extension="REPEAT"); n.image = bpy.data.images.load(path, check_existing=True)
        if nc: n.image.colorspace_settings.name = "Non-Color"
        t.nt.links.new(mp.outputs[0], n.inputs["Vector"]); return n.outputs["Color"]
    d, r, nrm = img(tex["Diffuse"]), img(tex["Rough"], True), img(tex["nor_gl"], True)
    lum = t.node("ShaderNodeRGBToBW"); t.nt.links.new(d, lum.inputs[0])
    grain = t.math("DIVIDE", lum.outputs[0], mean * 1.0, clamp=False)   # normalised grain luminance, mean ~1
    pal = palette.ramp(t, "chestnut", t.rng(t.math("ADD", bid, t.math("MULTIPLY", t.noise(m.tc.outputs["Object"], 1.3, t.math("MULTIPLY", bid, 30.0), 2), 0.18)), 0.05, 1.05, 0.15, 1.0))   # boards never sit at the dark extreme
    col = t.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); col.inputs[0].default_value = 1.0
    t.nt.links.new(pal, col.inputs[6])
    gg = t.node("ShaderNodeCombineColor"); [t.nt.links.new(t.math("ADD", 0.25, t.math("MULTIPLY", grain, 0.75), clamp=False), gg.inputs[i]) for i in range(3)]
    t.nt.links.new(gg.outputs[0], col.inputs[7])
    # board end-grain darkening is carried by AO; worn path: lighter, less saturated, glossier, scratched
    worn = t.math("MULTIPLY", wear, t.rng(t.noise(m.tc.outputs["Object"], 7.0, 4.0, 4), 0.3, 0.7, 0.4, 1.0))
    c2 = t.mix(t.math("MULTIPLY", worn, 0.18), col.outputs[2], palette.lin("#8c6a47"))   # worn varnish: a touch paler, not bleached
    scratch = t.node("ShaderNodeTexWave", wave_type="BANDS", bands_direction="X"); scratch.inputs["Scale"].default_value = 70.0; scratch.inputs["Distortion"].default_value = 6.0; scratch.inputs["Detail"].default_value = 3.0
    t.nt.links.new(m.tc.outputs["Object"], scratch.inputs["Vector"])
    m.set(Base_Color=c2, Roughness=t.math("SUBTRACT", t.math("ADD", 0.62, t.math("MULTIPLY", r, 0.25)), t.math("MULTIPLY", worn, 0.22), clamp=True), Specular_IOR_Level=0.45, Coat_Weight=0.2, Coat_Roughness=0.35)
    nn = t.node("ShaderNodeNormalMap"); nn.inputs["Strength"].default_value = 0.7; t.nt.links.new(nrm, nn.inputs["Color"])
    bn = m.bump(t.math("MULTIPLY", t.rng(scratch.outputs["Fac"], 0.8, 1.0), t.math("ADD", 0.2, worn)), 0.25, 0.0008)
    t.nt.links.new(nn.outputs[0], bn.inputs["Normal"])
    return m.m


# ----------------------------------------------------------------------------- skirting
SKIRT_PROFILE = [(0.0, 0.0), (0.032, 0.0), (0.032, 0.115), (0.0305, 0.121), (0.026, 0.123), (0.0245, 0.128), (0.0245, 0.140), (0.0225, 0.150),
                 (0.0185, 0.158), (0.012, 0.164), (0.0075, 0.168), (0.0, 0.170)]   # (depth from wall, height): plinth + ogee cap


def skirting(B, room, door):
    hx, hy = B.RX / 2, B.RY / 2
    mat = painted("HSkirt", ["#4a2f1c", "#3a2416", "#2a1a10"], rough=0.45, seed=5.0)   # stained walnut, rubbed through at the arrises
    runs = [("W", "x", -hx, +1, hy), ("E", "x", hx, -1, hy), ("S", "y", -hy, +1, hx), ("N", "y", hy, -1, hx)]
    objs = []
    for nm, axis, pos, sgn, half in runs:
        spans = [(-half, half)]
        if nm == "N": spans = [(-half, door[0] - 0.005), (door[1] + 0.005, half)]
        for si, (a, b) in enumerate(spans):
            mitre_a = si == 0 or nm != "N"; mitre_b = si == len(spans) - 1 or nm != "N"
            bm = bmesh.new(); rows = []
            for d, z in SKIRT_PROFILE:
                ta = a + (d if (a == -half) else 0.0); tb = b - (d if (b == half) else 0.0)   # mitre only at room corners
                rows.append(((ta, d, z), (tb, d, z)))
            vs = []
            for (pa, pb) in rows:
                vs.append((bm.verts.new((pa[0], pa[1], pa[2])), bm.verts.new((pb[0], pb[1], pb[2]))))
            for (a0, b0), (a1, b1) in zip(vs[:-1], vs[1:]): bm.faces.new((a0, b0, b1, a1))
            # end caps
            bm.faces.new([v[0] for v in vs]); bm.faces.new([v[1] for v in reversed(vs)])
            # map (t, d, z) -> room-local x,y,z
            for v in bm.verts:
                t_, d_, z_ = v.co
                v.co = Vector((pos + sgn * d_, t_, z_)) if axis == "x" else Vector((t_, pos + sgn * d_, z_))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            o = from_bm(f"Hero_Skirt_{nm}{si}", bm, mat, room, smooth=False)
            # outward normals: flip if the first face points into the wall
            objs.append(o)
    return objs


# ----------------------------------------------------------------------------- door + hardware
DOOR_X0, DOOR_X1, DOOR_H = -0.82, 0.02, 2.05


def door(B, room):
    hy = B.RY / 2
    paint = painted("HDoor", ["#6e7b62", "#b3a273", "#4b3220"], rough=0.5, seed=17.0, scale=1.0)   # sage over ochre over chestnut
    trim = painted("HDoorTrim", ["#d4c8a8", "#8a9477", "#4b3220"], rough=0.5, seed=29.0)
    brass = brass_hw(B)
    wall = hy  # N wall plane (inward = -y)
    cx, W = (DOOR_X0 + DOOR_X1) / 2, DOOR_X1 - DOOR_X0
    ob = []
    def blk(nm, x0, x1, z0, z1, o0, o1, mat, r=0.003):
        ob.append(bevelled_box(nm, (x1 - x0, o1 - o0, z1 - z0), r, mat, room, loc=((x0 + x1) / 2, wall - (o0 + o1) / 2, (z0 + z1) / 2)))
    # casing (architrave) 0.09 wide, 0.026 proud of the panelling; head slightly wider (mitred look by overlapping head on stiles)
    cw = 0.09; o_leaf = 0.050
    blk("Hero_Door_CasingL", DOOR_X0 - cw, DOOR_X0, 0.0, DOOR_H + cw, 0.0, 0.058, trim, 0.004)
    blk("Hero_Door_CasingR", DOOR_X1, DOOR_X1 + cw, 0.0, DOOR_H + cw, 0.0, 0.058, trim, 0.004)
    blk("Hero_Door_CasingHead", DOOR_X0 - cw - 0.015, DOOR_X1 + cw + 0.015, DOOR_H, DOOR_H + cw, 0.0, 0.064, trim, 0.004)
    blk("Hero_Door_CasingCap", DOOR_X0 - cw - 0.03, DOOR_X1 + cw + 0.03, DOOR_H + cw, DOOR_H + cw + 0.028, 0.0, 0.074, trim, 0.006)
    # leaf: stiles / rails with four raised panels, 0.045 thick, 0.006 recessed behind the casing front
    sw, rw = 0.115, 0.14
    blk("Hero_Door_Core", DOOR_X0 + 0.005, DOOR_X1 - 0.005, 0.0, DOOR_H - 0.005, 0.0, 0.040, paint, 0.002)
    blk("Hero_Door_StileL", DOOR_X0 + 0.005, DOOR_X0 + 0.005 + sw, 0.0, DOOR_H - 0.005, 0.0, 0.050, paint, 0.003)
    blk("Hero_Door_StileR", DOOR_X1 - 0.005 - sw, DOOR_X1 - 0.005, 0.0, DOOR_H - 0.005, 0.0, 0.050, paint, 0.003)
    zr = [0.0, 0.30, 0.95, 1.18, DOOR_H - 0.005]   # rail bands: bottom, lock rail between 0.95-1.18 handled below
    for nm, z0, z1, h in (("Bot", 0.0, 0.22, 0.050), ("Lock", 0.92, 1.08, 0.050), ("Mid", 1.50, 1.60, 0.050), ("Top", DOOR_H - 0.005 - rw, DOOR_H - 0.005, 0.050)):
        blk(f"Hero_Door_Rail{nm}", DOOR_X0 + 0.005 + sw, DOOR_X1 - 0.005 - sw, z0, z1, 0.0, h, paint, 0.003)
    # raised panels (two tall lower, two upper) with bevelled field
    px0, px1 = DOOR_X0 + 0.005 + sw + 0.012, DOOR_X1 - 0.005 - sw - 0.012
    for pi, (z0, z1) in enumerate(((0.235, 0.905), (1.095, 1.485), (1.615, DOOR_H - rw - 0.02))):
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts: v.co = Vector(((px1 - px0) * v.co.x, 0.014 * v.co.y, (z1 - z0) * v.co.z))
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.006, segments=2, affect="EDGES")
        ob.append(from_bm(f"Hero_Door_Panel{pi}", bm, paint, room, True, (cx, wall - 0.043, (z0 + z1) / 2)))
    # brass: 3 butt hinges on the left stile, knob + escutcheon, key-plate, kick strip
    for hi_, hz in enumerate((0.25, 1.02, 1.80)):
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.0055, radius2=0.0055, depth=0.10)
        o = from_bm(f"Hero_Hinge{hi_}_barrel", bm, brass, room, True, (DOOR_X0 + 0.004, wall - 0.054, hz))
        ob.append(o)
        ob.append(bevelled_box(f"Hero_Hinge{hi_}_leaf", (0.040, 0.0025, 0.10), 0.0008, brass, room, loc=(DOOR_X0 + 0.022, wall - 0.0535, hz)))
        for k in (-0.035, 0.0, 0.035):
            bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.0035, radius2=0.0035, depth=0.002)
            ob.append(from_bm(f"Hero_Hinge{hi_}_screw{k}", bm, brass, room, True, (DOOR_X0 + 0.030, wall - 0.0555, hz + k), (math.radians(90), 0, 0)))
    kx, kz = DOOR_X1 - 0.005 - 0.055, 1.00
    ob.append(bevelled_box("Hero_Door_LockPlate", (0.045, 0.003, 0.17), 0.001, brass, room, loc=(kx, wall - 0.0515, kz)))
    ob.append(lathe("Hero_Door_Rose", [(0.0, 0.0), (0.026, 0.0), (0.027, 0.002), (0.022, 0.006), (0.012, 0.009), (0.0, 0.009)], brass, room, 32, (kx, wall - 0.053, kz + 0.04), (math.radians(90), 0, 0)))
    ob.append(lathe("Hero_Door_Knob", [(0.0, 0.0), (0.008, 0.0), (0.0075, 0.030), (0.010, 0.036), (0.020, 0.052), (0.0255, 0.068), (0.026, 0.078), (0.021, 0.094), (0.010, 0.104), (0.0, 0.106)], brass, room, 40, (kx, wall - 0.062, kz + 0.04), (math.radians(90), 0, 0)))
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.0042, radius2=0.0042, depth=0.004)
    ob.append(from_bm("Hero_Door_KeyholeRound", bm, bpy.data.materials["HKeyhole"] if "HKeyhole" in bpy.data.materials else M("HKeyhole").set(Base_Color=(0.005, 0.004, 0.003, 1), Roughness=0.9).m, room, True, (kx, wall - 0.0535, kz - 0.035), (math.radians(90), 0, 0)))
    ob.append(bevelled_box("Hero_Door_KeyholeSlot", (0.0022, 0.004, 0.016), 0.0004, bpy.data.materials["HKeyhole"], room, loc=(kx, wall - 0.0535, kz - 0.050)))
    ob.append(bevelled_box("Hero_Door_KickPlate", (W - 0.06, 0.003, 0.12), 0.001, brass, room, loc=(cx, wall - 0.0515, 0.12)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.0035, radius2=0.0035, depth=0.002)
            ob.append(from_bm(f"Hero_Door_KickScrew{sx}{sz}", bm, brass, room, True, (cx + sx * (W / 2 - 0.045), wall - 0.054, 0.14 + sz * 0.065), (math.radians(90), 0, 0)))
    return ob


# ----------------------------------------------------------------------------- switch + socket (S wall)
def switchgear(B, room):
    hy = B.RY / 2; wall = -hy
    plate = M("HPlate"); t = plate.t
    plate.set(Base_Color=t.mix(t.rng(t.noise(plate.tc.outputs["Object"], 40.0, 1.0, 3), 0.4, 0.7, 0.0, 0.5), palette.lin("#dcd0b4"), palette.lin("#b8a77f")), Roughness=0.28, Coat_Weight=0.4, Coat_Roughness=0.1)   # glazed ivory porcelain, crazed
    plate.bump(t.rng(plate.nt.nodes.new("ShaderNodeTexVoronoi").outputs["Distance"], 0.0, 0.05), 0.15, 0.0005)
    brass = brass_hw(B); ob = []; bk = M("HBakelite").set(Base_Color=(0.012, 0.008, 0.006, 1), Roughness=0.25, Coat_Weight=0.3).m
    def screw(nm, x, z, o):
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.0032, radius2=0.0032, depth=0.0018)
        ob.append(from_bm(nm, bm, brass, room, True, (x, wall + o, z), (math.radians(90), 0, 0)))
        ob.append(bevelled_box(nm + "_slot", (0.005, 0.0006, 0.0008), 0.0001, bk, room, loc=(x, wall + o + 0.0011, z), rot=(0, math.radians(35), 0)))
    # rotary-toggle switch: plate 0.075 x 0.115, toggle lever, brass collar
    x, z = -0.78, 1.25
    ob.append(bevelled_box("Hero_Switch_Plate", (0.075, 0.009, 0.115), 0.0025, plate.m, room, loc=(x, wall + 0.0285, z), seg=3))
    ob.append(lathe("Hero_Switch_Collar", [(0.0, 0.0), (0.016, 0.0), (0.016, 0.004), (0.012, 0.009), (0.0, 0.009)], brass, room, 28, (x, wall + 0.033, z), (math.radians(-90), 0, 0)))
    ob.append(lathe("Hero_Switch_Lever", [(0.0, 0.0), (0.0065, 0.0), (0.0045, 0.020), (0.0055, 0.026), (0.0, 0.028)], bk, room, 20, (x, wall + 0.042, z), (math.radians(-90 + 28), 0, 0)))
    for k in (-1, 1): screw(f"Hero_Switch_Screw{k}", x, z + k * 0.047, 0.0335)
    # double socket (Italian 10/16 A, two round holes each + earth): plate 0.12 x 0.075, skirting-height
    x, z = -0.95, 0.32
    ob.append(bevelled_box("Hero_Socket_Plate", (0.125, 0.009, 0.078), 0.0025, plate.m, room, loc=(x, wall + 0.0285, z), seg=3))
    for k, sx in enumerate((-1, 1)):
        for hx_ in (-0.0095, 0.0095):
            ob.append(lathe(f"Hero_Socket_Hole{k}{hx_}", [(0.0, 0.0), (0.0042, 0.0), (0.0042, 0.0016), (0.0, 0.0016)], bk, room, 16, (x + sx * 0.030 + hx_, wall + 0.0332, z), (math.radians(-90), 0, 0)))
        ob.append(lathe(f"Hero_Socket_Earth{k}", [(0.0, 0.0), (0.0028, 0.0), (0.0028, 0.0016), (0.0, 0.0016)], brass, room, 12, (x + sx * 0.030, wall + 0.0332, z + 0.014), (math.radians(-90), 0, 0)))
        screw(f"Hero_Socket_Screw{k}", x + sx * 0.052, z, 0.0335)
    return ob


# ----------------------------------------------------------------------------- pencils, notebook, lamp cable
def pencils(B, room):
    zt = 0.75; ob = []; rnd = random.Random(5)
    tipm = M("HPencilWood").set(Base_Color=palette.lin("#d9b98a"), Roughness=0.8).m
    lead = M("HPencilLead").set(Base_Color=(0.035, 0.035, 0.04, 1), Roughness=0.35, Metallic=0.6).m
    eras = M("HPencilEraser").set(Base_Color=palette.lin("#b8707a"), Roughness=0.85).m
    brass = brass_hw(B)
    for n, lac in zip(("Pencil_0", "Pencil_1", "Pencil_2"), ("#b3892a", "#244a78", "#8a2a1c")):
        e = bpy.data.objects[n]
        for c in list(e.children): bpy.data.objects.remove(c, do_unlink=True)
        L = 0.175 + rnd.uniform(-0.03, 0.0)   # sharpened to different lengths
        lacm = M(f"HLacquer_{n}"); lt = lacm.t
        lacm.set(Base_Color=palette.lin(lac), Roughness=0.22, Coat_Weight=1.0, Coat_Roughness=0.08); lacm.b.inputs["Coat Weight"].default_value = 0.6
        # hexagonal barrel with rounded arrises
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.0041, radius2=0.0041, depth=L)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.00045, segments=2, affect="EDGES")
        body = from_bm(n + "_body", bm, lacm.m, e, True, (0, 0, 0), (0, math.radians(90), 0))
        # sharpened cone: wood with 12 irregular knife facets, graphite point
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.0041, radius2=0.0008, depth=0.017)
        for i, v in enumerate(bm.verts):
            if v.co.z > 0: v.co.x += rnd.gauss(0, 0.00005); v.co.y += rnd.gauss(0, 0.00005)
        tip = from_bm(n + "_tip", bm, tipm, e, False, (L / 2 + 0.0085, 0, 0), (0, math.radians(90), 0))
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.0009, radius2=0.00012, depth=0.0045)
        pt = from_bm(n + "_lead", bm, lead, e, True, (L / 2 + 0.017 + 0.0021, 0, 0), (0, math.radians(90), 0))
        fer = lathe(n + "_ferr", [(0.0, 0.0), (0.0036, 0.0), (0.0043, 0.0005), (0.0043, 0.0016), (0.0040, 0.0022), (0.0043, 0.0028), (0.0043, 0.0042), (0.0040, 0.0048), (0.0043, 0.0054), (0.0043, 0.0068), (0.0037, 0.0074), (0.0, 0.0074)], brass, e, 24, (-L / 2 + 0.0004, 0, 0), (0, math.radians(-90), 0))
        er = lathe(n + "_eras", [(0.0, 0.0), (0.0030, 0.0), (0.0034, 0.0008), (0.0034, 0.0058), (0.0030, 0.0066), (0.0, 0.0066)], eras, e, 24, (-L / 2 - 0.0074, 0, 0), (0, math.radians(-90), 0))
        ob += [body, tip, pt, fer, er]
        # gold stamping band near the ferrule
        band = M(f"HStamp_{n}").set(Base_Color=palette.lin("#c9a24a"), Roughness=0.3, Metallic=1.0).m
        ob.append(bevelled_box(n + "_stamp", (0.032, 0.0012, 0.0016), 0.0003, band, e, loc=(-L / 2 + 0.03, 0, 0.0034), seg=1))
    return ob


def pens(B, room):
    ob = []; brass = brass_hw(B)
    # porcelain pen cup: thrown profile, cobalt glaze pooling at the foot, crazed, unglazed foot ring
    cup = M("HPenCupGlaze"); t = cup.t
    pos = cup.tc.outputs["Object"]
    pool = t.rng(t.noise(pos, 30.0, 2.0, 4), 0.35, 0.65)
    cup.set(Base_Color=t.mix(pool, palette.lin("#27406b"), palette.lin("#15264a")), Roughness=0.12, Coat_Weight=0.5, Coat_Roughness=0.05)
    vor = t.node("ShaderNodeTexVoronoi", feature="F1"); vor.inputs["Scale"].default_value = 260.0; t.nt.links.new(pos, vor.inputs["Vector"])
    cup.bump(t.rng(vor.outputs["Distance"], 0.0, 0.08), 0.12, 0.0004)
    old = bpy.data.objects["PenCup"]; loc = old.location.copy(); par = old.parent; bpy.data.objects.remove(old, do_unlink=True)
    o = lathe("PenCup", [(0.0, 0.0), (0.026, 0.0), (0.0285, 0.003), (0.030, 0.010), (0.0375, 0.045), (0.0395, 0.080), (0.0405, 0.088), (0.0385, 0.0895), (0.0365, 0.088), (0.0365, 0.080), (0.0345, 0.046), (0.027, 0.008), (0.0, 0.006)], cup.m, par, 48, (loc.x, loc.y, loc.z - 0.045))
    ob.append(o)
    old = bpy.data.objects["Pen"]; loc = old.location.copy(); par = old.parent; bpy.data.objects.remove(old, do_unlink=True)
    gold = M("HPenGold").set(Base_Color=palette.lin("#caa24a"), Metallic=1.0, Roughness=0.22).m
    ob.append(lathe("Pen", [(0.0, 0.0), (0.0016, 0.0), (0.0036, 0.012), (0.0046, 0.050), (0.0050, 0.090), (0.0050, 0.126), (0.0048, 0.1305), (0.0046, 0.131), (0.0, 0.1315)], gold, par, 24, (loc.x, loc.y, loc.z - 0.07 + 0.01), (math.radians(8), 0, 0)))
    # black pen: barrel + brass cap with clip and nib section
    e = bpy.data.objects["PenBlack"]
    for c in list(e.children): bpy.data.objects.remove(c, do_unlink=True)
    blk = M("HPenBlack").set(Base_Color=(0.012, 0.012, 0.016, 1), Roughness=0.12, Coat_Weight=0.8, Coat_Roughness=0.03).m
    ob.append(lathe("PenBlack_body", [(0.0, -0.070), (0.0042, -0.070), (0.0047, -0.066), (0.0047, 0.020), (0.0040, 0.040), (0.0028, 0.062), (0.0010, 0.071), (0.0, 0.0715)], blk, e, 24, (0, 0, 0), (0, math.radians(90), 0)))
    ob.append(lathe("PenBlack_cap", [(0.0, 0.0), (0.0052, 0.0), (0.0052, 0.044), (0.0049, 0.048), (0.0, 0.0485)], brass, e, 24, (-0.0235, 0, 0), (0, math.radians(-90), 0)))
    ob.append(bevelled_box("PenBlack_clip", (0.026, 0.0012, 0.0022), 0.0004, brass, e, loc=(-0.045, 0, 0.0058), seg=1))
    return ob


def notebook(B, room):
    nb = bpy.data.objects["Notebook"]
    for c in list(nb.children): bpy.data.objects.remove(c, do_unlink=True)
    cov = B.pbr("HNotebookCover", "brown_leather", 1.5, (0.20, 0.60, 0.42), gain=4.0, rough=0.5)
    pag = M("HPages"); t = pag.t
    stripe = t.node("ShaderNodeTexWave", wave_type="BANDS", bands_direction="Z"); stripe.inputs["Scale"].default_value = 900.0; stripe.inputs["Distortion"].default_value = 1.5
    t.nt.links.new(pag.tc.outputs["Object"], stripe.inputs["Vector"])
    pag.set(Base_Color=t.mix(t.math("MULTIPLY", t.rng(stripe.outputs["Fac"], 0.0, 1.0), 0.25), palette.lin("#d9ccaa"), palette.lin("#a8987a")), Roughness=0.9)
    pag.bump(stripe.outputs["Fac"], 0.5, 0.0003)
    band = M("HBand").set(Base_Color=palette.lin("#15110d"), Roughness=0.55).m
    ob = []
    ob.append(bevelled_box("Notebook_bottom", (0.150, 0.212, 0.0032), 0.0012, cov, nb, loc=(0, 0, 0.0016)))
    ob.append(bevelled_box("Notebook_top", (0.150, 0.212, 0.0032), 0.0012, cov, nb, loc=(0, 0, 0.0134)))
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.0078, radius2=0.0078, depth=0.212)
    ob.append(from_bm("Notebook_spine", bm, cov, nb, True, (-0.0715, 0, 0.0075), (math.radians(90), 0, 0)))
    ob.append(bevelled_box("Notebook_pages", (0.1415, 0.2, 0.0098), 0.0004, pag.m, nb, loc=(0.0005, 0, 0.0075), seg=1))
    for bi, dx in enumerate((0.040, 0.046)):   # elastic band: two thin straps front/back joined over the edge
        ob.append(bevelled_box(f"Notebook_band{bi}", (0.0095, 0.213, 0.0006), 0.0002, band, nb, loc=(dx + 0.003 * bi, 0, 0.0152 + 0.0006 * bi), seg=1) if bi == 0 else bevelled_box("Notebook_band_under", (0.0095, 0.213, 0.0006), 0.0002, band, nb, loc=(dx - 0.006, 0, -0.0001), seg=1))
    # ribbon bookmark hanging out of the bottom edge
    rib = M("HRibbon").set(Base_Color=palette.lin("#8a2a1c"), Roughness=0.55).m
    ob.append(tube("Notebook_ribbon", [(-0.01, -0.100, 0.0138), (-0.01, -0.108, 0.0145), (-0.009, -0.122, 0.0090), (-0.006, -0.134, 0.0030)], 0.0016, rib, nb, 6))
    return ob


def lamp_cable(B, room):
    lamp = bpy.data.objects["DeskLamp"]
    mw = lamp.matrix_world
    p0 = Vector((-1.45, 0.50, 0.762)); p1 = Vector((-1.668, 0.46, 0.745))   # from the base (room-local) back over the desk edge toward the wall socket
    pts = []
    for i in range(24):
        s = i / 23
        p = p0.lerp(p1, s); p.z = 0.7515 + 0.0016 * math.sin(math.pi * s * 5) + (0.0025 * math.sin(math.pi * s)); p.y += 0.02 * math.sin(math.pi * s * 1.7)
        pts.append(p)
    cloth = M("HCableCloth"); t = cloth.t
    wv = t.node("ShaderNodeTexWave", wave_type="BANDS", bands_direction="X"); wv.inputs["Scale"].default_value = 520.0
    t.nt.links.new(cloth.tc.outputs["Object"], wv.inputs["Vector"])
    cloth.set(Base_Color=t.mix(wv.outputs["Fac"], palette.lin("#2b2118"), palette.lin("#4a3a28")), Roughness=0.8)
    cloth.bump(wv.outputs["Fac"], 0.4, 0.0004)
    return tube("Hero_LampCable", pts, 0.0028, cloth.m, room, 10)


# ----------------------------------------------------------------------------- sills and left jambs
def sills(B, room):
    ob = []
    hx, hy = B.RX / 2, B.RY / 2
    sill_m = painted("HSill", ["#d9ceb0", "#9aa383", "#5b3a22"], rough=0.42, seed=41.0)
    for tag, sill, cx, wl, axis in (("Win", "Win_Sill", (B.WIN_Y0 + B.WIN_Y1) / 2, B.WIN_Y1 - B.WIN_Y0, "x"), ("Win2", "Win2_Sill", (B.WIN2_X0 + B.WIN2_X1) / 2, B.WIN2_X1 - B.WIN2_X0, "y")):
        so = bpy.data.objects[sill]; sz = so.location.z
        L = (wl + 0.14); D = 0.22
        bm = bmesh.new()
        prof = [(0.0, -0.03), (0.0, 0.0), (0.205, 0.0), (0.216, 0.004), (0.22, 0.012), (0.22, 0.016), (0.216, 0.024), (0.205, 0.028), (0.0, 0.028)]   # depth, z: bullnose front
        # rebuild as extruded profile along its length (nosing faces the room), with a drip groove under
        bm = bmesh.new(); rows = []
        for d, z in prof:
            rows.append((bm.verts.new((d, -L / 2, z)), bm.verts.new((d, L / 2, z))))
        for (a0, b0), (a1, b1) in zip(rows[:-1], rows[1:]): bm.faces.new((a0, a1, b1, b0))
        bm.faces.new([r[0] for r in reversed(rows)]); bm.faces.new([r[1] for r in rows])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        # subdivide the top for a slight sag/wear dip; place: room-local, sill top at SILL
        bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.y - e.verts[1].co.y) > 0.2], cuts=40, use_grid_fill=True)
        for v in bm.verts:
            if v.co.z > 0.027: v.co.z -= 0.0007 * math.exp(-((v.co.y / (L / 2)) ** 2) * 2) * (v.co.x / 0.22)   # shallow wear dip toward the nosing
        if axis == "x":   # window wall: depth runs +x from the wall, length along y
            for v in bm.verts: v.co = Vector((-hx + v.co.x - 0.015, cx + v.co.y, B.SILL - 0.028 + v.co.z))
        else:
            for v in bm.verts: v.co = Vector((cx + v.co.y, -hy + v.co.x - 0.015, B.SILL - 0.028 + v.co.z))
        # world axis fix for the S wall: depth along +y
        o = from_bm(f"Hero_{tag}_Sill", bm, sill_m, room, True)
        ob.append(o)
        so.hide_render = True; so.hide_viewport = True
        # apron under the sill: corbel blocks at the ends + moulded board
        for k, off in enumerate((-wl / 2 - 0.02, wl / 2 + 0.02)):
            bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts: v.co = Vector((0.06 * v.co.x * (1 + (0.5 - (v.co.z > 0)) * 0.6), 0.035 * v.co.y, 0.07 * v.co.z))
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.004, segments=2, affect="EDGES")
            if axis == "x": loc = (-hx + 0.04, cx + off, B.SILL - 0.028 - 0.04)
            else: loc = (cx + off, -hy + 0.04, B.SILL - 0.028 - 0.04)
            o = from_bm(f"Hero_{tag}_Corbel{k}", bm, sill_m, room, True, loc, (0, 0, 0 if axis == "x" else math.radians(90)))
            ob.append(o)
    # left jambs (casing with an inner bead) for both windows
    for tag, nm, axis in (("Win", "Win_L", "x"), ("Win2", "Win2_L", "y")):
        o = bpy.data.objects[nm]
        mat = painted(f"H{tag}Jamb", ["#d9ceb0", "#9aa383", "#5b3a22"], rough=0.42, seed=53.0 + len(tag))
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]; lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))); hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        R = room.matrix_world.inverted(); lo, hi = R @ lo, R @ hi
        lo, hi = Vector([min(a, b) for a, b in zip(lo, hi)]), Vector([max(a, b) for a, b in zip(lo, hi)])
        sz = hi - lo; c = (lo + hi) / 2
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts: v.co = Vector((sz.x * v.co.x, sz.y * v.co.y, sz.z * v.co.z))
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.004, segments=3, affect="EDGES")
        ob.append(from_bm(f"Hero_{tag}_JambL", bm, mat, room, True, tuple(c)))
        # inner glazing bead (thin, stepped) on the weather side of the jamb
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        bs = Vector((sz.x * 0.35 if axis == "x" else sz.x * 0.45, sz.y * 0.45 if axis == "x" else sz.y * 0.35, sz.z - 0.01))
        for v in bm.verts: v.co = Vector((bs.x * v.co.x, bs.y * v.co.y, bs.z * v.co.z))
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.0018, segments=2, affect="EDGES")
        shift = Vector((sz.x * 0.35, sz.y * 0.0, 0)) if axis == "x" else Vector((0, sz.y * 0.35, 0))
        ob.append(from_bm(f"Hero_{tag}_JambBead", bm, mat, room, True, tuple(c + shift)))
        o.hide_render = True; o.hide_viewport = True
    return ob


# ----------------------------------------------------------------------------- entry
def apply(B, room):
    assert not bpy.data.objects.get("Hero_FloorBoards"), "hero already applied"
    out = {}
    out["floor"] = floor_boards(B, room)
    out["skirt"] = skirting(B, room, (DOOR_X0 - 0.09, DOOR_X1 + 0.09))
    out["door"] = door(B, room)
    out["switch"] = switchgear(B, room)
    out["pencils"] = pencils(B, room)
    out["pens"] = pens(B, room)
    out["notebook"] = notebook(B, room)
    out["cable"] = lamp_cable(B, room)
    out["sills"] = sills(B, room)
    print("hero:", {k: (len(v) if isinstance(v, list) else 1) for k, v in out.items()})
    return out
