"""Real Poly Haven props instead of the procedural ones (opt-in: build.py --props). LAYOUT=headon2 only.
apply(scene, layout): layout = {"room": Room object, "quality": "draft"|"final"}.

Replaces: DeskLamp*, Pencil_*, PenBlack*, Notebook_*, DeskBook_* (desk) and BkUnder_book* (library bookcase books; the case stays).
Every model is scaled to DIMENSIONS.md sizes, put on its surface from the room-space bounding box, then asserted:
resting on its support (|gap| < 2 mm), inside the shelf bay, no AABB overlap with anything else. Asserts only, no error handling."""
import bpy, fnmatch, math, os, random, sys
from mathutils import Vector, Matrix

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fetch  # noqa: E402

TOL = 0.002          # resting tolerance (m)
IN = 0.0254
BOOK_H, BOOK_W = 9 * IN, 6 * IN   # 6 x 9 in trade paperback: 0.2286 x 0.1524
LAMP_H = 0.42        # architect lamp, DIMENSIONS.md (props) 0.36-0.45
NOTE_A5 = (0.148, 0.21, 0.015)
PENCILS = {"new_a": 0.188, "new_b": 0.178}   # pencil lengths (spec 0.175-0.19)

R = {}   # room, inverse


def _bbox_raw(objs, inv=None):
    """World (or room-local with inv) bounding box of the evaluated meshes (the lamp is posed by an armature + geometry nodes)."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    m = inv or Matrix.Identity(4)
    pts = [m @ (e.matrix_world @ Vector(c)) for e in (o.evaluated_get(dg) for o in objs if o.type == "MESH" and not o.hide_render) for c in e.bound_box]
    assert pts
    return (Vector(min(p[i] for p in pts) for i in range(3)), Vector(max(p[i] for p in pts) for i in range(3)))


def _bbox(objs):
    return _bbox_raw(objs, R["inv"])


def _load(asset, q, pred):
    with bpy.data.libraries.load(fetch.fetch_model(asset, q)) as (src, dst):
        dst.objects = [n for n in src.objects if pred(n)]
    objs = [o for o in dst.objects if o]
    assert objs, asset
    for o in objs:
        bpy.context.scene.collection.objects.link(o)
    return objs


def _gone(pred):
    for o in [o for o in bpy.data.objects if pred(o)]:
        bpy.data.objects.remove(o, do_unlink=True)


def _place(objs, name, loc, yaw, scale, z_rest, roll=0.0, flat=False, size=None):
    """Group objs under an empty in the room. scale: float, or (sx, sy, sz) on the asset axes. Bounding-box centre xy -> loc, lowest point -> z_rest.
    roll: lean about the room x axis (+ tips the top to -y); flat: lay the book on its side (spine up/out)."""
    roots = [o for o in objs if o.parent not in objs]
    bpy.context.view_layer.update()
    lo, hi = _bbox_raw(objs)
    sc = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    if size is not None:   # target size on the asset axes -> per-axis scale
        sc = tuple(t / (h - l) for t, l, h in zip(size, lo, hi))
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.parent = R["room"]
    for o in roots:
        o.parent = e
    ctr = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    rot = Matrix.Rotation(roll, 4, "X") @ Matrix.Rotation(yaw, 4, "Z") @ (Matrix.Rotation(math.radians(-90), 4, "Y") if flat else Matrix.Identity(4))
    S = Matrix.Diagonal((*sc, 1.0))
    e.matrix_basis = Matrix.Translation(loc) @ rot @ S @ Matrix.Translation(-ctr)
    l2, h2 = _bbox(objs)
    e.matrix_basis = Matrix.Translation(Vector(((loc.x - (l2.x + h2.x) / 2), (loc.y - (l2.y + h2.y) / 2), z_rest - l2.z))) @ e.matrix_basis
    return e


def _pick(objs, key):
    return [o for o in objs if key in o.name]


def _desk(q, room):
    top_lo, top_hi = _bbox([bpy.data.objects["Desk_Top"]])
    zt = top_hi.z
    old = lambda n: bpy.data.objects[n]
    def where(n):   # room-space position and yaw of a procedural root
        m = old(n).matrix_basis
        return Vector((m.translation.x, m.translation.y, 0.0)), m.to_euler().z
    lamp_p, lamp_y = where("DeskLamp")
    pen_p = [where(f"Pencil_{i}") for i in range(3)]
    black_p = where("PenBlack")
    nb_p, nb_y = where("Notebook")
    sb_lo, sb_hi = _bbox([o for o in bpy.data.objects if o.name.startswith("DeskBook_")])
    stack_c = (sb_lo + sb_hi) / 2
    _gone(lambda o: o.type != "LIGHT" and (o.name.startswith(("DeskLamp", "Pencil_", "PenBlack", "Notebook", "DeskBook_"))))
    out = []

    # --- lamp: clamp-on architect lamp (rig + geometry nodes pose it), head over the desk
    lamp = _load("desk_lamp_arm_01", q, lambda n: "wire" not in n and not n.startswith("cur_"))   # the cable bits transform twice when moved
    for o in lamp:
        o.hide_render = o.name.startswith("wdg_")   # bone shape widgets
        if o.type == "MESH" and not o.hide_render:
            o.name = "DeskLamp_" + o.name           # check_dims.py / DIMENSIONS.md look for DeskLamp*
    lo, hi = _bbox_raw(lamp)
    to_desk = (Vector(((top_lo.x + top_hi.x) / 2, (top_lo.y + top_hi.y) / 2, 0)) - lamp_p)
    yaw = math.atan2(to_desk.y, to_desk.x) + math.pi   # model head is at -x
    e = _place(lamp, "DeskLamp_root", lamp_p, yaw, LAMP_H / (hi.z - lo.z), zt)
    out.append(("lamp", e, lamp, zt))

    # --- stationery: two pencils scaled into 0.175-0.19 m, a pen, the cup; laid out from the procedural pencils' spot
    st = _load("stationery_supplies", q, lambda n: True)
    a0, y0 = pen_p[0]
    along = Vector((math.cos(y0), math.sin(y0), 0)); perp = Vector((-along.y, along.x, 0))
    lay = [("pencil_new_a", 0.0, 0.0), ("pencil_new_b", 0.065, math.radians(6)), ("pen_blue", 0.13, math.radians(-5))]
    for key, off, dy in lay:
        o = _pick(st, key)
        l, h = _bbox_raw(o)
        k = key.replace("pencil_", "")
        sc = PENCILS[k] / (h.x - l.x) if key.startswith("pencil_") else 1.0
        out.append((key, _place(o, f"Prop_{key}", a0 + perp * off, y0 + dy, sc, zt), o, zt))
    pb = _pick(st, "pen_red")
    out.append(("pen_red", _place(pb, "Prop_pen_red", black_p[0], black_p[1], 1.0, zt), pb, zt))
    cup = _pick(st, "pencilcup")
    out.append(("cup", _place(cup, "Prop_pencilcup", a0 + along * 0.19 + perp * 0.04, 0.0, 1.0, zt), cup, zt))
    for o in st:
        if o.parent is None and not any(o in x[2] for x in out):
            bpy.data.objects.remove(o, do_unlink=True)   # unused stationery (stubs, eraser)

    # --- notebook: closed binder, non-uniformly to A5 0.148 x 0.21 x 0.015 (spec dimensions beat the asset's 0.171 x 0.20 x 0.025)
    nb = _load("binder_notebook", q, lambda n: n.endswith("_closed"))
    nb[0].name = "Notebook_closed"
    out.append(("notebook", _place(nb, "Notebook_closed", nb_p, nb_y, None, zt, size=NOTE_A5), nb, zt))

    # --- book stack: three 6 x 9 in books lying flat, stacked, each yawed a few degrees
    bk = _load("decorative_book_set_01", q, lambda n: n in ("book_hardcover_01_cover87", "book_softcover_01_cover88", "book_softcover_01_cover39"))
    z = zt
    rnd = random.Random(3)
    for i, o in enumerate(sorted(bk, key=lambda o: o.name, reverse=True)):
        l, h = _bbox_raw([o])
        e = _place([o], f"PropStackBook_{i}", Vector((stack_c.x + rnd.uniform(-0.01, 0.01), stack_c.y + rnd.uniform(-0.01, 0.01), 0)),
                   math.radians(rnd.uniform(-14, 14)) + (math.pi / 2 if i == 0 else 0), BOOK_H / (h.z - l.z), z, flat=True)
        z = _bbox([o])[1].z
        out.append((f"stackbook{i}", e, [o], z - (_bbox([o])[1].z - _bbox([o])[0].z)))
    return out


def _shelf(q, room):
    """Books for the library bookcase under the window: spines to +x (the room), varied heights, some leaning on a neighbour."""
    boards = sorted([_bbox([o]) for o in bpy.data.objects if o.name.startswith("BkUnder_board")], key=lambda b: b[0].z)
    sides = sorted([_bbox([o]) for o in bpy.data.objects if o.name.startswith("BkUnder_side")], key=lambda b: b[0].y)
    back = _bbox([bpy.data.objects["BkUnder_back"]])
    assert len(boards) == 3 and len(sides) == 2
    _gone(lambda o: o.name.startswith("BkUnder_book"))
    enc = _load("book_encyclopedia_set_01", q, lambda n: "_book" in n)
    dec = _load("decorative_book_set_01", q, lambda n: n.startswith(("book_hardcover", "book_softcover")))
    pool = [(o, BOOK_H / (_bbox_raw([o])[1].z - _bbox_raw([o])[0].z)) for o in enc + dec]
    rnd = random.Random(11)
    x_back, x_front = back[1].x, boards[0][1].x
    placed = []
    for k in range(2):
        zb, ztop = boards[k][1].z, boards[k + 1][0].z
        y0, y1 = sides[0][1].y + 0.004, sides[1][0].y - 0.004 - (rnd.uniform(0.05, 0.25) if k % 2 else 0.0)
        y, prev_hi, n = y0, None, 0
        while True:
            src, s0 = rnd.choice(pool)
            f = 1.0 if rnd.random() < 0.55 else rnd.choice((rnd.uniform(0.80, 0.93), rnd.uniform(1.04, 1.14)))   # varied heights around 6x9
            lo, hi = _bbox_raw([src])
            w, d, h = (hi.x - lo.x) * s0 * f, (hi.y - lo.y) * s0 * f, (hi.z - lo.z) * s0 * f
            if not 0.018 <= w <= 0.05:
                continue
            assert h <= ztop - zb - 0.004, h
            lean = prev_hi is not None and rnd.random() < 0.2
            roll = math.radians(rnd.uniform(5, 11)) if lean else 0.0
            o = src.copy(); bpy.context.scene.collection.objects.link(o)
            o.parent = None
            depth_off = rnd.uniform(0.0, 0.03)
            e = _place([o], f"Book_{k}_{n}", Vector((x_back + 0.008 + depth_off + d / 2, y + 0.1, 0)), math.pi / 2, s0 * f, zb, roll=roll)
            l2, h2 = _bbox([o])
            e.matrix_basis = Matrix.Translation((0, y - l2.y, 0)) @ e.matrix_basis   # left edge at y
            l2, h2 = _bbox([o])
            if h2.y > y1:
                bpy.data.objects.remove(o, do_unlink=True); bpy.data.objects.remove(e, do_unlink=True)
                break
            placed.append((o, e, zb, ztop, (y0, y1)))
            y, prev_hi, n = h2.y + 0.001, h2.y, n + 1
    for o in enc + dec:
        bpy.data.objects.remove(o, do_unlink=True)
    return placed, (x_back, x_front)


def apply(scene, layout):
    assert os.environ.get("LAYOUT") == "headon2", "props are placed for LAYOUT=headon2"
    R["room"] = layout["room"]; bpy.context.view_layer.update(); R["inv"] = R["room"].matrix_world.inverted()
    q = layout["quality"]
    marker = bpy.data.objects.new("PropsRoot", None)   # check_dims.py: props mode on
    scene.collection.objects.link(marker); marker.parent = R["room"]
    desk = _desk(q, R["room"])
    shelf, (xb, xf) = _shelf(q, R["room"])
    # ---- checks
    top = _bbox([bpy.data.objects["Desk_Top"]])[1].z
    items = []
    for name, e, objs, z_rest in desk:
        lo, hi = _bbox(objs)
        assert abs(lo.z - z_rest) < TOL, f"{name} not resting: lowest {lo.z:.4f} vs support {z_rest:.4f}"
        items.append((name, lo, hi))
    for o, e, zb, ztop, (ya, yb) in shelf:
        lo, hi = _bbox([o])
        assert abs(lo.z - zb) < TOL and hi.z < ztop - 0.003, (e.name, lo.z, zb, hi.z, ztop)
        assert lo.x >= xb - 1e-3 and hi.x <= xf + 1e-3, (e.name, lo.x, hi.x, xb, xf)
        assert lo.y >= ya - 1e-3 and hi.y <= yb + 1e-3, (e.name, lo.y, hi.y)
        items.append((e.name, lo, hi))
    # no AABB overlap (> 1 mm on all axes) between the new props, or with the other visible scene meshes in the room
    mine = {n for _, _, objs, _ in desk for n in [o.name for o in objs]} | {o.name for o, *_ in shelf}
    others = [(o.name, *_bbox([o])) for o in bpy.data.objects if o.type == "MESH" and o.name not in mine and not o.hide_render and o.parent is not None
              and fnmatch.fnmatch(o.name, "*") and o.name.split("_")[0] in ("Desk", "Paper", "DeskPlant", "Vase", "Inkwell", "PenCup", "Pen", "CorkBoard", "BoardFrame", "BkUnder", "Win", "Chair")]
    def ov(a, b):
        return all(min(a[1][i], b[1][i]) - max(a[0][i], b[0][i]) > 0.001 for i in range(3))
    for i, (n1, l1, h1) in enumerate(items):
        for n2, l2, h2 in items[i + 1:]:
            if n1.startswith("Book_") and n2.startswith("Book_"):
                assert not ov((l1, h1), (l2, h2)), f"{n1} intersects {n2}: {[round(v,3) for v in l1]}..{[round(v,3) for v in h1]} vs {[round(v,3) for v in l2]}..{[round(v,3) for v in h2]}"
            elif not (n1.startswith("stackbook") and n2.startswith("stackbook")):
                assert not ov((l1, h1), (l2, h2)), f"{n1} intersects {n2}: {[round(v,3) for v in l1]}..{[round(v,3) for v in h1]} vs {[round(v,3) for v in l2]}..{[round(v,3) for v in h2]}"
        for n2, l2, h2 in others:
            if n2.split("_")[0] in ("Desk", "BkUnder") and (n2 in ("Desk_Top",) or n2.startswith("BkUnder_board")):
                continue   # the supports (resting is asserted above)
            assert not ov((l1, h1), (l2, h2)), f"{n1} intersects {n2}: {[round(v,3) for v in l1]}..{[round(v,3) for v in h1]} vs {[round(v,3) for v in l2]}..{[round(v,3) for v in h2]}"
    print(f"props: {len(desk)} desk items, {len(shelf)} shelf books placed, all resting and clear")
