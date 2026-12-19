"""Interpenetration check for the room (BVH overlap + penetration depth). Asserts on any penetration deeper than TOL.

    python scene/check_clip.py scene.blend        # or: import check_clip; check_clip.run()  (build.py calls it at the end)

Pairs: every two meshes under the Room empty (recursive) whose room-local AABBs overlap by > TOL. For each pair whose
triangles intersect (mathutils.bvhtree.overlap), depth = deepest vertex of one mesh lying behind the nearest surface of the
other (signed distance via find_nearest + face normal), within the overlap box. Intended contacts are listed in ALLOW.
"""
import fnmatch, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

TOL = 0.001
ALLOW = [   # (pattern a, pattern b): intended contacts / embeds, matched both ways
    ("CottoFloor", "*"), ("Floor", "*"), ("Ceiling", "*"),          # tiles sit in the mortar bed; feet stand 1-4 mm into hand-made tiles
    ("Plank_*", "Beam_*"), ("Plank_*", "Plank_*"), ("CeilNails", "*"), 
    # (no beam/plank-wall entries: beams sit in pockets, planks stop 2 mm short of the walls over the lowered plaster)
    ("Shell_*", "PlasterUp_*"), ("Shell_*", "PanSlab_*"), ("Shell_*", "Rail_*"), ("Shell_*", "Stile_*"), ("Shell_*", "Pan*"), ("PlasterUp_*", "*Slab*"), ("PlasterUp_*", "PlasterUp_*"),   # welded reveal shell laps the wall layers
    ("Pan*", "Pan*"), ("Pan*", "Rail_*"), ("Pan*", "Stile_*"), ("Rail_*", "Stile_*"), ("Rail_*", "Rail_*"), ("Stile_*", "Stile_*"), ("Rail_*", "PlasterUp_*"), ("Stile_*", "PlasterUp_*"), ("Pan*", "PlasterUp_*"),   # joinery is built from overlapping parts
    ("Win_*", "Win_*"), ("Win2_*", "Win2_*"), ("Win*_Glass", "*"), ("Putty_*", "*"), ("HW_*", "*"), ("Win*_Sill", "Shell_*"), ("Win_*", "Shell_*"), ("Win2_*", "Shell_*"),
    ("Scuro*", "Scuro*"), ("Scuro*", "Shell_*"),
    ("Lintel_*", "Shell_*"), ("Lintel_*", "PlasterUp_*"),           # lintel is built into the masonry; plaster laps its edges by design (LINTEL_LAP)
    ("Meadow*", "Meadow*"), ("MeadowSill*", "Shell_*"),               # potted plant parts interleave; the outer sill is bedded in the wall
    ("Clock*", "Clock*"), ("Desk*", "Desk*"), ("Chair*", "Chair*"), ("Bk*", "Bk*"), ("Book*", "Bk*"), ("Book*", "Book*"), ("Shelf*", "*"),
    ("Pencil_*", "Pencil_*"), ("DipPen", "Inkwell"),                 # pencil parts are one object family; the dip pen stands in the inkwell
    ("Cork*", "Cork*"), ("Note*", "*"), ("Pin*", "*"), ("Det_*", "*"),   # decals/fixings on their host; the santino is tucked behind the board frame
    ("Lamp*", "*"), ("DeskLamp*", "*"), ("Rug*", "*"),   # feet and legs press into the rug pile
    ("*Bubbles", "*Water"), ("*Water", "Glass*"), ("*Caustic", "*"), ("InkwellInk", "Inkwell"), ("BookPencil*", "OpenBook"), ("BookPencil*", "BookPencil*"),   # glassware: bubbles in water, water in the glass, hidden caustic lens; open-book pencil rests in the gutter
    ("DipPen*", "Inkwell"),
]


def _ok(a, b):
    return any((fnmatch.fnmatch(a, p) and fnmatch.fnmatch(b, q)) or (fnmatch.fnmatch(b, p) and fnmatch.fnmatch(a, q)) for p, q in ALLOW)


def _under(o, root):
    while o.parent is not None:
        if o.parent == root: return True
        o = o.parent
    return False


def run(tol=TOL, verbose=True):
    room = bpy.data.objects["Room"]
    Mi = room.matrix_world.inverted()
    dg = bpy.context.evaluated_depsgraph_get()
    import build as B
    vlo, vhi = Vector((-B.RX / 2 - B.WALL_T - 0.05, -B.RY / 2 - B.WALL_T - 0.05, -0.05)), Vector((B.RX / 2 + 0.05, B.RY / 2 + 0.05, B.H + 0.05))   # room + wall thickness
    def inside(o):
        M = Mi @ o.matrix_world; c = [M @ Vector(v) for v in o.bound_box]
        return all(min(p[k] for p in c) >= vlo[k] - 0.5 and max(p[k] for p in c) <= vhi[k] + 0.5 for k in range(3))   # exterior is parented to Room too: keep only meshes within the room shell
    objs = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render and _under(o, room) and o.visible_camera and inside(o)]
    data = {}
    for o in objs:
        e = o.evaluated_get(dg); me = e.to_mesh()
        M = Mi @ o.matrix_world
        vs = [M @ v.co for v in me.vertices]
        if not vs: e.to_mesh_clear(); continue
        polys = [tuple(p.vertices) for p in me.polygons]
        e.to_mesh_clear()
        lo = Vector([min(v[i] for v in vs) for i in range(3)]); hi = Vector([max(v[i] for v in vs) for i in range(3)])
        data[o.name] = (vs, polys, lo, hi)
    names = sorted(data)
    bvh, bad = {}, []
    get = lambda n: bvh.get(n) or bvh.setdefault(n, BVHTree.FromPolygons(data[n][0], data[n][1], epsilon=0.0))
    for i, a in enumerate(names):
        la, ha = data[a][2], data[a][3]
        for b in names[i + 1:]:
            lb, hb = data[b][2], data[b][3]
            if any(min(ha[k], hb[k]) - max(la[k], lb[k]) <= tol for k in range(3)) or _ok(a, b):
                continue
            if not get(a).overlap(get(b)):
                continue
            blo = Vector([max(la[k], lb[k]) for k in range(3)]); bhi = Vector([min(ha[k], hb[k]) for k in range(3)])
            depth = 0.0
            for x, y in ((a, b), (b, a)):
                ty = get(y)
                for v in data[x][0]:
                    if not all(blo[k] - 1e-6 <= v[k] <= bhi[k] + 1e-6 for k in range(3)): continue
                    loc, nrm, _, dist = ty.find_nearest(v)
                    if loc is not None and (v - loc).dot(nrm) < 0: depth = max(depth, dist)
            if depth > tol:
                bad.append((depth, a, b))
    bad.sort(reverse=True)
    if verbose:
        print(f"check_clip: {len(objs)} meshes, {len(bad)} penetrations > {tol * 1000:.0f} mm")
        for d, a, b in bad[:60]: print(f"  {d * 1000:7.1f} mm  {a}  <->  {b}")
    return bad


if __name__ == "__main__":
    assert os.environ.get("LAYOUT") and os.environ.get("WAINSCOT"), "set LAYOUT and WAINSCOT as for the build (room box comes from build.py); without them Shell_* walls fall inside the box and fail"
    bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
    bad = run()
    assert not bad, f"{len(bad)} interpenetrations > {TOL * 1000:.0f} mm"
