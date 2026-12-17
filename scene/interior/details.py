"""Small real-world details that make the study read as a photograph (docs/details.md). `build.py --int details`.
apply(B, room, el, az): B = build.py module, room = Room empty (room-local coords: -X = window wall W, +Y = desk-side wall N).
Adds only new objects, all named Det_*; deletes nothing. Placement on surfaces is found by ray casts, so it follows the other
agents' rebuilt furniture/walls. Textures come from details_tex/ (make them with details_tex.py). Asserts only, no try/except.
  wiring: twisted cloth flex on porcelain knobs, junction box, rotary switch   wall: ghost of a removed frame, nail + holes, filler patches,
  hairline cracks   cobwebs (no spider) + a dusty strand from a beam + backlit threads in the window corner   calendar (July 1974) on the old nail   santino + postcard on the board
  window espagnolette (cremonese) rod + brass handle   floor wear strip   dip pen + ink blot   matchbox + spent matches
  fruit.py: glazed bowl of white table grapes + an apple on the bookcase top, a cut apple and slice beside it
  reading glasses   clock winding crank   wine-glass rings   enamel thermometer
  grime2.py (called last): dust on horizontal tops with clean footprints, soot plume above the lamp, hand grease round the switch,
  chair-back dents on the N dado rail"""
import bpy, bmesh, math, os, random, sys
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, "details_tex")
B = ROOM = None
_M = {}
OBJS = []


# ----------------------------------------------------------------------------- helpers
def reg(o):
    assert o.name.startswith("Det_"), o.name
    OBJS.append(o)
    return o


def M(name, col, rough=0.5, metal=0.0, img=None, alpha=1.0, coat=0.0, trans=0.0, ior=1.45, patina=None, sheen=0.0, metal_img=None, bump=0.0):
    """Principled material; img = details_tex/<img>.png on UV (its alpha x `alpha` -> coverage); patina = darker colour mixed in by noise."""
    if name in _M:
        return _M[name]
    m = bpy.data.materials.new("Det_" + name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]; L = nt.links.new
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Transmission Weight"].default_value = trans
    b.inputs["IOR"].default_value = ior
    b.inputs["Sheen Weight"].default_value = sheen
    if img:
        p = os.path.join(TEX, img + ".png"); assert os.path.isfile(p), p
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(p, check_existing=True); t.extension = "CLIP"
        L(nt.nodes.new("ShaderNodeUVMap").outputs["UV"], t.inputs["Vector"])
        L(t.outputs["Color"], b.inputs["Base Color"])
        mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = alpha
        L(t.outputs["Alpha"], mu.inputs[0]); L(mu.outputs[0], b.inputs["Alpha"])
        if bump:   # image alpha as depth: dents
            bp = nt.nodes.new("ShaderNodeBump"); bp.invert = True; bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.002
            L(t.outputs["Alpha"], bp.inputs["Height"]); L(bp.outputs["Normal"], b.inputs["Normal"])
    if metal_img:   # gilt: mask image -> Metallic, and lower roughness there
        p = os.path.join(TEX, metal_img + ".png"); assert os.path.isfile(p), p
        g = nt.nodes.new("ShaderNodeTexImage"); g.image = bpy.data.images.load(p, check_existing=True); g.image.colorspace_settings.name = "Non-Color"; g.extension = "CLIP"
        L(nt.nodes.new("ShaderNodeUVMap").outputs["UV"], g.inputs["Vector"]); L(g.outputs["Color"], b.inputs["Metallic"])
        rr = nt.nodes.new("ShaderNodeMapRange"); rr.inputs[3].default_value = rough; rr.inputs[4].default_value = 0.28
        L(g.outputs["Color"], rr.inputs[0]); L(rr.outputs[0], b.inputs["Roughness"])
    if patina:
        tc = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 180.0; nz.inputs["Detail"].default_value = 6
        L(tc.outputs["Object"], nz.inputs["Vector"])
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
        mx.inputs[6].default_value = (*col, 1); mx.inputs[7].default_value = (*patina, 1)
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs[1].default_value = 0.42; mr.inputs[2].default_value = 0.62
        L(nz.outputs["Fac"], mr.inputs[0]); L(mr.outputs[0], mx.inputs[0]); L(mx.outputs[2], b.inputs["Base Color"])
        rr = nt.nodes.new("ShaderNodeMapRange"); rr.inputs[3].default_value = rough; rr.inputs[4].default_value = min(1.0, rough + 0.35)
        L(mr.outputs[0], rr.inputs[0]); L(rr.outputs[0], b.inputs["Roughness"])
    m.diffuse_color = (*col, 1)
    _M[name] = m
    return m


def mesh(name, verts, faces, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), uvs=None, smooth=False):
    me = B.mesh_from(name, verts, faces, smooth)
    if uvs:
        ul = me.uv_layers.new()
        for li, lp in enumerate(me.loops):
            ul.data[li].uv = uvs[lp.vertex_index]
    o = reg(B.new_obj(name, me, parent or ROOM, loc, rot))
    o.data.materials.append(mat)
    return o


def quad(name, c, u, v, mat, parent=None, flip=False):
    """Decal/sheet: centre c, full-size edge vectors u (image x) and v (image y), UV 0..1 (flip mirrors x)."""
    c, u, v = Vector(c), Vector(u) / 2, Vector(v) / 2
    vs = [c - u - v, c + u - v, c + u + v, c - u + v]
    uv = [(1, 0), (0, 0), (0, 1), (1, 1)] if flip else [(0, 0), (1, 0), (1, 1), (0, 1)]
    return mesh(name, [tuple(p) for p in vs], [(0, 1, 2, 3)], mat, parent, uvs=uv)


def grid(name, w, h, nx, ny, disp, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Sheet in local XZ (x right, z up, normal -Y): disp(s, t) -> offset along -Y; s, t in 0..1 from bottom-left."""
    vs, uvs, fs = [], [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            s, t = i / nx, j / ny
            vs.append(((s - 0.5) * w, -disp(s, t), (t - 1) * h)); uvs.append((s, t))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i; fs.append((a, a + 1, a + nx + 2, a + nx + 1))
    return mesh(name, vs, fs, mat, parent, loc, rot, uvs, smooth=True)


def lathe(name, prof, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), seg=20, sy=1.0):
    """Revolve [(r, z), ...] about local Z (sy squashes the y axis). Every turned part is 0.3-1 % out of round (seeded by its name)."""
    e = random.Random(name).uniform(0.003, 0.01) * random.Random(name + "s").choice((-1, 1))
    sx, sy = 1 + e, sy * (1 - e)
    vs, fs = [], []
    for r, z in prof:
        vs += [(sx * r * math.cos(2 * math.pi * k / seg), sy * r * math.sin(2 * math.pi * k / seg), z) for k in range(seg)]
    for i in range(len(prof) - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            fs.append((a, b, b + seg, a + seg))
    vs += [(0, 0, prof[0][1]), (0, 0, prof[-1][1])]
    n = len(prof) * seg
    fs += [(n, (k + 1) % seg, k) for k in range(seg)] + [(n + 1, (len(prof) - 1) * seg + k, (len(prof) - 1) * seg + (k + 1) % seg) for k in range(seg)]
    return mesh(name, vs, fs, mat, parent, loc, rot, smooth=True)


def tube(name, pts, r, mat, parent=None, res=2):
    """Thin round strand along a polyline (curve object with bevel); pts parent-local. r may be a list per point (radius scale)."""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = res; cu.use_fill_caps = True
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (*q[:3], 1.0); p.radius = q[3] if len(q) > 3 else 1.0
    o = reg(B.new_obj(name, cu, parent or ROOM))
    cu.materials.append(mat)
    return o


def ball(name, c, r, mat, parent=None, sub=2, sz=1.0):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    for v in bm.verts: v.co.z *= sz
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = reg(B.new_obj(name, me, parent or ROOM, c)); o.data.materials.append(mat)
    return o


def group(name, loc, rz=0.0):
    return reg(B.new_obj(name, None, ROOM, loc, (0, 0, rz)))


def cast(p, d):
    """Ray cast in room-local coords -> (hit point, object name). Asserts a hit."""
    Mw = ROOM.matrix_world
    dg = bpy.context.evaluated_depsgraph_get()
    ok, loc, nrm, _, ob, _ = bpy.context.scene.ray_cast(dg, Mw @ Vector(p), (Mw.to_3x3() @ Vector(d)).normalized())
    assert ok, f"ray from {p} dir {d} hit nothing"
    return Mw.inverted() @ loc, ob.name


def top(x, y, z0=1.6):
    """Height of the first surface below (x, y)."""
    p, nm = cast((x, y, z0), (0, 0, -1))
    return p.z, nm


# ----------------------------------------------------------------------------- details
def wall_clear(xw, y, z):
    """True if nothing but the window-wall plaster lies within 6 cm in front of the wall at (y, z), with 3 mm to spare."""
    p, _ = cast((xw + 0.06, y, z), (-1, 0, 0))
    return p.x <= xw + 0.003


def wiring(xw, yn):
    """1930s-50s surface wiring: brown twisted cloth flex on glazed porcelain knobs 2 cm off the plaster, high along the window wall
    (above the lintel), through a round porcelain junction box, down the strip between the cork board and the N corner to a rotary
    porcelain switch. The run height is the highest one whose whole footprint (cable, knobs, box, switch + 3 mm) is clear of every
    other object (lintel, beams, board, plant), checked by ray casts; asserted."""
    so, yc, zs = 0.02, yn - 0.075, 1.45
    y0, jy = -1.86, -0.30
    def run_clear(zr):
        h = all(wall_clear(xw, y / 100, zr + dz) for y in range(int(y0 * 100), int(yc * 100) + 1) for dz in (-0.027, -0.012, 0.0, 0.006))
        v = all(wall_clear(xw, yc + dy, z / 100) for z in range(int((zs - 0.07) * 100), int(zr * 100) + 1) for dy in (-0.008, 0.0, 0.008))
        sw = all(wall_clear(xw, yc + dy, zs - 0.032 + dz) for dy in (-0.036, 0.0, 0.036) for dz in (-0.036, 0.0, 0.036))
        jb = all(wall_clear(xw, jy + dy, zr + dz) for dy in (-0.04, 0.0, 0.04) for dz in (-0.04, 0.0, 0.04))
        return h and v and sw and jb
    zr = next((z / 100 for z in range(282, 250, -1) if run_clear(z / 100)), None)
    assert zr is not None, "no clear height for the wiring run between 2.82 and 2.51 m"
    por, cloth, bak = M("Porcelain", (0.86, 0.84, 0.78), 0.12, coat=0.6, patina=(0.86, 0.84, 0.78)), M("ClothFlex", (0.16, 0.10, 0.06), 0.9, sheen=0.4), M("Bakelite", (0.03, 0.018, 0.012), 0.3, coat=0.4, patina=(0.03, 0.018, 0.012))
    screw = M("ScrewSteel", (0.35, 0.33, 0.30), 0.45, 1.0, patina=(0.12, 0.09, 0.07))
    knobs_h = [y0 + 0.06 + 0.31 * k for k in range(14) if y0 + 0.06 + 0.31 * k < yc - 0.08]
    knobs_v = [zr - 0.12 - 0.30 * k for k in range(5) if zr - 0.12 - 0.30 * k > zs + 0.08]
    # centreline: horizontal run with ~2 mm sag between knobs, rounded corner, vertical drop
    cl, R = [], 0.04
    ys = sorted(knobs_h + [y0, yc - R])
    for a, b in zip(ys, ys[1:]):
        for s in [i / 20 for i in range(20)]:
            cl.append(Vector((xw + so, a + (b - a) * s, zr - 0.002 * math.sin(math.pi * s) * (b - a) / 0.31)))
    for k in range(9):
        t = math.pi / 2 * k / 8
        cl.append(Vector((xw + so, yc - R + R * math.sin(t), zr - R + R * math.cos(t))))
    z = zr - R
    while z > zs:
        z -= 0.01; cl.append(Vector((xw + so, yc, z)))
    # resample at 2.5 mm, then two strands twisted around it (pitch 18 mm)
    pts, acc = [cl[0]], 0.0
    for a, b in zip(cl, cl[1:]):
        L = (b - a).length; n = max(1, int(L / 0.0025))
        pts += [a + (b - a) * (i / n) for i in range(1, n + 1)]
    nrm = Vector((1, 0, 0))
    for si in range(2):
        st, s = [], 0.0
        for i, p in enumerate(pts):
            if i: s += (p - pts[i - 1]).length
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized(); bn = t.cross(nrm)
            ph = 2 * math.pi * s / 0.018 + si * math.pi
            st.append(tuple(p + 0.0019 * (math.cos(ph) * nrm + math.sin(ph) * bn)))
        tube(f"Det_Flex{si}", st, 0.0018, cloth, res=1)
    # porcelain knobs: groove at the wire's standoff; knob axis sits beside the wire (wire is tied into the groove)
    prof = [(0.0, 0.0), (0.011, 0.0), (0.011, 0.004), (0.0095, 0.012), (0.0075, 0.016), (0.0075, 0.023), (0.0095, 0.026), (0.0095, 0.032), (0.006, 0.036), (0.0, 0.037)]
    rot = (0, math.pi / 2, 0)
    places = [(y, zr - 0.0115) for y in knobs_h] + [(yc - 0.0115, z) for z in knobs_v]
    for i, (y, z) in enumerate(places):
        lathe(f"Det_Knob{i}", prof, por, loc=(xw, y, z), rot=rot, seg=16)
        lathe(f"Det_KnobScrew{i}", [(0.0, 0.0), (0.0032, 0.0), (0.003, 0.0012), (0.0, 0.0016)], screw, loc=(xw + 0.0368, y, z), rot=rot, seg=10)
    # round junction box (scatola di derivazione) on the run, lid screw; short branch up into the cornice
    lathe("Det_JBox", [(0.0, 0.0), (0.037, 0.0), (0.037, 0.022), (0.034, 0.028), (0.030, 0.031), (0.0, 0.032)], por, loc=(xw, jy, zr), rot=rot, seg=32)
    lathe("Det_JBoxScrew", [(0.0, 0.0), (0.004, 0.0), (0.0037, 0.0014), (0.0, 0.0019)], screw, loc=(xw + 0.0318, jy, zr), rot=rot, seg=12)
    zc = cast((xw + 0.03, jy, 2.6), (0, 0, 1))[0].z
    for si in range(2):
        tube(f"Det_FlexUp{si}", [(xw + so, jy + (si - 0.5) * 0.004, zr + 0.03), (xw + so, jy + (si - 0.5) * 0.004, zc + 0.01)], 0.0018, cloth, res=1)
    # rotary switch: porcelain base with two screw ears, domed cap, bakelite lever knob
    lathe("Det_SwBase", [(0.0, 0.0), (0.032, 0.0), (0.032, 0.008), (0.026, 0.012), (0.0, 0.012)], por, loc=(xw, yc, zs - 0.032), rot=rot, seg=32)
    lathe("Det_SwCap", [(0.0, 0.0), (0.024, 0.0), (0.024, 0.014), (0.019, 0.022), (0.009, 0.026), (0.0, 0.026)], por, loc=(xw + 0.012, yc, zs - 0.032), rot=rot, seg=32)
    for k in (-1, 1):
        lathe(f"Det_SwScrew{k}", [(0.0, 0.0), (0.0032, 0.0), (0.003, 0.0012), (0.0, 0.0016)], screw, loc=(xw + 0.008, yc + k * 0.027, zs - 0.032), rot=rot, seg=10)
    B.box("Det_SwLever", (xw + 0.043, yc, zs - 0.032), (0.012, 0.009, 0.034), bak, ROOM, 0.0).rotation_euler = (math.radians(28), 0, 0)
    reg(bpy.data.objects["Det_SwLever"])


def wall_marks(xw, yn):
    """Ghost of a frame that hung for decades on the N wall (the calendar now hangs on its nail), nail holes, filler patches, cracks."""
    gx, gz = -1.10, 1.80
    quad("Det_Ghost", (gx, yn - 0.0005, gz), (0.46, 0, 0), (0, 0, 0.60), M("Ghost", (1, 1, 1), 0.9, img="ghost"))
    iron = M("NailIron", (0.09, 0.08, 0.07), 0.55, 1.0, patina=(0.18, 0.09, 0.04))
    nz = gz + 0.20
    lathe("Det_Nail", [(0.0, 0.0), (0.0013, 0.0), (0.0013, 0.016), (0.0034, 0.0165), (0.0034, 0.018), (0.0, 0.0185)], iron, loc=(gx, yn + 0.004, nz), rot=(math.radians(90 + 12), 0, 0), seg=10)
    hole, patch = M("Hole", (1, 1, 1), 0.9, img="hole"), M("Patch", (1, 1, 1), 0.85, img="patch")
    for i, (y, z) in enumerate(((-1.63, 2.46), (-1.41, 2.47), (0.22, 2.66), (-0.62, 2.62))):
        quad(f"Det_HoleW{i}", (xw + 0.0005, y, z), (0, 0.012, 0), (0, 0, 0.012), hole)
    for i, (y, z) in enumerate(((-1.52, 2.30), (0.10, 2.58))):
        quad(f"Det_PatchW{i}", (xw + 0.0006, y, z), (0, 0.03, 0), (0, 0, 0.026), patch)
    quad("Det_HoleN0", (-0.78, yn - 0.0005, 1.66), (0.012, 0, 0), (0, 0, 0.012), hole)
    quad("Det_PatchN0", (-0.86, yn - 0.0006, 2.20), (0.03, 0, 0), (0, 0, 0.026), patch)
    # hairline cracks: from both window-head corners (lintel ends) up and out; from the cornice down the W/N corner
    c1, c2 = M("Crack1", (1, 1, 1), 0.9, img="crack1"), M("Crack2", (1, 1, 1), 0.9, img="crack2")
    s = 0.42; zh = B.WIN_TOP + 0.17
    quad("Det_CrackR", (xw + 0.0007, B.WIN_Y1 + 0.18 + s / 2, zh + s / 2), (0, s, 0), (0, 0, s), c1)
    quad("Det_CrackL", (xw + 0.0007, B.WIN_Y0 - 0.20 - s / 2, zh + s / 2), (0, s, 0), (0, 0, s), c2, flip=True)
    zcor = cast((xw + 0.2, yn - 0.2, 2.5), (0, 0, 1))[0].z
    quad("Det_CrackN", (xw + 0.03 + 0.15, yn - 0.0007, zcor - 0.02 - 0.15), (0.30, 0, 0), (0, 0, -0.30), c2)


def cobwebs(xw, yn, ys):
    """Old dusty webs (no spider) in the two upper corners of the window wall, just under the cornice, and one dangling strand with a
    dust clump from a ceiling beam that catches the window light."""
    silk = M("Silk", (0.62, 0.60, 0.56), 0.6, alpha=1.0, sheen=0.6)
    dust = M("WebDust", (0.42, 0.39, 0.35), 0.95)
    rnd = random.Random(13)
    for ci, (yw, sy) in enumerate(((yn, -1), (ys, 1))):
        zc = cast((xw + 0.25, yw + sy * 0.25, 2.4), (0, 0, 1))[0].z - 0.002          # underside of cornice/ceiling near the corner
        dx = cast((xw + 0.3, yw + sy * 0.05, zc - 0.005), (-1, 0, 0))[0].x + 0.002     # cornice/wall face just below it
        dy = cast((xw + 0.05, yw + sy * 0.3, zc - 0.005), (0, -sy, 0))[0].y - sy * 0.002
        apex = Vector((dx, dy, zc))
        anchors = [Vector((dx + 0.04 + 0.05 * k, dy, zc)) for k in range(4)] + [Vector((dx, dy + sy * (0.04 + 0.05 * k), zc)) for k in range(4)] + \
                  [Vector((dx, dy, zc - 0.05 - 0.06 * k)) for k in range(3)]
        anchors = [a + Vector((rnd.uniform(-0.01, 0.01), 0, 0)) for a in anchors]
        # sheet: the apex is not the attachment; the web hangs between a ring of anchors on the three faces
        hub = apex + Vector((0.06, sy * 0.06, -0.06))
        for k, a in enumerate(anchors):
            tube(f"Det_Web{ci}_r{k}", [tuple(a), tuple((a + hub) / 2 + Vector((0, 0, -0.004))), tuple(hub)], 0.00022, silk, res=0)
        order = anchors[:4][::-1] + anchors[8:][::-1][::-1] + anchors[4:8]
        for f in (0.25, 0.45, 0.65, 0.85):
            for k, (a, b) in enumerate(zip(order, order[1:])):
                p, q = hub + (a - hub) * f, hub + (b - hub) * f
                m = (p + q) / 2 + Vector((0, 0, -0.006 * f))
                tube(f"Det_Web{ci}_c{int(f * 100)}_{k}", [tuple(p), tuple(m), tuple(q)], 0.00016, silk, res=0)
        for k in range(2):   # long drooping threads, broken
            a = anchors[rnd.randrange(len(anchors))]; L = rnd.uniform(0.12, 0.25)
            tube(f"Det_Web{ci}_d{k}", [tuple(a), tuple(a + Vector((0.03, sy * 0.03, -L * 0.6))), tuple(a + Vector((0.05, sy * 0.02, -L)))], 0.0002, silk, res=0)
        for k in range(7):
            a = anchors[rnd.randrange(len(anchors))]; f = rnd.uniform(0.3, 0.9)
            ball(f"Det_WebDust{ci}_{k}", tuple(hub + (a - hub) * f), rnd.uniform(0.0008, 0.0016), dust, sub=1)
    bx, by = -B.RX / 3, 0.2
    zb = cast((bx, by, 2.4), (0, 0, 1))[0].z
    pts = [(bx + 0.004 * math.sin(t * 3), by + 0.006 * t, zb - 0.32 * t) for t in [i / 12 for i in range(13)]]
    tube("Det_BeamStrand", pts, 0.00025, silk, res=0)
    ball("Det_BeamStrandDust", pts[-1], 0.0025, dust, sub=2, sz=0.7)


def window_strand(xw):
    """Two silk threads across the top-left corner of the window opening, just inside the room face: seen against the bright sky and
    lit from behind by the low sun, they are the one place a web should read at 2880. Sheen + some transmission so they glow when backlit."""
    lit = M("SilkLit", (0.85, 0.83, 0.78), 0.35, trans=0.4, sheen=1.0)
    x = xw - 0.02
    head = cast((x, B.WIN_Y0 + 0.14, B.SILL + 0.8), (0, 0, 1))[0]
    jamb = cast((x, B.WIN_Y0 + 0.35, B.WIN_TOP - 0.16), (0, -1, 0))[0]
    jamb2 = cast((x, B.WIN_Y0 + 0.35, B.WIN_TOP - 0.34), (0, -1, 0))[0]
    assert abs(head.z - B.WIN_TOP) < 0.2 and abs(jamb.y - B.WIN_Y0) < 0.1, (head, jamb)
    for k, (a, b, sag) in enumerate(((head, jamb, 0.010), (head + Vector((0, 0.07, 0)), jamb2, 0.018))):
        a, b = a - Vector((0, 0, 0.001)), b + Vector((0, 0.001, 0))
        pts = [tuple(a + (b - a) * t - Vector((0, 0, sag * 4 * t * (1 - t)))) for t in [i / 16 for i in range(17)]]
        tube(f"Det_WinStrand{k}", pts, 0.0003, lit, res=1)


def calendar(yn):
    """Stationer's calendar, July 1974, hung by its tin strip on the old picture nail; torn stubs of Jan-June under the strip,
    sheet bowed off the wall with curled lower corners."""
    gx, ztop = -1.10, 2.0 - 0.012
    w, h = 0.30, 0.46
    g = group("Det_Calendar", (gx, yn, ztop))
    disp = lambda s, t: 0.0025 + 0.014 * (1 - t) ** 2.2 * (0.6 + 0.4 * abs(s - 0.5) * 2) + 0.008 * max(0.0, 1 - t * 6) * (abs(s - 0.5) * 2) ** 3
    grid("Det_CalSheet", w, h, 12, 18, disp, M("CalPaper", (1, 1, 1), 0.85, img="calendar", sheen=0.2), g)
    quad("Det_CalStubs", (0, -0.0042, -0.010), (w, 0, 0), (0, 0, -0.015), M("CalStub", (1, 1, 1), 0.85, img="calstub"), g)
    B.box("Det_CalStrip", (0, -0.0045, 0.002), (w + 0.008, 0.0012, 0.016), M("TinRed", (0.32, 0.05, 0.04), 0.4, 0.6, patina=(0.15, 0.10, 0.07)), g)
    reg(bpy.data.objects["Det_CalStrip"])


def board_extras(xc):
    """Santino tucked behind the top-right of the cork-board frame (top hidden by the rail) and a sepia postcard on a pin."""
    # card curled away from the cork (lower corners lift ~4 mm, the rubbed corner most); top 2 cm hidden behind the frame rail
    curl = lambda s, t: 0.0008 + 0.004 * (1 - t) ** 2 * (0.4 + 0.6 * s) + 0.0015 * (abs(s - 0.5) * 2) ** 2
    grid("Det_Santino", 0.065, 0.11, 8, 12, curl, M("Santino", (1, 1, 1), 0.45, img="santino", coat=0.25, metal_img="santino_gilt"),
         loc=(xc + 0.0008, 1.635, 2.04), rot=(0, math.radians(-7), math.pi / 2))
    ang = math.radians(-4)
    c = Vector((xc + 0.0012, 1.50, 1.30))
    u, v = Vector((0, math.cos(ang), math.sin(ang))) * 0.14, Vector((0, -math.sin(ang), math.cos(ang))) * 0.09
    quad("Det_Postcard", c, u, v, M("Postcard", (1, 1, 1), 0.55, img="postcard"))
    p = c + v * 0.42
    ball("Det_PostPin", (p.x + 0.0045, p.y, p.z), 0.0042, M("PinGreen", (0.05, 0.25, 0.10), 0.25, coat=0.5, patina=(0.05, 0.25, 0.10)), sub=2)


def espagnolette():
    """Cremonese on the opening leaf's meeting stile: painted 7 mm rod over the stile with guide keepers, aged brass rosette + lever."""
    ms = [o for o in bpy.data.objects if o.name.startswith("Win_MullV") and o.type == "MESH"]
    if not ms:   # walls2 casement (lookdev/farm.py sash) brings its own forged lever handle
        assert any(o.name.startswith("HW_") and o.name.endswith("_Lever") for o in bpy.data.objects), "neither Win_MullV* nor a walls2 HW_*_Lever"
        return
    Mi = ROOM.matrix_world.inverted()
    bbs = []
    for o in ms:
        pts = [Mi @ (o.matrix_world @ Vector(c)) for c in o.bound_box]
        bbs.append((max(p.y for p in pts), [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]))
    _, lo, hi = max(bbs, key=lambda b: b[0])
    xf, yc = hi[0], (lo[1] + hi[1]) / 2
    paint, brass = M("RodPaint", (0.80, 0.78, 0.72), 0.45, patina=(0.68, 0.64, 0.56)), M("OldBrass", (0.62, 0.45, 0.20), 0.3, 1.0, patina=(0.20, 0.15, 0.07))
    z0, z1, zh = lo[2] + 0.06, hi[2] - 0.06, (lo[2] + hi[2]) / 2 - 0.05
    tube("Det_CremRod", [(xf + 0.006, yc, z0), (xf + 0.006, yc, z1)], 0.0035, paint, res=2)
    for i, z in enumerate((z0 + 0.06, zh - 0.12, zh + 0.12, z1 - 0.06)):
        B.box(f"Det_CremGuide{i}", (xf + 0.004, yc, z), (0.008, 0.016, 0.012), paint, ROOM, 0.0); reg(bpy.data.objects[f"Det_CremGuide{i}"])
    lathe("Det_CremRosette", [(0.0, 0.0), (0.016, 0.0), (0.016, 0.003), (0.012, 0.006), (0.0, 0.007)], brass, loc=(xf, yc, zh), rot=(0, math.pi / 2, 0), seg=24, sy=2.4)
    tube("Det_CremLever", [(xf + 0.006, yc, zh), (xf + 0.022, yc, zh - 0.004), (xf + 0.028, yc + 0.003, zh - 0.03), (xf + 0.03, yc + 0.006, zh - 0.085)], 0.0042, brass, res=3)
    ball("Det_CremKnob", (xf + 0.03, yc + 0.006, zh - 0.088), 0.0065, brass, sz=1.3)


def floor_wear(xw):
    """Dulled strip in front of clock + bookcase: kneeling/foot traffic, scratches, grit along the skirting, two black scuffs."""
    z = top(xw + 0.05, -1.13, 0.3)[0] + 0.0008
    quad("Det_FloorWear", (xw + 0.14, -0.75, z), (0.28, 0, 0), (0, 2.3, 0), M("FloorWear", (1, 1, 1), 0.7, img="floorwear", alpha=1.6))


def desk_props(el):
    """Dip pen + ink blot on the papers, matchbox with 2 spent matches, reading glasses on the notebook, a wine-glass ring."""
    rnd = random.Random(21)
    zp, nm = top(-1.22, 1.00)
    assert nm.startswith("Paper"), f"expected the papers under the pen, hit {nm}"
    lac, cork_, steel = M("PenLacquer", (0.02, 0.015, 0.012), 0.25, coat=0.6, patina=(0.02, 0.015, 0.012)), M("PenCork", (0.45, 0.33, 0.22), 0.85), M("NibSteel", (0.55, 0.55, 0.56), 0.2, 1.0, patina=(0.05, 0.05, 0.08))
    ang = math.radians(118)
    g = group("Det_DipPen", (-1.22, 1.00, zp + 0.0048), ang)
    rot = (0, math.pi / 2, 0)
    lathe("Det_PenHolder", [(0.0, -0.085), (0.003, -0.085), (0.0042, 0.02), (0.0042, 0.04)], lac, g, rot=rot, seg=14)
    lathe("Det_PenGrip", [(0.0, 0.04), (0.0048, 0.04), (0.0048, 0.068), (0.0, 0.068)], cork_, g, rot=rot, seg=14)
    lathe("Det_PenFerrule", [(0.0, 0.068), (0.0043, 0.068), (0.0036, 0.082), (0.0, 0.082)], steel, g, rot=rot, seg=14)
    lathe("Det_PenNib", [(0.0, 0.080), (0.0032, 0.080), (0.0014, 0.098), (0.0, 0.103)], steel, g, rot=rot, seg=10, sy=0.35)
    tip = Vector((math.cos(ang), math.sin(ang), 0)) * 0.105
    quad("Det_InkBlot", (-1.22 + tip.x + 0.012, 1.00 + tip.y - 0.006, zp + 0.0004), (0.014, 0, 0), (0, 0.014, 0), M("Ink", (1, 1, 1), 0.15, img="ink", coat=0.4))
    # matchbox, tray half open, safety matches inside; two spent matches beside
    zd, nm = top(-1.10, 1.74)
    assert nm.startswith("Desk"), f"expected the desk top for the matches, hit {nm}"
    mb = group("Det_Matchbox", (-1.10, 1.74, zd), math.radians(22))
    card, strike, wood, head, char = M("BoxCard", (0.60, 0.50, 0.30), 0.8), M("Striker", (0.18, 0.10, 0.06), 0.95), M("MatchWood", (0.72, 0.60, 0.42), 0.8), M("MatchHead", (0.35, 0.06, 0.04), 0.6), M("Char", (0.02, 0.018, 0.016), 0.9)
    L, W, Hh = 0.053, 0.036, 0.016
    B.box("Det_MbSleeve", (0, 0, Hh / 2), (L, W, Hh), card, mb); reg(bpy.data.objects["Det_MbSleeve"])
    B.box("Det_MbTray", (0.021, 0, Hh / 2 - 0.0008), (L - 0.002, W - 0.002, Hh - 0.0025), card, mb); reg(bpy.data.objects["Det_MbTray"])
    quad("Det_MbLabel", (0, 0, Hh + 0.0003), (L - 0.002, 0, 0), (0, W - 0.002, 0), M("MatchLabel", (1, 1, 1), 0.6, img="matchlabel"), mb)
    for sgn in (-1, 1):
        quad(f"Det_MbStrike{sgn}", (0, sgn * (W / 2 + 0.0003), Hh / 2), (L - 0.004, 0, 0), (0, 0, Hh - 0.005), strike, mb)
    for k in range(9):   # match heads poking out of the open tray top
        y = -W / 2 + 0.004 + k * 0.0035
        B.box(f"Det_Match{k}", (0.026 + rnd.uniform(-0.002, 0.002), y, Hh - 0.0012), (0.044, 0.0022, 0.0022), wood, mb); reg(bpy.data.objects[f"Det_Match{k}"])
        ball(f"Det_MatchHead{k}", (0.026 + 0.022 + rnd.uniform(-0.002, 0.002), y, Hh - 0.0012), 0.0018, head, mb, sub=1, sz=0.85)
    for k, (dx, dy, a) in enumerate(((-0.06, -0.035, 0.6), (-0.075, -0.005, -0.3))):
        sm = group(f"Det_Spent{k}", (-1.10 + dx, 1.74 + dy, zd + 0.0011), a)
        B.box(f"Det_SpentStick{k}", (0.0, 0, 0), (0.044, 0.0022, 0.0022), wood, sm); reg(bpy.data.objects[f"Det_SpentStick{k}"])
        B.box(f"Det_SpentChar{k}", (0.016 + 0.004 * k, 0, 0), (0.012 + 0.01 * k, 0.0023, 0.0023), char, sm); reg(bpy.data.objects[f"Det_SpentChar{k}"])
        ball(f"Det_SpentHead{k}", (0.022 + 0.004 * k + 0.006 * k, 0, 0.0002), 0.0017, char, sm, sub=1, sz=0.8)
    # reading glasses lying lenses-down on the notebook, temples folded across
    zn, nm = top(-1.15, 0.73)
    gl = group("Det_Glasses", (-1.15, 0.73, zn), math.radians(-14))
    wire, glass = M("GlassesWire", (0.62, 0.58, 0.52), 0.28, 1.0, patina=(0.22, 0.17, 0.10)), M("Lens", (1, 1, 1), 0.02, trans=1.0, ior=1.5, patina=(0.97, 0.97, 0.96))
    for sx in (-1, 1):
        cx = sx * 0.025
        tube(f"Det_Rim{sx}", [(cx + 0.021 * math.cos(t), 0.0193 * math.sin(t), 0.0012) for t in [2 * math.pi * i / 40 for i in range(41)]], 0.0007, wire, gl, res=1)
        ln = lathe(f"Det_Lens{sx}", [(0.0, 0.0006), (0.0205, 0.0008), (0.0205, 0.0016), (0.0, 0.0020)], glass, gl, (cx, 0, 0), seg=32, sy=0.94)
        ln.visible_shadow = False   # a clear lens must not shadow the cover under it (no caustics needed to see through it)
        hx = sx * 0.046
        tube(f"Det_Temple{sx}", [(hx, 0.004, 0.0015), (hx - sx * 0.006, 0.010 + 0.004 * sx, 0.004 + 0.0015 * (sx + 1)), (-hx * 0.85, 0.012 + 0.004 * sx, 0.004 + 0.0015 * (sx + 1)),
                                 (-hx * 1.15, 0.006 + 0.004 * sx, 0.003 + 0.0015 * (sx + 1))], 0.0006, wire, gl, res=1)
    tube("Det_Bridge", [(-0.004, 0.006, 0.0013), (0.0, 0.010, 0.0035), (0.004, 0.006, 0.0013)], 0.0010, wire, gl, res=1)
    zr, nm = top(-1.12, 0.53)
    assert nm.startswith("Desk"), f"expected the desk top for the ring, hit {nm}"
    quad("Det_RingDesk", (-1.12, 0.53, zr + 0.0004), (0.09, 0, 0), (0, 0.09, 0), M("Ring", (1, 1, 1), 0.3, img="ring", alpha=0.8))


def clock_key():
    """Brass winding crank left on the bookcase top beside the clock, by a faint ring where a glass stood."""
    x, y = -1.50, -0.88
    z, nm = top(x, y, 1.5)
    assert z > 0.3, f"bookcase top expected under the key, hit {nm} at {z:.3f}"
    brass, wood = M("OldBrass", (0.62, 0.45, 0.20), 0.3, 1.0, patina=(0.20, 0.15, 0.07)), M("KeyWood", (0.10, 0.05, 0.03), 0.4, coat=0.3)
    g = group("Det_CrankKey", (x, y, z), math.radians(-35))
    rot = (0, math.pi / 2, 0)
    lathe("Det_KeyShaft", [(0.0, 0.0), (0.0055, 0.0), (0.0055, 0.045), (0.004, 0.05), (0.0, 0.05)], brass, g, (0, 0, 0.0055), rot, seg=14)
    B.box("Det_KeyArm", (0.051, 0.022, 0.0055), (0.008, 0.06, 0.005), brass, g); reg(bpy.data.objects["Det_KeyArm"])
    lathe("Det_KeyHandle", [(0.0, 0.0), (0.0058, 0.0), (0.0062, 0.012), (0.0055, 0.026), (0.0, 0.027)], wood, g, (0.051, 0.048, 0.008), seg=14)
    quad("Det_RingShelf", (x + 0.02, y + 0.22, z + 0.0004), (0.08, 0, 0), (0, 0.08, 0), M("RingFaint", (1, 1, 1), 0.3, img="ring", alpha=0.45))


def thermometer(xw):
    """Enamel tin thermometer between the clock and the window, 27 C alcohol column, two screws."""
    y, z = -1.13, 1.50
    g = group("Det_Thermo", (xw, y, z))
    B.box("Det_ThermoPlate", (0.0015, 0, 0), (0.003, 0.045, 0.22), M("Enamel", (0.86, 0.85, 0.80), 0.25, coat=0.5, patina=(0.86, 0.85, 0.80)), g); reg(bpy.data.objects["Det_ThermoPlate"])
    quad("Det_ThermoFace", (0.0032, 0, 0), (0, 0.045, 0), (0, 0, 0.22), M("ThermoFace", (1, 1, 1), 0.25, img="thermo", coat=0.6), g)
    zt = lambda T: 0.11 - 0.22 * (930 - 760 * (T + 20) / 70) / 1100
    glass, red = M("TubeGlass", (1, 1, 1), 0.03, trans=1.0, ior=1.5, patina=(1, 1, 1)), M("Alcohol", (0.6, 0.03, 0.02), 0.2)
    tube("Det_ThermoTube", [(0.0062, 0, zt(-24)), (0.0062, 0, zt(53))], 0.0024, glass)
    bpy.data.objects["Det_ThermoTube"].parent = g
    tube("Det_ThermoColumn", [(0.0062, 0, zt(-24)), (0.0062, 0, zt(27))], 0.0009, red, g)
    ball("Det_ThermoBulb", (0.0062, 0, zt(-26)), 0.0042, red, g, sub=2, sz=1.2)
    screw = M("ScrewSteel", (0.35, 0.33, 0.30), 0.45, 1.0, patina=(0.12, 0.09, 0.07))
    for k in (-1, 1):
        ball(f"Det_ThermoScrew{k}", (0.0034, 0, k * 0.102), 0.0028, screw, g, sub=1, sz=0.5)


def apply(B_, room, el=None, az=None):
    global B, ROOM
    B, ROOM = B_, room
    assert B.HEADON2, "details.py is laid out for LAYOUT=headon2"
    assert not any(o.name.startswith("Det_") for o in bpy.data.objects), "details already applied"
    bpy.context.view_layer.update()
    xw = cast((0.0, -0.3, 2.5), (-1, 0, 0))[0].x          # window-wall plaster face (above the dado)
    yn = cast((-1.1, 0.0, 1.8), (0, 1, 0))[0].y           # N wall face at the calendar
    ys = cast((-1.4, 0.0, 2.7), (0, -1, 0))[0].y          # S wall face (upper left corner web)
    xc, nm = cast((0.0, 1.62, 1.95), (-1, 0, 0))          # cork face near the santino
    assert nm.startswith("Cork"), f"expected the cork board, hit {nm}"
    assert -1.75 < xw < -1.6 and 1.8 < yn < 1.95 and -1.95 < ys < -1.8, (xw, yn, ys)
    # all casts first (they must not hit our own objects), then build
    wiring(xw, yn); wall_marks(xw, yn); cobwebs(xw, yn, ys); window_strand(xw); calendar(yn); board_extras(xc.x); espagnolette(); floor_wear(xw)
    desk_props(el); clock_key(); thermometer(xw)
    import fruit; fruit.apply(sys.modules[__name__])
    import grime2; grime2.apply(sys.modules[__name__], ROOM)
    assert len(OBJS) > 100, len(OBJS)
    print(f"details: {len(OBJS)} objects")
