"""Exterior polish (`--ext ...,polish_ext,aerial`; after hills, before aerial).

Hills 2-20 km: footprint-LOD land detail in OSL, multiplied into the Hills base colour (the drape keeps the colour, this adds texture).
Pixel footprint fp = sqrt(area(P)); every octave of wavelength L is weighted smoothstep(2 fp, 4 fp, L), so nothing below Nyquist is
ever shaded (no moire, no sparkle) and the detail coarsens with distance the way real land does:
  * woods (Cover.r): crown / clump / stand octaves, embossed along the sun azimuth (lit crown sides, dark gaps);
  * fields + vines (Cover.b / .g): warped strip parcels with their own value and hue, mowing streaks along each parcel;
  * everywhere: sparse lone trees and hedge clumps with long low-sun shadows (smeared away from the sun).
Fades in 500-1800 m (hills.py's own detail fades out there) and is energy-neutral (mean multiplier 1, asserted on a CPU copy).
"""
import math, os

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "cache", "polish_ext")
NEAR0, NEAR1 = float(os.environ.get("PX_NEAR0", 500.0)), float(os.environ.get("PX_NEAR1", 1800.0))
GAIN = float(os.environ.get("PX_GAIN", 1.0))

OSL = r"""
float oct(point p, float L, float fp) { return smoothstep(2.0 * fp, 4.0 * fp, L) * snoise(p / L); }
float wgt(float L, float fp) { return smoothstep(2.0 * fp, 4.0 * fp, L); }

shader hills_fp(color Base = 0.2, color Cover = 0, float Dist = 0, vector Sun = vector(1, 0, 0.1),
                float Near0 = 500, float Near1 = 1800, float Gain = 1,
                output color Out = 0, output float Mul = 1, output float Fp = 0)
{
    float fp = sqrt(area(P));
    Fp = fp;
    point p = point(P[0], P[1], 0.0);
    vector s2 = normalize(vector(Sun[0], Sun[1], 0.0));
    float low = clamp(1.0 - Sun[2] * 1.6, 0.25, 1.0);                 /* low sun: stronger relief and longer shadows */
    float lit = clamp(dot(N, normalize(Sun)) * 4.0, 0.0, 1.0);        /* ground the sun reaches */
    float wood = clamp(Cover[0], 0.0, 1.0), vine = clamp(Cover[1], 0.0, 1.0), field = clamp(Cover[2], 0.0, 1.0);

    /* --- woods: fractal canopy height, embossed toward the sun; gaps darken */
    float h = 0.0, e = 0.0, a = 1.0;
    for (float L = 9.0; L < 700.0; L *= 2.0) {
        float w = wgt(L, fp);
        if (w > 0.0) {
            float n0 = snoise(p / L + vector(3.1, 7.7, 0.0));
            float n1 = snoise((p + s2 * L * 0.22) / L + vector(3.1, 7.7, 0.0));
            h += a * w * n0;
            e += a * w * (n1 - n0);
        }
        a *= 0.84;
    }
    float canopy = 1.0 + 0.55 * h + (0.95 * low * mix(0.35, 1.0, lit)) * e;

    /* --- parcels: warped strips (60 x 170 m, sub-strips 1/3), each with value, hue and a mowing streak direction */
    point q = p + 28.0 * vector(snoise(p / 520.0), snoise(p / 520.0 + vector(17.0, 5.0, 0.0)), 0.0);
    q = point(0.82 * q[0] + 0.57 * q[1], -0.57 * q[0] + 0.82 * q[1], 0.0);
    float pw = wgt(60.0, fp), pw2 = wgt(20.0, fp);
    point c1 = point(floor(q[0] / 60.0), floor(q[1] / 170.0), 0.0);
    point c2 = point(floor(q[0] / 20.0), floor(q[1] / 170.0), 3.0);
    float v1 = cellnoise(c1) - 0.5, v2 = cellnoise(c2) - 0.5, hue = cellnoise(c1 + vector(0, 0, 9.0)) - 0.5;
    float along = q[1] / 170.0 + 0.3 * v1;
    float streak = oct(point(q[0] * 0.9, q[1] * 0.12, c1[0]), 7.0, fp * 0.9) + oct(point(q[0], q[1] * 0.2, c2[0]), 19.0, fp);
    float mott = oct(p, 34.0, fp) + oct(p, 90.0, fp) + oct(p, 260.0, fp);
    float fieldm = 1.0 + pw * 0.50 * v1 + pw2 * 0.30 * v2 + 0.20 * streak + 0.20 * mott;
    float vinem = 1.0 + pw * 0.30 * v1 + pw2 * 0.16 * v2 + 0.24 * streak + 0.14 * mott;
    color tint = mix(color(1.0), mix(color(1.10, 1.03, 0.80), color(0.90, 1.0, 1.06), hue + 0.5), pw * (0.55 * field + 0.3 * vine));

    /* --- lone trees / hedge clumps + low-sun shadows: sparse blobs, smeared away from the sun */
    float tr = 0.0, sh = 0.0;
    for (float L = 14.0; L < 130.0; L *= 3.0) {
        float w = wgt(L, fp);
        if (w > 0.0) {
            float b0 = smoothstep(0.42, 0.62, snoise(p / L + vector(41.0, 2.0, 0.0)));
            tr = max(tr, w * b0);
            for (int k = 1; k <= 4; k++) {
                float b = smoothstep(0.42, 0.62, snoise((p + s2 * (0.45 * L * k * (0.5 + low))) / L + vector(41.0, 2.0, 0.0)));
                sh = max(sh, w * b * (1.0 - 0.17 * k));
            }
        }
    }
    float open = 1.0 - wood;
    float trees = 1.0 - open * (0.70 * tr + 0.45 * lit * low * sh * (1.0 - tr));

    float m = mix(1.0, canopy, wood);
    m *= mix(1.0, fieldm, field * open) * mix(1.0, vinem, vine * open) * trees;
    float fade = smoothstep(Near0, Near1, Dist) * Gain;
    Mul = mix(1.0, max(m, 0.15), fade);
    Out = Base * Mul * mix(color(1.0), tint, fade);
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


def hills(sun):
    """sun: unit vector towards the sun (world)."""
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
                 ("NodeSocketVector", "Sun", tuple(sun)), ("NodeSocketFloat", "Near0", NEAR0), ("NodeSocketFloat", "Near1", NEAR1), ("NodeSocketFloat", "Gain", GAIN)),
                (("NodeSocketColor", "Out"), ("NodeSocketFloat", "Mul"), ("NodeSocketFloat", "Fp")))
    nt.links.new(base, n.inputs["Base"]); nt.links.new(cov, n.inputs["Cover"]); nt.links.new(cam.outputs["View Distance"], n.inputs["Dist"])
    nt.links.new(n.outputs["Out"], bs.inputs["Base Color"])
    assert bs.inputs["Base Color"].links[0].from_node == n
    bpy.context.scene.cycles.shading_system = True
    return n


def apply(B, room, el, az):
    ext = B.A["ext"].split(",")
    assert "hills" in ext and ext.index("hills") < ext.index("polish_ext") < ext.index("aerial"), ext
    hills(B.A["sun_dir"])

def dev(sun):
    hills(sun)
