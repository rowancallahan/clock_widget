"""Shared helpers for the Sun Lakes vegetation (veg.py, veg_tree.py, veg_reeds.py, veg_lawn.py).

Camera ground frame (CGF): every veg object is built in this frame and parented to the empty "VegRoot".
  origin = the ground point under the photo camera, +Y = the camera's horizontal heading, +X = right of the view, +Z up (metres).
  z = 0 is the lawn at the camera's feet. build.py places VegRoot with   VegRoot.matrix_world = T(cam_foot_world) @ Rz(heading_world - 90 deg)
  (heading measured counter-clockwise from world +X = east), see veg.place_root().

Camera: data/camera.json (camera.py: eye height, f_px, pitch, world position and heading). Every plant position is derived from the
photo pixels by intersecting the camera ray with the ground (pix_to_ground), so a re-solved camera moves the plants with it.

ground_z(x, y): the 1 m lidar (terrain.load / terrain.sample) under the CGF point, minus the DEM height at the camera foot, plus a few cm
of lawn unevenness on the mown lawn. WATER_Z = the lake (world z = 0) in CGF.  At this site the lawn is ~2.1 m above the lake and the
lidar falls to the marsh (~0.4-0.6 m above the lake) 35-50 m out; the reed band fills the space from the lawn edge (FRONT: SPEC 3.1
lawn / reed boundary rows) to the open water (BACK: SPEC 3.1 near-water rows over reed tops ~1.9 m above the lake).
"""
import math, os
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "cache", "veg")
OUT = os.path.join(HERE, "out", "veg")
REF = os.path.join(HERE, "ref", "Park_Lake_5145.jpg")
SEASONS = ("photo", "july")

import json
_j = json.load(open(os.path.join(HERE, "data", "camera.json")))
CAM = dict(h=float(_j["eye_height_above_ground_m"]), f_px=float(_j["f_px"]), pitch_deg=float(_j["pitch_deg"]), W=int(_j["image_size"][0]), H=int(_j["image_size"][1]),
           cx=float(_j["principal_point"][0]), cy=float(_j["principal_point"][1]), pos=tuple(_j["position"]), heading=float(_j["heading_deg"]), roll_deg=float(_j["roll_deg"]))
_sa, _se = math.radians(_j["sun_az_deg"] - _j["heading_deg"]), math.radians(_j["sun_el_deg"])
SUN = np.array([math.sin(_sa) * math.cos(_se), math.cos(_sa) * math.cos(_se), math.sin(_se)])      # unit vector to the photo sun, CGF
CAM["row_horizon"] = CAM["cy"] + CAM["f_px"] * math.tan(math.radians(CAM["pitch_deg"]))
_H = math.radians(CAM["heading"])
_FWD = np.array([math.sin(_H), math.cos(_H)]); _RIGHT = np.array([math.cos(_H), -math.sin(_H)])
_DEM = {}


def world_xy(x, y):
    """CGF (x, y) -> terrain.py world (x, y)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    return CAM["pos"][0] + x * _RIGHT[0] + y * _FWD[0], CAM["pos"][1] + x * _RIGHT[1] + y * _FWD[1]


def dem_world(x, y):
    """Lidar / DEM height (world z, m above the lake) at CGF (x, y)."""
    if not _DEM:
        import sys
        sys.path.insert(0, HERE)
        import terrain
        _DEM["lv"] = terrain.load()[0]; _DEM["sample"] = terrain.sample
        _DEM["foot"] = float(terrain.sample(_DEM["lv"], np.array([CAM["pos"][0]]), np.array([CAM["pos"][1]]))[0])
        assert abs(_DEM["foot"] + CAM["h"] - CAM["pos"][2]) < 0.05, ("camera.json eye is not 1.6 m above the DEM", _DEM["foot"], CAM["pos"])
    X, Y = world_xy(x, y)
    return np.asarray(_DEM["sample"](_DEM["lv"], np.atleast_1d(X).ravel(), np.atleast_1d(Y).ravel())).reshape(np.shape(X))


def foot():
    dem_world(0.0, 0.0)
    return _DEM["foot"]


def season_ok(season):
    assert season in SEASONS, season
    return season


def _photo_line(pts, ztop=None):
    """SPEC pixel polyline (column, row) -> CGF points: on the ground (ztop None) or where the ray reaches world height ztop."""
    out = []
    for u, r in pts:
        out.append(pix_to_ground(u, r)[:2] if ztop is None else pix_at_height(u, r, ztop)[:2])
    return np.array(out)


def front_dist(x, y):
    """Distance (m) beyond the reed front (lawn edge) along +y, scaled to the normal; positive towards the lake."""
    F = front_line()
    return (np.asarray(y, float) - np.interp(np.asarray(x, float), F[:, 0], F[:, 1], left=None, right=None)) * 0.95


def back_dist(x, y):
    B = back_line()
    return (np.asarray(y, float) - np.interp(np.asarray(x, float), B[:, 0], B[:, 1])) * 0.95


def _extend(L, x0, x1):
    k0 = (L[1, 1] - L[0, 1]) / (L[1, 0] - L[0, 0]); k1 = (L[-1, 1] - L[-2, 1]) / (L[-1, 0] - L[-2, 0])
    return np.vstack([[x0, L[0, 1] + k0 * (x0 - L[0, 0])], L, [x1, L[-1, 1] + k1 * (x1 - L[-1, 0])]])


_LINES = {}
# lawn edge and reed tops measured on 3 x gridded crops of the photo (SPEC 3.1's 479-482 at x > 1000 is the edge of the shadow on the lawn, not the lawn's)
FRONT_PX = [(45, 514), (170, 511), (300, 509), (420, 508), (500, 502), (560, 498), (650, 493), (720, 487), (800, 479), (860, 474), (920, 471), (1000, 467), (1060, 464), (1100, 462), (1200, 459), (1280, 457)]
BACK_PX = [(100, 424), (220, 425), (480, 423), (640, 418), (720, 413), (800, 408), (880, 405)]
TOP_PX = [(-100, 428), (100, 426), (200, 426), (300, 425), (400, 424), (480, 423), (640, 424), (655, 419), (672, 415), (720, 414), (790, 409), (880, 406), (905, 408), (960, 418), (1000, 428), (1040, 439), (1085, 455)]
REED_TOP_WORLD = 1.95          # reed tops over the marsh (world z): sets where the photo's near-water rows put the back edge


def front_line():
    if "f" not in _LINES:
        _LINES["f"] = _extend(_photo_line(FRONT_PX), -40.0, 40.0)
    return _LINES["f"]


def back_line():
    if "b" not in _LINES:
        _LINES["b"] = _extend(_photo_line(BACK_PX, REED_TOP_WORLD), -40.0, 60.0)
    return _LINES["b"]


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def micro(x, y):
    """Lawn unevenness (m): a few cm of low bumps, deterministic."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    return (0.012 * np.sin(0.83 * x + 0.4 * y + 1.3) + 0.010 * np.sin(-0.55 * x + 1.21 * y + 0.2) + 0.007 * np.sin(2.3 * x + 1.7 * y + 2.1)
            + 0.004 * np.sin(3.9 * x - 3.1 * y + 0.7) + 0.003 * np.sin(5.3 * x + 6.1 * y))


def ground_dem(x, y):
    """CGF lidar ground (no lawn unevenness)."""
    return dem_world(x, y) - foot()


def ground_z(x, y):
    """CGF ground height: lidar minus the camera foot, plus lawn unevenness that fades out at the reed front."""
    lawn = 1 - smoothstep(-0.5, 1.0, front_dist(x, y))
    return dem_world(x, y) - foot() + micro(x, y) * lawn


def water_z():
    return -foot()


def cam_euler():
    """Photo camera rotation in CGF (Blender XYZ euler, radians): camera.json's euler without the heading."""
    return (math.radians(90.0 + CAM["pitch_deg"]), math.radians(-CAM["roll_deg"]), 0.0)


def _axes():
    """Camera right, forward, up in CGF (same matrix Blender builds from cam_euler)."""
    a, b, _ = cam_euler()
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    R = Ry @ Rx
    return R[:, 0], -R[:, 2], R[:, 1]


def _ray(u, row):
    r, f, up = _axes()
    return r * (u - CAM["cx"]) / CAM["f_px"] + f - up * (row - CAM["cy"]) / CAM["f_px"]


def project(P):
    """CGF points (n, 3) -> photo pixels (n, 2) (camera.json camera; roll ignored)."""
    P = np.atleast_2d(np.asarray(P, float))
    r, f, up = _axes()
    d = P - np.array([0, 0, CAM["h"]])
    zc = d @ f
    return np.stack([CAM["cx"] + CAM["f_px"] * (d @ r) / zc, CAM["cy"] - CAM["f_px"] * (d @ up) / zc], -1)


def pix_to_ground(u, row, d=None):
    """Photo pixel -> CGF point where the camera ray meets ground_z (or, with d, where it is d metres forward)."""
    e = np.array([0, 0, CAM["h"]]); v = _ray(u, row)
    if d is not None:
        return e + v * d / v[1]
    t = np.linspace(0.5, 400.0, 4000) / v[1]
    P = e[None] + t[:, None] * v[None]
    h = P[:, 2] - ground_dem(P[:, 0], P[:, 1])
    i = int(np.argmax(h < 0)); assert h[i] < 0 and i > 0, ("ray does not reach the ground", u, row)
    lo, hi = t[i - 1], t[i]
    for _ in range(30):
        m = 0.5 * (lo + hi); q = e + m * v
        if q[2] - float(ground_dem(q[0], q[1])) > 0:
            lo = m
        else:
            hi = m
    return e + lo * v


def pix_at_height(u, row, zworld):
    """Photo pixel -> CGF point where the ray reaches world height zworld (m above the lake)."""
    e = np.array([0, 0, CAM["h"]]); v = _ray(u, row)
    t = (zworld - foot() - CAM["h"]) / v[2]
    assert t > 0, (u, row, zworld)
    return e + t * v


# ------------------------------------------------------------------ mesh / object helpers
def mesh_from(name, V, F, attrs=None, uv=None, smooth=True, mat_idx=None):
    """V (n, 3), F list/array of quads or tris (n, 3|4); attrs: {name: (domain, array)}; uv: per-vertex (n, 2) -> corner UV."""
    V = np.asarray(V, np.float32); F = np.asarray(F, np.int64)
    me = bpy.data.meshes.new(name)
    nf, k = F.shape
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel())
    me.loops.add(nf * k); me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", (np.arange(nf) * k).astype(np.int32)); me.polygons.foreach_set("loop_total", np.full(nf, k, np.int32))
    me.polygons.foreach_set("use_smooth", np.full(nf, smooth, bool))
    if mat_idx is not None:
        me.polygons.foreach_set("material_index", np.asarray(mat_idx, np.int32))
    me.update(calc_edges=True)
    for an, (dom, arr) in (attrs or {}).items():
        arr = np.asarray(arr, np.float32)
        ty = "FLOAT" if arr.ndim == 1 else {2: "FLOAT2", 3: "FLOAT_VECTOR", 4: "FLOAT_COLOR"}[arr.shape[1]]
        a = me.attributes.new(an, ty, dom)
        a.data.foreach_set("value" if ty == "FLOAT" else ("vector" if ty in ("FLOAT2", "FLOAT_VECTOR") else "color"), arr.ravel())
    if uv is not None:
        l = me.uv_layers.new(name="UV"); l.data.foreach_set("uv", np.asarray(uv, np.float32)[F.ravel()].ravel())
    return me


def acc_mesh(name, acc, extra=None):
    """treegen.Acc -> mesh with Shade / Nrm colour attributes and UV (same layout as exterior/trees.to_mesh)."""
    V, F, S, U, M, N = acc.cat()
    one = np.ones((len(V), 1), np.float32)
    attrs = {"Shade": ("POINT", np.concatenate([S, one], 1)), "Nrm": ("POINT", np.concatenate([N * 0.5 + 0.5, one], 1))}
    attrs.update(extra or {})
    return mesh_from(name, V, F, attrs, uv=U, mat_idx=M)


def obj(name, me, coll, parent=None):
    o = bpy.data.objects.new(name, me)
    coll.objects.link(o)
    if parent is not None:
        o.parent = parent
    return o


def coll(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


# ------------------------------------------------------------------ material helpers
class NT:
    """Tiny node-tree builder for materials: n(type, **inputs), l(out, in)."""
    def __init__(s, mat):
        s.m = mat; s.t = mat.node_tree
        for n in list(s.t.nodes):
            s.t.nodes.remove(n)
        s.out = s.t.nodes.new("ShaderNodeOutputMaterial")

    def n(s, ty, **kw):
        nd = s.t.nodes.new(ty)
        for k, v in kw.items():
            if k.startswith("_"):
                setattr(nd, k[1:], v)
            else:
                nd.inputs[k.replace("__", " ")].default_value = v
        return nd

    def l(s, a, b):
        s.t.links.new(a, b)

    def attr(s, name, out="Fac"):
        a = s.n("ShaderNodeAttribute"); a.attribute_name = name
        return a.outputs[out]

    def attr_any(s, name):
        """Float attribute from the mesh or, for GN instances, from the instancer (the missing one reads 0)."""
        b = s.n("ShaderNodeAttribute"); b.attribute_name = name; b.attribute_type = "INSTANCER"
        return s.math("ADD", s.attr(name), b.outputs["Fac"])

    def math(s, op, a, b=None, clamp=False):
        m = s.n("ShaderNodeMath"); m.operation = op; m.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                s.l(v, m.inputs[i])
        return m.outputs[0]

    def mix(s, f, a, b, blend="MIX"):
        m = s.n("ShaderNodeMix"); m.data_type = "RGBA"; m.blend_type = blend
        for sock, v in ((m.inputs[0], f), (m.inputs[6], a), (m.inputs[7], b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            elif isinstance(v, tuple):
                sock.default_value = (*v[:3], 1.0)
            else:
                s.l(v, sock)
        return m.outputs[2]

    def img(s, path, cs="sRGB", vec=None, ext="REPEAT"):
        n = s.n("ShaderNodeTexImage"); n.image = bpy.data.images.load(path, check_existing=True); n.image.colorspace_settings.name = cs; n.extension = ext
        if vec is not None:
            s.l(vec, n.inputs["Vector"])
        return n

    def noise(s, vec, scale, detail=4.0, rough=0.5):
        n = s.n("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail; n.inputs["Roughness"].default_value = rough
        s.l(vec, n.inputs["Vector"])
        return n

    def ramp(s, f, a, b, lo=0.0, hi=1.0):
        r = s.n("ShaderNodeMapRange"); r.inputs["From Min"].default_value = lo; r.inputs["From Max"].default_value = hi; r.clamp = True
        s.l(f, r.inputs[0]); return s.mix(r.outputs[0], a, b)

    def maprange(s, f, lo, hi, a=0.0, b=1.0):
        r = s.n("ShaderNodeMapRange"); r.inputs["From Min"].default_value = lo; r.inputs["From Max"].default_value = hi
        r.inputs["To Min"].default_value = a; r.inputs["To Max"].default_value = b; r.clamp = True
        s.l(f, r.inputs[0]); return r.outputs[0]


def new_mat(name):
    m = bpy.data.materials.new(name)
    return m, NT(m)


def plant_surface(nt, col, trans=0.35, rough=0.6, alpha=None, nrm=None, spec=0.25, trans_tint=(1.25, 1.15, 0.6), sheen=0.0):
    """Principled + Translucent (sunlight through leaves / blades), optional alpha cut and object-space shading normal (Nrm attribute)."""
    b = nt.n("ShaderNodeBsdfPrincipled", Roughness=rough)
    b.inputs["Specular IOR Level"].default_value = spec
    nt.l(col, b.inputs["Base Color"])
    tl = nt.n("ShaderNodeBsdfTranslucent"); nt.l(nt.mix(1.0, col, trans_tint, "MULTIPLY"), tl.inputs["Color"])
    if nrm is not None:
        nm = nt.n("ShaderNodeNormalMap"); nm.space = "OBJECT"; nt.l(nt.attr(nrm, "Color"), nm.inputs["Color"])
        nt.l(nm.outputs[0], b.inputs["Normal"]); nt.l(nm.outputs[0], tl.inputs["Normal"])
    mx = nt.n("ShaderNodeMixShader"); mx.inputs[0].default_value = trans
    nt.l(b.outputs[0], mx.inputs[1]); nt.l(tl.outputs[0], mx.inputs[2])
    sh = mx.outputs[0]
    if alpha is not None:
        tp = nt.n("ShaderNodeBsdfTransparent"); am = nt.n("ShaderNodeMixShader")
        nt.l(nt.math("GREATER_THAN", alpha, 0.45), am.inputs[0]); nt.l(tp.outputs[0], am.inputs[1]); nt.l(sh, am.inputs[2]); sh = am.outputs[0]
    nt.l(sh, nt.out.inputs["Surface"])


def fetch_bark(asset="bark_brown_02"):
    """Poly Haven CC0 bark scan -> data/cache/veg (fresh machine); md5 checked."""
    import hashlib, subprocess
    os.makedirs(CACHE, exist_ok=True)
    want = {(k, r): os.path.join(CACHE, f"{asset}_{k}_{r}.jpg") for k, r in (("Diffuse", "2k"), ("Rough", "2k"), ("nor_gl", "2k"), ("Displacement", "1k"))}
    if all(os.path.exists(p) for p in want.values()):
        return
    d = json.loads(subprocess.check_output(["curl", "-sSf", "https://api.polyhaven.com/files/" + asset]))
    for (k, r), p in want.items():
        e = d[k][r]["jpg"]; b = subprocess.check_output(["curl", "-sSf", e["url"]])
        assert hashlib.md5(b).hexdigest() == e["md5"], e["url"]
        open(p, "wb").write(b)


def bark_mat(name, asset, tint, tile_scale=1.0, nstrength=1.4, sat=1.0):
    """Poly Haven bark scan (copied into data/cache/veg) on the treegen tube UVs; tint multiplies the colour; per-object random tone."""
    fetch_bark(asset)
    m, nt = new_mat(name)
    p = lambda k, cs: nt.img(os.path.join(CACHE, f"{asset}_{k}"), cs)
    uv = nt.n("ShaderNodeUVMap"); uv.uv_map = "UV"
    mp = nt.n("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (tile_scale, tile_scale, 1); nt.l(uv.outputs[0], mp.inputs[0])
    dif, rough, nor = p("Diffuse_2k.jpg", "sRGB"), p("Rough_2k.jpg", "Non-Color"), p("nor_gl_2k.jpg", "Non-Color")
    for t in (dif, rough, nor):
        nt.l(mp.outputs[0], t.inputs["Vector"])
    oi = nt.n("ShaderNodeObjectInfo")
    tone = nt.maprange(oi.outputs["Random"], 0, 1, 0.85, 1.15)
    hs = nt.n("ShaderNodeHueSaturation", Saturation=sat); nt.l(dif.outputs["Color"], hs.inputs["Color"])
    tn = nt.mix(1.0, hs.outputs[0], tint, "MULTIPLY")
    tc = nt.n("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        nt.l(tone, tc.inputs[ch])
    col = nt.mix(1.0, tn, tc.outputs[0], "MULTIPLY")
    b = nt.n("ShaderNodeBsdfPrincipled"); b.inputs["Specular IOR Level"].default_value = 0.2
    nt.l(col, b.inputs["Base Color"]); nt.l(rough.outputs["Color"], b.inputs["Roughness"])
    nm = nt.n("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = nstrength; nt.l(nor.outputs["Color"], nm.inputs["Color"]); nt.l(nm.outputs[0], b.inputs["Normal"])
    nt.l(b.outputs[0], nt.out.inputs["Surface"])
    return m


def bark_height(asset):
    from PIL import Image
    a = np.asarray(Image.open(os.path.join(CACHE, f"{asset}_Displacement_1k.jpg")).convert("L"), np.float32) / 255.0
    assert a.ndim == 2 and a.std() > 0.02, a.std()
    return a


def furrow_height(seed=3, n=512):
    """Cottonwood-style bark height map (0..1): deep, long, interlacing vertical furrows + the scan's fine detail. Rows = along the stem (v)."""
    rng = np.random.default_rng(seed)
    v, u = np.mgrid[0:n, 0:n] / n
    h = np.zeros((n, n))
    for k in range(5):           # ridges meander and merge: ridge phase shifted by slow along-stem noise
        f = rng.integers(5, 9)
        ph = sum(rng.uniform(0.2, 0.5) / (j + 1) * np.sin(2 * np.pi * ((j + 1) * v + rng.random())) for j in range(3))
        h += np.abs(np.sin(np.pi * (f * u + ph + rng.random()))) ** 0.6 / 5
    det = bark_height("bark_brown_02")
    det = det[(np.arange(n) * det.shape[0] // n)[:, None], (np.arange(n) * det.shape[1] // n)[None, :]]
    from scipy.ndimage import gaussian_filter
    det = gaussian_filter(det, (26, 9), mode="wrap")                      # no finer than the trunk mesh (6 cm rings), else it aliases into ripples; the normal map has the rest
    det = (det - det.min()) / np.ptp(det)
    h = 0.75 * h + 0.25 * det
    h = (h - h.min()) / (h.max() - h.min())
    return h.astype(np.float32)


def exclude(c):
    """Exclude a collection from the view layer (prototype collections that are only instanced)."""
    def find(lc):
        if lc.collection == c:
            return lc
        for ch in lc.children:
            r = find(ch)
            if r:
                return r
    lc = find(bpy.context.view_layer.layer_collection)
    assert lc is not None, c.name
    lc.exclude = True


def instancer(name, protos_coll, coll_, pos, idx, rot, scl, extra=None, parent=None, mat=None):
    """Point mesh + Geometry Nodes Instance on Points (prototype picked by 'idx', Euler 'rot', vector 'scl'); extra point attributes
    (float) are propagated to the instances (shaders read them with an Attribute node, e.g. 'rnd')."""
    n = len(pos)
    assert n > 0 and len(idx) == n == len(rot) == len(scl) and int(np.max(idx)) < len(protos_coll.objects), name
    me = bpy.data.meshes.new(name); me.vertices.add(n); me.vertices.foreach_set("co", np.asarray(pos, np.float32).ravel())
    for an, ty, arr in [("idx", "INT", idx), ("rot", "FLOAT_VECTOR", rot), ("scl", "FLOAT_VECTOR", scl)] + [(k, "FLOAT", v) for k, v in (extra or {}).items()]:
        a = me.attributes.new(an, ty, "POINT"); a.data.foreach_set("vector" if ty == "FLOAT_VECTOR" else "value", np.asarray(arr, np.int32 if ty == "INT" else np.float32).ravel())
    o = obj(name, me, coll_, parent)
    ng = bpy.data.node_groups.new(name + "_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    ci = N("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = protos_coll
    ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    ip = N("GeometryNodeInstanceOnPoints"); ip.inputs["Pick Instance"].default_value = True
    def attr(nm, dt):
        a = N("GeometryNodeInputNamedAttribute"); a.data_type = dt; a.inputs["Name"].default_value = nm; return a.outputs["Attribute"]
    e2r = N("FunctionNodeEulerToRotation"); L(attr("rot", "FLOAT_VECTOR"), e2r.inputs[0])
    L(gi.outputs[0], ip.inputs["Points"]); L(ci.outputs[0], ip.inputs["Instance"]); L(attr("idx", "INT"), ip.inputs["Instance Index"])
    L(e2r.outputs[0], ip.inputs["Rotation"]); L(attr("scl", "FLOAT_VECTOR"), ip.inputs["Scale"]); L(ip.outputs[0], go.inputs[0])
    o.modifiers.new("Inst", "NODES").node_group = ng
    return o


def proto_coll(name, parent_coll):
    c = bpy.data.collections.new(name); parent_coll.children.link(c)
    return c
