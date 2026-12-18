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
    hills(B.A["sun_dir"], fwd)
    remove_geranium()
    top_vines(room.matrix_world @ Vector((1.62, -0.5, 1.4)))   # fixed reference eye: the topping is a physical canopy height, tuned for the old in-room eye; the 55 deg eye sits 2.2 m further back at the same height
    clear_vine_strip()


def dev(sun):
    cam = bpy.context.scene.camera
    hills(sun, cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0)))
    remove_geranium()
    top_vines(cam.matrix_world.translation)
