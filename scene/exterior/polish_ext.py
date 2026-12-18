"""Exterior polish (`--ext ...,polish_ext,aerial`; after hills, before aerial).

Hills 2-20 km: footprint-LOD land detail in OSL, multiplied into the Hills base colour (the drape keeps the colour, this adds texture).
Pixel footprint fp = sqrt(area(P)); every octave of wavelength L is weighted smoothstep(2 fp, 4 fp, L), so nothing below Nyquist is
ever shaded (no moire, no sparkle) and the detail coarsens with distance the way real land does:
  * canopy space (lateral, up, depth / 7): ground-plane noise foreshortens ~10x at grazing angles and reads as smoke / wood grain;
    standing vegetation is seen side-on, so its lumps keep their size on screen. fp is taken in that space (cross(Dx, Dy));
  * woods (Cover.r): crown / clump / stand billow octaves, embossed toward the sun (lit crown sides, dark gaps);
  * fields + vines (Cover.b / .g): strip parcels on the ground with their own value and hue (band-limited by sqrt(area(P))), mottling;
  * open land: sparse lone trees and hedge clumps.
Fades in 500-1800 m (hills.py's own detail fades out there) and is energy-neutral (mean multiplier 1, asserted on a CPU copy).
"""
import math, os

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "cache", "polish_ext")
NEAR0, NEAR1 = float(os.environ.get("PX_NEAR0", 500.0)), float(os.environ.get("PX_NEAR1", 1800.0))
GAIN = float(os.environ.get("PX_GAIN", 1.6))                  # tuned on the grime-free albedo (merge15): 1.0 barely reads, 2.2 is blotchy
STRETCH = float(os.environ.get("PX_STRETCH", 7.0))            # canopy space: depth compressed by this (typical 1 / sin(grazing angle))

OSL = r"""
float wgt(float L, float fp) { return smoothstep(2.0 * fp, 4.0 * fp, L); }
float oct(point p, float L, float fp) { return wgt(L, fp) * snoise(p / L); }
float billow(point p) { return 2.0 * abs(snoise(p)) - 0.62; }      /* round bright lumps, thin dark gaps; mean ~0 */

shader hills_fp(color Base = 0.2, color Cover = 0, float Dist = 0, vector Sun = vector(1, 0, 0.1), vector Fwd = vector(-1, 0, 0),
                float Near0 = 500, float Near1 = 1800, float Gain = 1, float Stretch = 7,
                output color Out = 0, output float Mul = 1, output float Fp = 0)
{
    /* canopy space: lateral, up, depth / Stretch. Standing vegetation is seen side-on, so its texture must not foreshorten with
       the ground: lumps of L metres stay L metres wide and tall on screen on any slope. */
    vector f2 = normalize(vector(Fwd[0], Fwd[1], 0.0)), r2 = vector(-f2[1], f2[0], 0.0);
    point c = point(dot(vector(P), r2), P[2] * 1.6, dot(vector(P), f2) / Stretch);   /* 1.6: clumps wider than tall */
    float fp = sqrt(length(cross(Dx(c), Dy(c))));                   /* pixel footprint in canopy space */
    float fg = sqrt(area(P));                                       /* pixel footprint on the ground */
    Fp = fp;
    point p = point(P[0], P[1], 0.0);
    vector sn = normalize(Sun);
    vector sc = vector(dot(sn, r2), 0.6, dot(sn, f2) / Stretch);    /* towards the sun (and up) in canopy space */
    float low = clamp(1.0 - sn[2] * 1.6, 0.25, 1.0);
    float lit = clamp(dot(N, sn) * 4.0, 0.0, 1.0);
    float wood = clamp(Cover[0], 0.0, 1.0), vine = clamp(Cover[1], 0.0, 1.0), field = clamp(Cover[2], 0.0, 1.0);

    /* --- woods: crown / clump / stand lumps, embossed toward the sun */
    float h = 0.0, e = 0.0, a = 1.0;
    for (float L = 7.0; L < 260.0; L *= 2.0) {
        float w = wgt(L, fp);
        if (w > 0.0) {
            point o = c / L + vector(3.1, 7.7, 1.3);
            float n0 = billow(o);
            h += a * w * n0;
            e += a * w * (billow(o + sc * 0.22) - n0);
        }
        a *= 0.74;
    }
    float canopy = 1.0 + 0.42 * h + (0.75 * low * mix(0.4, 1.0, lit)) * e;

    /* --- open land: strip parcels on the ground (value + hue), fine mottling in canopy space (grass tufts, scrub, vine rows end-on) */
    point q = p + 28.0 * vector(snoise(p / 520.0), snoise(p / 520.0 + vector(17.0, 5.0, 0.0)), 0.0);
    q = point(0.82 * q[0] + 0.57 * q[1], -0.57 * q[0] + 0.82 * q[1], 0.0);
    float pw = wgt(60.0, fg), pw2 = wgt(20.0, fg);
    point c1 = point(floor(q[0] / 60.0), floor(q[1] / 170.0), 0.0);
    point c2 = point(floor(q[0] / 20.0), floor(q[1] / 170.0), 3.0);
    float v1 = cellnoise(c1) - 0.5, v2 = cellnoise(c2) - 0.5, hue = cellnoise(c1 + vector(0, 0, 9.0)) - 0.5;
    float mott = 0.0; a = 1.0;
    for (float L = 5.0; L < 400.0; L *= 2.3) { mott += a * oct(c + vector(9.0, 0.0, 4.0), L, fp); a *= 0.85; }
    float fieldm = 1.0 + pw * 0.40 * v1 + pw2 * 0.25 * v2 + 0.22 * mott;
    float vinem = 1.0 + pw * 0.25 * v1 + pw2 * 0.14 * v2 + 0.20 * mott;
    color tint = mix(color(1.0), mix(color(1.10, 1.03, 0.80), color(0.90, 1.0, 1.06), hue + 0.5), pw * (0.55 * field + 0.3 * vine));

    /* --- lone trees and hedge clumps on open land: sparse dark upright blobs */
    float tr = 0.0;
    for (float L = 11.0; L < 110.0; L *= 3.0)
        tr = max(tr, wgt(L, fp) * smoothstep(0.40, 0.60, snoise(c / L + vector(41.0, 2.0, 0.0))));
    float open = 1.0 - wood;
    float trees = 1.0 - open * 0.65 * tr;

    float m = mix(1.0, canopy, wood);
    m *= mix(1.0, fieldm, field * open) * mix(1.0, vinem, vine * open) * trees;
    /* --- far field: land-use tone patches (150-900 m, on the ground) and a contrast lift against the haze, from 2.5 km out */
    float far = smoothstep(2500.0, 7000.0, Dist);
    m *= 1.0 + far * 0.16 * (oct(p, 170.0, fg) + oct(p + vector(50.0, 0, 0), 410.0, fg) + oct(p, 900.0, fg));
    m = 1.0 + (m - 1.0) * (1.0 + 0.8 * far);
    float fade = smoothstep(Near0, Near1, Dist) * Gain;
    Mul = mix(1.0, max(m, 0.15), fade);
    Out = Base * Mul * mix(color(1.0), tint, min(fade, 1.0));
}
"""


def _compile(name, src):
    os.makedirs(CACHE, exist_ok=True)
    import _cycles
    f_src, f_oso = os.path.join(CACHE, name + ".osl"), os.path.join(CACHE, name + ".oso")
    open(f_src, "w").write(src)
    assert _cycles.osl_compile(f_src, f_oso), "OSL compile failed: " + name
    assert os.path.getsize(f_oso) > 0
    return f_src


def _script(nt, name, src, ins, outs):
    n = nt.nodes.new("ShaderNodeScript")
    n.mode, n.filepath, n.name = "EXTERNAL", _compile(name, src), name
    for typ, nm, val in ins:
        s = n.inputs.new(typ, nm, identifier=nm)
        if val is not None:
            s.default_value = val
    for typ, nm in outs:
        n.outputs.new(typ, nm, identifier=nm)
    return n


def hills(sun, fwd):
    """sun: unit vector towards the sun; fwd: camera forward (both world)."""
    m = bpy.data.materials["Hills"]
    nt = m.node_tree
    assert "hills_fp" not in nt.nodes, "polish_ext.hills ran twice"
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    lk = bs.inputs["Base Color"].links[0]
    base = lk.from_socket
    cov = next(n for n in nt.nodes if n.type == "SEPARATE_COLOR" and n.inputs["Color"].links and n.inputs["Color"].links[0].from_node.type == "MIX").inputs["Color"].links[0].from_socket
    cam = next(n for n in nt.nodes if n.type == "CAMERA")
    sun = np.asarray(sun, float); sun = sun / np.linalg.norm(sun)
    assert sun[2] > -0.1, sun
    n = _script(nt, "hills_fp", OSL,
                (("NodeSocketColor", "Base", None), ("NodeSocketColor", "Cover", None), ("NodeSocketFloat", "Dist", None),
                 ("NodeSocketVector", "Sun", tuple(sun)), ("NodeSocketVector", "Fwd", tuple(fwd)), ("NodeSocketFloat", "Near0", NEAR0), ("NodeSocketFloat", "Near1", NEAR1), ("NodeSocketFloat", "Gain", GAIN), ("NodeSocketFloat", "Stretch", STRETCH)),
                (("NodeSocketColor", "Out"), ("NodeSocketFloat", "Mul"), ("NodeSocketFloat", "Fp")))
    nt.links.new(base, n.inputs["Base"]); nt.links.new(cov, n.inputs["Cover"]); nt.links.new(cam.outputs["View Distance"], n.inputs["Dist"])
    nt.links.new(n.outputs["Out"], bs.inputs["Base Color"])
    assert bs.inputs["Base Color"].links[0].from_node == n
    bpy.context.scene.cycles.shading_system = True
    return n


def hills_nodes(sun, fwd, pix_angle):
    """POLISH_OSL=0: hills_fp rebuilt from shader nodes (no OSL, so CUDA works too). Nodes have no Dx / area(P): the pixel footprint is
    1.4 x View Distance x pix_angle in canopy space and x sqrt(Stretch) on the ground (grazing view): pix_angle must be the plate's
    (hfov / (W * SS)), as OSL's ray differentials are. Blender's Noise Texture has OSL snoise's statistics (measured: std 0.276, E|n| 0.226)."""
    m_ = bpy.data.materials["Hills"]; nt = m_.node_tree
    assert "hills_fp" not in nt.nodes, "polish_ext.hills ran twice"
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); base = bs.inputs["Base Color"].links[0].from_socket
    cov = next(n for n in nt.nodes if n.type == "SEPARATE_COLOR" and n.inputs["Color"].links and n.inputs["Color"].links[0].from_node.type == "MIX").inputs["Color"].links[0].from_socket
    dist = next(n for n in nt.nodes if n.type == "CAMERA").outputs["View Distance"]
    N_ = nt.nodes.new
    def lnk(sock, v):
        nt.links.new(v, sock) if hasattr(v, "node") else setattr(sock, "default_value", v)
    def m(op, a, b=0.0, clamp=False):
        n = N_("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp; lnk(n.inputs[0], a); lnk(n.inputs[1], b); return n.outputs[0]
    def vec(x, y, z):
        n = N_("ShaderNodeCombineXYZ"); [lnk(n.inputs[i], v) for i, v in enumerate((x, y, z))]; return n.outputs[0]
    def vm(op, a, b):
        n = N_("ShaderNodeVectorMath"); n.operation = op; lnk(n.inputs[0], a); lnk(n.inputs[1], b); return n.outputs[0]
    def sn(v):            # OSL snoise ~ 2 * Perlin - 1
        n = N_("ShaderNodeTexNoise"); n.noise_dimensions = "3D"; n.inputs["Scale"].default_value = 1.0; n.inputs["Detail"].default_value = 0.0
        nt.links.new(v, n.inputs["Vector"]); return m("SUBTRACT", m("MULTIPLY", n.outputs["Fac"], 2.0), 1.0)
    def cell(v):
        fl = N_("ShaderNodeVectorMath"); fl.operation = "FLOOR"; nt.links.new(v, fl.inputs[0])
        n = N_("ShaderNodeTexWhiteNoise"); n.noise_dimensions = "3D"; nt.links.new(fl.outputs[0], n.inputs["Vector"]); return n.outputs["Value"]
    def ss(e0, e1, x):
        n = N_("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"; lnk(n.inputs["Value"], x)
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = e0, e1; return n.outputs["Result"]
    def wgt(L, fpx): return ss(0.0, 1.0, m("SUBTRACT", m("DIVIDE", L / 2.0, fpx), 1.0))   # smoothstep(2 fp, 4 fp, L)
    def mix(a, b, t): return m("ADD", a, m("MULTIPLY", m("SUBTRACT", b, a), t))
    geo = N_("ShaderNodeNewGeometry"); P = geo.outputs["Position"]; xyz = N_("ShaderNodeSeparateXYZ"); nt.links.new(P, xyz.inputs[0])
    Px, Py, Pz = xyz.outputs[0], xyz.outputs[1], xyz.outputs[2]
    f2 = np.array([fwd[0], fwd[1]]); f2 = f2 / np.linalg.norm(f2); r2 = np.array([-f2[1], f2[0]])
    sun = np.asarray(sun, float); sun = sun / np.linalg.norm(sun); assert sun[2] > -0.1, sun
    c = vec(m("ADD", m("MULTIPLY", Px, r2[0]), m("MULTIPLY", Py, r2[1])), m("MULTIPLY", Pz, 1.6),
            m("DIVIDE", m("ADD", m("MULTIPLY", Px, f2[0]), m("MULTIPLY", Py, f2[1])), STRETCH))
    fp = m("MULTIPLY", dist, 1.4 * pix_angle); fg = m("MULTIPLY", fp, math.sqrt(STRETCH))   # 1.4: OSL's canopy-space |Dx x Dy| on the 2-20 km slopes
    p = vec(Px, Py, 0.0)
    sc = (sun[0] * r2[0] + sun[1] * r2[1], 0.6, (sun[0] * f2[0] + sun[1] * f2[1]) / STRETCH)
    low = min(max(1.0 - sun[2] * 1.6, 0.25), 1.0)
    lit = m("MULTIPLY", vm("DOT_PRODUCT", geo.outputs["Normal"], tuple(sun)).node.outputs["Value"], 4.0, clamp=True)
    sep = N_("ShaderNodeSeparateColor"); nt.links.new(cov, sep.inputs[0])
    wood, vine, field = (m("MINIMUM", m("MAXIMUM", sep.outputs[i], 0.0), 1.0) for i in range(3))
    billow = lambda v: m("SUBTRACT", m("MULTIPLY", m("ABSOLUTE", sn(v)), 2.0), 0.62)
    h, e, a, L = 0.0, 0.0, 1.0, 7.0
    while L < 260.0:                                   # woods: crown / clump / stand lumps, embossed toward the sun
        w = wgt(L, fp); o = vm("ADD", vm("MULTIPLY", c, (1.0 / L,) * 3), (3.1, 7.7, 1.3))
        n0 = billow(o)
        h = m("ADD", h, m("MULTIPLY", n0, m("MULTIPLY", w, a)))
        e = m("ADD", e, m("MULTIPLY", m("SUBTRACT", billow(vm("ADD", o, tuple(x * 0.22 for x in sc))), n0), m("MULTIPLY", w, a)))
        a *= 0.74; L *= 2.0
    canopy = m("ADD", m("ADD", 1.0, m("MULTIPLY", h, 0.42)), m("MULTIPLY", e, m("MULTIPLY", mix(0.4, 1.0, lit), 0.75 * low)))
    p520 = vm("MULTIPLY", p, (1 / 520.0,) * 3)
    q = vm("ADD", p, vm("MULTIPLY", vec(sn(p520), sn(vm("ADD", p520, (17.0, 5.0, 0.0))), 0.0), (28.0,) * 3))
    qx = vm("DOT_PRODUCT", q, (0.82, 0.57, 0.0)).node.outputs["Value"]; qy = vm("DOT_PRODUCT", q, (-0.57, 0.82, 0.0)).node.outputs["Value"]
    pw, pw2 = wgt(60.0, fg), wgt(20.0, fg)
    c1 = vec(m("DIVIDE", qx, 60.0), m("DIVIDE", qy, 170.0), 0.0); c2 = vec(m("DIVIDE", qx, 20.0), m("DIVIDE", qy, 170.0), 3.0)
    v1, v2 = m("SUBTRACT", cell(c1), 0.5), m("SUBTRACT", cell(c2), 0.5)
    hue = m("SUBTRACT", cell(vm("ADD", vm("FLOOR", c1, (0, 0, 0)), (0.0, 0.0, 9.0))), 0.5)   # cellnoise(floor(c1) + (0,0,9))
    mott, a, L = 0.0, 1.0, 5.0
    c9 = vm("ADD", c, (9.0, 0.0, 4.0))
    while L < 400.0:
        mott = m("ADD", mott, m("MULTIPLY", m("MULTIPLY", wgt(L, fp), sn(vm("MULTIPLY", c9, (1.0 / L,) * 3))), a)); a *= 0.85; L *= 2.3
    lin3 = lambda k1, k2, k3: m("ADD", m("ADD", m("ADD", 1.0, m("MULTIPLY", m("MULTIPLY", pw, v1), k1)), m("MULTIPLY", m("MULTIPLY", pw2, v2), k2)), m("MULTIPLY", mott, k3))
    fieldm, vinem = lin3(0.40, 0.25, 0.22), lin3(0.25, 0.14, 0.20)
    tr, L = 0.0, 11.0
    while L < 110.0:
        tr = m("MAXIMUM", tr, m("MULTIPLY", wgt(L, fp), ss(0.40, 0.60, sn(vm("ADD", vm("MULTIPLY", c, (1.0 / L,) * 3), (41.0, 2.0, 0.0)))))); L *= 3.0
    opn = m("SUBTRACT", 1.0, wood)
    trees = m("SUBTRACT", 1.0, m("MULTIPLY", m("MULTIPLY", opn, tr), 0.65))
    mm = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", mix(1.0, canopy, wood), mix(1.0, fieldm, m("MULTIPLY", field, opn))), mix(1.0, vinem, m("MULTIPLY", vine, opn))), trees)
    far = ss(2500.0, 7000.0, dist)
    oc = lambda pv, L: m("MULTIPLY", wgt(L, fg), sn(vm("MULTIPLY", pv, (1.0 / L,) * 3)))
    mm = m("MULTIPLY", mm, m("ADD", 1.0, m("MULTIPLY", m("MULTIPLY", far, 0.16), m("ADD", m("ADD", oc(p, 170.0), oc(vm("ADD", p, (50.0, 0.0, 0.0)), 410.0)), oc(p, 900.0)))))
    mm = m("ADD", 1.0, m("MULTIPLY", m("SUBTRACT", mm, 1.0), m("ADD", 1.0, m("MULTIPLY", far, 0.8))))
    fade = m("MULTIPLY", ss(NEAR0, NEAR1, dist), GAIN)
    mul = mix(1.0, m("MAXIMUM", mm, 0.15), fade)
    def cmix(t, a_, b_):   # colour mix; a_, b_: RGB tuples or sockets
        n = N_("ShaderNodeMix"); n.data_type = "RGBA"; lnk(n.inputs[0], t)
        for i, v in ((6, a_), (7, b_)): lnk(n.inputs[i], (*v, 1.0) if isinstance(v, tuple) else v)
        return n.outputs[2]
    tint = cmix(m("MULTIPLY", pw, m("ADD", m("MULTIPLY", field, 0.55), m("MULTIPLY", vine, 0.3))), (1.0, 1.0, 1.0), cmix(m("ADD", hue, 0.5), (1.10, 1.03, 0.80), (0.90, 1.0, 1.06)))
    tint = cmix(m("MINIMUM", fade, 1.0), (1.0, 1.0, 1.0), tint)
    out = N_("ShaderNodeMix"); out.data_type = "RGBA"; out.blend_type = "MULTIPLY"; out.inputs[0].default_value = 1.0
    nt.links.new(base, out.inputs[6]); nt.links.new(tint, out.inputs[7])
    sc_ = N_("ShaderNodeVectorMath"); sc_.operation = "SCALE"; nt.links.new(out.outputs[2], sc_.inputs[0]); nt.links.new(mul, sc_.inputs["Scale"])
    nt.links.new(sc_.outputs[0], bs.inputs["Base Color"]); sc_.name = "hills_fp"
    print(f"polish_ext: hill detail as nodes (POLISH_OSL=0), {len(nt.nodes)} nodes in Hills", flush=True)
    return sc_.outputs[0]


def remove_geranium():
    """The sill pot hid the village and castle (the most readable things outside). Removes the pot and everything standing in it."""
    pot = bpy.data.objects["MeadowPot"]
    at = pot.location.copy()
    gone = [o for o in bpy.data.objects if o.name.startswith("Meadow") and (o.location - at).length < 0.3 and max(o.dimensions) < 1.0]
    names = sorted(o.name for o in gone)
    assert {"MeadowPot", "MeadowGeraniumLeaves", "MeadowGeraniumFlowers"} <= set(names) and len(names) <= 8, names
    for o in gone:
        bpy.data.objects.remove(o)
    print("polish_ext: geranium removed", names)


TOP_DEG = float(os.environ.get("PX_VINE_TOP", 0.0))       # was -5.6: with the lifted near ground (hills NEAR_SLOPE 0.04) every near face is above -5.6 deg (95 % removed); vineyard.py now tops the canopy at 1.68 m itself
THIN = float(os.environ.get("PX_VINE_THIN", 0.2))         # fraction of the remaining near leaf faces removed


def top_vines(eye):
    """Cimatura: the near rows (25-60 m) are topped flat and thinned, so they stop walling off the lower panes and the posts, wires and
    shoots read. Faces whose centre rises above TOP_DEG from the eye (world position) are cut; THIN of the rest go at random."""
    import bmesh
    rng = np.random.default_rng(11)
    eye = np.asarray(eye, float)
    for name, thin in (("VineRows_Leaves", THIN), ("VineRows_LeavesYellow", THIN), ("VineRows_Shoots", 0.0)):
        o = bpy.data.objects[name]; me = o.data
        c = np.empty(len(me.polygons) * 3, np.float32); me.polygons.foreach_get("center", c)
        w = c.reshape(-1, 3) @ np.array(o.matrix_world.to_3x3()).T + np.array(o.matrix_world.translation)
        d = w - eye
        el = np.degrees(np.arctan2(d[:, 2], np.hypot(d[:, 0], d[:, 1])))
        kill = (el > TOP_DEG) | (rng.random(len(el)) < thin)
        assert (kill.any() or thin == 0.0) and kill.mean() < 0.9, (name, kill.mean())
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.nonzero(kill)[0]], context="FACES")
        bm.to_mesh(me); bm.free()
        print(f"polish_ext: {name} topped at {TOP_DEG} deg, {kill.mean():.0%} of faces removed")


def clear_vine_strip():
    """Meadow grass / seed-head instance points that stand inside the near vine block (they showed as orange straw spikes in the
    topped rows) are removed: the alleys keep the vineyard module's own grass."""
    import bmesh
    v = bpy.data.objects["VineRows_Leaves"]
    bb = np.array([v.matrix_world @ Vector(c) for c in v.bound_box])
    lo, hi = bb.min(0)[:2] - 0.5, bb.max(0)[:2] + 0.5
    tot = 0
    for o in [o for o in bpy.data.objects if o.name.startswith("Meadow") and not o.name.startswith(("MeadowWall", "MeadowPosts", "MeadowRails")) and o.type == "MESH" and "idx" in o.data.attributes and not o.data.polygons]:   # plants only: the wall and fence stay
        me = o.data
        c = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", c)
        w = c.reshape(-1, 3) @ np.array(o.matrix_world.to_3x3()).T + np.array(o.matrix_world.translation)
        kill = ((w[:, :2] > lo) & (w[:, :2] < hi)).all(1)
        if kill.any():
            bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(kill)[0]], context="VERTS")
            bm.to_mesh(me); bm.free()
            tot += int(kill.sum())
            print(f"polish_ext: {o.name}: {int(kill.sum())} of {len(kill)} meadow points inside the vine block removed")
    assert tot > 0, "no meadow points inside the vine block (meadow or vineyard layout changed)"


def apply(B, room, el, az):
    ext = B.A["ext"].split(",")
    assert "hills" in ext and ext.index("hills") < ext.index("polish_ext") < ext.index("aerial"), ext
    cp = [float(t) for t in os.environ["CAM_POSE"].split(",")] if os.environ.get("CAM_POSE") else list(B.CAM_POSE_DEFAULT)
    yw = math.radians(cp[3])
    fwd = room.matrix_world.to_3x3() @ Vector((-math.cos(yw), math.sin(yw), 0.0))      # same convention as view.py
    if os.environ.get("POLISH_OSL", "1") == "0":   # no OSL: hill detail as shader nodes (CUDA-safe fallback if osl_parity fails on OptiX)
        hills_nodes(B.A["sun_dir"], fwd, math.radians(cp[5]) / (int(os.environ.get("W", 2880)) * int(os.environ.get("SS", 2))))   # pixel angle of the plate render
    else:
        hills(B.A["sun_dir"], fwd)
    remove_geranium()
    top_vines(room.matrix_world @ Vector((1.62, -0.5, 1.4)))   # fixed reference eye: the topping is a physical canopy height, tuned for the old in-room eye; the 55 deg eye sits 2.2 m further back at the same height
    clear_vine_strip()


def dev(sun):
    cam = bpy.context.scene.camera
    hills(sun, cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0)))
    remove_geranium()
    top_vines(cam.matrix_world.translation)
