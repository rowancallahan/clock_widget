"""Resort cabin off-frame left of the photo camera (SPEC 3.4: the hard-edged shadow in the lower left of the photo is a building's).

    import cabin; objs = cabin.build(S, cam_obj, cam, sun_az, sun_el)      (build.py calls it; cam = build.Cam)

A 1950s-60s Sun Lakes resort cabin (ref: scratchpad/sunlakes/Cabins_5148.jpg: small cream-painted wood cabins, dark red-brown gable roofs,
white trim, gable end to the lake): concrete foundation, painted horizontal lap siding, hip-and-gable roof with overhanging eaves,
fascia, windows with trim, a door, a brick chimney. Real, visible geometry from every direction (no shadow-only tricks).

Placement: the photo's shadow corner (485, 669) and its two edges (towards (0, 658) and (255, 853)) are back-projected onto the lawn
(ray cast on the real ground: VegLawnGround / Terrain) and lifted along the PHOTO sun (build.photo_sun(), the one sun of SPEC 3.5) to the height of the roof's
lower eave edge. That lifted corner is the eave corner of the cabin; its long eave runs along the lifted top edge (a horizontal eave casts
a shadow edge parallel to itself), the ridge is parallel to it. The roof is HIPPED at that end (so the second shadow edge, towards the
camera, also comes from a horizontal eave: the photo's edge is straight) and GABLED at the far end, which faces the lake. The building is fixed in the
world (built from the photo sun in both seasons). Asserted: no vertex projects inside the photo frame. Printed: the angle between the
photo's second shadow edge and the cabin's (rectangular) gable side, i.e. how well a rectangle explains the photo's shadow.
"""
import math
import numpy as np
import bpy
from mathutils import Vector

SHADOW_PX = {"corner": (485, 669), "top": (0, 658), "diag": (255, 853)}
L, W = 9.0, 6.6                 # wall footprint (m): along the ridge, across
FOUND, WALL_TOP = 0.90, 3.55    # top of the foundation (raised: the lawn slopes to the lake), top of the walls (above ground); lower and the roof enters the frame
PITCH = math.radians(24.0)      # ~5.3:12
EAVE_OH, RAKE_OH, ROOF_T = 0.55, 0.40, 0.16
EAVE_H = WALL_TOP - EAVE_OH * math.tan(PITCH)   # height of the roof's lower outer edge (casts the shadow corner)


def _mat(name, base, rough=0.7, kind="plain"):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name); nt = m.node_tree; N = nt.nodes; Lk = nt.links
    b = N["Principled BSDF"]; b.inputs["Roughness"].default_value = rough
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); Lk.new(tc.outputs["Object"], sep.inputs[0])
    noise = N.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 3.0; noise.inputs["Detail"].default_value = 8
    Lk.new(tc.outputs["Object"], noise.inputs["Vector"])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs[6].default_value = (*base, 1)
    mix.inputs[7].default_value = (*[c * 0.8 for c in base], 1); Lk.new(noise.outputs["Fac"], mix.inputs[0])
    Lk.new(mix.outputs[2], b.inputs["Base Color"])
    if kind in ("siding", "shingle"):     # horizontal boards / shingle courses: bump from a saw wave on object z
        per = 0.20 if kind == "siding" else 0.14
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Z"; wv.wave_profile = "SAW"
        wv.inputs["Scale"].default_value = 1.0 / per; wv.inputs["Distortion"].default_value = 0.0
        mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, 1, 1)
        Lk.new(tc.outputs["Object"], mp.inputs[0]); Lk.new(mp.outputs[0], wv.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.6; bump.inputs["Distance"].default_value = 0.02
        Lk.new(wv.outputs["Fac"], bump.inputs["Height"]); Lk.new(bump.outputs[0], b.inputs["Normal"])
    if kind == "glass":
        b.inputs["Metallic"].default_value = 0.0; b.inputs["Specular IOR Level"].default_value = 0.5
    return m


def _obj(S, name, verts, faces, mat, smooth=False):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(map(float, v)) for v in verts], [], faces); me.update(calc_edges=True)
    assert not me.validate(), name
    me.materials.append(mat); o = bpy.data.objects.new(name, me); S.collection.objects.link(o)
    return o


def _box(S, name, o, ax, ay, az, mat):
    """Oriented box: corner o (Vector), edge vectors ax, ay, az."""
    V = [o + ax * i + ay * j + az * k for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    F = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return _obj(S, name, V, F, mat)


def _ground_px(c, foot, px, py):
    R = c.matrix_world.to_3x3(); o = c.matrix_world.translation
    f = c.data.lens / c.data.sensor_width * 1280.0
    d = R @ Vector(((px - 640.0) / f, -(py - 426.5) / f, -1.0)); assert d.z < 0, (px, py)
    return o + d * ((foot - o.z) / d.z)


def project(c, p):
    """World point -> photo pixel (x, y) at 1280 x 853, or None behind the camera."""
    q = c.matrix_world.inverted() @ Vector(p)
    if q.z >= -1e-3:
        return None
    f = c.data.lens / c.data.sensor_width * 1280.0
    return 640.0 + f * q.x / -q.z, 426.5 - f * q.y / -q.z


def _hit(objs, o, d):
    """Nearest hit of the ray (o, d) on the given mesh objects (world coordinates), or None."""
    best = None
    for ob in objs:
        Mi = ob.matrix_world.inverted(); lo = Mi @ o; ld = (Mi.to_3x3() @ d).normalized()
        ok, loc, *_ = ob.ray_cast(lo, ld)
        if ok:
            w = ob.matrix_world @ loc; t = (w - o).length
            best = (t, w) if best is None or t < best[0] else best
    return None if best is None else best[1]


def ground_objs(S):
    return [o for o in (S.objects.get("VegLawnGround"), S.objects.get("Terrain")) if o is not None and o.type == "MESH"]


def _ground_ray(S, c, px, py):
    """Lawn point seen at photo pixel (px, py): ray cast on the real ground meshes (veg lawn, terrain)."""
    R = c.matrix_world.to_3x3(); o = c.matrix_world.translation
    f = c.data.lens / c.data.sensor_width * 1280.0
    d = R @ Vector(((px - 640.0) / f, -(py - 426.5) / f, -1.0))
    g = _hit(ground_objs(S), o, d)
    assert g is not None, ("no ground under pixel", px, py)
    return g


def build(S, c, cam, sun_az, sun_el):
    """Roof: hipped at the end that casts the photo's shadow corner (so both shadow edges come from horizontal eaves: the photo's two
    straight edges), gabled at the far (lake) end like the resort cabins."""
    bpy.context.view_layer.update()
    a, e = math.radians(sun_az), math.radians(sun_el)
    sv = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    Gc, Ga, Gb = (_ground_ray(S, c, *SHADOW_PX[k]) for k in ("corner", "top", "diag"))
    up = Vector((0, 0, 1))
    base = Gc.z
    for _ in range(3):   # eave height above the cabin's own ground; iterate on the ground under the footprint
        zE = base + EAVE_H
        lift = lambda g: g + Vector((sv.x, sv.y, 0)) * ((zE - g.z) / sv.z)
        P, A, B = lift(Gc), lift(Ga), lift(Gb)
        e1 = A - P; e1.z = 0; e1.normalize()                            # ridge / long eave direction
        e2 = Vector((-e1.y, e1.x, 0)); gb = B - P; gb.z = 0; gb.normalize()
        if e2.dot(gb) < 0:
            e2 = -e2                                                    # the cabin lies on the shadow's side
        O = P + e1 * EAVE_OH + e2 * EAVE_OH                             # wall corner (hip end overhang = eave overhang)
        zs = [g.z for g in (_hit(ground_objs(S), O + e1 * t + e2 * u + up * 80, -up) for t in (0, L) for u in (0, W)) if g is not None]
        assert zs, "no ground under the cabin"
        base = min(zs)
    skew = math.degrees(math.acos(max(-1, min(1, e2.dot(gb)))))
    P.z = zE; O.z = base
    m_found = _mat("CabinConcrete", (0.50, 0.48, 0.44), 0.9)
    m_wall = _mat("CabinSiding", (0.74, 0.67, 0.52), 0.6, "siding")
    m_roof = _mat("CabinShingle", (0.24, 0.10, 0.07), 0.85, "shingle")
    m_trim = _mat("CabinTrim", (0.80, 0.79, 0.74), 0.5)
    m_glass = _mat("CabinGlass", (0.02, 0.025, 0.03), 0.05, "glass")
    m_brick = _mat("CabinBrick", (0.36, 0.17, 0.12), 0.9)
    objs = {}
    objs["found"] = _box(S, "CabinFoundation", O - up * 0.8 - e1 * 0.05 - e2 * 0.05, e1 * (L + 0.1), e2 * (W + 0.1), up * (FOUND + 0.8), m_found)
    rise = W / 2 * math.tan(PITCH)
    # walls: box from the foundation to the wall top + the gable triangle at the lake end (t = L)
    V = [O + e1 * t + e2 * u + up * z for z in (FOUND, WALL_TOP) for t in (0, L) for u in (0, W)] + [O + e1 * L + e2 * (W / 2) + up * (WALL_TOP + rise)]
    F = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5), (6, 8, 7)]
    objs["walls"] = _obj(S, "CabinWalls", V, F, m_wall)
    # roof surface (lower side): eaves at zE, hip at t0, gable at t1, then solidified upwards by ROOF_T
    half = W / 2 + EAVE_OH; t0, t1 = -EAVE_OH, L + RAKE_OH
    E = lambda t, u: O + e1 * t + e2 * u + up * (EAVE_H)
    Rh = O + e1 * (t0 + half) + e2 * (W / 2) + up * (EAVE_H + half * math.tan(PITCH))
    R1 = O + e1 * t1 + e2 * (W / 2) + up * (EAVE_H + half * math.tan(PITCH))
    V = [E(t0, -EAVE_OH), E(t1, -EAVE_OH), R1, Rh, E(t0, W + EAVE_OH), E(t1, W + EAVE_OH)]
    F = [(0, 1, 2, 3), (4, 3, 2, 5), (0, 3, 4)]
    objs["roof"] = _obj(S, "CabinRoof", V, F, m_roof)
    for f in objs["roof"].data.polygons:
        if f.normal.z < 0:
            f.flip()
    sol = objs["roof"].modifiers.new("thickness", "SOLIDIFY"); sol.thickness = ROOF_T; sol.offset = 1.0
    # fascia boards along the three eaves
    for n, o0, ax in (("A", E(t0, -EAVE_OH), e1 * (t1 - t0)), ("B", E(t0, W + EAVE_OH), e1 * (t1 - t0)), ("H", E(t0, -EAVE_OH), e2 * (W + 2 * EAVE_OH))):
        objs["fascia" + n] = _box(S, "CabinFascia" + n, o0 - up * 0.18, ax, (e2 if n != "H" else e1) * 0.05 * (1 if n == "B" else -1), up * 0.2, m_trim)
    # windows (2 per long side), door on the gable end at t = L (lake side), trim frames
    def opening(name, t, u, z0, w, h, wall_n, along):
        base = O + e1 * t + e2 * u + up * z0
        _box(S, name + "Trim", base - along * 0.08 - up * 0.08 - wall_n * 0.01, along * (w + 0.16), wall_n * 0.04, up * (h + 0.16), m_trim)
        _box(S, name + "Glass", base - wall_n * 0.0, along * w, wall_n * 0.045, up * h, m_glass if "Win" in name else m_trim)
    for i, t in enumerate((2.2, 6.0)):
        opening(f"CabinWinA{i}", t, 0.0, 1.25, 1.2, 1.0, -e2, e1)
        opening(f"CabinWinB{i}", t, W, 1.25, 1.2, 1.0, e2, e1)
    opening("CabinDoor", L, 1.2, FOUND, 0.9, 2.05, e1, e2)
    opening("CabinWinGable", L, 3.6, 1.25, 1.6, 1.0, e1, e2)
    objs["chimney"] = _box(S, "CabinChimney", O + e1 * (L * 0.7) + e2 * (W / 2 + 0.6), e1 * 0.55, e2 * 0.55, up * (WALL_TOP + rise + 0.9), m_brick)
    # the cabin must stay outside the photo frame
    inside = []
    for o in S.objects:
        if o.name.startswith("Cabin") and o.type == "MESH":
            for v in o.data.vertices:
                p = project(c, o.matrix_world @ v.co)
                if p and 0 <= p[0] < 1280 and 0 <= p[1] < 853:
                    inside.append((o.name, [round(x) for x in p]))
    assert not inside, f"cabin visible in the photo frame: {inside[:5]}"
    u, v = cam.world_to_cgf(P.x, P.y)
    print(f"cabin: eave corner CGF ({u:.1f}, {v:.1f}) m at {EAVE_H:.2f} m, {L} x {W} m walls, ridge {WALL_TOP + rise:.2f} m; "
          f"photo sun az {sun_az:.1f} el {sun_el:.1f}; gable side vs photo shadow edge {skew:.1f} deg", flush=True)
    return objs
