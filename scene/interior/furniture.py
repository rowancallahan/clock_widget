"""Hero furniture for LAYOUT=headon2, applied with `build.py --int furniture` after build_furniture(): replaces the box-built desk, chair,
under-window bookcase carcass, cork-board frame, desk lamp and clock case with modelled, joined, worn walnut/chestnut pieces.
Books, rug, glass, inkwell and the clock's dial/hands/pendulum/weights are not touched. apply(B, room): B is the build.py module.
No try/except: any mismatch asserts.
"""
import bpy, bmesh, math, os, random, sys, fnmatch
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wood
from wood import block, prism, lathe, ring_moulding, rect_poly, jitter

B = None
S = {}   # shared state: materials


# ----------------------------------------------------------------------------- helpers
def local_bbox(room, pat):
    inv = room.matrix_world.inverted()
    pats = pat.split(",")
    obs = [o for o in bpy.data.objects if o.type == "MESH" and any(fnmatch.fnmatch(o.name, p) for p in pats)]
    assert obs, pat
    pts = [inv @ (o.matrix_world @ Vector(c)) for o in obs for c in o.bound_box]
    return (Vector([min(p[i] for p in pts) for i in range(3)]), Vector([max(p[i] for p in pts) for i in range(3)]))


def remove(pats):
    for o in list(bpy.data.objects):
        if any(fnmatch.fnmatch(o.name, p) for p in pats):
            me = o.data if o.type == "MESH" else None
            bpy.data.objects.remove(o, do_unlink=True)
            if me and not me.users:
                bpy.data.meshes.remove(me)


def smooth_profile(anchors, per=6):
    """anchors [(r, z[, sharp])]: Catmull-Rom between them, corners where sharp=True. Returns [(r, z)] bottom to top."""
    runs, cur = [], []
    for a in anchors:
        cur.append(a[:2])
        if len(a) > 2 and a[2]:
            runs.append(cur); cur = [a[:2]]
    runs.append(cur)
    out = []
    for run in runs:
        if len(run) < 3:
            pts = run
        else:
            pts = []
            P = [run[0]] + run + [run[-1]]
            for i in range(1, len(P) - 2):
                p0, p1, p2, p3 = [Vector(p) for p in P[i - 1:i + 3]]
                for k in range(per):
                    t = k / per
                    q = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
                    pts.append((max(q.x, 0.0), q.y))
            pts.append(run[-1])
        out += pts if not out else pts[1:]
    return out


def gauss(x, y, cx, cy, sx, sy):
    return math.exp(-(((x - cx) / sx) ** 2 + ((y - cy) / sy) ** 2))


def discs(name, parent, centres, axis, sign, r, mat, n=10, depth=0.0006):
    """Small dark discs (pin holes) on a face: centres are 3D points on the face, `axis`/`sign` its outward normal."""
    bm = bmesh.new()
    for c in centres:
        c = Vector(c)
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            off = [0, 0, 0]; b_, c_ = (axis + 1) % 3, (axis + 2) % 3
            off[b_], off[c_] = r * math.cos(a), r * math.sin(a)
            p = c + Vector(off); p[axis] += sign * depth
            ring.append(bm.verts.new(p))
        bm.faces.new(ring if sign > 0 else ring[::-1])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    return B.new_obj(name, me, parent)


def peg(name, parent, p, axis, sign, mats, rnd, r=0.0045, L=0.007):
    """Draw-bore peg end: a short dowel whose end grain shows, standing proud of face at p along axis*sign."""
    o = lathe(name, parent, [(r * 0.8, 0), (r, 0.0008), (r, L - 0.001), (r * 0.82, L)], mats, seg=12, bevel=0.0004, rnd=rnd)
    rot = {0: (0, math.radians(90 * sign), 0), 1: (math.radians(-90 * sign), 0, 0), 2: (0, 0 if sign > 0 else math.radians(180), 0)}[axis]
    o.location, o.rotation_euler = p, rot
    return o


# ----------------------------------------------------------------------------- desk
def build_desk(room, M, rnd):
    wm, we = M["walnut"]
    mats = [wm, we]
    bb_lo, bb_hi = S["old_desk"]
    cx, cy = (bb_lo.x + bb_hi.x) / 2, (bb_lo.y + bb_hi.y) / 2
    root = B.new_obj("Desk_Root", None, room, (cx, cy, 0), (0, 0, math.radians(90)))   # local x = width (world +y), local -y = front (world +x)
    W, D, ZT, TH = 1.40, 0.70, 0.75, 0.032
    zb = ZT - TH
    dents = [(rnd.uniform(-0.6, 0.6), rnd.uniform(-0.3, 0.3), rnd.uniform(0.0002, 0.0005), rnd.uniform(0.005, 0.012)) for _ in range(26)]
    def deform(p):   # dents: always into the surface, <= 0.5 mm so nothing on the desk floats
        d = sum(-dp * math.exp(-((p.x - dx) ** 2 + (p.y - dy) ** 2) / (r * r)) for dx, dy, dp, r in dents) * (0.4 + 0.6 * (p.z - zb) / TH)
        return (0, 0, d)
    def wear_top(p):   # forearm/writing wear on the front half, lamp-side stain
        return min(1.0, 0.45 * gauss(p.x, p.y, -0.05, -0.20, 0.45, 0.10) + 0.25 * gauss(p.x, p.y, 0.55, -0.25, 0.2, 0.12)) * (p.z > ZT - 0.004)
    # top: three planks, grain along the length, front plank with a thumbnail edge
    pw = D / 3
    prof = [(-0.346, zb)] + [(-0.1167, zb), (-0.1167, ZT)] + [(x, z) for x, z in wood.arc_pts(-0.342, ZT - 0.008, 0.008, 90, 180, 5)] + [(-0.35, zb + 0.003)]
    o = prism("Desk_Top0", root, [(p[0], p[1]) for p in prof], 0, -W / 2, W / 2, mats, step=0.006, wear_fn=wear_top, deform=deform, bevel=0.0012, rnd=rnd)
    for i in (1, 2):
        y0 = -D / 2 + i * pw
        block(f"Desk_Top{i}", root, (-W / 2, y0 + 0.0003, zb), (W / 2, y0 + pw - 0.0003, ZT), 0, mats, step=0.006, wear_fn=wear_top, deform=deform, bevel=0.0012, rnd=rnd)
    # legs: turned shaft below a square pommel where the aprons are tenoned in
    LX, LY, LS = 0.6275, 0.2775, 0.055
    shaft = smooth_profile([(0.0155, 0.0, True), (0.0195, 0.006), (0.0225, 0.026), (0.0150, 0.046, True), (0.0150, 0.050), (0.0185, 0.20), (0.0225, 0.33, False), (0.0250, 0.35, True),
                            (0.0215, 0.362), (0.0250, 0.380, True), (0.0195, 0.43), (0.0170, 0.465), (0.0215, 0.50), (0.0265, 0.535), (0.0275, 0.56, True)], 5)
    for k, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        leg = lathe(f"Desk_Leg{k}", root, shaft, mats, seg=32, bevel=0.0004, rnd=rnd, loc=(sx * LX, sy * LY, 0), wear_fn=lambda p: 0.5 * math.exp(-(p.z / 0.012) ** 2) * 0 + 0.35 * (p.z < 0.012))
        leg.rotation_euler = (0, 0, math.radians(rnd.uniform(0, 360)))
        pom = block(f"Desk_Pommel{k}", root, (sx * LX - LS / 2, sy * LY - LS / 2, 0.56), (sx * LX + LS / 2, sy * LY + LS / 2, zb), 2, mats, step=0.04, bevel=0.0015, rnd=rnd)
        jitter(pom, rnd, 0.04, 0.2)
    ap_z0 = zb - 0.115
    AT = 0.022
    fy0 = -LY - LS / 2                       # flush with the leg faces
    def apron(nm, lo, hi, grain):
        return jitter(block(nm, root, lo, hi, grain, mats, step=0.05, bevel=0.0012, wear_fn=None, rnd=rnd), rnd, 0.03, 0.2)
    # front apron around the drawer opening (mortise-and-tenon: the 25 mm tenons run into the pommels)
    ox0, ox1, oz0, oz1 = -0.38, 0.38, ap_z0 + 0.022, zb - 0.014
    apron("Desk_ApronF_top", (-LX - 0.025, fy0, oz1), (LX + 0.025, fy0 + AT, zb - 0.0003), 0)
    apron("Desk_ApronF_bot", (-LX - 0.025, fy0, ap_z0), (LX + 0.025, fy0 + AT, oz0), 0)
    apron("Desk_ApronF_L", (-LX - 0.025, fy0, oz0), (ox0, fy0 + AT, oz1), 2)
    apron("Desk_ApronF_R", (ox1, fy0, oz0), (LX + 0.025, fy0 + AT, oz1), 2)
    dz0, dz1 = oz0 + 0.0025, oz1 - 0.0025
    drawer = block("Desk_Drawer", root, (ox0 + 0.0025, fy0 + 0.0015, dz0), (ox1 - 0.0025, fy0 + AT, dz1), 0, mats, step=0.02, bevel=0.0015, rnd=rnd,
                   wear_fn=lambda p: 0.3 * gauss(p.x, p.z, 0.0, 0.67, 0.4, 0.03))
    dark = B.plain("DrawerInterior", (0.012, 0.007, 0.004), 0.9)
    box_ = B.box("Desk_DrawerBox", (0, fy0 + AT + 0.09, (dz0 + dz1) / 2), (ox1 - ox0 - 0.04, 0.18, dz1 - dz0 - 0.02), dark, root)
    brass = B.brass_mat()
    for sx in (-0.2, 0.2):
        kn = lathe(f"Desk_Knob{int(sx * 10)}", root, smooth_profile([(0.004, 0.0, True), (0.004, 0.008), (0.0075, 0.014), (0.0135, 0.021), (0.0150, 0.0265), (0.0125, 0.0305), (0.006, 0.0325, True)], 4),
                   mats, seg=24, bevel=0.0003, rnd=rnd, loc=(sx, fy0 + 0.0015, (dz0 + dz1) / 2), rot=(math.radians(90), 0, 0))
        kn.rotation_euler = (math.radians(-90), 0, 0)
    esc = lathe("Desk_Escutcheon", root, [(0.0095, 0), (0.0095, 0.0012), (0.0085, 0.0015), (0.0001, 0.0015)], [brass, brass], seg=20, bevel=0, loc=(0.0, fy0 + 0.0015, (dz0 + dz1) / 2 + 0.002), rot=(math.radians(-90), 0, 0))
    # side and rear aprons
    sx_in = LX + LS / 2 - AT
    for sgn, nm in ((-1, "L"), (1, "R")):
        x0, x1 = (sx_in, sx_in + AT) if sgn > 0 else (-sx_in - AT, -sx_in)
        apron(f"Desk_ApronS_{nm}", (x0, -LY - 0.025, ap_z0 + 0.01), (x1, LY + 0.025, zb - 0.0003), 1)
    apron("Desk_ApronB", (-LX - 0.025, LY + LS / 2 - AT, ap_z0 + 0.01), (LX + 0.025, LY + LS / 2, zb - 0.0003), 0)
    # H-stretcher low down (halved/tenoned: the cross piece runs into the side pieces)
    for sgn, nm in ((-1, "L"), (1, "R")):
        block(f"Desk_StrS_{nm}", root, (sgn * LX - 0.016, -LY - 0.025, 0.150), (sgn * LX + 0.016, LY + 0.025, 0.182), 1, mats, step=0.05, bevel=0.002, rnd=rnd)
    block("Desk_StrC", root, (-LX - 0.01, -0.016, 0.152), (LX + 0.01, 0.016, 0.180), 0, mats, step=0.05, bevel=0.002, rnd=rnd)
    # draw-bore pegs through the leg faces at every apron/stretcher joint
    for sx in (-1, 1):
        for sy in (-1, 1):
            for z in (zb - 0.035, ap_z0 + 0.030):
                peg("Desk_Peg", root, (sx * LX + sx * LS / 2, sy * LY + sy * 0.008, z), 0, sx, mats, rnd)
                peg("Desk_Peg", root, (sx * LX + sx * 0.008, sy * LY + sy * LS / 2, z), 1, -sy * -1 if False else sy, mats, rnd)
    return root


# ----------------------------------------------------------------------------- cork-board frame
def build_frame(room, M, rnd):
    wm, we = M["walnut"]
    lo, hi = S["old_frame"]
    yc, zc = (lo.y + hi.y) / 2, (lo.z + hi.z) / 2
    hw, hh = 0.567, 0.417    # opening: the cork (1.14 x 0.84) is overlapped by 3 mm
    loop = rect_poly(yc - hw, yc + hw, zc - hh, zc + hh)
    prof = [(0.003, 0.0), (0.033, 0.0), (0.033, 0.012), (0.0325, 0.0145), (0.031, 0.019), (0.027, 0.0235), (0.022, 0.0275), (0.016, 0.0292), (0.010, 0.0300),
            (0.006, 0.0290), (0.0035, 0.0272), (0.0, 0.0262), (0.0, 0.025), (0.003, 0.025)]
    o = ring_moulding("BoardFrame_Moulding", room, loop, 0, lo.x, prof, [wm, we], rnd=rnd, bevel=0.0003,
                      wear_fn=lambda p: 0.0)
    # brass hanging plates top left/right (screws into the wall plaster)
    return o


# ----------------------------------------------------------------------------- bookcase
def build_bookcase(room, M, rnd):
    wm, we = M["walnut"]
    mats = [wm, we]
    lo, hi = S["old_case"]
    x0, y0, y1 = lo.x, lo.y, hi.y
    W, T, TOP = y1 - y0, 0.03, 0.69
    assert abs(W - 1.42) < 0.02 and abs(hi.z - TOP) < 0.003, (W, hi.z)
    yc = (y0 + y1) / 2
    FF = 0.285                                          # face frame plane (depth from the wall)
    # back: vertical shiplap boards (V-grooves from the bevels)
    nb = 14; bw = W / nb
    for i in range(nb):
        block(f"BkUnder_back{i}", room, (x0, y0 + i * bw + 0.0004, 0.0), (x0 + 0.010, y0 + (i + 1) * bw - 0.0004, TOP), 2, mats, step=0.06, bevel=0.0008, rnd=rnd)
    # sides: frame-and-panel (stiles, rails, floating panel), 30 mm thick
    for side, (ya, yb) in (("L", (y0, y0 + T)), ("R", (y1 - T, y1))):
        for nm, xa, xb in (("rs", x0 + 0.010, x0 + 0.055), ("fs", x0 + FF - 0.05, x0 + FF)):
            jitter(block(f"BkUnder_side{side}_{nm}", room, (xa, ya, 0), (xb, yb, TOP), 2, mats, step=0.05, bevel=0.0012, rnd=rnd), rnd, 0.03, 0.2)
        for nm, za, zb_ in (("rail_b", 0, 0.05), ("rail_m", 0.31, 0.38), ("rail_t", 0.64, TOP)):
            block(f"BkUnder_side{side}_{nm}", room, (x0 + 0.055 - 0.02, ya, za), (x0 + FF - 0.05 + 0.02, yb, zb_), 0, mats, step=0.05, bevel=0.0012, rnd=rnd)
        for nm, za, zb_ in (("pan_l", 0.05, 0.31), ("pan_u", 0.38, 0.64)):
            pm = (ya + yb) / 2
            block(f"BkUnder_side{side}_{nm}", room, (x0 + 0.045, pm - 0.006, za - 0.012 + 0.0), (x0 + FF - 0.04, pm + 0.006, zb_ + 0.012), 2, mats, step=0.04, bevel=0.0018, seg=2, rnd=rnd,
                  uvoff=(rnd.random() * 3, rnd.random() * 3))
    # boards: floor board, adjustable middle shelf on pins (sags 3 mm), top
    inner0, inner1 = y0 + T, y1 - T
    block("BkUnder_boardF", room, (x0 + 0.010, inner0, 0.0), (x0 + FF, inner1, 0.03), 1, mats, step=0.05, bevel=0.0012, rnd=rnd)
    SAG = 0.003
    S["sag"] = lambda y: SAG * max(0.0, 1 - ((y - yc) / ((inner1 - inner0) / 2)) ** 2)
    block("BkUnder_boardM", room, (x0 + 0.010, inner0 + 0.0006, 0.33), (x0 + FF - 0.0005, inner1 - 0.0006, 0.36), 1, mats, step=0.02, bevel=0.0012, rnd=rnd,
          deform=lambda p: (0, 0, -S["sag"](p.y)), wear_fn=lambda p: 0.35 * gauss(p.y, p.x, yc, x0 + FF, 0.5, 0.05) * (p.z > 0.345))
    block("BkUnder_boardT", room, (x0, y0, 0.66), (x0 + 0.30, y1, TOP), 1, mats, step=0.03, bevel=0.0015, rnd=rnd,
          wear_fn=lambda p: min(1.0, 0.4 * gauss(p.y, p.x, yc - 0.2, x0 + FF, 0.45, 0.05) + 0.3 * (p.x > x0 + 0.297)))
    # face frame: stiles, bottom/middle rails and a cove-moulded top rail (front plane at x0+0.30 so the case stays 0.30 deep)
    for nm, ya, yb in (("L", y0, y0 + 0.045), ("R", y1 - 0.045, y1)):
        block(f"BkUnder_stile{nm}", room, (x0 + FF, ya, 0), (x0 + 0.30, yb, 0.66), 2, mats, step=0.05, bevel=0.0015, rnd=rnd)
    for nm, za, zb_ in (("b", 0.0, 0.05), ("m", 0.325, 0.365)):
        block(f"BkUnder_frail_{nm}", room, (x0 + FF, y0 + 0.045 - 0.01, za), (x0 + 0.30, y1 - 0.045 + 0.01, zb_), 1, mats, step=0.05, bevel=0.0015, rnd=rnd)
    cove = [(0.0, 0.0), (0.0, 0.0)]   # profile in (z, x) local to the plane x = x0
    cp = [(0.640, x0 + 0.285), (0.660, x0 + 0.285), (0.660, x0 + 0.300)] + [(0.640 + 0.02 * math.sin(math.radians(a)), x0 + 0.300 + 0.02 * math.cos(math.radians(a)) - 0.02) for a in (90, 105, 120, 135, 150, 165, 180)][1:]
    cp = [(0.640, x0 + 0.280), (0.660, x0 + 0.280), (0.660, x0 + 0.300)] + [(0.640 + 0.02 * math.sin(math.radians(a)), x0 + 0.300 + 0.02 * math.cos(math.radians(a))) for a in (105, 120, 135, 150, 165)]
    prism("BkUnder_frail_t", room, cp, 1, y0 + 0.045 - 0.01, y1 - 0.045 + 0.01, mats, step=0.05, bevel=0.0008, rnd=rnd)
    # shelf pins: two columns of 6 mm holes on 32 mm centres in both stiles, brass pins under the middle shelf
    hz = [0.325 + 0.032 * k for k in range(-8, 10) if 0.07 < 0.325 + 0.032 * k < 0.63 and abs(0.325 + 0.032 * k - 0.33) > 0.02]
    for nm, ya, sgn in (("L", inner0, 1), ("R", inner1, -1)):
        discs(f"BkUnder_holes{nm}", room, [(x_, ya, z_) for x_ in (x0 + 0.025, x0 + FF - 0.025) for z_ in hz], 1, sgn, 0.0032, B.plain("PinHole", (0.012, 0.007, 0.004), 0.9))
    brass = B.brass_mat()
    for nm, ya, sgn in (("L", inner0, 1), ("R", inner1, -1)):
        for x_ in (x0 + 0.025, x0 + FF - 0.025):
            lathe(f"BkUnder_pin{nm}{int(x_ * 1000)}", room, [(0.0035, 0), (0.0035, 0.011), (0.0028, 0.0118)], [brass, brass], seg=10, bevel=0,
                  loc=(x_, ya - sgn * 0.0, 0.3250), rot=(math.radians(-90 * sgn), 0, 0))
    # books on the sagging shelf follow it down (so nothing floats)
    for o in bpy.data.objects:
        if fnmatch.fnmatch(o.name, "BkUnder_book1_*") and o.parent == room:
            o.location.z -= S["sag"](o.location.y)


# ----------------------------------------------------------------------------- chair
def build_chair(room, M, rnd):
    wm, we = M["chestnut"]
    mats = [wm, we]
    loc, rot = S["old_chair"]
    root = B.new_obj("Chair_Root", None, room, loc, rot)
    RAKE = math.radians(2.5); TR = math.tan(RAKE)
    SX0, SX1, SH, ST = -0.1685, 0.200, 0.45, 0.035
    zs = SH - ST
    LEG = 0.032
    FXc, FYc = SX1 - 0.025 - LEG / 2, 0.22 - 0.025 - LEG / 2      # front leg centres
    RXc = -0.165
    def seat_deform(p):     # saddle dish, deeper where you sit
        t = (p.z - zs) / ST
        return (0, 0, -0.006 * gauss(p.x, p.y, 0.02, 0.0, 0.11, 0.15) * t)
    def seat_wear(p):
        return min(1.0, 0.9 * gauss(p.x, p.y, 0.03, 0.0, 0.10, 0.13) * (p.z > SH - 0.004) + 0.5 * (p.x > SX1 - 0.012) * (p.z > SH - 0.006))
    npl = 3; pd = (SX1 - SX0) / npl
    for i in range(npl):
        block(f"Chair_Seat{i}", root, (SX0 + i * pd + 0.0003, -0.22, zs), (SX0 + (i + 1) * pd - 0.0003, 0.22, SH), 1, mats, step=0.008, bevel=0.0035, seg=3, rnd=rnd,
              deform=seat_deform, wear_fn=seat_wear)
    # front legs: turned, square where the rails join
    prof = smooth_profile([(0.0105, 0.0, True), (0.0135, 0.008), (0.0155, 0.030), (0.0110, 0.052, True), (0.0120, 0.06), (0.0140, 0.20), (0.0158, 0.33), (0.0165, 0.345, True),
                           (0.0120, 0.352), (0.0160, 0.362, True), (0.0160, 0.372)], 4)
    for k, (sy) in enumerate((-1, 1)):
        lathe(f"Chair_LegF{k}", root, prof, mats, seg=24, bevel=0.0003, rnd=rnd, loc=(FXc, sy * FYc, 0.0))
        jitter(block(f"Chair_LegFSq{k}", root, (FXc - LEG / 2, sy * FYc - LEG / 2, 0.372), (FXc + LEG / 2, sy * FYc + LEG / 2, zs - 0.0003), 2, mats, step=0.05, bevel=0.0012, rnd=rnd), rnd, 0.05, 0.3)
    # rear posts: square, raked 2.5 deg, running from the floor to 0.95
    for k, sy in enumerate((-1, 1)):
        h = 0.95 / math.cos(RAKE)
        p = block(f"Chair_Post{k}", root, (-LEG / 2, -LEG / 2, 0), (LEG / 2, LEG / 2, h), 2, mats, step=0.06, bevel=0.0015, seg=2, rnd=rnd, loc=(RXc, sy * FYc, 0),
                  rot=(0, -RAKE, 0))
        jitter(p, rnd, 0.05, 0.3, axes=(1, 0, 1))
    def xr(z):   # rear-post centre x at height z
        return RXc - z * TR
    RT = 0.020
    # seat rails (tenoned into the legs, pegged)
    z0r, z1r = zs - 0.052, zs - 0.0003
    block("Chair_RailF", root, (FXc + LEG / 2 - RT, -FYc - 0.02, z0r), (FXc + LEG / 2, FYc + 0.02, z1r), 1, mats, step=0.05, bevel=0.0012, rnd=rnd)
    block("Chair_RailB", root, (xr(0.39) - RT / 2 - 0.004, -FYc - 0.02, z0r), (xr(0.39) + RT / 2 - 0.004, FYc + 0.02, z1r), 1, mats, step=0.05, bevel=0.0012, rnd=rnd)
    for k, sy in enumerate((-1, 1)):
        ya, yb = (sy * (FYc + LEG / 2) - (RT if sy > 0 else 0), sy * (FYc + LEG / 2) + (0 if sy > 0 else RT)) if False else (sy * (FYc - LEG / 2) + (0 if sy > 0 else 0), 0)
        y_in, y_out = sy * (FYc + LEG / 2 - RT), sy * (FYc + LEG / 2)
        block(f"Chair_RailS{k}", root, (xr(0.39) - 0.02, min(y_in, y_out), z0r), (FXc + 0.02, max(y_in, y_out), z1r), 0, mats, step=0.05, bevel=0.0012, rnd=rnd)
    # round stretchers with turned ends
    sprof = smooth_profile([(0.0085, 0.0, True), (0.0085, 0.02), (0.0100, 0.026), (0.0115, 0.04, True), (0.0105, 0.05), (0.0100, 0.07)], 3)
    def rod_x(nm, x0, x1, y, z):
        L = x1 - x0; half = L / 2
        pr = [(r, zz) for r, zz in sprof] ; mid = [(sprof[-1][0], L / 2)]
        full = pr + [(0.0100, half)] + [(r, L - zz) for r, zz in reversed(pr)]
        return lathe(nm, root, full, mats, seg=18, bevel=0.0003, rnd=rnd, loc=(x0, y, z), rot=(0, math.radians(90), 0))
    for k, sy in enumerate((-1, 1)):
        rod_x(f"Chair_StrS{k}", xr(0.17) - 0.012, FXc + 0.012, sy * FYc, 0.17)
    ycrs = lambda: None
    L = 2 * FYc
    full = [(r, z) for r, z in sprof] + [(0.0100, L / 2)] + [(r, L - z) for r, z in reversed(sprof)]
    lathe("Chair_StrC", root, full, mats, seg=18, bevel=0.0003, rnd=rnd, loc=(0.0, -FYc, 0.15), rot=(math.radians(-90), 0, 0))
    # back: slat rails, turned spindles, arched crest rail
    for nm, zc_, h_ in (("RailLow", 0.545, 0.042), ("RailMid", 0.780, 0.040)):
        block(f"Chair_{nm}", root, (-0.011, -FYc - 0.012, zc_ - h_ / 2), (0.011, FYc + 0.012, zc_ + h_ / 2), 1, mats, step=0.02, bevel=0.0015, rnd=rnd, loc=(xr(zc_), 0, 0))
    sp = smooth_profile([(0.0070, 0.0, True), (0.0070, 0.018), (0.0105, 0.05), (0.0082, 0.085), (0.0070, 0.11), (0.0100, 0.14), (0.0082, 0.175), (0.0070, 0.205, True), (0.0070, 0.222)], 3)
    for k, yy in enumerate((-0.108, -0.036, 0.036, 0.108)):
        lathe(f"Chair_Spindle{k}", root, sp, mats, seg=14, bevel=0.0002, rnd=rnd, loc=(xr(0.545 + 0.0), yy, 0.545 + 0.021 - 0.0035), rot=(0, -RAKE, 0))
    zc0, zc1 = 0.880, 0.940
    arch = lambda p: (0, 0, 0.012 * (1 - (p.y / (FYc + 0.012)) ** 2) * ((p.z - zc0) / (zc1 - zc0)))
    block("Chair_Crest", root, (-0.0115, -FYc - 0.012, zc0), (0.0115, FYc + 0.012, zc1), 1, mats, step=0.008, bevel=0.0022, seg=3, rnd=rnd, deform=arch, loc=(xr(0.91), 0, 0),
          wear_fn=lambda p: 0.35 * gauss(p.y, 0, 0, 0, 0.12, 1) * (p.z > 0.93))
    return root


# ----------------------------------------------------------------------------- desk lamp (brass student lamp, green cased-glass shade)
def build_lamp(room, M, rnd):
    lo, hi = S["old_lamp"]
    cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    brass = B.brass_mat()
    el = B.sun_at(B.A["time"])[0]
    root = B.new_obj("DeskLamp_Root", None, room, (cx, cy, 0.75))
    base = smooth_profile([(0.075, 0.0, True), (0.075, 0.004), (0.071, 0.010), (0.060, 0.016), (0.048, 0.022), (0.036, 0.032), (0.022, 0.044, True), (0.013, 0.052), (0.010, 0.062)], 4)
    stem = [(0.010, 0.062)] + smooth_profile([(0.010, 0.062, True), (0.013, 0.095), (0.020, 0.115), (0.0115, 0.135), (0.0095, 0.17), (0.0095, 0.24), (0.0135, 0.262), (0.017, 0.275, True),
                                                (0.030, 0.285), (0.032, 0.300, True), (0.026, 0.310), (0.012, 0.325, True)], 4)[1:]
    lathe("DeskLamp_Base", root, base + stem[1:], [brass, brass], seg=40, bevel=0, subsurf=0)
    # fount ring and burner collar carrying the shade
    lathe("DeskLamp_Collar", root, [(0.012, 0.325), (0.030, 0.328), (0.030, 0.338), (0.012, 0.340)], [brass, brass], seg=32)
    shade_m = bpy.data.materials.new("LampShade"); shade_m.use_nodes = True
    nt = shade_m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.55
    df = nt.nodes.new("ShaderNodeBsdfDiffuse"); df.inputs["Color"].default_value = (0.03, 0.20, 0.07, 1)
    tl = nt.nodes.new("ShaderNodeBsdfTranslucent"); tl.inputs["Color"].default_value = (0.05, 0.42, 0.15, 1)
    gl = nt.nodes.new("ShaderNodeBsdfGlossy"); gl.inputs["Roughness"].default_value = 0.05; gl.inputs["Color"].default_value = (0.8, 0.9, 0.8, 1)
    m2 = nt.nodes.new("ShaderNodeMixShader"); m2.inputs[0].default_value = 0.12
    nt.links.new(df.outputs[0], mx.inputs[1]); nt.links.new(tl.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], m2.inputs[1]); nt.links.new(gl.outputs[0], m2.inputs[2])
    nt.links.new(m2.outputs[0], out.inputs[0])
    dome = smooth_profile([(0.0875, 0.352, True), (0.089, 0.372), (0.080, 0.415), (0.058, 0.462), (0.032, 0.490), (0.006, 0.496, True)], 5)
    shell = dome + [(r - 0.0022 if r > 0.01 else 0.0004, z - 0.0022 if r < 0.01 else z - 0.0022) for r, z in reversed(dome)]
    lathe("DeskLamp_Shade", root, shell, [shade_m, shade_m], seg=48, bevel=0, cap_bottom=False, cap_top=False)
    lathe("DeskLamp_Finial", root, smooth_profile([(0.0035, 0.490, True), (0.0075, 0.496), (0.0055, 0.5), (0.0015, 0.5025, True)], 3), [brass, brass], seg=14)
    bulb = B.plain("LampBulb", (1.0, 0.82, 0.5), 0.3, emit=(40.0 if el < 8 else 0.0))
    lathe("DeskLampBulb", root, smooth_profile([(0.012, 0.342, True), (0.022, 0.372), (0.027, 0.400), (0.018, 0.430), (0.003, 0.438, True)], 4), [bulb, bulb], seg=24, bevel=0)
    return root


# ----------------------------------------------------------------------------- grandfather clock case (dial, hands, pendulum, weights, glass untouched)
def build_clock(room, M, rnd):
    wm, we = M["walnut"]
    mats = [wm, we]
    brass = B.brass_mat()
    lo, hi = S["old_clock"]
    xb, cy = lo.x, (lo.y + hi.y) / 2
    assert abs(hi.x - lo.x - 0.28) < 0.01 and abs(hi.y - lo.y - 0.60) < 0.01 and abs(hi.z - 2.10) < 0.01, (lo, hi)
    old = bpy.data.objects["Clock_Body"]
    # 1) keep only the dial plate / moon arch / dial glass of the original mesh as Clock_Dial
    inv = room.matrix_world.inverted() @ old.matrix_world
    bm = bmesh.new(); bm.from_mesh(old.data)
    def keep(c):
        return -1.50 < c.x < -1.425 and abs(c.y - cy) < 0.20 and 1.455 < c.z < 2.0
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(inv @ f.calc_center_median())], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    assert len(bm.faces) > 200, len(bm.faces)
    me = bpy.data.meshes.new("Clock_Dial"); bm.to_mesh(me); bm.free()
    for m in old.data.materials:
        me.materials.append(m)
    dial = bpy.data.objects.new("Clock_Dial", me); bpy.context.scene.collection.objects.link(dial)
    dial.parent = old.parent; dial.matrix_parent_inverse = old.matrix_parent_inverse; dial.matrix_basis = old.matrix_basis
    bpy.data.objects.remove(old, do_unlink=True)
    # 2) the new case, built in room-local coordinates, baked into one Clock_Body
    parts = []
    def blk(nm, x0, x1, y0, y1, z0, z1, grain, **kw):
        parts.append(block(nm, room, (xb + x0, cy + y0, z0), (xb + x1, cy + y1, z1), grain, mats, rnd=rnd, **kw))
    P = lambda *a, **k: parts.append(ring_moulding(*a, **k))
    plan = rect_poly(xb + 0.03, xb + 0.25, cy - 0.27, cy + 0.27)
    foot = [(0, 0), (0.03, 0), (0.03, 0.012), (0.027, 0.017), (0.02, 0.026), (0.012, 0.038), (0.005, 0.05), (0, 0.055)]
    cap = [(0, 0), (0.006, 0), (0.012, 0.004), (0.02, 0.012), (0.03, 0.016), (0.03, 0.026), (0.024, 0.030), (0.016, 0.036), (0.006, 0.039), (0, 0.04)]
    crown = [(0, 0), (0.03, 0), (0.03, 0.006), (0.027, 0.012), (0.018, 0.016), (0.014, 0.030), (0.020, 0.040), (0.024, 0.046), (0.020, 0.052), (0.010, 0.058), (0, 0.060)]
    wear_low = lambda p: 0.6 * math.exp(-(p.z / 0.03) ** 2)
    P("Clock_Foot", room, plan, 2, 0.0, foot, mats, rnd=rnd, wear_fn=wear_low)
    blk("Clock_PlinthCore", 0.03, 0.25, -0.27, 0.27, 0.0, 0.056, 2)
    # base: frame-and-panel carcass with an arched raised panel
    blk("Clock_BaseCore", 0.0, 0.224, -0.24, 0.24, 0.055, 0.336, 2)
    for sg in (-1, 1):
        blk("Clock_BaseSide", 0.0, 0.25, min(sg * 0.24, sg * 0.26), max(sg * 0.24, sg * 0.26), 0.055, 0.336, 2)
        blk("Clock_BaseStile", 0.224, 0.25, min(sg * 0.21, sg * 0.26), max(sg * 0.21, sg * 0.26), 0.055, 0.336, 2)
    blk("Clock_BaseRailB", 0.224, 0.25, -0.215, 0.215, 0.055, 0.105, 1)
    blk("Clock_BaseRailT", 0.224, 0.25, -0.215, 0.215, 0.285, 0.336, 1)
    arch = lambda p: (0, 0, 0.03 * max(0.0, 1 - (p.y - cy) ** 2 / 0.21 ** 2) * max(0.0, (p.z - 0.15) / 0.15))
    blk("Clock_BasePanel", 0.231, 0.247, -0.20, 0.20, 0.10, 0.28, 2, step=0.01, bevel=0.003, seg=3, deform=arch)
    P("Clock_Cap", room, plan, 2, 0.336, cap, mats, rnd=rnd)
    blk("Clock_CapCore", 0.03, 0.25, -0.27, 0.27, 0.336, 0.376, 1)
    # trunk: boards, stiles, door frame round the glass (0.194 x 0.577 at x = xb+0.198), rails
    Z0, Z1 = 0.376, 1.44
    blk("Clock_TrunkBack", 0.0, 0.012, -0.215, 0.215, Z0, Z1, 2)
    for sg in (-1, 1):
        blk("Clock_TrunkSide", 0.0, 0.235, min(sg * 0.19, sg * 0.215), max(sg * 0.19, sg * 0.215), Z0, Z1, 2)
        blk("Clock_TrunkStile", 0.205, 0.235, min(sg * 0.17, sg * 0.215), max(sg * 0.17, sg * 0.215), Z0, Z1, 2)
    blk("Clock_TrunkRailL", 0.205, 0.230, -0.17, 0.17, Z0, 0.612, 2, bevel=0.002)
    blk("Clock_TrunkPanelL", 0.230, 0.2345, -0.115, 0.115, 0.425, 0.575, 2, bevel=0.003, seg=3, step=0.01)
    blk("Clock_TrunkRailT", 0.205, 0.230, -0.17, 0.17, 1.342, Z1, 1, bevel=0.002)
    door = rect_poly(cy - 0.100, cy + 0.100, 0.682, 1.272)
    P("Clock_Door", room, door, 0, xb + 0.205, [(0, 0), (0.07, 0), (0.07, 0.025), (0.012, 0.025), (0.0085, 0.028), (0.004, 0.0275), (0.0, 0.0235)], mats, rnd=rnd)
    # hood: floor, sides, back, arched dial frame, columns, crown moulding, finials
    blk("Clock_HoodFloor", 0.0, 0.26, -0.26, 0.26, 1.44, 1.45, 1)
    blk("Clock_HoodBack", 0.0, 0.012, -0.258, 0.258, 1.45, 2.0, 2)
    for sg in (-1, 1):
        blk("Clock_HoodSide", 0.0, 0.25, min(sg * 0.235, sg * 0.258), max(sg * 0.235, sg * 0.258), 1.45, 2.0, 2)
        blk("Clock_HoodStile", 0.215, 0.245, min(sg * 0.222, sg * 0.258), max(sg * 0.222, sg * 0.258), 1.45, 2.0, 2)
    blk("Clock_HoodSill", 0.215, 0.245, -0.225, 0.225, 1.45, 1.50, 1)
    n = 12; hw, zs_, rise = 0.178, 1.87, 0.085
    R = (rise ** 2 + hw ** 2) / (2 * rise); zc = zs_ + rise - R; th = math.asin(hw / R)
    loop = [(cy + hw, 1.50), (cy + hw, zs_)] + [(cy + R * math.sin(th - 2 * th * i / n), zc + R * math.cos(th - 2 * th * i / n)) for i in range(1, n)] + [(cy - hw, zs_), (cy - hw, 1.50)]
    loop = [(cy - hw, 1.50), (cy + hw, 1.50), (cy + hw, zs_)] + [(cy + R * math.sin(th - 2 * th * i / n), zc + R * math.cos(th - 2 * th * i / n)) for i in range(1, n)] + [(cy - hw, zs_)]
    P("Clock_DialFrame", room, loop, 0, xb + 0.215, [(0, 0), (0.046, 0), (0.046, 0.030), (0.012, 0.030), (0.008, 0.0335), (0.004, 0.033), (0.0, 0.027)], mats, rnd=rnd)
    colp = smooth_profile([(0.0165, 0.0, True), (0.0165, 0.010), (0.0125, 0.020, True), (0.0165, 0.032), (0.0185, 0.15), (0.0175, 0.30), (0.0145, 0.44, True), (0.0165, 0.452), (0.0165, 0.49)], 3)
    for sg in (-1, 1):
        parts.append(lathe("Clock_Column", room, colp, mats, seg=28, bevel=0.0003, rnd=rnd, loc=(xb + 0.236, cy + sg * 0.245, 1.50)))
        for zz in (1.495, 1.99):
            parts.append(lathe("Clock_ColCap", room, [(0.021, 0), (0.021, 0.010), (0.0185, 0.0125)], [brass, brass], seg=24, loc=(xb + 0.236, cy + sg * 0.245, zz)))
    P("Clock_Crown", room, plan, 2, 2.0, crown, mats, rnd=rnd)
    blk("Clock_CrownCore", 0.03, 0.25, -0.27, 0.27, 2.0, 2.061, 1)
    fin = smooth_profile([(0.012, 0.0, True), (0.016, 0.004), (0.011, 0.010), (0.014, 0.016), (0.010, 0.024), (0.0045, 0.030), (0.0030, 0.034), (0.0070, 0.036), (0.0075, 0.039), (0.0, 0.0395, True)], 3)
    parts.append(lathe("Clock_Finial", room, fin, mats, seg=24, bevel=0, rnd=rnd, loc=(xb + 0.14, cy, 2.0605)))
    for sg in (-1, 1):
        parts.append(lathe("Clock_FinialS", room, [(r * 0.75, z * 0.6) for r, z in fin], mats, seg=20, bevel=0, rnd=rnd, loc=(xb + 0.235, cy + sg * 0.255, 2.0605)))
    body = wood.bake_join("Clock_Body", room, parts, mats + [brass])
    pts = [Vector(c) for c in body.bound_box]
    d = Vector([max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)])
    assert abs(d.x - 0.28) < 0.01 and abs(d.y - 0.60) < 0.01 and abs(d.z - 2.10) < 0.02, tuple(d)
    return body

# ----------------------------------------------------------------------------- entry
def apply(B_, room, el=None, az=None):
    global B
    B = B_; wood.B = B_
    assert B.HEADON2, "furniture module is laid out for LAYOUT=headon2"
    bpy.context.view_layer.update()
    rnd = random.Random(1887)
    S["old_desk"] = local_bbox(room, "Desk_*")
    S["old_frame"] = local_bbox(room, "BoardFrame_*")
    S["old_lamp"] = local_bbox(room, "DeskLamp*")
    S["old_clock"] = local_bbox(room, "Clock_Body")
    S["old_case"] = local_bbox(room, "BkUnder_side*,BkUnder_board*,BkUnder_back*")
    cr = bpy.data.objects["ChairRoot"]
    S["old_chair"] = (tuple(cr.location), tuple(cr.rotation_euler))
    M = {"walnut": wood.wood_mats("Walnut", (0.34, 0.21, 0.14)), "chestnut": wood.wood_mats("Chestnut", (0.38, 0.23, 0.15), coat=0.7)}
    remove(["Desk_*", "BoardFrame_*", "DeskLamp*", "Chair_*", "ChairRoot", "BkUnder_side*", "BkUnder_board*", "BkUnder_back*"])
    build_desk(room, M, rnd)
    build_frame(room, M, rnd)
    build_bookcase(room, M, rnd)
    build_chair(room, M, rnd)
    build_lamp(room, M, rnd)
    build_clock(room, M, rnd)
    print("furniture: hero pieces built", flush=True)
