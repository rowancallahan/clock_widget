"""Foreground 0-60 m beyond the main window: sill + geranium pot, gravel aia, dry July meadow, rutted track, stone wall, fence, barrow.

`--ext meadow`. Removes NO built-in object: "MeadowGround" is a thin overlay 3 cm above the built-in Terrain (alpha-faded to it at ~60 m).
All heights come from B.terrain_h, so the vineyard / trees modules see the same ground.
Grass, seed heads and flowers are Geometry-Nodes instances (Instance on Points) with 3 LODs by distance u from the wall:
  u < 9 m   real blade-ribbon clumps | 9-26 m  alpha-card clumps | > 26 m  larger "patch" cards.
Grass shader = diffuse + Translucent BSDF (light through the blade) + a sun-aligned rim emission on the blade tips -> backlit glow at 20:30.
Textures are generated procedurally (PIL) into scene/cache/meadow (gitignored).

EXT_QUALITY=final (default "preview") changes:
  - Poly Haven CC0 scans (4k diffuse / roughness / normal / displacement; see scene/exterior/README.md) drive gravel, track, ground, sill and wall
    stones, with TRUE displacement (material displacement "BOTH") on fine meshes: gravel 12 cm grid, ground 30 cm, track 80 cross points;
    sill / stones / posts / rails are subdivided and noise-displaced so no edge is straight.
  - 2.5x instance density (flowers 2x); real blade-ribbon clumps out to 22 m (28 blades, 8 segments) instead of 9 m.
  - Volume haze is left to the sky module (this module adds none).
"""
import math, os
import numpy as np
import bpy, bmesh
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, "..", "cache", "meadow")
QUALITY = os.environ.get("EXT_QUALITY", "preview")   # "preview": procedural, <= 3 min on CPU | "final": see the docstring
assert QUALITY in ("preview", "final"), QUALITY
FIN = QUALITY == "final"


# ----------------------------------------------------------------------------- procedural textures (RGBA)
def _save(rgb, mask, name, W, H):
    out = Image.merge("RGBA", (*rgb.resize((W, H), Image.LANCZOS).split(), mask.resize((W, H), Image.LANCZOS)))
    p = os.path.join(TEX, name + ".png")
    out.save(p)
    return p


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _blade(dr, da, x0, base_y, h, lean, w0, cb, ct, S):
    ts = np.linspace(0, 1, 14)
    cx = x0 + lean * ts ** 1.7
    cy = base_y - h * ts
    w = w0 * (1 - ts) ** 0.75 + 0.4 * S
    for k in range(13):
        q = [(cx[k] - w[k], cy[k]), (cx[k] + w[k], cy[k]), (cx[k + 1] + w[k + 1], cy[k + 1]), (cx[k + 1] - w[k + 1], cy[k + 1])]
        dr.polygon(q, fill=_lerp(cb, ct, ts[k] ** 0.8)); da.polygon(q, fill=255)


def tex_grass(name, W, H, n, seed, wide, hrange, straw):
    S = 3
    rng = np.random.default_rng(seed)
    rgb = Image.new("RGB", (W * S, H * S), (90, 85, 40)); al = Image.new("L", (W * S, H * S), 0)
    dr, da = ImageDraw.Draw(rgb), ImageDraw.Draw(al)
    for _ in range(n):
        dry = rng.random() < straw
        _blade(dr, da, W * S * (0.5 + rng.normal(0, wide)), H * S, H * S * rng.uniform(*hrange), rng.normal(0, 0.22) * W * S,
               rng.uniform(2.2, 4.2) * S * W / 256, (48, 54, 20) if not dry else (78, 62, 28),
               (165, 140, 78) if dry else (118, 135, 48), S)
    return _save(rgb, al, name, W, H)


def tex_seed(name, W, H, seed, style="rye"):
    S = 3
    rng = np.random.default_rng(seed)
    rgb = Image.new("RGB", (W * S, H * S), (170, 145, 80)); al = Image.new("L", (W * S, H * S), 0)
    dr, da = ImageDraw.Draw(rgb), ImageDraw.Draw(al)
    for _ in range(5):   # a few leaves at the base
        _blade(dr, da, W * S * rng.uniform(0.3, 0.7), H * S, H * S * rng.uniform(0.2, 0.4), rng.normal(0, 0.15) * W * S, 6 * S, (80, 82, 30), (190, 175, 90), S)
    ns_, drp = {"rye": (9, 0.0), "brome": (6, 0.5), "dactylis": (7, 0.15), "avena": (5, 0.8)}[style]
    for _ in range(ns_):   # stems with a spike / panicle on top
        x0, top = W * S * rng.uniform(0.2, 0.8), H * S * rng.uniform(0.04, 0.35)
        lean = rng.normal(0, 0.12) * W * S * (1 + 2 * drp)
        ys = np.linspace(H * S, top, 30); xs = x0 + lean * ((H * S - ys) / (H * S)) ** 1.5
        dr.line(list(zip(xs, ys)), fill=(185, 160, 90), width=int(2.2 * S)); da.line(list(zip(xs, ys)), fill=255, width=int(2.2 * S))
        L = H * S * {"rye": 0.16, "brome": 0.2, "dactylis": 0.1, "avena": 0.24}[style]
        for k in range(14):
            t = k / 13; px, py = xs[-1] + lean * (0.02 + drp * 0.25) * t + (W * S * 0.09 * drp * math.sin(t * 5 + x0) if style == "avena" else 0), top + L * t * (1 - 0.3 * drp)
            r = (3.2 + 2.2 * math.sin(math.pi * (0.15 + 0.85 * t))) * S * (1.5 if style == "dactylis" and k % 4 < 2 else 1.0)
            c = _lerp((205, 175, 95), (150, 120, 60), rng.random())
            for sgn in (-1, 1):
                dr.ellipse([px + sgn * r * 0.6 - r * 0.7, py - r * 1.1, px + sgn * r * 0.6 + r * 0.7, py + r * 1.1], fill=c)
                da.ellipse([px + sgn * r * 0.6 - r * 0.7, py - r * 1.1, px + sgn * r * 0.6 + r * 0.7, py + r * 1.1], fill=255)
                dr.line([(px + sgn * r, py), (px + sgn * r * 3.2, py - r * 3.5)], fill=(215, 190, 120), width=S); da.line([(px + sgn * r, py), (px + sgn * r * 3.2, py - r * 3.5)], fill=255, width=S)
    return _save(rgb, al, name, W, H)


def _petal(dr, da, cx, cy, ang, ln, wd, col, S, tooth=False):
    pts = []
    for t in np.linspace(0, 2 * math.pi, 28):
        a, b = (1 + math.cos(t)) * ln / 2, math.sin(t) * wd / 2 * (1 - 0.25 * math.cos(t))
        pts.append((cx + a * math.cos(ang) - b * math.sin(ang), cy + a * math.sin(ang) + b * math.cos(ang)))
    dr.polygon(pts, fill=col); da.polygon(pts, fill=255)


def tex_flower(name, W, kind, seed):
    S = 3
    rng = np.random.default_rng(seed)
    rgb = Image.new("RGB", (W * S, W * S), (90, 90, 170) if kind == "chicory" else (170, 20, 20)); al = Image.new("L", (W * S, W * S), 0)
    dr, da = ImageDraw.Draw(rgb), ImageDraw.Draw(al)
    c = W * S / 2
    if kind == "chicory":   # ~14 toothed ray florets, sky blue, darker stamen tube
        for i in range(14):
            _petal(dr, da, c, c, 2 * math.pi * i / 14 + rng.normal(0, 0.04), c * 0.96, c * 0.2, _lerp((120, 150, 225), (150, 175, 240), rng.random()), S)
        dr.ellipse([c - c * 0.12, c - c * 0.12, c + c * 0.12, c + c * 0.12], fill=(70, 70, 150))
    elif kind == "geranium":   # 5 red petals
        for i in range(5):
            _petal(dr, da, c, c, 2 * math.pi * i / 5 + 0.3, c * 0.95, c * 0.62, _lerp((178, 48, 42), (228, 92, 78), rng.random()), S)
            _petal(dr, da, c, c, 2 * math.pi * i / 5 + 0.3, c * 0.5, c * 0.22, (120, 18, 28), S)   # darker throat
        dr.ellipse([c - c * 0.09, c - c * 0.09, c + c * 0.09, c + c * 0.09], fill=(60, 12, 18))
    elif kind == "leaf":   # round scalloped leaf with a darker horseshoe zone
        pts = [(c + c * 0.95 * (1 + 0.06 * math.cos(9 * t)) * math.cos(t), c + c * 0.95 * (1 + 0.06 * math.cos(9 * t)) * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 90)]
        dr.polygon(pts, fill=(40, 66, 22)); da.polygon(pts, fill=255)
        pts2 = [(c + 0.9 * (x_ - c), c + 0.9 * (y_ - c)) for x_, y_ in pts]; dr.polygon(pts2, fill=(78, 122, 44))   # darker leaf edge
        dr.ellipse([c * 0.4, c * 0.4, c * 1.6, c * 1.6], outline=(52, 84, 30), width=int(c * 0.12))
        for i in range(7):
            a = 2 * math.pi * i / 7
            dr.line([(c, c), (c + c * 0.85 * math.cos(a), c + c * 0.85 * math.sin(a))], fill=(130, 165, 80), width=S * 2)
        notch = [(c, c), (c + c * 0.3, c + c), (c - c * 0.3, c + c)]; da.polygon(notch, fill=0)
    elif kind == "umbel":   # flat-topped cluster of white sub-umbels
        for i in range(22):
            a, r = rng.uniform(0, 2 * math.pi), c * 0.72 * math.sqrt(rng.random())
            sx, sy = c + r * math.cos(a), c + r * math.sin(a)
            dr.line([(c, c), (sx, sy)], fill=(190, 200, 170), width=S); da.line([(c, c), (sx, sy)], fill=255, width=S)
            for _ in range(16):
                a2, r2 = rng.uniform(0, 2 * math.pi), c * 0.14 * math.sqrt(rng.random())
                x, y = sx + r2 * math.cos(a2), sy + r2 * math.sin(a2)
                rr = rng.uniform(1.6, 2.6) * S
                dr.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(246, 244, 236)); da.ellipse([x - rr, y - rr, x + rr, y + rr], fill=255)
    return _save(rgb, al, name, W, W)


# ----------------------------------------------------------------------------- mesh helpers
class M:
    """Vertex / face / uv accumulator."""
    def __init__(s):
        s.v, s.f, s.uv = [], [], []

    def add(s, verts, faces, uvs):
        o = len(s.v); s.v += [tuple(map(float, p)) for p in verts]; s.f += [tuple(i + o for i in f) for f in faces]; s.uv += uvs

    def ribbon(s, pts, widths, side):
        """Strip along 3D polyline pts, half-widths per point, in-plane side vector."""
        pts, side = np.asarray(pts, float), np.asarray(side, float)
        n = len(pts)
        verts = [p + side * w * sg for p, w in zip(pts, widths) for sg in (-1, 1)]
        uvs = [(0.0 if sg < 0 else 1.0, k / (n - 1)) for k in range(n) for sg in (-1, 1)]
        s.add(verts, [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(n - 1)], uvs)

    def card(s, c, ax, ay, grid=(1, 1), cup=0.0):
        """Quad centred at c spanned by half-vectors ax, ay (uv 0..1); optional cup bends the edges up along the normal."""
        c, ax, ay = map(lambda a: np.asarray(a, float), (c, ax, ay))
        nrm = np.cross(ax, ay); nrm /= np.linalg.norm(nrm)
        gi, gj = grid
        verts, uvs = [], []
        for j in range(gj + 1):
            for i in range(gi + 1):
                x, y = 2 * i / gi - 1, 2 * j / gj - 1
                verts.append(c + ax * x + ay * y + nrm * cup * (x * x + y * y)); uvs.append((i / gi, j / gj))
        W = gi + 1
        s.add(verts, [(j * W + i, j * W + i + 1, (j + 1) * W + i + 1, (j + 1) * W + i) for j in range(gj) for i in range(gi)], uvs)

    def obj(s, name, mat, smooth=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata(s.v, [], s.f); me.update()
        if smooth:
            for p in me.polygons:
                p.use_smooth = True
        uv = me.uv_layers.new(name="UV")
        vi = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", vi)
        uv.data.foreach_set("uv", np.asarray(s.uv, np.float32)[vi].ravel())
        me.materials.append(mat)
        return bpy.data.objects.new(name, me)


def _blade_clump(rng, nb, hr, mat, name, w=0.0045, r0max=0.04):
    m = M()
    for _ in range(nb):
        ph, bend = rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi)
        r0, h = rng.uniform(0, r0max), rng.uniform(*hr)
        base = np.array([r0 * math.cos(ph), r0 * math.sin(ph), 0.0])
        d = np.array([math.cos(bend), math.sin(bend), 0.0]); side = np.array([-d[1], d[0], 0.0])
        ts = np.linspace(0, 1, 9 if FIN else 6)
        pts = [base + d * h * rng.uniform(0.25, 0.5) * t ** 2 + np.array([0, 0, h * (t - 0.12 * t ** 2)]) for t in ts]
        m.ribbon(pts, w * (1 - ts) ** 0.7 + 0.0004, side)
    return m.obj(name, mat)


# ----------------------------------------------------------------------------- materials
def _nodes(m):
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return nt, nt.nodes.new, nt.links.new


def foliage(B, name, tex=None, c0=(0.06, 0.1, 0.02), c1=(0.35, 0.3, 0.1), trans=0.5, rim=0.6, tint=0.0, thr=0.4, rough=0.6, mul=None):
    """Diffuse + Translucent + sun-aligned rim glow, optional alpha-cut texture."""
    m = bpy.data.materials.new(name)
    nt, N, L = _nodes(m)
    out = N("ShaderNodeOutputMaterial")
    tc = N("ShaderNodeTexCoord")
    sep = N("ShaderNodeSeparateXYZ"); L(tc.outputs["UV"], sep.inputs[0])
    if tex:
        im = N("ShaderNodeTexImage"); im.image = bpy.data.images.load(tex, check_existing=True); im.extension = "EXTEND"
        L(tc.outputs["UV"], im.inputs[0]); col, alpha = im.outputs["Color"], im.outputs["Alpha"]
    else:
        rp = N("ShaderNodeValToRGB"); L(sep.outputs["Y"], rp.inputs[0])
        rp.color_ramp.elements[0].color = (*c0, 1); rp.color_ramp.elements[1].color = (*c1, 1); col, alpha = rp.outputs["Color"], None
    if mul:
        mm_ = N("ShaderNodeMix"); mm_.data_type, mm_.blend_type = "RGBA", "MULTIPLY"; mm_.inputs[0].default_value = 1.0; mm_.inputs[7].default_value = (*mul, 1)
        L(col, mm_.inputs[6]); col = mm_.outputs[2]
    if tint:   # per-instance random: green -> straw
        oi = N("ShaderNodeObjectInfo")
        tm = N("ShaderNodeMix"); tm.data_type, tm.blend_type = "RGBA", "MULTIPLY"; tm.inputs[0].default_value = tint
        gold = N("ShaderNodeMix"); gold.data_type = "RGBA"; gold.inputs[6].default_value = (0.8, 0.95, 0.7, 1); gold.inputs[7].default_value = (1.15, 0.92, 0.55, 1)
        L(oi.outputs["Random"], gold.inputs[0]); L(gold.outputs[2], tm.inputs[7]); L(col, tm.inputs[6]); col = tm.outputs[2]
    df = N("ShaderNodeBsdfDiffuse"); L(col, df.inputs["Color"]); df.inputs["Roughness"].default_value = rough
    tr = N("ShaderNodeBsdfTranslucent")
    tcm = N("ShaderNodeMix"); tcm.data_type, tcm.blend_type = "RGBA", "MULTIPLY"; tcm.inputs[0].default_value = 1.0; tcm.inputs[7].default_value = (0.9, 0.7, 0.3, 1)
    L(col, tcm.inputs[6]); L(tcm.outputs[2], tr.inputs["Color"])
    mx = N("ShaderNodeMixShader"); mx.inputs[0].default_value = trans; L(df.outputs[0], mx.inputs[1]); L(tr.outputs[0], mx.inputs[2])
    # rim: strong when the camera looks towards the sun through the blade, stronger at the tips (uv.y)
    sd = B.A["sun_dir"]
    gm = N("ShaderNodeNewGeometry")
    dt = N("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; dt.inputs[1].default_value = (-sd.x, -sd.y, -sd.z); L(gm.outputs["Incoming"], dt.inputs[0])
    pw = N("ShaderNodeMath"); pw.operation = "POWER"; pw.use_clamp = True; pw.inputs[1].default_value = 3.0
    cl = N("ShaderNodeMath"); cl.operation = "MAXIMUM"; cl.inputs[1].default_value = 0.0; L(dt.outputs["Value"], cl.inputs[0]); L(cl.outputs[0], pw.inputs[0])
    ty = N("ShaderNodeMath"); ty.operation = "MULTIPLY"; ty.inputs[1].default_value = rim; L(pw.outputs[0], ty.inputs[0])
    tp = N("ShaderNodeMath"); tp.operation = "POWER"; tp.inputs[1].default_value = 1.5; L(sep.outputs["Y"], tp.inputs[0])
    rs = N("ShaderNodeMath"); rs.operation = "MULTIPLY"; L(ty.outputs[0], rs.inputs[0]); L(tp.outputs[0], rs.inputs[1])
    em = N("ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.5, 0.14, 1); L(rs.outputs[0], em.inputs["Strength"])
    ad = N("ShaderNodeAddShader"); L(mx.outputs[0], ad.inputs[0]); L(em.outputs[0], ad.inputs[1])
    if alpha:
        cut = N("ShaderNodeMath"); cut.operation = "GREATER_THAN"; cut.inputs[1].default_value = thr; L(alpha, cut.inputs[0])
        tp_ = N("ShaderNodeBsdfTransparent"); fm = N("ShaderNodeMixShader"); L(cut.outputs[0], fm.inputs[0]); L(tp_.outputs[0], fm.inputs[1]); L(ad.outputs[0], fm.inputs[2])
        L(fm.outputs[0], out.inputs["Surface"])
    else:
        L(ad.outputs[0], out.inputs["Surface"])
    return m


def principled(name, color, rough=0.7, metal=0.0, noise=0.0, noise_scale=40.0, bump=0.0):
    """Principled with colour variation by object-space noise and optional per-instance random brightness."""
    m = bpy.data.materials.new(name)
    nt, N, L = _nodes(m)
    out, b = N("ShaderNodeOutputMaterial"), N("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    tc = N("ShaderNodeTexCoord"); nz = N("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = noise_scale; nz.inputs["Detail"].default_value = 6
    L(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = N("ShaderNodeMix"); ramp.data_type = "RGBA"; ramp.inputs[6].default_value = tuple(c * (1 - noise) for c in color) + (1,); ramp.inputs[7].default_value = (*color, 1)
    L(nz.outputs["Fac"], ramp.inputs[0])
    oi = N("ShaderNodeObjectInfo"); rm = N("ShaderNodeMath"); rm.operation = "MULTIPLY_ADD"; rm.inputs[1].default_value = 0.5; rm.inputs[2].default_value = 0.75; L(oi.outputs["Random"], rm.inputs[0])
    mm = N("ShaderNodeMix"); mm.data_type, mm.blend_type = "RGBA", "MULTIPLY"; mm.inputs[0].default_value = 1.0; L(ramp.outputs[2], mm.inputs[6])
    gc = N("ShaderNodeCombineColor"); [L(rm.outputs[0], gc.inputs[c]) for c in ("Red", "Green", "Blue")]; L(gc.outputs[0], mm.inputs[7])
    L(mm.outputs[2], b.inputs["Base Color"])
    if bump:
        bp = N("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.01
        L(nz.outputs["Fac"], bp.inputs["Height"]); L(bp.outputs["Normal"], b.inputs["Normal"])
    L(b.outputs[0], out.inputs["Surface"])
    return m


def stone_mat(name, base=(0.36, 0.27, 0.16), scale=30.0, lichen=True):
    """Limestone / sandstone: per-instance tone, fine pitting, grey-green lichen patches."""
    m = principled(name, base, 0.85, noise=0.35, noise_scale=scale, bump=0.6)
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    if lichen:
        N, L = nt.nodes.new, nt.links.new
        tc = N("ShaderNodeTexCoord"); nz = N("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6.0; nz.inputs["Detail"].default_value = 4; L(tc.outputs["Object"], nz.inputs["Vector"])
        mr = N("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.5; mr.inputs["From Max"].default_value = 0.58; L(nz.outputs["Fac"], mr.inputs[0])
        lm = N("ShaderNodeMix"); lm.data_type = "RGBA"; lm.inputs[7].default_value = (0.2, 0.2, 0.06, 1); L(mr.outputs[0], lm.inputs[0])
        L(b.inputs["Base Color"].links[0].from_socket, lm.inputs[6]); L(lm.outputs[2], b.inputs["Base Color"])
    return m


def ground_mat(B, name, kind, sun):
    """kind: 'meadow' (dry straw + cracked soil), 'gravel', 'track' (dirt with ruts); alpha / blend from vertex colour 'Mask'."""
    m = bpy.data.materials.new(name)
    nt, N, L = _nodes(m)
    out, b = N("ShaderNodeOutputMaterial"), N("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = 0.95; b.inputs["Specular IOR Level"].default_value = 0.0
    tc = N("ShaderNodeTexCoord")
    def noise(scale, detail=4):
        n = N("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail; L(tc.outputs["Object"], n.inputs["Vector"]); return n.outputs["Fac"]
    def mix(f, a, c, blend="MIX"):
        x = N("ShaderNodeMix"); x.data_type, x.blend_type = "RGBA", blend
        for i, v in ((6, a), (7, c)):
            if isinstance(v, tuple): x.inputs[i].default_value = v
            else: L(v, x.inputs[i])
        if isinstance(f, float): x.inputs[0].default_value = f
        else: L(f, x.inputs[0])
        return x.outputs[2]
    def rng_(v, lo, hi):
        r = N("ShaderNodeMapRange"); r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = lo, hi; L(v, r.inputs[0]); return r.outputs[0]
    at = N("ShaderNodeAttribute"); at.attribute_name = "Mask"
    if kind == "gravel":
        vo = N("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 45.0; vo.inputs["Randomness"].default_value = 1.0; L(tc.outputs["Object"], vo.inputs["Vector"])
        bw = N("ShaderNodeRGBToBW"); L(vo.outputs["Color"], bw.inputs[0])
        pal = mix(rng_(bw.outputs[0], 0.2, 0.8), (0.7, 0.5, 0.26, 1), (0.42, 0.3, 0.15, 1))
        pal = mix(rng_(noise(1.3), 0.4, 0.7), pal, (0.5, 0.3, 0.12, 1))
        col = mix(rng_(vo.outputs["Distance"], 0.15, 0.55), pal, (0.1, 0.085, 0.065, 1))   # dark dusty gaps between stones
        hgt = vo.outputs["Distance"]; bs = 1.4
        b.inputs["Roughness"].default_value = 0.8
    elif kind == "track":
        pebbles = N("ShaderNodeTexVoronoi"); pebbles.inputs["Scale"].default_value = 28.0; L(tc.outputs["Object"], pebbles.inputs["Vector"])
        dirt = mix(noise(9.0), (0.115, 0.085, 0.05, 1), (0.18, 0.13, 0.075, 1))   # dusty marl (warm ochre, albedo ~0.13; the cold sky fill greys it, so it is kept warm). Was ~0.2: read 0.49 of the brightest leaf, target 0.25-0.4. It renders near-white anyway: the whole exterior is lit hot (sky alone = display 0.45 on albedo 0.12; AgX at EV +1). The lever is exposure/sun, not albedo (see scene/exterior/check_path_albedo.py)
        stones = mix(rng_(pebbles.outputs["Distance"], 0.1, 0.16), (0.16, 0.12, 0.075, 1), dirt)
        wet = N("ShaderNodeAttribute"); wet.attribute_name = "Rut"
        col = mix(wet.outputs["Fac"], stones, (0.07, 0.048, 0.03, 1))
        col = mix(rng_(at.outputs["Fac"], 0.2, 0.6), (0.3, 0.2, 0.09, 1), col)   # verge: bare ochre (the grass is real tufts): blend to the straw ground
        hgt = pebbles.outputs["Distance"]; bs = 0.7
    else:   # meadow ground: straw / olive patches, dark cracks
        patch, mid, fine = noise(0.09, 3), noise(1.2), noise(14.0, 3)
        base = mix(rng_(patch, 0.30, 0.50), (0.25, 0.18, 0.045, 1), (0.075, 0.105, 0.016, 1))   # vineyard.py alley grass: green with straw patches
        base = mix(0.35, base, mix(rng_(fine, 0.3, 0.7), (0.7, 0.7, 0.7, 1), (1.25, 1.2, 1.1, 1)), "MULTIPLY")
        cr = N("ShaderNodeTexVoronoi"); cr.feature = "DISTANCE_TO_EDGE"; cr.inputs["Scale"].default_value = 3.0; L(tc.outputs["Object"], cr.inputs["Vector"])
        col = mix(rng_(cr.outputs["Distance"], 0.005, 0.02), (0.04, 0.05, 0.015, 1), base)
        hgt = fine; bs = 0.5
    bp = N("ShaderNodeBump"); bp.inputs["Strength"].default_value = bs; bp.inputs["Distance"].default_value = 0.02; L(hgt, bp.inputs["Height"]); L(bp.outputs["Normal"], b.inputs["Normal"])
    L(col, b.inputs["Base Color"])
    if kind == "track":
        L(b.outputs[0], out.inputs["Surface"])
    else:   # ragged alpha edge: vertex mask + noise dither
        dn = N("ShaderNodeMath"); dn.operation = "MULTIPLY_ADD"; dn.inputs[1].default_value = 0.5; L(noise(0.7, 3), dn.inputs[0]); dn.inputs[2].default_value = -0.25
        sm = N("ShaderNodeMath"); sm.operation = "ADD"; L(at.outputs["Fac"], sm.inputs[0]); L(dn.outputs[0], sm.inputs[1])
        th = N("ShaderNodeMath"); th.operation = "GREATER_THAN"; th.inputs[1].default_value = 0.5; L(sm.outputs[0], th.inputs[0])
        tp = N("ShaderNodeBsdfTransparent"); fm = N("ShaderNodeMixShader"); L(th.outputs[0], fm.inputs[0]); L(tp.outputs[0], fm.inputs[1]); L(b.outputs[0], fm.inputs[2]); L(fm.outputs[0], out.inputs["Surface"])
    return m


def fetch_tex(B, tex_id, want="4k"):
    """Local override of fetch.fetch_texture with a resolution: `want` if the asset has it, else 4k."""
    f = B.fetch
    d = os.path.join(f.CACHE, "textures", tex_id); os.makedirs(d, exist_ok=True)
    info = f._files(tex_id)
    res = want if want in info["Diffuse"] else "4k"
    out = {}
    for m in ("Diffuse", "Rough", "nor_gl", "Displacement"):
        ent = info[m][res]; ent = ent.get("jpg") or ent.get("png")
        fn = os.path.join(d, f"{tex_id}_{m}_{res}." + ent["url"].rsplit(".", 1)[1])
        if not os.path.exists(fn):
            f._get(ent["url"], fn)
        out[m] = fn
    return out


def scan_glow(B, m, dry):
    """Per-use copy of a Poly Haven plant material (its shader group already has Translucency, Dead Amount, Hue/Sat/Value inputs)."""
    m = m.copy(); m.name += "_dry" if dry else "_g"
    g = next(n for n in m.node_tree.nodes if n.type == "GROUP")
    for k, v in (("Dead Amount", 1.0 if dry else 0.0), ("Translucency", 0.45 if dry else 0.15), ("Value", 0.8), ("Saturation", 1.0 if dry else 0.75)):   # green 25% less saturated
        if k in g.inputs:
            g.inputs[k].default_value = v
    return m


def load_scans(B, asset, names, dry, quality, mult):
    """Poly Haven plant objects as instancing prototypes (origin at the base); returns [(obj, scale multiplier)]."""
    blend = B.fetch.fetch_model(asset, quality)
    with bpy.data.libraries.load(blend) as (src, dst):
        assert all(n in src.objects for n in names), (asset, [n for n in names if n not in src.objects])
        dst.objects = list(names)
    out = []
    for o, k in zip(dst.objects, mult):
        assert o.type == "MESH" and o.dimensions.z > 0.01, o.name
        for sl in o.material_slots:
            mt = sl.material; sl.link = "OBJECT"; sl.material = scan_glow(B, mt, dry)
        out.append((o, k))
    return out


def ph_surface(B, m, tex_id, scale, replace=False, disp=0.04, want="4k", tint=None):
    """Final only: Poly Haven scan on material m (object-space box mapping): real normal + roughness + true displacement.
    replace=False keeps the procedural palette and modulates it with the scan's luminance detail."""
    maps = fetch_tex(B, tex_id, want)
    nt = m.node_tree; N, L = nt.nodes.new, nt.links.new
    b = nt.nodes["Principled BSDF"]
    tc = N("ShaderNodeTexCoord"); mp = N("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (scale,) * 3; L(tc.outputs["Object"], mp.inputs[0])
    def img(path, nc):
        n = N("ShaderNodeTexImage"); n.image = bpy.data.images.load(path, check_existing=True)
        if nc: n.image.colorspace_settings.name = "Non-Color"
        n.projection, n.projection_blend = "BOX", 0.2; L(mp.outputs[0], n.inputs[0]); return n
    d = img(maps["Diffuse"], False)
    if replace and tint:
        tm = N("ShaderNodeMix"); tm.data_type, tm.blend_type = "RGBA", "MULTIPLY"; tm.inputs[0].default_value = 1.0; tm.inputs[7].default_value = (*tint, 1)
        L(d.outputs["Color"], tm.inputs[6]); L(tm.outputs[2], b.inputs["Base Color"])
    elif replace:
        L(d.outputs["Color"], b.inputs["Base Color"])
    else:
        old = b.inputs["Base Color"].links[0].from_socket
        bw = N("ShaderNodeRGBToBW"); L(d.outputs["Color"], bw.inputs[0])
        mr = N("ShaderNodeMapRange"); mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.05, 0.5; mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 0.45, 1.7; L(bw.outputs[0], mr.inputs[0])
        gc = N("ShaderNodeCombineColor"); [L(mr.outputs[0], gc.inputs[c]) for c in ("Red", "Green", "Blue")]
        mx = N("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"; mx.inputs[0].default_value = 1.0; L(old, mx.inputs[6]); L(gc.outputs[0], mx.inputs[7]); L(mx.outputs[2], b.inputs["Base Color"])
    r = img(maps["Rough"], True); L(r.outputs["Color"], b.inputs["Roughness"])
    nm = N("ShaderNodeNormalMap"); L(img(maps["nor_gl"], True).outputs["Color"], nm.inputs["Color"]); L(nm.outputs["Normal"], b.inputs["Normal"])
    dn = N("ShaderNodeDisplacement"); dn.inputs["Scale"].default_value = disp; dn.inputs["Midlevel"].default_value = 0.5
    L(img(maps["Displacement"], True).outputs["Color"], dn.inputs["Height"]); L(dn.outputs[0], nt.nodes["Material Output"].inputs["Displacement"])
    m.displacement_method = "BOTH"


def deform(o, sub=4, amp=0.01, scale=6.0, simple=True):
    """Final only: subdivide and noise-displace the geometry itself (no perfectly straight edges)."""
    sm = o.modifiers.new("Sub", "SUBSURF"); sm.subdivision_type = "SIMPLE" if simple else "CATMULL_CLARK"; sm.levels = sm.render_levels = sub
    tx = bpy.data.textures.new("MeadowDeform", "CLOUDS"); tx.noise_scale = 1.0 / scale
    dm = o.modifiers.new("Def", "DISPLACE"); dm.texture = tx; dm.strength = amp; dm.mid_level = 0.5


# ----------------------------------------------------------------------------- instancing (Geometry Nodes: Instance on Points)
def instancer(B, room, name, protos, idx, pos, rot, scl):
    n = len(pos)
    assert n > 0 and len(idx) == n == len(rot) == len(scl) and idx.max() < len(protos), name
    col = bpy.data.collections.new(name + "_protos")
    for p in protos:
        col.objects.link(p)
        p.location = (0.0, 0.0, -500.0)   # Reset Children ignores it; the proto itself must not render at the world origin (= inside the room)
    me = bpy.data.meshes.new(name); me.from_pydata(np.asarray(pos, float).tolist(), [], [])
    for an, ty, arr in (("idx", "INT", idx), ("rot", "FLOAT_VECTOR", rot), ("scl", "FLOAT_VECTOR", scl)):
        a = me.attributes.new(an, ty, "POINT"); a.data.foreach_set("value" if ty == "INT" else "vector", np.asarray(arr).ravel())
    o = B.new_obj(name, me, room)
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    ci = N("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = col; ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    ios = N("GeometryNodeInstanceOnPoints"); ios.inputs["Pick Instance"].default_value = True
    def attr(nm, dt):
        a = N("GeometryNodeInputNamedAttribute"); a.data_type = dt; a.inputs["Name"].default_value = nm; return a.outputs["Attribute"]
    e2r = N("FunctionNodeEulerToRotation"); L(attr("rot", "FLOAT_VECTOR"), e2r.inputs[0])
    L(gi.outputs[0], ios.inputs["Points"]); L(ci.outputs[0], ios.inputs["Instance"]); L(attr("idx", "INT"), ios.inputs["Instance Index"])
    L(e2r.outputs[0], ios.inputs["Rotation"]); L(attr("scl", "FLOAT_VECTOR"), ios.inputs["Scale"]); L(ios.outputs[0], go.inputs[0])
    o.modifiers.new("Inst", "NODES").node_group = ng
    return o


# ----------------------------------------------------------------------------- the module
def apply(B, room, el, az):
    os.makedirs(TEX, exist_ok=True)
    rng = np.random.default_rng(15)
    X0 = -B.RX / 2 - B.WALL_T                       # outside face of the window wall (room-local x)
    th = lambda u, v: B.terrain_h(u, v)
    P = lambda u, v, dz=0.0: (X0 - u, v, float(th(u, v)) + dz)

    # ---- track polyline (u, v): leaves the yard at u~11 and runs downhill (towards -v) between wall and fence
    cp = np.array([(3, 3.0), (11, 0.5), (20, -2.5), (32, -9), (46, -21), (62, -38), (80, -60)], float)
    ts = np.linspace(0, 1, len(cp)); tt = np.linspace(0, 1, 900)
    def cr(p0, p1, p2, p3, t):
        return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
    cpe = np.vstack([cp[0] * 2 - cp[1], cp, cp[-1] * 2 - cp[-2]]); seg = np.minimum((tt * (len(cp) - 1)).astype(int), len(cp) - 2)
    path = np.array([cr(cpe[s], cpe[s + 1], cpe[s + 2], cpe[s + 3], x * (len(cp) - 1) - s) for s, x in zip(seg, tt)])
    assert th(*path[0]) - th(*path[-1]) > 1.0, "track must run downhill"
    seglen = np.hypot(*np.diff(path, axis=0).T)
    tang = np.gradient(path, axis=0); tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    nrm = np.stack([-tang[:, 1], tang[:, 0]], 1)

    def track_dist(u, v):
        """distance to the track centre line and signed lateral offset (chunked nearest-sample search)."""
        q = np.stack([np.ravel(u), np.ravel(v)], 1); d = np.empty(len(q)); s = np.empty(len(q))
        for i in range(0, len(q), 4000):
            dd = np.hypot(q[i:i + 4000, None, 0] - path[None, :, 0], q[i:i + 4000, None, 1] - path[None, :, 1]); k = dd.argmin(1)
            d[i:i + 4000] = dd[np.arange(len(k)), k]
            s[i:i + 4000] = ((q[i:i + 4000] - path[k]) * nrm[k]).sum(1)
        return d, s

    # ---- yard (aia) mask: irregular blob next to the house
    def yard(u, v):
        r = np.hypot((np.asarray(u) - 0.0) / 7.5, (np.asarray(v) + 1.0) / 12.0)
        return 1.0 - np.clip((r - 0.85 + 0.12 * np.sin(np.asarray(v) * 0.55) + 0.08 * np.sin(np.asarray(u) * 1.3 + 2)) / 0.05, 0, 1)

    bpy.context.scene.cycles.transparent_max_bounces = 48   # alpha cards stack deeper than the default 8 (black holes otherwise)
    sun = B.A["sun_dir"]
    assert sun.length > 0.99
    mats = {}
    mats["ground"] = ground_mat(B, "MeadowGround", "meadow", sun)
    mats["gravel"] = ground_mat(B, "MeadowGravel", "gravel", sun)
    mats["track"] = ground_mat(B, "MeadowTrack", "track", sun)

    # ---- meadow overlay (0.6 m grid, hole along the track, alpha-faded to the Terrain beyond ~60 m)
    GR = 0.3 if FIN else 0.6
    us, vs = np.arange(0.3, 78.0, GR), np.arange(-60, 60.01, GR)
    U, V = np.meshgrid(us, vs, indexing="ij")
    td, _ = track_dist(U, V); td = td.reshape(U.shape)
    fade = np.clip((76 - U) / 40.0, 0, 1) * np.clip((55 - np.abs(V)) / 30.0, 0, 1)
    mask = fade * np.clip((td - 1.5) / 0.5, 0, 1)
    def grid_obj(name, U, V, dz, mat, attrs):
        h, w = U.shape
        verts = np.stack([X0 - U, V, th(U, V) + dz], -1).reshape(-1, 3)
        ix = np.arange(h * w).reshape(h, w)
        quad = np.stack([ix[:-1, :-1], ix[:-1, 1:], ix[1:, 1:], ix[1:, :-1]], -1).reshape(-1, 4)
        me = B.mesh_from(name, verts.tolist(), quad.tolist(), smooth=True)
        for an, arr in attrs.items():
            a = me.color_attributes.new(an, "FLOAT_COLOR", "POINT"); a.data.foreach_set("color", np.stack([arr] * 3 + [np.ones_like(arr)], -1).reshape(-1, 4).ravel())
        o = B.new_obj(name, me, room); o.data.materials.append(mat); return o
    grid_obj("MeadowGround", U, V, 0.03, mats["ground"], {"Mask": mask.ravel()})
    ug, vg = np.meshgrid(np.arange(0.2, 16, 0.12 if FIN else 0.3), np.arange(-24, 20.01, 0.12 if FIN else 0.3), indexing="ij")
    grid_obj("MeadowGravel", ug, vg, 0.045, mats["gravel"], {"Mask": (yard(ug, vg) * 1.2 - 0.1).clip(0, 1).ravel()})

    # ---- track ribbon: fine cross profile with two tyre ruts (+-0.8 m, 0.13 m wide, 7 cm deep), grass hump between
    xs = np.linspace(-1.6, 1.6, 80 if FIN else 40)
    ci_ = np.arange(0, len(path), 1 if FIN else 2)
    TU = path[ci_, 0:1] + nrm[ci_, 0:1] * xs[None, :]; TV = path[ci_, 1:2] + nrm[ci_, 1:2] * xs[None, :]
    rutp = np.exp(-(((np.abs(xs) - 0.8) / 0.13) ** 2))
    prof = -0.085 * rutp + 0.02 * np.exp(-((np.abs(xs) - 1.0) / 0.12) ** 2) + 0.03 * np.exp(-((xs / 0.35) ** 2)) - 0.012
    prof = prof * np.clip((1.6 - np.abs(xs)) / 0.5, 0, 1)   # level with the overlay at the verge
    gv = np.stack([X0 - TU, TV, th(TU, TV) + 0.03 + prof[None, :] + 0.07 * np.clip((1.5 - np.abs(xs)) / 0.4, 0, 1)[None, :]], -1).reshape(-1, 3)
    ix = np.arange(TU.size).reshape(TU.shape)
    quad = np.stack([ix[:-1, :-1], ix[:-1, 1:], ix[1:, 1:], ix[1:, :-1]], -1).reshape(-1, 4)
    me = B.mesh_from("MeadowTrack", gv.tolist(), quad.tolist(), smooth=True)
    for an, arr in (("Mask", np.clip((1.6 - np.abs(xs)) / 0.5, 0, 1)[None, :] * np.ones_like(TU)), ("Rut", np.clip(rutp * 1.3, 0, 1)[None, :] * np.ones_like(TU))):
        a = me.color_attributes.new(an, "FLOAT_COLOR", "POINT"); a.data.foreach_set("color", np.stack([arr.ravel()] * 3 + [np.ones(arr.size)], -1).ravel())
    to = B.new_obj("MeadowTrack", me, room); to.data.materials.append(mats["track"])

    # ---- sill, plinth, geranium pot
    stone = stone_mat("SillStone", (0.36, 0.26, 0.15), 18.0)
    # outer sill: projects 0.26 from the wall face, top 2 mm under the reveal floor at the wall, slopes out; a narrow tongue runs in under
    # the reveal to the frame (0.6 m wall: the old 0.58 slab ran 0.3 m into the reveal and through the frame and scuri)
    SL, TOP = 0.26, B.SILL - 0.002
    sill = B.box("MeadowSill", (X0 - SL / 2, (B.WIN_Y0 + B.WIN_Y1) / 2, TOP - 0.025 - 0.05 * SL / 2), (SL, B.WIN_Y1 - B.WIN_Y0 + 0.30, 0.05), stone, room)
    B.bev(sill, 0.012, 3)
    sill.rotation_euler[1] = -0.05   # slopes outward (drains)
    tongue = B.box("MeadowSillIn", (X0 + 0.055, (B.WIN_Y0 + B.WIN_Y1) / 2, TOP - 0.025), (0.11, B.WIN_Y1 - B.WIN_Y0 - 0.27 - 0.004, 0.05), stone, room)
    drip = B.box("MeadowSillDrip", (X0 - SL + 0.04, (B.WIN_Y0 + B.WIN_Y1) / 2, TOP - 0.05 - 0.04 - 0.05 * SL), (0.04, B.WIN_Y1 - B.WIN_Y0 + 0.30, 0.08), stone, room); B.bev(drip, 0.01, 2)
    if FIN:
        ph_surface(B, mats["gravel"], "gravel_ground_01", 0.6, replace=True, tint=(1.5, 1.1, 0.65), disp=0.05, want="8k")
        ph_surface(B, mats["track"], "dry_ground_rocks", 0.5, replace=True, tint=(1.5, 1.05, 0.65), disp=0.06)
        ph_surface(B, mats["ground"], "dry_ground_rocks", 0.3, disp=0.04)
        ph_surface(B, stone, "old_sandstone_02", 1.2, replace=True, disp=0.025, want="8k", tint=(1.25, 1.0, 0.75))
        deform(sill, 5, 0.012, 8.0); deform(drip, 5, 0.01, 8.0)
    wall_m = principled("WallBelow", (0.62, 0.5, 0.33), 0.95, noise=0.4, noise_scale=5.0, bump=0.5)
    B.box("MeadowWallBelow", (X0 + B.WALL_T / 2, 0, -4.0), (B.WALL_T, 7.0, 8.0), wall_m, room)
    plinth = B.box("MeadowPlinth", (X0 - 0.04, 0, th(0.0, 0.0) + 0.3), (0.1, 7.0, 0.8), stone_mat("PlinthStone", (0.36, 0.27, 0.16), 10.0), room)
    if FIN:
        ph_surface(B, plinth.data.materials[0], "sandstone_blocks_08", 0.5, replace=True, tint=(1.2, 1.0, 0.8)); deform(plinth, 6, 0.02, 3.0)

    soil_m = principled("WallSoil", (0.1, 0.07, 0.04), 0.95, noise=0.5, noise_scale=25.0, bump=0.8)
    su, sv = np.meshgrid(np.arange(11.7, 13.4, 0.1 if FIN else 0.25), np.arange(-25.0, -2.5, 0.1 if FIN else 0.25), indexing="ij")
    grid_obj("MeadowWallSoil", su, sv, 0.06, soil_m, {})   # damp dark soil line at the wall base
    mortar_m = principled("WallMortar", (0.35, 0.3, 0.22), 0.95, noise=0.4, noise_scale=30.0, bump=0.5)
    zc_ = float(th(12.5, -14.0))
    mort = B.box("MeadowWallCore", (X0 - 12.5, -13.75, zc_ + 0.4), (0.36, 22.5, 0.8), mortar_m, room)
    mort.rotation_euler[1] = 0.0
    pot_m = principled("Terracotta", (0.62, 0.27, 0.12), 0.8, noise=0.45, noise_scale=7.0, bump=0.35)
    ptn = pot_m.node_tree; pb = ptn.nodes["Principled BSDF"]; PN, PL = ptn.nodes.new, ptn.links.new
    ptc = PN("ShaderNodeTexCoord"); psp = PN("ShaderNodeSeparateXYZ"); PL(ptc.outputs["Object"], psp.inputs[0])
    pn1 = PN("ShaderNodeTexNoise"); pn1.inputs["Scale"].default_value = 28.0; pn1.inputs["Detail"].default_value = 6; PL(ptc.outputs["Object"], pn1.inputs["Vector"])
    def _mr(src, a, b_, c, d_):
        r = PN("ShaderNodeMapRange"); r.inputs["From Min"].default_value, r.inputs["From Max"].default_value, r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = a, b_, c, d_; r.clamp = True; PL(src, r.inputs[0]); return r.outputs[0]
    def _mul(a_, b_):
        n_ = PN("ShaderNodeMath"); n_.operation = "MULTIPLY"; PL(a_, n_.inputs[0]); PL(b_, n_.inputs[1]); return n_.outputs[0]
    def _cmix(f, a_, c_):
        x = PN("ShaderNodeMix"); x.data_type = "RGBA"; PL(f, x.inputs[0]); PL(a_, x.inputs[6])
        if isinstance(c_, tuple): x.inputs[7].default_value = c_
        else: PL(c_, x.inputs[7])
        return x.outputs[2]
    salt = _mul(_mr(psp.outputs["Z"], 0.1, 0.2, 0.0, 1.0), _mr(pn1.outputs["Fac"], 0.5, 0.65, 0.0, 1.0))   # white efflorescence towards the rim
    moss = _mul(_mr(psp.outputs["Z"], 0.07, 0.0, 0.0, 1.0), _mr(pn1.outputs["Fac"], 0.35, 0.55, 0.0, 1.0))   # moss at the base
    c_ = _cmix(salt, pb.inputs["Base Color"].links[0].from_socket, (0.7, 0.66, 0.58, 1))
    PL(_cmix(moss, c_, (0.05, 0.11, 0.02, 1)), pb.inputs["Base Color"])
    pm = bpy.data.materials.new("Soil"); pm.use_nodes = True; pm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.035, 0.025, 1)
    prof_pot = [(0.0, 0.0), (0.075, 0.0), (0.082, 0.012), (0.105, 0.17), (0.115, 0.195), (0.128, 0.205), (0.13, 0.24), (0.118, 0.24), (0.108, 0.222), (0.0, 0.212)]
    pv, pf = [], []
    for z_ in range(len(prof_pot)):
        for k in range(32):
            a = 2 * math.pi * k / 32; pv.append((prof_pot[z_][0] * math.cos(a), prof_pot[z_][0] * math.sin(a), prof_pot[z_][1]))
    for z_ in range(len(prof_pot) - 1):
        for k in range(32):
            pf.append((z_ * 32 + k, z_ * 32 + (k + 1) % 32, (z_ + 1) * 32 + (k + 1) % 32, (z_ + 1) * 32 + k)[::-1])
    pc = (X0 - 0.17, B.WIN_Y0 + 0.28, TOP - 0.05 * 0.17)   # on the sloping sill top
    pot = B.new_obj("MeadowPot", B.mesh_from("MeadowPot", pv, pf, smooth=True), room, pc); pot.data.materials.append(pot_m)
    tex = {k: tex_flower("m_" + k, 128 if k != "umbel" else 256, k, i) for i, k in enumerate(("chicory", "geranium", "leaf", "umbel"))}
    gm, dm_ = M(), M()
    for li in range(44):   # leaves on short stems, a dense rounded mound (the last 6 are dried)
        a, r = rng.uniform(0, 2 * math.pi), 0.115 * math.sqrt(rng.random()) + 0.02
        h = 0.225 + 0.08 * (1 - r / 0.14) + rng.uniform(0, 0.12)
        c = np.array([r * math.cos(a), r * math.sin(a), h]); s_ = rng.uniform(0.045, 0.07)
        tilt = np.array([math.cos(a), math.sin(a), 0]) * rng.uniform(0.2, 0.6)
        n_ = np.array([0, 0, 1.0]) * rng.uniform(0.35, 1.0) + tilt * 1.6; n_ /= np.linalg.norm(n_)
        t1 = np.cross(n_, [0, 1, 0]); t1 /= np.linalg.norm(t1); t2 = np.cross(n_, t1)
        (dm_ if li >= 38 else gm).card(c, t1 * s_, t2 * s_, (4, 4), cup=0.35 * s_)
        gm.ribbon([np.array([0.0, 0.0, 0.21]) + (c - [0, 0, 0.21]) * t for t in np.linspace(0, 1, 3)], [0.0025] * 3, [0, 0, 1])
    pot_geo = gm.obj("MeadowGeraniumLeaves", foliage(B, "GeraniumLeaf", tex["leaf"], trans=0.35, rim=0.3, thr=0.5))
    bpy.context.scene.collection.objects.link(pot_geo); pot_geo.parent = room; pot_geo.location = pc
    dried = dm_.obj("MeadowDriedLeaves", foliage(B, "DriedLeaf", tex["leaf"], trans=0.3, rim=0.2, thr=0.5, mul=(2.6, 1.7, 0.9)))
    bpy.context.scene.collection.objects.link(dried); dried.parent = room; dried.location = pc
    fm, spent = M(), M()
    for _ in range(9):   # flower heads on tall peduncles: ~34 florets each
        a, r = rng.uniform(0, 2 * math.pi), 0.09 * math.sqrt(rng.random())
        base = np.array([r * math.cos(a), r * math.sin(a), 0.22]); top = base + np.array([math.cos(a), math.sin(a), 0]) * rng.uniform(0, 0.05) + np.array([0, 0, rng.uniform(0.15, 0.3)])
        fm.ribbon([base + (top - base) * t for t in np.linspace(0, 1, 4)], [0.003] * 4, [-math.sin(a), math.cos(a), 0])
        for _ in range(28):
            d = rng.normal(0, 1, 3); d[2] = abs(d[2]) * 0.8 + 0.1; d /= np.linalg.norm(d)
            c = top + d * 0.05; t1 = np.cross(d, [0.3, 0.8, 0.1]); t1 /= np.linalg.norm(t1); t2 = np.cross(d, t1)
            (spent if rng.random() < 0.12 else fm).card(c, t1 * 0.0125, t2 * 0.0125)
    fl = fm.obj("MeadowGeraniumFlowers", foliage(B, "GeraniumFlower", tex["geranium"], trans=0.5, rim=0.2, thr=0.5))
    bpy.context.scene.collection.objects.link(fl); fl.parent = room; fl.location = pc
    sp_ = spent.obj("MeadowSpentFlowers", foliage(B, "SpentFlower", tex["geranium"], trans=0.4, rim=0.1, thr=0.5, mul=(0.7, 0.5, 0.4)))
    bpy.context.scene.collection.objects.link(sp_); sp_.parent = room; sp_.location = pc

    # ---- grass / seed / flower prototypes
    gtex = [tex_grass("g_a", 256, 512, 40, 1, 0.14, (0.4, 1.0), 0.05), tex_grass("g_b", 256, 512, 34, 2, 0.2, (0.3, 0.9), 0.05), tex_grass("g_patch", 512, 512, 110, 3, 0.26, (0.25, 0.85), 0.04)]
    gtex.append(tex_grass("g_green", 256, 512, 40, 6, 0.16, (0.3, 0.8), 0.02))
    stexs = [tex_seed("g_seed_" + st, 256, 512, i, st) for i, st in enumerate(("rye", "brome", "dactylis", "avena"))]
    gm_card = foliage(B, "GrassCard", None, trans=0.4, rim=0.3, tint=0.9)
    mats_card = [foliage(B, f"GrassCard{i}", t, trans=0.08, rim=0.0, tint=0.0, mul=(0.55, 0.7, 0.45)) for i, t in enumerate(gtex)]
    mat_seeds = [foliage(B, "SeedCard" + str(i), t, trans=0.25, rim=0.15, tint=0.2, mul=(0.6, 0.58, 0.45)) for i, t in enumerate(stexs)]
    mat_blade = foliage(B, "GrassBlade", None, c0=(0.07, 0.09, 0.025), c1=(0.38, 0.32, 0.12), trans=0.4, rim=0.3, tint=0.9)
    mat_seedg = foliage(B, "SeedGeo", None, c0=(0.3, 0.24, 0.1), c1=(0.55, 0.42, 0.2), trans=0.65, rim=0.55, tint=0.3)

    def cards(name, mat, w, h, ncross, bend=0.05):
        m = M()
        for k in range(ncross):
            a = math.pi * k / ncross + 0.3
            side = np.array([math.cos(a), math.sin(a), 0.0]); lean = np.array([-math.sin(a), math.cos(a), 0.0])
            pts = [lean * bend * h * t * t + np.array([0, 0, h * t]) for t in np.linspace(0, 1, 4)]
            m.ribbon(pts, [w / 2] * 4, side)
        return m.obj(name, mat)
    # real scans for the near field: Poly Haven CC0 grass_medium_01 (green) / grass_bermuda_01 dead (dry) / weed_plant_02, scaled to real heights
    qm = "final" if FIN else "draft"; lod = "LOD0" if FIN else "LOD1"
    dry_n = [("grass_medium_01", f"grass_medium_01_{k}_{lod}", h) for k, h in (("tall_b", 1.1), ("tall_c", 1.05), ("large_c", 1.0), ("mid_c", 1.0))]
    gre_n = [("grass_medium_01", f"grass_medium_01_{k}_{lod}", h) for k, h in (("tall_a", 1.1), ("large_a", 1.1), ("large_b", 1.0), ("mid_a", 1.0), ("mid_b", 1.0), ("small_a", 1.0))]
    scan_d, scan_g = [], []
    # (the dry grass_medium_01 scans read as beige paper tulips: replaced below by thin-stemmed seed-head panicles)
    for asset, nm_, h_ in gre_n:
        scan_g += load_scans(B, asset, [nm_], False, qm, [h_])
    scan_g += load_scans(B, "weed_plant_02", [f"weed_plant_02_{k}_{lod if FIN else 'LOD2'}" for k in ("a", "c")], False, qm, [3.0, 3.0])
    tall = [(_blade_clump(rng, 28 if FIN else 16, (0.2, 0.42), mat_blade, "NearA"), 0.8), (_blade_clump(rng, 24 if FIN else 14, (0.12, 0.3), mat_blade, "NearB"), 0.8)]
    n_tall = [o for o, _ in tall]
    sg = M()   # near seed heads: stems ending in a spiky spike (ribbons)
    for _ in range(7):
        ph, d = rng.uniform(0, 6.28), rng.uniform(0, 6.28); h = rng.uniform(0.38, 0.62); dv = np.array([math.cos(d), math.sin(d), 0])
        ts_ = np.linspace(0, 1, 7); pts = [np.array([0.02 * math.cos(ph), 0.02 * math.sin(ph), 0]) + dv * 0.18 * t ** 3 + np.array([0, 0, h * t]) for t in ts_]
        sg.ribbon(pts, 0.0017 + 0.0045 * np.exp(-((ts_ - 0.93) / 0.07) ** 2), [-dv[1], dv[0], 0])
    def panicle(name, h, nbr, droop, spk):
        """Wild oat / brome seed head: 1.6 mm stem, 1-2 mm branches, drooping spikelets (translucent brown)."""
        pm = M()
        for _ in range(3):   # a small tuft of 3 culms
            ph, d = rng.uniform(0, 6.28), rng.uniform(0, 6.28); hh = h * rng.uniform(0.8, 1.15); dv = np.array([math.cos(d), math.sin(d), 0])
            ts_ = np.linspace(0, 1, 8); base = np.array([0.025 * math.cos(ph), 0.025 * math.sin(ph), 0])
            stem = [base + dv * 0.09 * t ** 3 + np.array([0, 0, hh * t]) for t in ts_]
            sd_ = [-dv[1], dv[0], 0]
            pm.ribbon(stem, [0.0008] * len(stem), sd_)
            top = stem[-1]
            for k in range(nbr):
                a = rng.uniform(0, 6.28); bv = np.array([math.cos(a), math.sin(a), 0]); L_ = rng.uniform(0.05, 0.1)
                bp = [stem[-1 - rng.integers(0, 3)] + bv * L_ * t + np.array([0, 0, -droop * L_ * t ** 2 + 0.01 * t]) for t in np.linspace(0, 1, 4)]
                pm.ribbon(bp, [0.0005] * 4, [-bv[1], bv[0], 0])
                for _ in range(spk):   # spikelet hanging at the branch tip
                    sp = [bp[-1] + np.array([0, 0, -0.011 * t]) + bv * 0.004 * t for t in np.linspace(0, 1, 3)]
                    pm.ribbon(sp, [0.0016, 0.0022, 0.0004], [-bv[1], bv[0], 0])
        return pm.obj(name, mat_seedg)
    seeds = [panicle("PanicleOat", 0.75, 9, 0.9, 2), panicle("PanicleBrome", 0.6, 7, 1.2, 3), panicle("PanicleTall", 0.95, 11, 0.7, 2)]
    near = [o for o, _ in scan_g] + seeds + [sg.obj("NearSeed", mat_seedg)]
    nbase = np.array([k for _, k in scan_g] + [1.0] * (len(seeds) + 1))
    assert not any(t in o.name for o in near for t in ("tall_b", "tall_c", "large_c", "mid_c")), "tulip-shaped dry scan still in the near set"
    n_gre = list(range(len(scan_g))); n_dry = list(range(len(scan_g), len(scan_g) + len(seeds)))
    mid = [cards("MidA", mats_card[0], 0.4, 0.42, 2), cards("MidB", mats_card[1], 0.4, 0.34, 2), cards("MidG", mats_card[3], 0.4, 0.3, 2)] + [cards(f"MidSeed{i}", m_, 0.4, 0.6, 2) for i, m_ in enumerate(mat_seeds)]
    far = [cards("FarA", mats_card[2], 1.0, 0.55, 2), cards("FarB", mats_card[2], 0.8, 0.45, 2), cards("FarG", mats_card[3], 0.8, 0.4, 2)] + [cards(f"FarSeed{i}", m_, 0.7, 0.8, 2) for i, m_ in enumerate(mat_seeds)]

    # ---- scatter points
    def sample(n, u0, u1, v0, v1, dens):
        pts = np.stack([rng.uniform(u0, u1, n), rng.uniform(v0, v1, n)], 1)
        return pts[rng.random(n) < dens(pts[:, 0], pts[:, 1])]
    def meadow_density(u, v):
        """patchy; thin in the yard and on the track; fades out among the vine rows (u > 40)."""
        patch = 0.65 + 0.35 * np.sin(u * 0.21 + 1.3 * np.sin(v * 0.13)) * np.sin(v * 0.17 - u * 0.05 + 2)
        td, sg_ = track_dist(u, v)
        tr2 = np.clip((seg_dist(np.asarray(u), np.asarray(v), foot) - 0.3) / 0.6, 0.12, 1.0)   # trampled footpath
        d = tr2 * patch * (1 - B_yard(u, v)) * np.clip((td - 0.55) / 0.5, 0.0, 1.0)
        hump = (np.abs(np.abs(sg_) - 0.0) < 0.3) & (td < 0.4)   # tufts on the central hump
        d = np.where(hump, 0.6, d)
        vine = B.in_vine(u, v) * np.clip((u - B.VINE_U0) / 8.0, 0, 1)   # B.VINE_U0: first vine row (vineyard.py sets it)
        return d * (1 - 0.9 * vine) * np.clip((76 - u) / 30.0, 0, 1) * np.clip((58 - np.abs(v)) / 25.0, 0, 1)
    B_yard = yard
    foot = np.array([(4.0, -4.0), (12.0, -8.0), (22.0, -9.5), (34.0, -15.0)])
    def seg_dist(u, v, pl):
        q = np.stack([np.ravel(u), np.ravel(v)], 1); best = np.full(len(q), 1e9)
        for a_, b_ in zip(pl[:-1], pl[1:]):
            ab = b_ - a_; t = np.clip(((q - a_) @ ab) / (ab @ ab), 0, 1); best = np.minimum(best, np.hypot(*(q - (a_ + t[:, None] * ab)).T))
        return best.reshape(np.shape(u))
    gpatch = lambda u, v: 0.5 + 0.5 * np.sin(u * 0.09 + 1.0) * np.sin(v * 0.11 + 0.3)        # green patches (shade / damp)
    graze = lambda u, v: 0.5 + 0.5 * np.sin(u * 0.13 + v * 0.04 + 2) * np.sin(v * 0.09 - u * 0.03 + 1)   # short, grazed areas
    def place(pts, protos_n, lo, hi, scale_boost=0.0):
        u, v = pts[:, 0], pts[:, 1]
        z = th(u, v)
        s = rng.uniform(lo, hi, len(u)) * (1 + scale_boost * u / 60.0)
        pos = np.stack([X0 - u, v, z - 0.01], 1)
        n_ = len(u); lodged = rng.random(n_) < 0.08
        tilt = np.where(lodged, rng.uniform(0.8, 1.25, n_), np.abs(rng.normal(0.22, 0.12, n_)))   # lean with the wind, some lodged stems
        yaw = np.where(rng.random(n_) < 0.75, 1.3 + rng.normal(0, 0.45, n_), rng.uniform(0, 6.28, n_))
        rot = np.stack([rng.normal(0, 0.05, n_), tilt, yaw], 1)
        scl = np.stack([s, s, s * rng.uniform(0.8, 1.25, len(u))], 1)
        return pos, rot, scl, rng.integers(0, protos_n, len(u))
    def grass_set(name, protos, pts, lo, hi, boost, seedfrac, dry, green, seed, base=None):
        u, v = pts[:, 0], pts[:, 1]; n = len(u)
        pos, rot, scl, _ = place(pts, 1, lo, hi, boost)
        pg = np.clip((gpatch(u, v) + 0.45) * 1.6, 0, 0.97)
        pg = 0.75 + 0 * pg   # ~25% of the clumps are straw (near: thin-stemmed seed heads), chosen per clump, plus the ground's straw patches
        idx = np.where(rng.random(n) < seedfrac, rng.choice(seed, n), np.where(rng.random(n) < pg, rng.choice(green, n), rng.choice(dry, n)))
        scl = scl * np.where(graze(u, v) > 0.62, 0.45, 1.0)[:, None] * (base[idx][:, None] if base is not None else 1.0)
        instancer(B, room, name, protos, idx.astype(np.int32), pos, rot, scl)
        return n
    K, UN, UM = (2.5, 22.0, 40.0) if FIN else (1.0, 9.0, 26.0)   # density factor; near / mid LOD boundaries (m)
    fr = sample(4000, 0.5, 12, -22, 18, lambda u, v: 1.0 * ((np.maximum.reduce([B_yard(u + a_, v + b_) for a_, b_ in ((0.8, 0), (-0.8, 0), (0, 0.8), (0, -0.8))]) > 0.5) & (np.minimum.reduce([B_yard(u + a_, v + b_) for a_, b_ in ((0.8, 0), (-0.8, 0), (0, 0.8), (0, -0.8))]) < 0.5)))   # weeds along the yard fringe
    wd = [i for i in n_gre if i >= len(scan_g) - 2 + len(scan_d)]
    n_near = grass_set("MeadowNear", near, sample(int(1500 * K * UN / 9), 0.3, UN, -26, 20, meadow_density), 0.8, 1.35, 0.0, 0.04, n_dry, n_gre, [len(near) - 1], nbase * 0.35)   # 25% panicle clumps (the dry list), 4% spiky heads   # green scans only: the straw fraction comes from the lawn tufts
    n_mid = grass_set("MeadowMid", mid, sample(int(26000 * K * (UM - UN) / 17), UN, UM, -34, 34, meadow_density), 0.8, 1.4, 0.0, 0.05, [0, 1], [2], [3, 4, 5, 6])
    n_far = grass_set("MeadowFar", far, sample(int(52000 * K * (76 - UM) / 36), UM, 76.0, -58, 58, meadow_density), 0.45, 0.85, 0.0, 0.01, [0, 1], [2], [3, 4, 5, 6])   # short grazed strip in front of the vines (they start at 70 m): tall straw cards read as orange blobs in the lower panes
    # ---- mown lawn carpet: instanced tufts of real blades (not cards), dense near the window, 8-20 cm
    mat_lawn = foliage(B, "LawnBlade", None, c0=(0.05, 0.075, 0.012), c1=(0.098, 0.137, 0.021), trans=0.35, rim=0.25, tint=0.5)
    lawn = [_blade_clump(rng, nb_, hr_, mat_lawn, f"Lawn{i}", w=0.0032, r0max=0.05) for i, (nb_, hr_) in enumerate(((34 if FIN else 22, (0.07, 0.18)), (30 if FIN else 20, (0.05, 0.14)), (36 if FIN else 24, (0.09, 0.21))))]
    cm = M()
    for _ in range(5):   # clover: stems with 3 round leaflets + a white head
        a0 = rng.uniform(0, 6.28); b0 = np.array([0.03 * math.cos(a0), 0.03 * math.sin(a0), 0.0]); tp = b0 + np.array([0.04 * math.cos(a0), 0.04 * math.sin(a0), rng.uniform(0.05, 0.1)])
        cm.ribbon([b0, tp], [0.0012, 0.0012], [-math.sin(a0), math.cos(a0), 0])
        for k in range(3):
            ak = a0 + 2.1 * k; n_ = np.array([0.3 * math.cos(ak), 0.3 * math.sin(ak), 1.0]); n_ /= np.linalg.norm(n_)
            t1 = np.cross(n_, [0, 1, 0.2]); t1 /= np.linalg.norm(t1); t2 = np.cross(n_, t1)
            cm.card(tp + np.array([0.018 * math.cos(ak), 0.018 * math.sin(ak), 0.0]), t1 * 0.02, t2 * 0.02, (2, 2), cup=0.006)
    clover = cm.obj("Clover", foliage(B, "CloverLeaf", tex["leaf"], trans=0.4, rim=0.3, thr=0.5, mul=(0.55, 1.05, 0.45)))
    def lawn_density(u, v):
        td, _ = track_dist(u, v)
        fade = np.clip((B.VINE_U0 + 6 - u) / 14.0, 0, 1) * np.clip((40 - np.abs(v)) / 12.0, 0, 1) * (1 - 0.9 * B.in_vine(u, v) * np.clip((u - B.VINE_U0) / 8.0, 0, 1))
        return (0.75 + 0.25 * gpatch(u, v)) * (1 - B_yard(u, v)) * np.clip((td - 1.15) / 0.3, 0, 1) * fade
    UL = 14.0 if FIN else 9.0
    lp = sample(int(UL * 46 * (130 if FIN else 55) / 0.8), 0.3, UL, -26, 20, lawn_density)
    pos, rot, scl, _ = place(lp, 1, 0.8, 1.4, 0.0)
    scl = scl * np.where(graze(lp[:, 0], lp[:, 1]) > 0.7, 0.6, 1.0)[:, None]
    instancer(B, room, "MeadowLawn", lawn, rng.integers(0, 3, len(lp)).astype(np.int32), pos, rot, scl)
    cp_ = sample(int(UL * 46 * 12 / 0.8), 0.3, UL, -26, 20, lawn_density)
    pos, rot, scl, _ = place(cp_, 1, 0.9, 1.5, 0.0)
    instancer(B, room, "MeadowClover", [clover], np.zeros(len(cp_), np.int32), pos, rot, scl)
    mlp = sample(int(30000 * K), UL, UM, -34, 34, lawn_density)   # mid distance: dense short green cards
    pos, rot, scl, _ = place(mlp, 1, 0.9, 1.5, 0.0)
    instancer(B, room, "MeadowLawnMid", [cards("LawnCard", mats_card[3], 0.35, 0.2, 2)], np.zeros(len(mlp), np.int32), pos, rot, scl)
    cl = np.arange(0, len(path), 1)   # sparse tufts on the centre hump (and patchy at the verges) of the track
    lat = np.concatenate([rng.normal(0, 0.12, len(cl)), rng.choice([-1, 1], len(cl)) * rng.uniform(1.15, 1.7, len(cl))])
    ix_ = np.concatenate([cl, cl]); keep = rng.random(len(lat)) < np.where(np.abs(lat) < 0.5, 0.45, 0.12)
    tp_ = (path[ix_] + nrm[ix_] * lat[:, None])[keep]
    pos, rot, scl, _ = place(tp_, 1, 0.55, 1.0, 0.0)
    instancer(B, room, "MeadowTrackTufts", lawn, rng.integers(0, 3, len(tp_)).astype(np.int32), pos, rot, scl)
    print(f"meadow: lawn tufts {len(lp)}, clover {len(cp_)}, lawn cards {len(mlp)}")
    tl = sample(120, 11.0, 14.0, -25, -4, lambda u, v: np.where(np.abs(u - 12.5) < 1.6, 1.0, 0.0) * meadow_density(u, v) * 3.0)[:40]   # 2-3 tall clumps by the wall
    pos, rot, scl, _ = place(tl, 1, 0.8, 1.3, 0.0)
    instancer(B, room, "MeadowTall", n_tall + [near[-1]], rng.choice([0, 1, 2, 2], len(tl)).astype(np.int32), pos, rot, scl)
    grass_set("MeadowYardWeeds", near, fr, 0.9, 1.5, 0.0, 0.0, wd, wd, [len(near) - 1], nbase * 0.35)
    pu = sample(int(5000 * K * UN / 9), 0.3, UN, -26, 20, meadow_density)
    grass_set("MeadowUnder", near, pu[:len(pu) // 8], 0.55, 0.9, 0.0, 0.0, n_gre, n_gre, [len(near) - 1], nbase * 0.35)   # dense short green + dead straw underneath
    grass_set("MeadowUnderMid", mid, sample(int(12000 * K * (UM - UN) / 17), UN, UM, -34, 34, meadow_density), 0.5, 0.8, 0.0, 0.0, [0], [2], [3])
    print(f"meadow: grass clumps near {n_near} mid {n_mid} far {n_far}")

    # ---- flowers (instanced geometry; scaled up with distance so they still read as colour speckle)
    def stem_mat(name, c):
        return foliage(B, name, None, c0=c, c1=tuple(x * 1.5 for x in c), trans=0.12, rim=0.04)
    sm = stem_mat("FlowerStem", (0.12, 0.17, 0.05)); sm2 = stem_mat("PoppyStem", (0.2, 0.2, 0.1))
    fmat = {k: foliage(B, "F" + k, tex[k], trans=0.6, rim=0.3, thr=0.5) for k in ("chicory", "umbel")}
    chic = []
    for hh in (0.62, 0.5, 0.42):
        m = M(); pts = [np.array([0.0, 0.0, 0.0])]
        for k in range(1, 8):
            pts.append(pts[-1] + np.array([rng.normal(0, 0.035), rng.normal(0, 0.035), hh / 7]))
        m.ribbon(pts, [0.0035] * 8, [1, 0, 0]); m.ribbon(pts, [0.0035] * 8, [0, 1, 0])
        chic_flowers = M()
        for k in range(3, 8):
            a = rng.uniform(0, 6.28); d = np.array([math.cos(a), math.sin(a), 0.25]); d /= np.linalg.norm(d)
            c = pts[k] + d * 0.05; m.ribbon([pts[k], c], [0.002, 0.002], [-d[1], d[0], 0])
            t1 = np.cross(d, [0, 0, 1.0]); t1 /= np.linalg.norm(t1); t2 = np.cross(d, t1)
            chic_flowers.card(c, t1 * 0.02, t2 * 0.02)
        ms = M(); ms.v, ms.f, ms.uv = list(m.v), list(m.f), list(m.uv)
        ms.add(chic_flowers.v, chic_flowers.f, chic_flowers.uv)
        o_ = ms.obj("Chicory", sm); o_.data.materials.append(fmat["chicory"])
        nst = len(m.f)
        o_.data.polygons.foreach_set("material_index", [0] * nst + [1] * (len(ms.f) - nst))
        chic.append(o_)
    poppy = []
    capm = principled("PoppyCapsule", (0.2, 0.22, 0.07), 0.6, noise=0.5, noise_scale=60.0)
    petm = foliage(B, "PoppyPetal", None, c0=(0.55, 0.02, 0.01), c1=(0.8, 0.05, 0.02), trans=0.7, rim=0.3)
    for hh, petals in ((0.7, False), (0.55, False), (0.62, True)):
        m = M(); pts = [np.array([rng.normal(0, 0.02) * (k / 6) ** 2, rng.normal(0, 0.02) * (k / 6) ** 2, hh * k / 6]) for k in range(7)]
        m.ribbon(pts, [0.0022] * 7, [1, 0, 0]); m.ribbon(pts, [0.0022] * 7, [0, 1, 0])
        top = pts[-1]
        o_ = m.obj("PoppyStem", sm2)
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=7, radius=0.014)
        bmesh.ops.scale(bm, vec=(1, 1, 1.3), verts=bm.verts); bmesh.ops.translate(bm, vec=tuple(top + [0, 0, 0.012]), verts=bm.verts)
        cap = bpy.data.meshes.new("cap"); bm.to_mesh(cap); bm.free()
        o_.data.materials.append(capm)
        # merge capsule into stem mesh (second material slot)
        bm2 = bmesh.new(); bm2.from_mesh(o_.data); n0 = len(bm2.faces); bm2.from_mesh(cap)
        bm2.faces.ensure_lookup_table()
        for f in list(bm2.faces)[n0:]:
            f.material_index = 1
        for f in bm2.faces:
            f.smooth = f.material_index == 1
        if petals:
            for k in range(3):
                a = 2 * math.pi * k / 3
                p4 = [bm2.verts.new(tuple(top + [0, 0, 0.012] + np.array([math.cos(a), math.sin(a), 0]) * r_ + np.array([-math.sin(a), math.cos(a), 0]) * w_ + [0, 0, -0.03 * r_ / 0.05]))
                      for r_, w_ in ((0.015, -0.012), (0.015, 0.012), (0.06, 0.03), (0.06, -0.03))]
                f_ = bm2.faces.new(p4); f_.material_index = 2
        bm2.to_mesh(o_.data); bm2.free(); bpy.data.meshes.remove(cap)
        if petals:
            o_.data.materials.append(petm)
        poppy.append(o_)
    qal = []
    for hh in (0.85, 0.65, 0.5):
        m = M(); pts = [np.array([rng.normal(0, 0.02) * (k / 6) ** 2, rng.normal(0, 0.02) * (k / 6) ** 2, hh * k / 6]) for k in range(7)]
        m.ribbon(pts, [0.0035] * 7, [1, 0, 0]); m.ribbon(pts, [0.0035] * 7, [0, 1, 0])
        ns = len(m.f)
        top = pts[-1]
        r = 0.085
        ring_n = 14
        vv, ff, uu = [tuple(top + [0, 0, 0.03])], [], [(0.5, 0.5)]
        for ri in (1, 2, 3):
            for k in range(ring_n):
                a = 2 * math.pi * k / ring_n; rr = r * ri / 3
                vv.append(tuple(top + [rr * math.cos(a), rr * math.sin(a), 0.03 - 0.045 * (ri / 3) ** 2])); uu.append((0.5 + 0.5 * ri / 3 * math.cos(a), 0.5 + 0.5 * ri / 3 * math.sin(a)))
        for k in range(ring_n):
            ff.append((0, 1 + k, 1 + (k + 1) % ring_n))
        for ri in (0, 1):
            for k in range(ring_n):
                a0, a1 = 1 + ri * ring_n + k, 1 + ri * ring_n + (k + 1) % ring_n
                ff.append((a0, a0 + ring_n, a1 + ring_n, a1)[::1])
        m.add(vv, ff, uu)
        o_ = m.obj("QAL", sm); o_.data.materials.append(fmat["umbel"])
        o_.data.polygons.foreach_set("material_index", [0] * ns + [1] * (len(m.f) - ns))
        qal.append(o_)
    for nm_, pl, cnt, lo, hi, umax, clump in (("MeadowChicory", chic, 200, 0.8, 1.2, 55, 10), ("MeadowPoppy", poppy, 120, 0.8, 1.2, 40, 12), ("MeadowLace", qal, 350, 0.7, 1.1, 55, 14)):
        cnt *= 2 if FIN else 1
        cen = sample(cnt // clump * 6, 0.5, umax, -45, 40, lambda u, v: meadow_density(u, v) * np.clip(1.2 - u / umax, 0.15, 1))[: cnt // clump]
        pts = np.concatenate([c + rng.normal(0, 2.3, (clump, 2)) for c in cen])
        pts = pts[(pts[:, 0] > 0.5) & (pts[:, 0] < umax)]
        pts = pts[rng.random(len(pts)) < meadow_density(pts[:, 0], pts[:, 1]) + 0.1]
        pos, rot, scl, idx = place(pts, len(pl), lo, hi, 1.4)
        if nm_ == "MeadowPoppy":   # mid-July: mostly seed capsules, a few late flowers
            idx = rng.choice(len(pl), len(idx), p=[0.45, 0.45, 0.10])
        instancer(B, room, nm_, pl, idx.astype(np.int32), pos, rot, scl)

    # ---- dry-stone wall (left of the track) + fence (right), merged-geometry free: all stones / posts / rails are instances
    sp = []
    for _ in range(4):
        n, mm = 12, 8
        e = 0.62; verts, faces = [], []
        sg_ = lambda a, ex: np.sign(math.cos(a)) * abs(math.cos(a)) ** ex
        ss_ = lambda a, ex: np.sign(math.sin(a)) * abs(math.sin(a)) ** ex
        for i in range(mm + 1):
            psi = -math.pi / 2 + math.pi * i / mm
            for j in range(n):
                t_ = 2 * math.pi * j / n; jit = 1 + rng.normal(0, 0.11)
                verts.append((0.5 * sg_(psi, e) * sg_(t_, e) * jit, 0.5 * sg_(psi, e) * ss_(t_, e) * jit, 0.5 * ss_(psi, e) * (1 + rng.normal(0, 0.04))))
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(mm) for j in range(n)]
        sp.append(bpy.data.objects.new("Stone", B.mesh_from("Stone", verts, faces, smooth=True)))
        sp[-1].data.materials.append(stone)
    wall_u = 12.5
    pos, rot, scl = [], [], []
    for course in range(4):
        v = -24.0 + rng.uniform(0, 0.3) - 0.2 * course
        while v < -3.2:
            ln = rng.uniform(0.18, 0.85); dp = rng.uniform(0.36, 0.55); ht = rng.uniform(0.12, 0.3) if course < 3 else rng.uniform(0.08, 0.18)
            vc = v + ln / 2
            if vc < -3.4:
                zg = float(th(wall_u, vc))
                pos.append((X0 - wall_u + rng.normal(0, 0.02), vc, zg - 0.08 + course * 0.19 + ht / 2)); rot.append((rng.normal(0, 0.08), rng.normal(0, 0.08), rng.normal(0, 0.14))); scl.append((dp, ln * 0.93, ht * 1.0))
            v += ln * 0.97
    nst = len(pos)
    if FIN:
        for o_ in sp:
            deform(o_, 2, 0.11, 3.5, simple=False)
    instancer(B, room, "MeadowWall", sp, rng.integers(0, 4, nst).astype(np.int32), np.array(pos), np.array(rot), np.array(scl))
    wood = principled("WeatheredWood", (0.4, 0.29, 0.18), 0.9, noise=0.5, noise_scale=3.0, bump=0.3)
    post = M(); rail = M()
    def bx(m, x0, x1, y0, y1, z0, z1):
        v = [(a, b_, c) for a in (x0, x1) for b_ in (y0, y1) for c in (z0, z1)]
        m.add(v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], [(0, 0)] * 8)
    bx(post, -0.055, 0.055, -0.05, 0.05, -0.25, 1.0); bx(rail, 0, 1, -0.02, 0.02, -0.045, 0.045)
    po, ro = post.obj("FencePost", wood), rail.obj("FenceRail", wood)
    if FIN:
        deform(po, 4, 0.012, 3.0); deform(ro, 4, 0.01, 3.0)
    posts_v = np.arange(3.8, 26, 2.3)
    fp, fr, fs = [], [], []
    for v in posts_v:
        h_ = rng.uniform(0.95, 1.1); fp.append((X0 - wall_u, v, float(th(wall_u, v)))); fr.append((rng.normal(0, 0.03), rng.normal(0, 0.03), rng.uniform(0, 3))); fs.append((1, 1, h_))
    instancer(B, room, "MeadowPosts", [po], np.zeros(len(fp), np.int32), np.array(fp), np.array(fr), np.array(fs))
    rp, rr, rs = [], [], []
    for v0_, v1_ in zip(posts_v[:-1], posts_v[1:]):
        for zh in (0.4, 0.82):
            z0_, z1_ = float(th(wall_u, v0_)) + zh, float(th(wall_u, v1_)) + zh
            L_ = math.hypot(v1_ - v0_, z1_ - z0_)
            rp.append((X0 - wall_u + 0.07, v0_, z0_)); rr.append((0, -math.atan2(z1_ - z0_, v1_ - v0_), math.pi / 2)); rs.append((L_, 1, 1))
    instancer(B, room, "MeadowRails", [ro], np.zeros(len(rp), np.int32), np.array(rp), np.array(rr), np.array(rs))

    # ---- rusty wheelbarrow beside the wall gap
    bm = bmesh.new()
    def part(op, **kw):
        r = op(bm, **kw); return r
    def cube(c, s, rz=0.0, taper=1.0):
        g = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        bmesh.ops.scale(bm, vec=s, verts=g)
        for v_ in g:
            if v_.co.z > 0: v_.co.x *= taper; v_.co.y *= taper
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=__import__("mathutils").Matrix.Rotation(rz, 3, "Z"), verts=g); bmesh.ops.translate(bm, vec=c, verts=g)
    def rodp(p0, p1, r):
        d = np.array(p1) - np.array(p0); L_ = np.linalg.norm(d)
        g = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=r, radius2=r, depth=L_)["verts"]
        from mathutils import Vector
        q = Vector(d).to_track_quat("Z", "Y").to_matrix()
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=q, verts=g); bmesh.ops.translate(bm, vec=tuple((np.array(p0) + np.array(p1)) / 2), verts=g)
    cube((0.15, 0, 0.42), (0.85, 0.5, 0.26), taper=1.28)
    cube((0.15, 0, 0.3), (0.82, 0.46, 0.04))
    from mathutils import Matrix
    g = bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.2, radius2=0.2, depth=0.07)["verts"]
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=g); bmesh.ops.translate(bm, vec=(0.62, 0, 0.2), verts=g)
    for sg_y in (-1, 1):
        rodp((-0.7, sg_y * 0.24, 0.62), (0.45, sg_y * 0.2, 0.32), 0.016); rodp((-0.2, sg_y * 0.22, 0.4), (-0.35, sg_y * 0.22, 0.0), 0.015); rodp((0.62, sg_y * 0.05, 0.2), (0.4, sg_y * 0.2, 0.38), 0.012)
    me = bpy.data.meshes.new("Barrow"); bm.to_mesh(me); bm.free()
    rust = principled("Rust", (0.42, 0.17, 0.06), 0.75, noise=0.8, noise_scale=9.0, bump=0.5)
    rust.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.35
    bo = B.new_obj("MeadowBarrow", me, room, P(9.2, -5.2, -0.02), (0, 0, math.radians(200))); bo.data.materials.append(rust)
    for p_ in bo.data.polygons:
        p_.use_smooth = True
    print(f"meadow: {nst} wall stones, {len(posts_v)} fence posts, track {seglen.sum():.0f} m")
