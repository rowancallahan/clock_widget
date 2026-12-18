"""High-poly procedural deformation of the structural room geometry (beams, plaster, wainscot, mouldings, window frames).
Every displacement is a pure function of ROOM-LOCAL position, so adjoining objects deform identically and stay seam-free.
Fixed subdivision (edge length EDGE) at both qualities; asserts, no error handling."""
import bpy, bmesh, math, fnmatch
from mathutils import Vector, noise as N

EDGE = {"draft": 0.045, "final": 0.03}


def n1(p, s, o=0.0):
    return N.noise(Vector((p[0] * s + o, p[1] * s + 17.3 + o, p[2] * s - 5.1 + o)))


def fbm(p, s, o=0.0, k=3):
    return sum(n1(p, s * 2 ** i, o + i) / 2 ** i for i in range(k)) / (2 - 2 ** (1 - k))


def subdivide(bm, L):
    for _ in range(14):
        long = [e for e in bm.edges if e.calc_length() > L]
        if not long:
            return
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1, use_grid_fill=True)
    left = [e.calc_length() for e in bm.edges if e.calc_length() > L]
    assert not left, f"subdivision did not converge after 14 passes: {len(left)} edges > {L} m, longest {max(left):.4f} m"


def process(o, L, fn):
    """subdivide o to edge length L, then v.co += fn(room_local_pos, normal, local_co)."""
    me = o.data
    bm = bmesh.new(); bm.from_mesh(me)
    subdivide(bm, L)
    bm.normal_update()
    M = o.matrix_basis
    for v in bm.verts:
        d = fn(M @ v.co, v.normal.copy(), v.co)
        v.co += o.matrix_basis.to_3x3().inverted() @ d
    bm.to_mesh(me); bm.free()
    me.update()
    for p in me.polygons: p.use_smooth = True
    if not any(m.type == "EDGE_SPLIT" for m in o.modifiers):   # keep crisp arrises, smooth faces
        m = o.modifiers.new("es", "EDGE_SPLIT"); m.split_angle = math.radians(40)


def hewn_beam(o, seed, amp=1.0):
    """Chestnut beam: bow, taper, twist, adze facets, grain-driven relief, drying checks, worn arrises (bevel)."""
    long_ax = 0 if o.dimensions.x > o.dimensions.y else 1
    L0 = o.dimensions[long_ax]
    ph = seed * 7.3
    def fn(p, nrm, co):
        a = co[long_ax] / L0 + 0.5                       # 0..1 along the beam
        u = co[1 - long_ax]; w = co[2]
        bow = Vector((0, 0, 0)); bow[1 - long_ax] = 0.016 * math.sin(math.pi * a + ph) ; bow[2] = -0.010 * math.sin(math.pi * a * 1.3 + ph * 2)
        taper = 1.0 - 0.02 * a
        sq = Vector((0, 0, 0)); sq[1 - long_ax] = -w * 0.012 * (a - 0.5); sq[2] = u * 0.012 * (a - 0.5)   # out of square (twist)
        cs = Vector((0, 0, 0)); cs[1 - long_ax] = u * (taper - 1); cs[2] = w * (taper - 1)
        g = co[long_ax]
        q = (g * 7.0 + ph, u * 6.0, w * 6.0)
        facet = n1(q, 1.0)
        facet = round(facet * 3) / 3                                   # flat adze scoops
        grain = fbm((g * 3.0, u * 70.0, w * 70.0), 1.0, ph, 2)
        crack = 1 - abs(n1((g * 1.6 + ph, u * 55.0, w * 55.0), 1.0))                        # thin ridge = check along the grain
        depth = max(0.0, (crack - 0.90)) * 0.35 * max(0.0, n1((g * 1.0, u * 3.0, w * 3.0), 1.0, ph) + 0.1)
        return (bow + sq + cs - nrm * (depth) + nrm * (0.0075 * facet + 0.0025 * grain)) * amp
    process(o, EDGE_BEAM, fn)
    arris_chips(o, seed)   # also the lintel: chips go inward, so it stays inside its 5 mm recess
    b = o.modifiers.new("worn", "BEVEL"); b.width = 0.018; b.segments = 4; b.limit_method = "ANGLE"


def arris_chips(o, seed):
    """Local micro-geometry where the eye lands (bottom arrises, wall ends), no global remesh: subdivide only the faces within 4 cm of
    the two bottom arrises to ~1 cm, then knock out chips and splinters there, and open a drying split in the soffit near each wall end."""
    long_ax = 0 if o.dimensions.x > o.dimensions.y else 1; ua = 1 - long_ax
    me = o.data; bm = bmesh.new(); bm.from_mesh(me)
    zs = [v.co.z for v in bm.verts]; us = [v.co[ua] for v in bm.verts]
    zb, hu, L0 = min(zs), max(abs(u) for u in us), o.dimensions[long_ax]
    near = lambda v: v.co.z < zb + 0.04 and abs(v.co[ua]) > hu - 0.04
    for _ in range(3):
        es = [e for e in bm.edges if all(near(v) for v in e.verts) and e.calc_length() > 0.012]
        if not es: break
        bmesh.ops.subdivide_edges(bm, edges=es, cuts=1, use_grid_fill=True)
    ph = seed * 3.7
    for v in bm.verts:
        g, u, z = v.co[long_ax], v.co[ua], v.co.z
        du, dz = hu - abs(u), z - zb                      # distance from the nearest bottom arris (in the section)
        d = math.hypot(max(du, 0.0), max(dz, 0.0))
        if d < 0.035:
            sd = 1.0 if u > 0 else -1.0
            n = n1((g * 22.0 + ph, sd * 3.0, 0.0), 1.0)                                # chips: ~4 cm, sparse
            sp = n1((g * 4.0 + ph, sd * 7.0, 1.0), 1.0)                                # splinters: long and narrow
            dep = 0.013 * max(0.0, (n - 0.25) / 0.75) * max(0.0, 1 - d / 0.035) + 0.006 * max(0.0, (sp - 0.45) / 0.55) * max(0.0, 1 - d / 0.012)
            inward = Vector((0, 0, 0)); inward[ua] = -sd; inward.z = 1.0
            v.co += inward.normalized() * dep
        end = max(0.0, (abs(g) - (L0 / 2 - 0.35)) / 0.35)  # last 35 cm before the wall
        if end > 0 and dz < 0.002 and abs(u) < 0.012:
            v.co.z += 0.016 * end * (1 - abs(u) / 0.012)  # split opening in the soffit toward the wall
    bm.to_mesh(me); bm.free(); me.update()
    for p in me.polygons: p.use_smooth = True


EDGE_BEAM = 0.03


def wavy_plaster(o):
    """few-mm waviness over a metre, softened by being position-based; extra bulge near beam lines at the ceiling."""
    import build as B
    beam_y = () if B.HEADON2 else (-B.RY / 3, 0.0, B.RY / 3); beam_x = () if B.HEADON2 else (-B.RX / 3, 0.0, B.RX / 3)   # headon2: beams sit in pockets, no bulge
    def fn(p, nrm, co):
        w = 0.0035 * fbm(p, 0.9, 1.0, 3) + 0.0012 * fbm(p, 3.5, 4.0, 2)
        up = max(0.0, (p.z - (B.H - 0.7)) / 0.7)
        for c in beam_y: w += 0.003 * up * math.exp(-((p.y - c) / 0.25) ** 2)
        for c in beam_x: w += 0.003 * up * math.exp(-((p.x - c) / 0.25) ** 2)
        if ax is None: return nrm * w
        d = Vector((0, 0, 0)); d[ax] = w * (1.0 if nrm[ax] > 0 else -1.0) if abs(nrm[ax]) > 0.3 else 0.0   # along the wall normal only: shared
        return d                                                                                        # edges of adjacent pieces stay together (no hairline seams)
    ax = min(range(3), key=lambda i: o.dimensions[i]) if o.name.startswith("PlasterUp_") else None   # flat wall pieces; the welded shells keep vertex normals
    process(o, EDGE_PLASTER, fn)


EDGE_PLASTER = 0.06


def cupped_panel(o):
    """raised panel slightly cupped across its width, with a gentle bow along its length."""
    ta = min(range(3), key=lambda i: o.dimensions[i]); assert ta != 2
    tt = 1 - ta
    def fn2(p, nrm, co):
        t = co[tt] / o.dimensions[tt]; d = Vector((0, 0, 0))
        d[ta] = 0.0022 * (4 * t * t - 0.33) * (1.0 if co[ta] > 0 else 0.0) + 0.0007 * fbm(p, 7.0, 3.0, 2)
        return d
    process(o, EDGE_WOOD, fn2)


EDGE_WOOD = 0.03


def worn_wood(o, amp=0.0009):
    """mouldings, rails, stiles, window frames: arris wear + tiny irregularity, position-continuous."""
    def fn(p, nrm, co):
        return nrm * (amp * fbm(p, 11.0, 2.0, 3) + 0.0006 * n1(p, 3.0, 8.0))
    process(o, EDGE_WOOD, fn)
    if not any(m.type == "BEVEL" for m in o.modifiers):
        b = o.modifiers.new("wear", "BEVEL"); b.width = 0.0035; b.segments = 2; b.limit_method = "ANGLE"


def apply(room, quality):
    global EDGE_BEAM, EDGE_PLASTER, EDGE_WOOD
    EDGE_BEAM, EDGE_PLASTER, EDGE_WOOD = EDGE[quality] , EDGE[quality] * 2, EDGE[quality]
    objs = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == room]
    cnt = {}
    for i, o in enumerate(sorted(objs, key=lambda o: o.name)):
        nm = o.name
        if fnmatch.fnmatch(nm, "Beam_*"): hewn_beam(o, i); k = "beam"
        elif fnmatch.fnmatch(nm, "Lintel_*"): hewn_beam(o, i + 3, amp=0.3); k = "lintel"   # flush in the wall: keep its face within the 5 mm recess
        elif fnmatch.fnmatch(nm, "PlasterUp_*") or fnmatch.fnmatch(nm, "Shell_[WS]"): wavy_plaster(o); k = "plaster"
        elif fnmatch.fnmatch(nm, "PanRaised_*"): cupped_panel(o); k = "panel"
        elif any(fnmatch.fnmatch(nm, p) for p in ("PanMould_*", "Rail_*", "Stile_*", "Cornice_*", "Win_*", "Win2_*", "Scuro*")) and "Glass" not in nm: worn_wood(o); k = "wood"
        else: continue
        cnt[k] = cnt.get(k, 0) + 1
    print("hifi:", cnt, "verts:", sum(len(o.data.vertices) for o in objs))
    import build as B
    if B.HEADON2: assert cnt.get("beam", 0) == 4 and cnt.get("plaster", 0) >= 4 and (cnt.get("panel", 0) > 0) == (B.WAINSCOT == "b"), cnt
    else: assert cnt.get("beam", 0) == 6 and cnt.get("plaster", 0) >= 4 and cnt.get("panel", 0) > 0, cnt
