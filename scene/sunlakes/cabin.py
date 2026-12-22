"""Resort cabin off-frame left of the photo camera (SPEC 3.4: the hard-edged shadow in the lower left of the photo is a building's).

    import cabin; objs = cabin.build(S, cam_obj, cam, sun_az, sun_el)      (build.py calls it before sky_tod; cam = build.Cam)

Modelled on the Sun Lakes cabins of ref/Cabins_5148.jpg (the same resort, seen across the lake): small, single storey, putty-grey vertical
board siding, terracotta-red composition shingles, cream fascia, a low hip-and-gable roof with wide eaves, a covered entry with posts,
standing directly on the lawn. The lawn falls to the lake here, so the floor is on a skirted crawl space with steps up to the porch.
All of it is real geometry (shingle courses, battens, window frames with a room behind the glass, gutter, vents, table).

Placement: the photo's shadow corner (485, 669) and its two edges (to (0, 658) and (255, 853)) are ray cast onto the real lawn. The
ridge is parallel to the top shadow edge. The cabin is then moved so that the shadow of what is actually built (every vertex of roof,
fascia and gutter projected along the photo sun) has its corner there: the outer top edge casts the shadow, not the roof's lower plane.
Asserted: the shadow corner is within 3 px, and nothing of the cabin is inside the photo frame. The cabin is fixed in the world in both seasons.
"""
import math
import numpy as np
import bpy
from mathutils import Vector

SHADOW_PX = {"corner": (485, 669), "top": (0, 658), "diag": (255, 853)}
GRASS_H = 0.035                 # the shadow falls on the blades, not on the soil
L, W = 7.6, 6.0                 # wall footprint (m): along the ridge, across
FLOOR, WALL_H = 0.55, 2.48      # floor above the lowest ground under the cabin; floor to wall plate
PITCH = math.radians(24.0)      # ~5.3:12
EAVE_OH, RAKE_OH = 0.60, 0.45
COURSE = 0.145                  # shingle exposure
UP = Vector((0, 0, 1))


class Mesh:
    """Accumulates boxes and polygons per material, in the cabin frame (t along the ridge from the shadow end, u across, z up)."""
    def __init__(self):
        self.v, self.f = {}, {}

    def poly(self, mat, pts):
        V, F = self.v.setdefault(mat, []), self.f.setdefault(mat, [])
        F.append(tuple(range(len(V), len(V) + len(pts)))); V.extend(tuple(p) for p in pts)

    def box(self, mat, lo, hi):
        (a, b, c), (d, e, f) = np.minimum(lo, hi), np.maximum(lo, hi)
        assert d > a and e > b and f > c, (mat, lo, hi)
        p = [(a, b, c), (d, b, c), (d, e, c), (a, e, c), (a, b, f), (d, b, f), (d, e, f), (a, e, f)]
        for q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.poly(mat, [p[i] for i in q])

    def slab(self, mat, pts, d):
        """Closed plate: polygon pts (counter-clockwise seen from outside) and its copy moved by the vector -d."""
        d = np.array(d, float); lo = [np.array(p, float) - d for p in pts]
        self.poly(mat, pts); self.poly(mat, lo[::-1])
        for i in range(len(pts)):
            k = (i + 1) % len(pts); self.poly(mat, [lo[i], lo[k], pts[k], pts[i]])


def _mat(name, base, rough=0.7, spec=0.3, vary=0.18, scale=(3.0, 3.0, 3.0), bump=0.0):
    """Painted / weathered surface: colour varies with a noise stretched by `scale` (object metres), optional fine bump."""
    m = bpy.data.materials.new(name); nt = m.node_tree; N = nt.nodes; Lk = nt.links; b = N["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough; b.inputs["Specular IOR Level"].default_value = spec
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = scale; Lk.new(tc.outputs["Object"], mp.inputs[0])
    n = N.new("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = 8; Lk.new(mp.outputs[0], n.inputs["Vector"])
    r = N.new("ShaderNodeMapRange"); r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = 0.3, 0.7; Lk.new(n.outputs["Fac"], r.inputs[0])
    x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; Lk.new(r.outputs[0], x.inputs[0])
    x.inputs[6].default_value = (*[c * (1 - vary) for c in base], 1); x.inputs[7].default_value = (*[min(c * (1 + vary), 0.9) for c in base], 1)
    Lk.new(x.outputs[2], b.inputs["Base Color"])
    if bump:
        bp = N.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = bump; Lk.new(n.outputs["Fac"], bp.inputs["Height"]); Lk.new(bp.outputs[0], b.inputs["Normal"])
    return m


def _glass():
    m = bpy.data.materials.new("CabinGlass"); b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Transmission Weight"].default_value = 1.0; b.inputs["Roughness"].default_value = 0.0; b.inputs["IOR"].default_value = 1.01   # thin pane: no refraction shift
    b.inputs["Coat Weight"].default_value = 1.0; b.inputs["Coat Roughness"].default_value = 0.01
    return m


def materials():
    return {"siding": _mat("CabinSiding", (0.36, 0.34, 0.27), 0.75, scale=(5, 5, 0.8), vary=0.10), "trim": _mat("CabinTrim", (0.66, 0.62, 0.52), 0.55, vary=0.06),
            "shingle": _mat("CabinShingle", (0.21, 0.075, 0.045), 0.92, 0.2, vary=0.35, scale=(7, 7, 7), bump=0.004), "soffit": _mat("CabinSoffit", (0.50, 0.47, 0.40), 0.7, vary=0.06),
            "wood": _mat("CabinDeck", (0.22, 0.155, 0.10), 0.8, vary=0.25, scale=(12, 1.5, 12)), "skirt": _mat("CabinSkirt", (0.13, 0.12, 0.10), 0.9),
            "door": _mat("CabinDoor", (0.10, 0.045, 0.03), 0.5, vary=0.08), "metal": _mat("CabinMetal", (0.45, 0.45, 0.44), 0.4, 0.5, vary=0.05),
            "curtain": _mat("CabinCurtain", (0.62, 0.56, 0.45), 0.9, scale=(25, 25, 0.5)), "room": _mat("CabinRoom", (0.25, 0.20, 0.14), 0.9),
            "concrete": _mat("CabinConcrete", (0.42, 0.40, 0.36), 0.9, vary=0.12, bump=0.002), "glass": _glass()}


def roof_z(u):
    """Height of the main roof's top surface above the wall plate datum at distance u across (hip end: use the distance from the eave)."""
    return math.tan(PITCH) * min(u + EAVE_OH, W / 2 + EAVE_OH)


def wall(M, axis, at, n, a0, a1, z0, z1, holes):
    """Wall in the plane <axis> = at (axis 0: t, 1: u), outward sign n, from a0 to a1, with rectangular holes (a, z, w, h, kind): boards 0.1 thick around the holes,
    battens every 0.3 m, and a framed window or a door in each hole."""
    P = (lambda a, d, z: (at + n * d, a, z)) if axis == 0 else (lambda a, d, z: (a, at + n * d, z))
    cuts = sorted({a0, a1, *[h[0] for h in holes], *[h[0] + h[2] for h in holes]})
    for x0, x1 in zip(cuts, cuts[1:]):
        zs = [(z0, z1)]
        for a, z, w, h, _ in holes:
            if a < (x0 + x1) / 2 < a + w:
                zs = [(z0, z), (z + h, z1)] if z > z0 else [(z + h, z1)]
        for p, q in zs:
            M.box("siding", P(x0, -0.10, p), P(x1, 0.0, q))
    k = int(round((a1 - a0) / 0.30))
    for i in range(1, k):
        x = a0 + (a1 - a0) * i / k; zs = [(z0, z1)]
        for a, z, w, h, _ in holes:
            if a - 0.10 < x < a + w + 0.10:
                zs = ([(z0, z - 0.09)] if z > z0 else []) + [(z + h + 0.09, z1)]
        for p, q in zs:
            M.box("siding", P(x - 0.02, 0.0, p), P(x + 0.02, 0.018, q))
    for a, z, w, h, kind in holes:
        fr = 0.085
        M.box("trim", P(a - fr, 0.0, z + h), P(a + w + fr, 0.03, z + h + fr)); M.box("trim", P(a - fr, 0.0, z - (fr if kind == "win" else 0)), P(a, 0.03, z + h)); M.box("trim", P(a + w, 0.0, z - (fr if kind == "win" else 0)), P(a + w + fr, 0.03, z + h))
        if kind == "win":
            M.box("trim", P(a - fr - 0.02, 0.0, z - fr), P(a + w + fr + 0.02, 0.06, z))
            for p, q, r, s in ((a, a + w, z, z + 0.045), (a, a + w, z + h - 0.045, z + h), (a, a + 0.045, z, z + h), (a + w - 0.045, a + w, z, z + h), (a + w / 2 - 0.025, a + w / 2 + 0.025, z, z + h)):
                M.box("trim", P(p, -0.06, r), P(q, -0.02, s))
            M.poly("glass", [P(a, -0.04, z), P(a + w, -0.04, z), P(a + w, -0.04, z + h), P(a, -0.04, z + h)])
            for s0, s1 in ((a, a + 0.26 * w), (a + 0.74 * w, a + w)):   # pleated curtains, drawn to the sides
                c = [(s0 + (s1 - s0) * i / 12, -0.16 - 0.025 * (i % 2)) for i in range(13)]
                for (x0, d0), (x1, d1) in zip(c, c[1:]):
                    M.poly("curtain", [P(x0, d0, z - 0.05), P(x1, d1, z - 0.05), P(x1, d1, z + h + 0.05), P(x0, d0, z + h + 0.05)])
        else:
            M.box("door", P(a, -0.07, z), P(a + w, -0.03, z + h))
            for p, q in ((0.18, 0.80), (0.98, h - 0.18)):
                for s in (a + 0.12, a + w / 2 + 0.05):
                    M.box("door", P(s, -0.03, z + p), P(s + w / 2 - 0.17, -0.015, z + q))
            M.box("metal", P(a + w - 0.11, -0.03, z + 0.98), P(a + w - 0.06, 0.04, z + 1.03))


def shingles(M, A, B, C, D):
    """Overlapping courses on the roof plane with eave A-B and top edge D-C (D above A; triangles: C == D). Each course is a plate 8 mm proud of the next one's top."""
    A, B, C, D = (Vector(p) for p in (A, B, C, D)); nrm = (B - A).cross(D - A).normalized(); assert nrm.z > 0
    n = int(math.ceil((((C + D) / 2) - ((A + B) / 2)).length / COURSE))
    for i in range(n):
        s0, s1 = i / n, min((i + 1.25) / n, 1.0)
        a, b, c, d = A.lerp(D, s0) + nrm * 0.016, B.lerp(C, s0) + nrm * 0.016, B.lerp(C, s1) + nrm * 0.002, A.lerp(D, s1) + nrm * 0.002
        M.poly("shingle", [a, b, c, d] if (c - d).length > 1e-4 else [a, b, c]); M.poly("shingle", [a - nrm * 0.018, b - nrm * 0.018, b, a])


def model():
    """The cabin in its own frame: origin = wall corner at the shadow end (t = 0, u = 0) on the datum, +t = away from the shadow's corner along the ridge."""
    M = Mesh(); zp = FLOOR + WALL_H; half = W / 2 + EAVE_OH; zE = zp - EAVE_OH * math.tan(PITCH); zR = zE + half * math.tan(PITCH)
    t0, t1 = -EAVE_OH, L + RAKE_OH; PORCH = 2.0            # the porch is cut out of the gable (far) end, under the main roof
    M.box("skirt", (0.03, 0.03, -1.6), (L - 0.03, W - 0.03, FLOOR - 0.12)); M.box("trim", (-0.02, -0.02, FLOOR - 0.12), (L + 0.02, W + 0.02, FLOOR))
    Lw = L - PORCH
    for i in range(int(L / 0.19)):                          # skirting boards with gaps, a framed crawl-space vent
        for u, s in ((0.03, -1), (W - 0.03, 1)):
            M.box("siding", (0.02 + i * 0.19, u, -1.6), (0.02 + i * 0.19 + 0.175, u + s * 0.022, FLOOR - 0.12))
    for i in range(int(W / 0.19)):
        M.box("siding", (0.03, 0.02 + i * 0.19, -1.6), (0.008, 0.02 + i * 0.19 + 0.175, FLOOR - 0.12))
    for a in (0.9, 4.2):
        M.box("trim", (0.008, a, 0.36), (-0.015, a + 0.5, 0.62)); M.box("skirt", (-0.015, a + 0.04, 0.40), (-0.02, a + 0.46, 0.58))
    win = lambda a, w=1.15: (a, FLOOR + 0.95, w, 1.05, "win")
    wall(M, 1, 0.0, -1, 0.0, Lw, FLOOR, zp, [win(0.9), win(3.5)]); wall(M, 1, W, 1, 0.0, Lw, FLOOR, zp, [win(0.9, 0.75), win(3.3)])
    wall(M, 0, 0.0, -1, 0.0, W, FLOOR, zp, [win(1.0), win(3.7)]); wall(M, 0, Lw, 1, 0.0, W, FLOOR, zp, [win(0.7, 1.5), (3.2, FLOOR, 0.9, 2.05, "door")])
    for t, u in ((0, 0), (0, W), (Lw, 0), (Lw, W)):         # corner boards
        s, q = (1 if t else -1), (1 if u else -1); M.box("trim", (t + s * 0.025, u + q * 0.025, FLOOR), (t - s * 0.09, u - q * 0.09, zp))
    M.box("room", (0.12, 0.12, FLOOR), (Lw - 0.12, W - 0.12, FLOOR + 0.02)); M.box("room", (Lw * 0.5, 0.11, FLOOR + 0.02), (Lw * 0.5 + 0.08, W - 0.11, zp))
    # ceiling / soffit, roof deck, shingles
    M.box("soffit", (t0 + 0.02, -EAVE_OH + 0.02, zE - 0.02), (L, W + EAVE_OH - 0.02, zE + 0.004))
    e = lambda t, u, z=0.0: (t, u, zE + z); R0, R1 = (t0 + half, W / 2, zR), (t1, W / 2, zR); th = 0.05
    planes = [(e(t0, -EAVE_OH), e(t1, -EAVE_OH), R1, R0), (e(t1, W + EAVE_OH), e(t0, W + EAVE_OH), R0, R1), (e(t0, W + EAVE_OH), e(t0, -EAVE_OH), R0, R0)]
    for p in planes:
        q = [tuple(np.array(v) + (0, 0, th)) for v in p]; M.slab("soffit", q if q[2] != q[3] else q[:3], (0, 0, th)); shingles(M, *q)
    for a, b in ((R0, R1), (e(t0, -EAVE_OH), R0), (e(t0, W + EAVE_OH), R0)):   # ridge and hip caps
        a, b = Vector(a) + UP * (th + 0.03), Vector(b) + UP * (th + 0.03); d = (b - a).normalized(); s = d.cross(UP).normalized() * 0.14; k = int((b - a).length / 0.2)
        for i in range(k):
            p, q = a.lerp(b, i / k), a.lerp(b, min((i + 1.15) / k, 1)); w = UP * 0.05; l = UP * 0.008
            M.poly("shingle", [p + s - w, q + s - w - l, q - l, p]); M.poly("shingle", [p, q - l, q - s - w - l, p - s - w])
    for u, s in ((-EAVE_OH, -1), (W + EAVE_OH, 1)):         # fascia + gutter + downspout on the long eaves, fascia on the hip end
        M.box("trim", (t0, u, zE - 0.12), (t1, u + s * 0.03, zE + th)); M.box("trim", (t0, u + s * 0.03, zE - 0.07), (t1, u + s * 0.13, zE + 0.03))
        uw = 0.0 if s < 0 else W; M.box("trim", (0.12, uw + s * 0.02, 0.1), (0.20, uw + s * 0.09, zE - 0.02)); M.box("trim", (0.12, uw + s * 0.02, zE - 0.09), (0.20, u + s * 0.08, zE - 0.02))
    M.box("trim", (t0 - 0.03, -EAVE_OH, zE - 0.12), (t0, W + EAVE_OH, zE + th))
    # gable over the porch: siding triangle set in the rake, barge boards, louvre
    for t, m in ((L, "siding"),):
        M.slab(m, [(t, -0.0, zp - 0.24), (t, W, zp - 0.24), (t, W, zp), (t, W / 2, zR - 0.02), (t, 0, zp)], (0.08, 0, 0))
        for i in range(9):
            M.box("trim", (t, W / 2 - 0.28, zp + 0.42 + i * 0.055), (t + 0.03, W / 2 + 0.28, zp + 0.45 + i * 0.055))
    for u, s in ((-EAVE_OH, 1), (W + EAVE_OH, -1)):
        q = [(t1 + 0.035, u, zE - 0.13), (t1 + 0.035, W / 2, zR - 0.13), (t1 + 0.035, W / 2, zR + th), (t1 + 0.035, u, zE + th)]; M.slab("trim", q if s > 0 else q[::-1], (0.035, 0, 0))
    # porch: deck boards, posts, beam, rail, steps down to the lawn
    for i in range(int(W / 0.145)):
        M.box("wood", (Lw + 0.02, i * W / int(W / 0.145), FLOOR - 0.03), (L + 0.05, i * W / int(W / 0.145) + 0.135, FLOOR + 0.008))
    M.box("trim", (L - 0.14, 0, zp - 0.24), (L, W, zp - 0.02))
    posts = (0.0, 2.75, 4.35, W - 0.12)
    for u in posts:
        M.box("trim", (L - 0.13, u, FLOOR), (L - 0.01, u + 0.12, zp - 0.24))
    for u0, u1 in ((0.12, 2.75), (4.47, W - 0.12)):
        for z in (0.12, 0.92):
            M.box("wood", (L - 0.10, u0, FLOOR + z), (L - 0.04, u1, FLOOR + z + 0.05))
        k = int((u1 - u0) / 0.13)
        for i in range(k):
            u = u0 + (i + 0.5) * (u1 - u0) / k; M.box("wood", (L - 0.085, u - 0.018, FLOOR + 0.17), (L - 0.055, u + 0.018, FLOOR + 0.92))
    for s in (0.05, W - 0.09):
        for z in (0.12, 0.92):
            M.box("wood", (Lw + 0.03, s, FLOOR + z), (L - 0.13, s + 0.05, FLOOR + z + 0.05))
    for i in range(8):
        M.box("concrete", (L + 0.05 + i * 0.30, 2.80, -1.2), (L + 0.35 + i * 0.30, 4.42, FLOOR - 0.18 * (i + 1)))
    M.box("metal", (2.6, W * 0.68, zR - 0.55), (2.7, W * 0.68 + 0.1, zR + 0.18)); M.box("metal", (4.6, W * 0.30, zR - 0.55), (4.85, W * 0.30 + 0.25, zR + 0.02))   # plumbing vent, roof vent
    M.box("metal", (1.6 + 0.9, -0.12, FLOOR + 0.9), (1.6 + 1.15, -0.02, FLOOR + 1.35))     # electric meter
    # picnic table on the lawn beyond the porch
    M2 = Mesh()
    for i in range(5):
        M2.box("wood", (0, i * 0.15, 0.72), (1.85, i * 0.15 + 0.14, 0.76))
    for u in (-0.42, -0.27, 0.87, 1.02):
        M2.box("wood", (0, u, 0.42), (1.85, u + 0.14, 0.46))
    for t in (0.25, 1.52):
        M2.box("wood", (t, -0.42, 0.34), (t + 0.05, 1.16, 0.42)); M2.box("wood", (t, 0.0, 0.64), (t + 0.05, 0.74, 0.72))
        for u0, u1 in ((-0.28, 0.12), (1.02, 0.62)):
            M2.slab("wood", [(t + 0.05, u0, 0), (t + 0.05, u0 + 0.10, 0), (t + 0.05, u1 + 0.10, 0.72), (t + 0.05, u1, 0.72)], (0.05, 0, 0))
    return M, M2


# ---------------------------------------------------------------- photo geometry
def _f(c):
    return c.data.lens / c.data.sensor_width * 1280.0


def project(c, p):
    """World point -> photo pixel (x, y) at 1280 x 853, or None behind the camera."""
    q = c.matrix_world.inverted() @ Vector(p)
    return None if q.z >= -1e-3 else (640.0 + _f(c) * q.x / -q.z, 426.5 - _f(c) * q.y / -q.z)


def _hit(objs, o, d):
    """Nearest hit of the ray (o, d) on the given mesh objects (world coordinates)."""
    best = []
    for ob in objs:
        Mi = ob.matrix_world.inverted(); ok, loc, *_ = ob.ray_cast(Mi @ o, (Mi.to_3x3() @ d).normalized())
        if ok:
            w = ob.matrix_world @ loc; best.append(((w - o).length, tuple(w)))
    assert best, ("no ground under the ray", o, d)
    return Vector(min(best)[1])


def ground_objs(S):
    g = [o for o in (S.objects.get("VegLawnGround"), S.objects.get("Terrain")) if o is not None and o.type == "MESH"]; assert g, "no ground"
    return g


def _ground_ray(S, c, px, py):
    """Point on the blade tips (GRASS_H above the soil) seen at photo pixel (px, py)."""
    d = c.matrix_world.to_3x3() @ Vector(((px - 640.0) / _f(c), -(py - 426.5) / _f(c), -1.0)); assert d.z < 0
    return _hit(ground_objs(S), c.matrix_world.translation, d) + d * (GRASS_H / d.z)


def build(S, c, cam, sun_az, sun_el):
    bpy.context.view_layer.update()
    a, e = math.radians(sun_az), math.radians(sun_el); sv = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    G = {k: _ground_ray(S, c, *p) for k, p in SHADOW_PX.items()}; Gc = G["corner"]; go = ground_objs(S)
    e1 = G["top"] - Gc; e1.z = 0; e1.normalize(); e2 = Vector((-e1.y, e1.x, 0)); gb = G["diag"] - Gc; gb.z = 0; gb.normalize()
    if e2.dot(gb) < 0:
        e2 = -e2                                              # the cabin lies on the shadow's side
    M, M2 = model(); flip = e1.cross(e2).z < 0
    roof = np.array([p for m in ("shingle", "soffit", "trim") for p in M.v[m]])
    O = Gc.copy()
    for _ in range(6):   # move the wall corner until the built roof's shadow (on the lawn at the corner's height) has its corner on Gc; the datum is the lowest ground under the walls
        O.z = min(_hit(go, O + e1 * t + e2 * u + UP * 60, -UP).z for t in (0, L / 2, L) for u in (0, W / 2, W))
        k = (roof[:, 2] + O.z - Gc.z) / sv.z                  # shadow displacement along -sun
        so, d1, d2 = O - Gc, roof[:, 0] - k * sv.dot(e1), roof[:, 1] - k * sv.dot(e2)
        O -= e1 * (so.dot(e1) + float(d1.min())) + e2 * (so.dot(e2) + float(d2.min()))
    mats = materials(); objs = {}
    def add(name, MM, o, bevel):
        for m, V in MM.v.items():
            P = [o + e1 * float(p[0]) + e2 * float(p[1]) + UP * float(p[2]) for p in V]
            me = bpy.data.meshes.new(name + m.capitalize()); me.from_pydata([tuple(p - o) for p in P], [], [f[::-1] for f in MM.f[m]] if flip else MM.f[m]); me.update(); assert not me.validate(), m
            me.materials.append(mats[m]); ob = bpy.data.objects.new(me.name, me); ob.location = o; S.collection.objects.link(ob); objs[name + m] = ob
            if bevel and m in ("trim", "wood", "concrete"):
                import bmesh
                b = bmesh.new(); b.from_mesh(me); bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5); b.to_mesh(me); b.free()
    add("Cabin", M, O, True)
    T = O + e1 * (L + 3.6) + e2 * 5.6; T.z = _hit(go, T + UP * 60, -UP).z - 0.01; add("CabinTable", M2, T, True)
    bpy.context.view_layer.update()
    inside = [(o.name, p) for o in objs.values() for p in (project(c, o.matrix_world @ v.co) for v in o.data.vertices) if p and -4 <= p[0] < 1284 and -4 <= p[1] < 857]
    assert not inside, f"cabin visible in the photo frame: {len(inside)} verts, {inside[:4]}"
    P = O + e1 * float(d1.min()) + e2 * float(d2.min())       # shadow corner reached by the last iteration's displacement
    px = project(c, P + UP * (Gc.z - P.z)); err = math.hypot(px[0] - 485, px[1] - 669)
    skew = math.degrees(math.acos(max(-1, min(1, e2.dot(gb))))); u, v = cam.world_to_cgf(O.x, O.y)
    print(f"cabin: wall corner CGF ({u:.1f}, {v:.1f}) m, datum z {O.z:.2f} (lawn at the shadow corner {Gc.z:.2f}), eave {FLOOR + WALL_H - EAVE_OH * math.tan(PITCH):.2f} m, "
          f"{sum(len(o.data.polygons) for o in objs.values())} faces; shadow corner px ({px[0]:.0f}, {px[1]:.0f}); gable side vs photo shadow edge {skew:.1f} deg", flush=True)
    assert err < 3, (px, "shadow corner off (485, 669)")
    return objs
