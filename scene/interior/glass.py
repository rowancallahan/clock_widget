"""Hero glassware on the desk: tumbler of water + carafe (real wall thickness, water overlapping the inner wall by 0.3 mm, meniscus, bubbles,
IOR 1.5 / 1.33, fingerprint + dust roughness), glass inkwell with ink + dip pen, faint water ring, wavy seeded old window glass,
Cycles shadow caustics (MNEE: casters = glass + water, receiver = desk top, caustic light = GlassShaft spot).
INT_QUALITY=preview: 16-segment lathes, no bubbles, no caustics (proxy=True). Asserts only.
apply(B, room): B is the build module."""
import math, os, random
import bpy, bmesh, numpy as np
from mathutils import Vector
from scipy.interpolate import PchipInterpolator

FINE = os.environ.get("INT_QUALITY", "preview") == "final"
SEG = 128 if FINE else 16
ZT = 0.75                                       # desk top
GLASS_IOR, WATER_IOR = 1.5, 1.33


def lathe(name, prof, seg=SEG, smooth=True):
    """Revolve a (r, z) polyline about Z into a closed shell (profile is expected to start and end on the axis, or to close on itself)."""
    prof = np.asarray(prof, float); K = len(prof); th = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    bm = bmesh.new(); V = [[bm.verts.new((r * math.cos(t), r * math.sin(t), z)) for r, z in prof] for t in th]
    for i in range(seg):
        for j in range(K - 1):
            a, b, c, d = V[i][j], V[(i + 1) % seg][j], V[(i + 1) % seg][j + 1], V[i][j + 1]
            if abs(prof[j][0]) < 1e-9: bm.faces.new((a, c, d)) if abs(prof[j + 1][0]) > 1e-9 else None
            elif abs(prof[j + 1][0]) < 1e-9: bm.faces.new((a, b, c))
            else: bm.faces.new((a, b, c, d))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces: f.smooth = smooth
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); return me


def wall(outer, t, n=70):
    """Closed glass shell from the outer profile function-points [(r, z)...] bottom-centre -> rim, wall thickness t, thick base; returns (profile, inner r(z) fn)."""
    P = np.array(outer, float); tang = np.gradient(P, axis=0); tang /= np.linalg.norm(tang, axis=1)[:, None]; nrm = np.stack([tang[:, 1], -tang[:, 0]], -1)   # outward for a profile rising on the right
    return P, nrm


def tumbler_profile(h=0.095, rb=0.0285, rt=0.0355, t=0.0028, base=0.0105):
    z = np.linspace(0.0014, h - 0.002, 60); ro = rb + (rt - rb) * (z / h) ** 1.15; ri = ro - t
    outer = [(0.0, 0.0006), (rb * 0.8, 0.0000), (rb, 0.0006), (rb + 0.0010, 0.0016)] + list(zip(ro[1:], z[1:]))
    a = np.linspace(0, np.pi, 14)[1:-1]; cx = (rt - t / 2); rim = [(cx + t / 2 * math.cos(p), h - 0.002 + 0.002 * 0 + t / 2 * math.sin(p) * 0.9) for p in a]   # rolled lip
    inner = list(zip(ri[::-1][:-1], z[::-1][:-1])) + [(ri[1] if False else ri[0] - 0.0000, base + 0.0022)]
    fil = [((ri[0] - 0.0026) * math.cos(p) * 1.0 + 0.0, base + 0.0022 - 0.0022 * math.sin(p)) for p in np.linspace(0, np.pi / 2, 8)]
    prof = outer + rim + inner + [(ri[0] - 0.003, base + 0.0004), (0.0, base - 0.0009)]
    return np.array(prof), (lambda zz: rb + (rt - rb) * (zz / h) ** 1.15 - t), base


def carafe_profile(t=0.003):
    cp = np.array([[0.0, 0.0], [0.030, 0.0], [0.040, 0.003], [0.0462, 0.020], [0.0485, 0.050], [0.0452, 0.092], [0.0320, 0.130], [0.0195, 0.158], [0.0168, 0.185], [0.0172, 0.222], [0.0212, 0.246]])
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(cp, axis=0).T))]); f_r, f_z = PchipInterpolator(s, cp[:, 0]), PchipInterpolator(s, cp[:, 1])
    ss = np.linspace(0, s[-1], 110); P = np.stack([f_r(ss), f_z(ss)], -1); tg = np.stack([f_r(ss, 1), f_z(ss, 1)], -1); tg /= np.linalg.norm(tg, axis=1)[:, None]; nr = np.stack([tg[:, 1], -tg[:, 0]], -1)
    I = P - nr * t; I[:, 0] = np.maximum(I[:, 0], 0.0)
    skip = 8                                                      # inner profile starts above the thick base
    I = I[I[:, 1] > 0.007]; I[0, 0] = 0.0
    lip = [(P[-1, 0] - t / 2 + t / 2 * math.cos(p), P[-1, 1] + t / 2 * math.sin(p)) for p in np.linspace(0, np.pi, 10)[1:-1]]
    prof = np.concatenate([P, np.array(lip), I[::-1]]); r_in = PchipInterpolator(I[:, 1], I[:, 0]); return prof, r_in, (I[0, 1], I[-1, 1])


def water_mesh(name, r_in, z0, z1, zw, over=0.0003, men=0.0013, mr=0.0017):
    zs = np.linspace(z0 - 0.0002, zw, 40); side = [(float(r_in(z)) + over, z) for z in zs]; rw = side[-1][0]
    rr = np.linspace(rw, 0.0, 22); top = [(r, zw + men * math.exp(-(rw - r) / mr) - men * 0.0) for r in rr]
    return lathe(name, [(0.0, z0 - 0.0002)] + side + top[1:])


def glass_mat(name, ior, tint=(1, 1, 1), fingers=True, rough0=0.002, seed=0, shadow_tint=None):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*tint, 1); b.inputs["Transmission Weight"].default_value = 1.0; b.inputs["IOR"].default_value = ior; b.inputs["Roughness"].default_value = rough0
    if fingers:                                                    # faint fingerprints (ridge patches) + dust specks in the roughness
        tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (seed * 0.31, seed * 0.17, seed * 0.07); nt.links.new(tc.outputs["Object"], mp.inputs[0])
        def nz(sc, det=3.0):
            n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = sc; n.inputs["Detail"].default_value = det; nt.links.new(mp.outputs[0], n.inputs["Vector"]); return n.outputs["Fac"]
        def M(op, a, bb=None, clamp=False):
            n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
            for i, v in enumerate((a, bb)):
                if v is None: continue
                if isinstance(v, (int, float)): n.inputs[i].default_value = v
                else: nt.links.new(v, n.inputs[i])
            return n.outputs[0]
        def mr(x, a, bb, c, d):
            n = nt.nodes.new("ShaderNodeMapRange"); n.clamp = True
            for i, v in zip((1, 2, 3, 4), (a, bb, c, d)): n.inputs[i].default_value = v
            nt.links.new(x, n.inputs[0]); return n.outputs[0]
        wv = nt.nodes.new("ShaderNodeTexWave"); wv.wave_profile = "SAW"; wv.inputs["Scale"].default_value = 700; wv.inputs["Distortion"].default_value = 5.0; wv.inputs["Detail"].default_value = 1.0; nt.links.new(mp.outputs[0], wv.inputs["Vector"])
        patch = mr(nz(55, 2), 0.55, 0.68, 0.0, 1.0); ridges = M("MULTIPLY", wv.outputs["Fac"], patch); dust = mr(nz(2600, 1), 0.72, 0.78, 0.0, 1.0)
        lp = nt.nodes.new("ShaderNodeLightPath")        # fingerprints/dust only for camera rays: MNEE (shadow caustics) needs perfectly smooth specular surfaces
        r = M("ADD", rough0, M("MULTIPLY", M("ADD", M("MULTIPLY", ridges, 0.07), M("MULTIPLY", dust, 0.22)), lp.outputs["Is Camera Ray"]), True); nt.links.new(r, b.inputs["Roughness"])
    if shadow_tint:                                    # shell: shadow rays see a tinted transparent film (coloured shadow); the water body is the MNEE caster (2 interfaces instead of >6)
        out = nt.nodes["Material Output"]; lp2 = nt.nodes.new("ShaderNodeLightPath"); tr = nt.nodes.new("ShaderNodeBsdfTransparent"); tr.inputs["Color"].default_value = (*shadow_tint, 1); mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp2.outputs["Is Shadow Ray"], mx.inputs[0]); nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs["Surface"])
    m.diffuse_color = (0.8, 0.9, 0.9, 1); return m


def obj(name, me, mat, parent, loc, rz=0.0, caster=False, shell=False):
    me.materials.append(mat); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.parent = parent; o.location = loc; o.rotation_euler = (0, 0, rz)
    if caster: o.cycles.is_caustics_caster = True
    if shell: o.visible_shadow = False          # MNEE segments are blocked by any non-caster mesh: the shells around the water are kept out of shadow/MNEE rays (camera still sees them)
    if not FINE: o["proxy"] = True
    return o


def bubbles(name, pts, mat, parent, loc):
    bm = bmesh.new()
    for (x, y, z, r) in pts: bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r, matrix=__import__("mathutils").Matrix.Translation((x, y, z)))
    for f in bm.faces: f.smooth = True
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); return obj(name, me, mat, parent, loc, 0.0, False, True)


def window_glass():
    """Wavy old (cylinder) glass: seeded, horizontally streaked low-frequency normal noise, IOR 1.45 so the view distorts a little; shadow rays pass straight."""
    for nm_, seed in (("Win_Glass", 3), ("Win2_Glass", 8)):
        m = bpy.data.materials.get(nm_)
        if not m: continue
        nt = m.node_tree; gl = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED" and n.inputs["Transmission Weight"].default_value > 0.5); mx = next(n for n in nt.nodes if n.type == "MIX_SHADER")
        tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 5.5); mp.inputs["Location"].default_value = (seed * 1.7, seed * 0.9, seed * 2.3); nt.links.new(tc.outputs["Object"], mp.inputs[0])
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6.0; nz.inputs["Detail"].default_value = 4.0; nz.inputs["Distortion"].default_value = 0.6; nt.links.new(mp.outputs[0], nz.inputs["Vector"])
        bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.004; bp.inputs["Strength"].default_value = 0.8; nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], gl.inputs["Normal"])
        gl.inputs["IOR"].default_value = 1.45
        lp = nt.nodes.new("ShaderNodeLightPath"); tr = nt.nodes.new("ShaderNodeBsdfTransparent"); sw = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Shadow Ray"], sw.inputs[0]); nt.links.new(gl.outputs[0], sw.inputs[1]); nt.links.new(tr.outputs[0], sw.inputs[2]); nt.links.new(sw.outputs[0], mx.inputs[1])


def shaft_params(el_s):
    """Energy factor and colour of the GlassShaft spot for sun elevation el_s (one formula for the build and gpurender/timeofday)."""
    s_en = 6.0 * math.sin(math.radians(el_s)) ** 0.6 if el_s > 0 else 0.0
    k_ = min(1, max(0, el_s / 25.0)); k_ = k_ * k_ * (3 - 2 * k_)
    return s_en, (1.0, 0.55 + 0.42 * k_, 0.30 + 0.58 * k_)


def retime(S, el_s, dist=5.0):
    sp = S.objects["GlassShaft"].data; s_en, col = shaft_params(el_s)
    sp.energy = s_en * 4 * math.pi ** 2 * dist ** 2 * float(os.environ.get("SHAFT", 1.0)); sp.color = col


def apply(B, room, el=None, az=None):
    sc = bpy.context.scene; objs = bpy.data.objects; rnd = random.Random(5)
    global ZT
    from books import desk_state, find_spot, room_bbox
    tops, ZT, dx0, dx1, dy0, dy1, boxes = desk_state(room); dom = (dx0, dx1, dy0, dy1); bpy.context.view_layer.update()
    boxes0 = list(boxes); ik = room_bbox(room, "Inkwell"); boxes.append((ik[0][0] - 0.06, ik[1][0] + 0.30, ik[0][1] - 0.10, ik[1][1] + 0.05))     # the dip pen lies 0.19 m beside the inkwell
    cx_, cy_, _ = find_spot(room, tops, ZT, dom, boxes, 0.052, 0.052, (dx0 + 0.55, dy0 + 0.08), 0.02); boxes.append((cx_ - 0.05, cx_ + 0.05, cy_ - 0.05, cy_ + 0.05))     # window end of the desk, so the shaft reaches it through the opening
    tx_, ty_, _ = find_spot(room, tops, ZT, dom, boxes, 0.04, 0.04, (cx_ - 0.19, cy_), 0.02); boxes.append((tx_ - 0.04, tx_ + 0.04, ty_ - 0.04, ty_ + 0.04))
    rx_, ry_, _ = find_spot(room, tops, ZT, dom, boxes, 0.058, 0.058, (cx_ + 0.15, cy_), 0.005)
    window_glass()
    # ---- tumbler + water
    prof, r_in, base = tumbler_profile(); gm = glass_mat("GlassTumbler", GLASS_IOR, (0.93, 0.98, 0.96), True, 0.0, 1, (0.80, 0.93, 0.88)); wm = glass_mat("Water", WATER_IOR, (0.88, 0.99, 0.95), False, 0.0)
    tp = (tx_, ty_); tum = obj("GlassTumbler", lathe("GlassTumbler", prof), gm, room, (tp[0], tp[1], ZT), 0.0, False, True)
    zw = 0.071; wa = obj("TumblerWater", water_mesh("TumblerWater", r_in, base, 0.09, zw), wm, room, (tp[0], tp[1], ZT), 0.0, False, True)
    def proxy(name, me, loc):
        """MNEE cannot solve the ~6-interface path through water-in-glass. The caster is therefore a solid lens (water body out to the outer glass wall) that is invisible to the camera
        and to indirect rays; the real glass + water meshes are kept out of shadow/MNEE rays, so shadow and caustic come from the lens."""
        o = obj(name, me, pm, room, loc, 0.0, True); o.visible_camera = o.visible_diffuse = o.visible_glossy = o.visible_transmission = False; return o
    pm = glass_mat("CausticLens", WATER_IOR, (0.80, 0.97, 0.90), False, 0.0)
    tcl = proxy("TumblerCaustic", water_mesh("TumblerCaustic", r_in, base, 0.09, zw, 0.0030), (tp[0], tp[1], ZT))
    bm_ = bpy.data.materials.new("Bubble"); bm_.use_nodes = True; bb = bm_.node_tree.nodes["Principled BSDF"]; bb.inputs["Transmission Weight"].default_value = 1.0; bb.inputs["IOR"].default_value = 1.0 / WATER_IOR; bb.inputs["Roughness"].default_value = 0.0
    if FINE:
        pts = []
        for _ in range(16):                                         # bubbles clinging to the inner wall, a few rising
            z = rnd.uniform(base + 0.004, zw - 0.006); a = rnd.uniform(0, 6.283); rb = rnd.choice((0.0002, 0.0003, 0.0004, 0.0006, 0.0008)); rr = float(r_in(z)) + 0.0003 - rb * 0.8; pts.append((rr * math.cos(a), rr * math.sin(a), z, rb))
        for _ in range(7):
            z = rnd.uniform(base + 0.01, zw - 0.01); a = rnd.uniform(0, 6.283); rr = rnd.uniform(0.0, 0.020); pts.append((rr * math.cos(a), rr * math.sin(a), z, rnd.choice((0.0002, 0.0003))))
        bubbles("TumblerBubbles", pts, bm_, room, (tp[0], tp[1], ZT))
    # ---- carafe + water
    cprof, cr_in, (cz0, cz1) = carafe_profile(); cp = (cx_, cy_); car = obj("GlassCarafe", lathe("GlassCarafe", cprof), glass_mat("GlassCarafe", GLASS_IOR, (0.9, 0.97, 0.95), True, 0.0, 2, (0.78, 0.92, 0.86)), room, (cp[0], cp[1], ZT), 0.0, False, True)
    ccl = proxy("CarafeCaustic", water_mesh("CarafeCaustic", cr_in, cz0, cz1, 0.118, 0.0030, 0.0012, 0.0016), (cp[0], cp[1], ZT))
    cw = obj("CarafeWater", water_mesh("CarafeWater", cr_in, cz0, cz1, 0.118, 0.0003, 0.0012, 0.0016), wm, room, (cp[0], cp[1], ZT), 0.0, False, True)
    if FINE: bubbles("CarafeBubbles", [(float(cr_in(z)) * 0.93 * math.cos(a), float(cr_in(z)) * 0.93 * math.sin(a), z, rb) for z, a, rb in ((0.03, 1.0, 0.0004), (0.05, 2.5, 0.0003), (0.07, 4.0, 0.0006), (0.09, 5.2, 0.0003), (0.1, 0.3, 0.0004), (0.08, 3.3, 0.0002))], bm_, room, (cp[0], cp[1], ZT))
    # ---- glass inkwell (replaces the placeholder cylinder, same footprint 0.07 x 0.07 x 0.06) with ink, and a dip pen
    old = objs["Inkwell"]; ix, iy = old.location.x, old.location.y; objs.remove(old, do_unlink=True)
    ro, h, t = 0.035, 0.060, 0.0035; zz = np.linspace(0.004, 0.048, 14); body = [(0.0, 0.0), (ro * 0.8, 0.0), (ro - 0.003, 0.0006), (ro, 0.004)] + [(ro, z) for z in zz] + [(ro - 0.002 * math.sin(p) , 0.048 + 0.008 * (1 - math.cos(p))) for p in np.linspace(0, np.pi / 2, 8)[1:]]
    neck = [(0.0175, 0.056), (0.0175, 0.0585), (0.0195, h - 0.0005), (0.0175 + 0.0, h)]; inner = [(0.0145, h - 0.0004), (0.0145, 0.052), (ro - t - 0.002, 0.045)] + [(ro - t, z) for z in zz[::-1][1:]] + [(ro - t - 0.003, 0.0155), (0.0, 0.0125)]
    iw = obj("Inkwell", lathe("Inkwell", body + neck + inner), glass_mat("GlassInk", GLASS_IOR, (0.9, 0.97, 0.95), True, 0.0, 4, (0.8, 0.93, 0.88)), room, (ix, iy, ZT), 0.0, False)
    inkm = bpy.data.materials.new("InkFluid"); inkm.use_nodes = True; ib = inkm.node_tree.nodes["Principled BSDF"]; ib.inputs["Base Color"].default_value = (0.012, 0.014, 0.045, 1); ib.inputs["Roughness"].default_value = 0.04; ib.inputs["Specular IOR Level"].default_value = 0.8; ib.inputs["IOR"].default_value = 1.34
    ink = obj("InkwellInk", lathe("InkwellInk", [(0.0, 0.0126)] + [(ro - t + 0.0003, z) for z in zz[::-1][:0:-1]] [:0] + [(ro - t + 0.0003 - 0.0005, 0.0165), (ro - t + 0.0003, 0.02)] + [(ro - t + 0.0003, 0.030)] + [(r, 0.030 + 0.0010 * math.exp(-(ro - t + 0.0003 - r) / 0.0015)) for r in np.linspace(ro - t + 0.0003, 0.0, 14)[1:]]), inkm, room, (ix, iy, ZT), 0.0, False)
    # dip pen: turned wooden holder + steel nib, lying on the desk, nib toward the well
    pr = [(0.0, 0.0)] + [(0.0042 - 0.0012 * (1 - math.cos(math.pi * min(s, 1))) / 2 * 0 - 0.0022 * (s > 0.9) * ((s - 0.9) / 0.1), s * 0.150) for s in np.linspace(0.01, 1.0, 40)] + [(0.0, 0.150)]
    wood = bpy.data.materials.new("PenWood"); wood.use_nodes = True; wb = wood.node_tree.nodes["Principled BSDF"]; wb.inputs["Base Color"].default_value = (0.08, 0.035, 0.02, 1); wb.inputs["Roughness"].default_value = 0.25
    steel = bpy.data.materials.new("NibSteel"); steel.use_nodes = True; sb = steel.node_tree.nodes["Principled BSDF"]; sb.inputs["Base Color"].default_value = (0.62, 0.62, 0.64, 1); sb.inputs["Metallic"].default_value = 1.0; sb.inputs["Roughness"].default_value = 0.22
    ang = math.radians(168); R90 = lambda me_, rz_, rx_: None
    holder = obj("DipPen", lathe("DipPen", pr, 24), wood, room, (0, 0, 0)); holder.rotation_euler = (0, math.radians(90), 0); holder["axis"] = "x"
    nib = bpy.data.meshes.new("DipPenNib"); nbm = bmesh.new(); vs = [nbm.verts.new(p) for p in ((0, -0.0028, 0), (0, 0.0028, 0), (0.0012, 0.0016, 0.019), (0.0012, -0.0016, 0.019), (0.0, 0.0, 0.026), (0.0016, -0.0028, 0.0), (0.0016, 0.0028, 0.0))]
    nbm.faces.new((vs[0], vs[1], vs[2], vs[3])); nbm.faces.new((vs[3], vs[2], vs[4])); nbm.faces.new((vs[0], vs[3], vs[4])) if False else None; nbm.to_mesh(nib); nbm.free()
    nb = obj("DipPenNib", nib, steel, room, (0, 0, 0)); nb.parent = holder; nb.location = (0, 0, 0.150); nb.rotation_euler = (0, 0, 0)
    # lay it on the desk: holder axis (local Z -> world), nib end at the inkwell, a few degrees up at the butt
    bpy.context.view_layer.update(); pb = boxes0 + [(tx_ - 0.04, tx_ + 0.04, ty_ - 0.04, ty_ + 0.04), (cx_ - 0.05, cx_ + 0.05, cy_ - 0.05, cy_ + 0.05), (ix - 0.04, ix + 0.04, iy - 0.04, iy + 0.04)]
    px, py, pyaw = find_spot(room, tops, ZT, dom, pb, 0.085, 0.015, (ix + 0.17, iy - 0.05), 0.01, (0.0, math.pi / 2))     # nearest free strip for the 0.15 m pen; nib toward the inkwell
    yaw = math.atan2(-(iy - py), -(ix - px)) + math.radians(rnd.uniform(-10, 10)); holder.rotation_euler = (0, math.radians(-90 - 3), yaw)   # local +Z -> -X rotated by yaw
    holder.location = (px, py, ZT + 0.0045 + 0.0012)
    bpy.context.view_layer.update()
    Ri1 = room.matrix_world.inverted(); lo = min((Ri1 @ (holder.matrix_world @ Vector(c))).z for c in holder.bound_box); holder.location.z += ZT - lo + 0.0002; bpy.context.view_layer.update()
    # ---- faint water ring on the desk (a decal plane 0.2 mm above the desk top)
    rm = bpy.data.materials.new("WaterRing"); rm.use_nodes = True; nt = rm.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL": nt.nodes.remove(n)
    tcn = nt.nodes.new("ShaderNodeTexCoord"); vm = nt.nodes.new("ShaderNodeVectorMath"); vm.operation = "LENGTH"; nt.links.new(tcn.outputs["Object"], vm.inputs[0])
    nzn = nt.nodes.new("ShaderNodeTexNoise"); nzn.inputs["Scale"].default_value = 90; nt.links.new(tcn.outputs["Object"], nzn.inputs["Vector"])
    ring = nt.nodes.new("ShaderNodeMapRange"); ring.inputs[1].default_value = 0.0; ring.inputs[2].default_value = 0.0014; ring.inputs[3].default_value = 1.0; ring.inputs[4].default_value = 0.0
    sub = nt.nodes.new("ShaderNodeMath"); sub.operation = "SUBTRACT"; sub.inputs[1].default_value = 0.0335; nt.links.new(vm.outputs["Value"], sub.inputs[0]); ab = nt.nodes.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; nt.links.new(sub.outputs[0], ab.inputs[0]); nt.links.new(ab.outputs[0], ring.inputs[0])
    brk = nt.nodes.new("ShaderNodeMapRange"); brk.inputs[1].default_value = 0.35; brk.inputs[2].default_value = 0.6; nt.links.new(nzn.outputs["Fac"], brk.inputs[0])
    mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; nt.links.new(ring.outputs[0], mu.inputs[0]); nt.links.new(brk.outputs[0], mu.inputs[1]); mu2 = nt.nodes.new("ShaderNodeMath"); mu2.operation = "MULTIPLY"; mu2.inputs[1].default_value = 0.35; nt.links.new(mu.outputs[0], mu2.inputs[0])
    rb_ = nt.nodes.new("ShaderNodeBsdfPrincipled"); rb_.inputs["Base Color"].default_value = (0.05, 0.025, 0.012, 1); rb_.inputs["Roughness"].default_value = 0.08; rb_.inputs["Specular IOR Level"].default_value = 0.8
    tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mxs = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(mu2.outputs[0], mxs.inputs[0]); nt.links.new(tr.outputs[0], mxs.inputs[1]); nt.links.new(rb_.outputs[0], mxs.inputs[2]); nt.links.new(mxs.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    pl = bpy.data.meshes.new("WaterRing"); pl.from_pydata([(-0.04, -0.04, 0), (0.04, -0.04, 0), (0.04, 0.04, 0), (-0.04, 0.04, 0)], [], [(0, 1, 2, 3)]); wr = obj("WaterRing", pl, rm, room, (rx_, ry_, ZT + 0.0002)); wr.rotation_euler = (0, 0, 0.4)
    # ---- shadow caustics: casters glass + water, receiver desk top, spot as the caustics light; transmission bounces >= 12
    if FINE:
        cy = sc.cycles; cy.caustics_refractive = True; cy.caustics_reflective = False; cy.transmission_bounces = 12; B.A["min_bounces"] = 12; cy.max_bounces = max(cy.max_bounces, 12); cy.glossy_bounces = max(cy.glossy_bounces, 8)
        for d_ in tops: d_.cycles.is_caustics_receiver = True
    el_s, _ = B.sun_at(B.A["time"]); s_en, s_col = shaft_params(el_s)   # below the horizon: no shaft (energy 0), everything else stays
    T = Vector(((tp[0] + cp[0]) / 2 + 0.03, (tp[1] + cp[1]) / 2, ZT + 0.04)); el, beta = math.radians(36), math.radians(38)
    d = Vector((-math.cos(el) * math.cos(beta), -math.cos(el) * math.sin(beta), math.sin(el))); dist = 5.0
    sp = bpy.data.lights.new("GlassShaft", "SPOT"); sp.spot_size = math.radians(5.5); sp.spot_blend = 0.25; sp.shadow_soft_size = dist * math.tan(math.radians(0.265)); sp.color = s_col
    sp.energy = s_en * 4 * math.pi ** 2 * dist ** 2 * float(os.environ.get("SHAFT", 1.0)); sp.use_shadow = True
    if FINE: sp.cycles.is_caustics_light = True
    so = bpy.data.objects.new("GlassShaft", sp); sc.collection.objects.link(so); so.parent = room; so.location = T + d * dist; so.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    col = bpy.data.collections.new("GlassShaftReceivers"); [col.objects.link(o) for o in (*tops, tum, wa, car, cw, iw, ink, wr, tcl, ccl)]
    so.light_linking.receiver_collection = col
    bpy.context.view_layer.update()
    # ---- checks: on the desk, not floating, clear of everything else
    Ri0 = room.matrix_world.inverted()
    deskz = ZT
    for o in (tum, car, iw, holder):
        lo = min((Ri0 @ (o.matrix_world @ Vector(c))).z for c in o.bound_box); assert abs(lo - deskz) < 0.0008, (o.name, lo, deskz)
    Ri = room.matrix_world.inverted()
    def box(o): pts = [Ri @ (o.matrix_world @ Vector(c)) for c in o.bound_box]; return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]
    mine = [tum, car, iw, holder, wr]
    for a in mine:
        for b in objs:
            if b.type != "MESH" or b in mine or b.name.startswith(("Desk_", "Floor", "Ceiling", "Room", "Win", "Wall", "Plaster", "Panel")) or b.name in ("TumblerWater", "CarafeWater", "InkwellInk", "TumblerBubbles", "CarafeBubbles", "DipPenNib", "TumblerCaustic", "CarafeCaustic") or b.parent in (a,): continue
            la, ha = box(a); lb, hb = box(b)
            assert not all(la[i] < hb[i] and lb[i] < ha[i] for i in range(3)), f"{a.name} overlaps {b.name}"
    print("glass: tumbler %.0f verts, carafe %.0f, shaft %.0f W, caustics %s" % (len(tum.data.vertices), len(car.data.vertices), sp.energy, FINE))
