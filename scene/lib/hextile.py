"""Histogram-preserving hex tiling (Mikkelsen 2022, "Practical Real-Time Hex-Tiling", JCGT 11(2)) as Blender shader nodes.

    import sys; sys.path.insert(0, "scene/lib"); import hextile
    col = hextile.sample(nt, image, uv, rot=1.0)              # 2D uv socket -> colour socket (3 jittered, rotated taps on a hex grid)
    col = hextile.triplanar(nt, image, pos, nrm, scale=0.4)   # world/object position + normal -> colour (walls, beams, floors)

Each hex vertex gets a random offset and rotation (White Noise hash of the vertex id), the three taps are weighted by barycentric
weights sharpened with exponent GAMMA, and blended with the variance-preserving operator  mean + sum(w_i (c_i - mean)) / sqrt(sum w_i^2)
so contrast does not wash out where tiles blend. The image mean is measured once from its pixels. No UV seams, no visible period.
"""
import math
import bpy
import numpy as np

GAMMA = 6.0


class _N:
    def __init__(s, nt): s.nt = nt
    def n(s, typ, ins=(), **pr):
        nd = s.nt.nodes.new(typ)
        for k, v in pr.items(): setattr(nd, k, v)
        for k, v in dict(ins).items():
            if hasattr(v, "node"): s.nt.links.new(v, nd.inputs[k])
            else: nd.inputs[k].default_value = v
        return nd
    def m(s, op, a, b=None): return s.n("ShaderNodeMath", {i: v for i, v in enumerate((a, b)) if v is not None}, operation=op).outputs[0]
    def v(s, op, a, b=None, scale=None):
        nd = s.n("ShaderNodeVectorMath", {i: x for i, x in enumerate((a, b)) if x is not None}, operation=op)
        if scale is not None: nd.inputs["Scale"].default_value = scale
        return nd.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else "Vector"]
    def xyz(s, x, y, z=0.0): return s.n("ShaderNodeCombineXYZ", {0: x, 1: y, 2: z}).outputs[0]
    def sep(s, vec): return s.n("ShaderNodeSeparateXYZ", {0: vec}).outputs


def image_mean(img):
    px = np.empty(len(img.pixels), np.float32); img.pixels.foreach_get(px)
    c = px.reshape(-1, img.channels)[:, :3]
    if img.colorspace_settings.name == "sRGB" and not img.is_float:   # 8-bit pixels come back encoded; the texture node outputs linear
        c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    c = c.mean(0)
    assert np.all(np.isfinite(c)), img.name
    return (*map(float, c), 1.0)


def sample(nt, img, uv, rot=1.0, mean=None):
    """uv: 2D coordinates (z ignored) in texture repeats. Returns a colour socket."""
    t = _N(nt); mean = mean or image_mean(img)
    q = t.v("SCALE", uv, scale=2.0 * math.sqrt(3.0))
    x, y = t.sep(q)[0], t.sep(q)[1]
    sk = t.xyz(t.m("SUBTRACT", x, t.m("MULTIPLY", y, 0.57735027)), t.m("MULTIPLY", y, 1.15470054))     # to the skewed triangle grid
    base = t.v("FLOOR", sk); fr = t.v("FRACTION", sk)
    fx, fy = t.sep(fr)[0], t.sep(fr)[1]
    fz = t.m("SUBTRACT", t.m("SUBTRACT", 1.0, fx), fy)
    s = t.m("LESS_THAN", fz, 0.0); s2 = t.m("SUBTRACT", t.m("MULTIPLY", s, 2.0), 1.0)
    w = [t.m("MULTIPLY", t.m("MULTIPLY", fz, s2), -1.0), t.m("SUBTRACT", s, t.m("MULTIPLY", fy, s2)), t.m("SUBTRACT", s, t.m("MULTIPLY", fx, s2))]
    verts = [t.v("ADD", base, t.xyz(s, s)), t.v("ADD", base, t.xyz(s, t.m("SUBTRACT", 1.0, s))), t.v("ADD", base, t.xyz(t.m("SUBTRACT", 1.0, s), s))]
    taps, ws = [], []
    for vtx, wi in zip(verts, w):
        h = t.n("ShaderNodeTexWhiteNoise", {"Vector": vtx}, noise_dimensions="3D").outputs["Color"]        # per-vertex hash
        hx, hy, hz = t.sep(h)
        ang = t.m("MULTIPLY", t.m("SUBTRACT", hz, 0.5), 2.0 * math.pi * rot)
        ruv = t.n("ShaderNodeVectorRotate", {"Vector": uv, "Angle": ang}, rotation_type="Z_AXIS").outputs[0]
        tuv = t.v("ADD", ruv, t.xyz(t.m("MULTIPLY", hx, 7.0), t.m("MULTIPLY", hy, 7.0)))
        tex = t.n("ShaderNodeTexImage", {"Vector": tuv}); tex.image = img; tex.interpolation = "Linear"
        taps.append(tex.outputs["Color"]); ws.append(t.m("POWER", t.m("MAXIMUM", wi, 0.0), GAMMA))
    tot = t.m("ADD", t.m("ADD", ws[0], ws[1]), ws[2])
    ws = [t.m("DIVIDE", wi, tot) for wi in ws]
    norm = t.m("SQRT", t.m("ADD", t.m("ADD", t.m("MULTIPLY", ws[0], ws[0]), t.m("MULTIPLY", ws[1], ws[1])), t.m("MULTIPLY", ws[2], ws[2])))
    acc = None
    for c, wi in zip(taps, ws):
        d = t.v("MULTIPLY", t.v("SUBTRACT", c, mean[:3]), t.xyz(wi, wi, wi))
        acc = d if acc is None else t.v("ADD", acc, d)
    out = t.v("ADD", t.v("DIVIDE", acc, t.xyz(norm, norm, norm)), mean[:3])            # variance-preserving blend
    return t.v("MAXIMUM", out, (0.0, 0.0, 0.0))


def triplanar(nt, img, pos, nrm, scale=1.0, rot=1.0):
    """Hex-tiled sample on the three axis planes of `pos` (x scale = repeats per unit), blended by the normal (sharp, power 8)."""
    t = _N(nt); mean = image_mean(img)
    p = t.v("SCALE", pos, scale=scale); px, py, pz = t.sep(p)
    planes = [t.xyz(py, pz), t.xyz(px, pz), t.xyz(px, py)]
    cols = [sample(nt, img, uv, rot, mean) for uv in planes]
    a = t.v("ABSOLUTE", nrm); ax, ay, az = t.sep(a)
    ws = [t.m("POWER", c, 8.0) for c in (ax, ay, az)]
    tot = t.m("ADD", t.m("ADD", ws[0], ws[1]), ws[2])
    acc = None
    for c, wi in zip(cols, ws):
        f = t.m("DIVIDE", wi, tot); d = t.v("MULTIPLY", c, t.xyz(f, f, f))
        acc = d if acc is None else t.v("ADD", acc, d)
    return acc
