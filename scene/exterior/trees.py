"""Trees for the window view (`--ext trees`, after `--ext hills`): hero Cedar of Lebanon, oak + hornbeam woods (valleys, north slopes), Lombardy poplars
along streams, hazelnut orchards (5 x 5 m grids), two walnuts by the house, hedgerows.   EXT_QUALITY=preview|final (default preview).

REPLACES built-ins: objects "Cedar*" and "Tree_*" / "TreeProto_*" (built-in cedar, scatter_trees, and hills' re-seated copies). Needs hills.py: all
heights come from hills.terrain_height, woods follow the "Cover" wood weight painted on the Hills mesh, so trees stand on the real ground and in the
painted woods. Vineyard parcels (vineyard.PARCELS) and the cedar knoll are kept clear.

Assets: Poly Haven CC0 bark scans (colour, normal, roughness; height for REAL displaced bark geometry), leaf / needle spray atlases drawn by
leaftex.py (no CC0 leaf photo set with alpha exists for these species). Geometry: treegen.py (recursive branching, displaced bark tubes, leaf-spray cards).
Per species NV skeleton variants x 3 LODs; every instance gets random yaw, lean (x/y), non-uniform scale and mirroring (Geometry Nodes), and a random
leaf/bark tint (Object Info Random), so no two trees match. Leaves: Principled diffuse + Translucent BSDF (backlit sun glow), crown-radial shading normals.
Asserts only."""
import math, os, sys
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import treegen as TG   # noqa: E402
import leaftex as LT   # noqa: E402

QUALITY = os.environ.get("EXT_QUALITY", "preview")
assert QUALITY in ("preview", "final"), QUALITY
FIN = QUALITY == "final"
TREE_LOD = os.environ.get("TREE_LOD", "0") == "1"     # 0 (default): full geometry for every tree, no skyline pruning of woods (GPU frames); 1: distance LODs + pruning (small CPU containers)
Q = dict(
    tex="4k" if FIN else "2k", heights="2k" if FIN else "1k", leaf_tile=1024 if FIN else 512, cedar_tile=2048 if FIN else 768,
    bark_amp=0.07 if FIN else 0.035, ring0=0.05 if FIN else 0.14, ring1=0.12 if FIN else 0.35, leaf_mult=2 if FIN else 1,
    cedar_card=0.45 if FIN else 0.65, cedar_dens=1.6 if FIN else 1.7, NV=5 if FIN else 3, far=3600.0 if FIN else 2600.0,
    lod=(160.0, 600.0) if FIN else (110.0, 450.0), dens=1.4 if FIN else 1.0)
# Poly Haven (CC0) bark scans: species -> (asset id, tile size m, tint multiplier)
BARK = {"oak": ("bark_brown_02", 1.6, (0.34, 0.31, 0.27)), "hornbeam": ("bark_willow_02", 1.4, (0.38, 0.38, 0.37)), "poplar": ("bark_willow", 1.6, (0.30, 0.29, 0.27)),
        "hazel": ("sakura_bark", 1.0, (0.45, 0.40, 0.36)), "walnut": ("bark_brown_01", 1.6, (0.30, 0.26, 0.20)), "hedge": ("sakura_bark", 1.0, (0.42, 0.38, 0.33)),
        "cedar": ("pine_bark", 1.3, (0.12, 0.11, 0.10))}
VINE_PARCELS = [(58, -8, 85, 30, -14), (150, 20, 80, 42, -40), (215, -75, 120, 55, 12), (330, 60, 130, 70, -30), (470, -150, 170, 90, 25),
                (520, 50, 170, 100, -5), (700, 160, 220, 120, 35), (760, -90, 230, 120, 70), (960, 40, 300, 160, -20)]   # vineyard.py footprints (cu, cv, half len, half width, heading)
VILLAGE = (2100.0, -240.0, 160.0)     # settlements.py ridge village: keep woods off it
HERO_CEDAR = False                     # the hero cedar is not built (knoll and its walnuts stay)
CEDAR_D, CEDAR_FRAC = 125.0, 0.62      # hero cedar: distance from the camera (m) and position across the window (0 = left edge, 1 = right edge)
CEDAR_BAND = (0.02, 0.03)              # share of the aperture the main camera sees of the cedar: a framing branch tip and part of the crown at the left edge
CEDAR_MAX_ABOVE_WALK = 0.17           # walk centre (web version) is much closer to the window than the 55 deg main eye, so it sees more of the cedar
CEDAR_MAX_ABOVE = 0.10                # the hero cedar may cover up to 10 % of the aperture above the horizon from the walk centre (2-3 % from the main camera, CEDAR_BAND)
CEDAR_UV = (94.0, 63.0)               # hero cedar position (u out from the window wall, v lateral): ground there is ~30 m below the eye
KNOLL = (22.0, 40.0)  # (nominal height, sigma); the height is recomputed per camera so the cedar's base clears the skyline                  # cedar knoll: height (m) and gaussian radius (m). The hills ground drops ~38 m below the sill beyond 80 m and the meadow brow
                                      # hides everything below -10.8 deg, so a 25 m tree standing on the valley slope would show only its top; the knoll lifts it into view
_KN = [CEDAR_UV[0], CEDAR_UV[1]]            # knoll centre actually used (set in apply)
_CAM = [(-3.15, 0.45)]                # camera (u, v) actually used (set in apply)
CONE = (-70.0, 100.0)                 # bearing (deg clockwise from the window normal) range that gets trees


# ------------------------------------------------------------------ assets
def bark_files(B, asset, res, maps=("Diffuse", "nor_gl", "Rough")):
    F = B.fetch
    out, info = {}, None
    d = os.path.join(F.CACHE, "trees", asset)
    for m in maps:
        have = [f for f in (os.listdir(d) if os.path.isdir(d) else []) if f.startswith(f"{asset}_{m}_{res}.")]
        if have:
            out[m] = os.path.join(d, have[0]); continue
        info = info or F._files(asset)
        ent = info[m][res]; ent = ent.get("jpg") or ent.get("png")
        out[m] = F._get(ent["url"], os.path.join(d, f"{asset}_{m}_{res}." + ent["url"].rsplit(".", 1)[1]))
    return out


def bark_height(B, asset):
    """Displacement map as a float array (h, w) in 0..1, for real geometry displacement."""
    from PIL import Image
    p = bark_files(B, asset, Q["heights"], ("Displacement",))["Displacement"]
    im = Image.open(p).convert("L")
    a = np.asarray(im, np.float32) / 255.0
    assert a.ndim == 2 and a.std() > 0.02, (asset, a.std())
    return a


# ------------------------------------------------------------------ mesh from Acc
def to_mesh(name, acc):
    V, F, S, U, M, N = acc.cat()
    me = bpy.data.meshes.new(name)
    nf = len(F)
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(nf * 4); me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", (np.arange(nf) * 4).astype(np.int32)); me.polygons.foreach_set("loop_total", np.full(nf, 4, np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(nf, bool)); me.polygons.foreach_set("material_index", M.astype(np.int32))
    me.update(calc_edges=True)
    one = np.ones((len(V), 1), np.float32)
    at = me.color_attributes.new("Shade", "FLOAT_COLOR", "POINT"); at.data.foreach_set("color", np.concatenate([S, one], 1).ravel())
    an = me.color_attributes.new("Nrm", "FLOAT_COLOR", "POINT"); an.data.foreach_set("color", np.concatenate([N * 0.5 + 0.5, one], 1).astype(np.float32).ravel())
    uv = me.uv_layers.new(name="UV"); uv.data.foreach_set("uv", U[F.astype(np.int64).ravel()].astype(np.float32).ravel())
    return me


# ------------------------------------------------------------------ materials
def _nodes(m):
    nt = m.node_tree; return nt, nt.nodes.new, nt.links.new


def img_node(nt, path, cs, repeat=True):
    n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(path, check_existing=True); n.image.colorspace_settings.name = cs
    n.interpolation = "Linear"; n.extension = "REPEAT" if repeat else "CLIP"
    return n


def bark_material(B, name, asset, tint, L):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt, N, Ln = _nodes(m)
    f = bark_files(B, asset, Q["tex"])
    bsd = nt.nodes["Principled BSDF"]; out = nt.nodes["Material Output"]
    dif = img_node(nt, f["Diffuse"], "sRGB"); rough = img_node(nt, f["Rough"], "Non-Color"); nor = img_node(nt, f["nor_gl"], "Non-Color")
    oi = N("ShaderNodeObjectInfo")
    tn = N("ShaderNodeMix"); tn.data_type = "RGBA"; tn.blend_type = "MULTIPLY"; tn.inputs[0].default_value = 1.0
    tn.inputs[7].default_value = (*tint, 1.0)
    Ln(dif.outputs["Color"], tn.inputs[6])
    var = N("ShaderNodeMix"); var.data_type = "RGBA"; var.blend_type = "MULTIPLY"; var.inputs[0].default_value = 0.35
    vc = N("ShaderNodeMapRange"); vc.inputs["To Min"].default_value = 0.75; vc.inputs["To Max"].default_value = 1.2
    Ln(oi.outputs["Random"], vc.inputs[0]); cmb = N("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        Ln(vc.outputs[0], cmb.inputs[ch])
    Ln(tn.outputs[2], var.inputs[6]); Ln(cmb.outputs[0], var.inputs[7])
    Ln(var.outputs[2], bsd.inputs["Base Color"])
    Ln(rough.outputs["Color"], bsd.inputs["Roughness"])
    nm = N("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 1.2
    Ln(nor.outputs["Color"], nm.inputs["Color"]); Ln(nm.outputs["Normal"], bsd.inputs["Normal"])
    bsd.inputs["Specular IOR Level"].default_value = 0.25
    Ln(bsd.outputs[0], out.inputs["Surface"])
    B.hazify(m, L)
    return m


def leaf_material(B, name, atlas, col_gain, L, kind="card", trans=0.42):
    """kind 'card': atlas spray via mesh UV; 'blob': atlas box-projected in object space, partial holes. Translucent lobe lights the leaf from behind."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt, N, Ln = _nodes(m)
    bsd = nt.nodes["Principled BSDF"]; out = nt.nodes["Material Output"]
    bsd.inputs["Roughness"].default_value = 0.62; bsd.inputs["Specular IOR Level"].default_value = 0.12
    tex = img_node(nt, atlas, "sRGB")
    if kind == "blob":
        tc = N("ShaderNodeTexCoord"); mp = N("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.9, 0.9, 0.9)
        Ln(tc.outputs["Object"], mp.inputs["Vector"]); Ln(mp.outputs["Vector"], tex.inputs["Vector"]); tex.projection = "BOX"; tex.projection_blend = 0.3
    sh = N("ShaderNodeAttribute"); sh.attribute_name = "Shade"
    sep = N("ShaderNodeSeparateColor"); Ln(sh.outputs["Color"], sep.inputs["Color"])
    oi = N("ShaderNodeObjectInfo")
    # tint: random yellower / bluer individual, from instance + per-card randoms
    fac = N("ShaderNodeMath"); fac.operation = "MULTIPLY_ADD"; fac.inputs[1].default_value = 0.45; fac.use_clamp = True
    Ln(oi.outputs["Random"], fac.inputs[0]); Ln(sep.outputs["Green"], fac.inputs[2])
    tint = N("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"
    tint.inputs[6].default_value = (1, 1, 1, 1); tint.inputs[7].default_value = (1.35, 1.12, 0.45, 1)
    Ln(fac.outputs[0], tint.inputs[0])
    gain = N("ShaderNodeMath"); gain.operation = "MULTIPLY_ADD"; gain.inputs[1].default_value = 0.95; gain.inputs[2].default_value = 0.14 if kind == "card" else 0.3
    Ln(sep.outputs["Red"], gain.inputs[0])
    gv = N("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        Ln(gain.outputs[0], gv.inputs[ch])
    c1 = N("ShaderNodeMix"); c1.data_type = "RGBA"; c1.blend_type = "MULTIPLY"; c1.inputs[0].default_value = 1.0
    Ln(tex.outputs["Color"], c1.inputs[6]); Ln(gv.outputs[0], c1.inputs[7])
    c2 = N("ShaderNodeMix"); c2.data_type = "RGBA"; c2.blend_type = "MULTIPLY"; c2.inputs[0].default_value = 1.0
    Ln(c1.outputs[2], c2.inputs[6]); Ln(tint.outputs[2], c2.inputs[7])
    c3 = N("ShaderNodeMix"); c3.data_type = "RGBA"; c3.blend_type = "MULTIPLY"; c3.inputs[0].default_value = 1.0
    c3.inputs[7].default_value = (*col_gain, 1.0); Ln(c2.outputs[2], c3.inputs[6])
    Ln(c3.outputs[2], bsd.inputs["Base Color"])
    if kind == "card":
        nrm = N("ShaderNodeAttribute"); nrm.attribute_name = "Nrm"
        nm = N("ShaderNodeNormalMap"); nm.space = "OBJECT"; nm.inputs["Strength"].default_value = 1.0
        Ln(nrm.outputs["Color"], nm.inputs["Color"]); Ln(nm.outputs["Normal"], bsd.inputs["Normal"])
    tl = N("ShaderNodeBsdfTranslucent")
    tc2 = N("ShaderNodeMix"); tc2.data_type = "RGBA"; tc2.blend_type = "MULTIPLY"; tc2.inputs[0].default_value = 1.0
    tc2.inputs[7].default_value = (1.5, 1.25, 0.55, 1.0); Ln(c3.outputs[2], tc2.inputs[6]); Ln(tc2.outputs[2], tl.inputs["Color"])
    if kind == "card":
        Ln(nm.outputs["Normal"], tl.inputs["Normal"])
    mix = N("ShaderNodeMixShader"); mix.inputs[0].default_value = trans
    Ln(bsd.outputs[0], mix.inputs[1]); Ln(tl.outputs[0], mix.inputs[2])
    Ln(mix.outputs[0], out.inputs["Surface"])
    B.hazify(m, L)
    src = out.inputs["Surface"].links[0].from_socket
    tp = N("ShaderNodeBsdfTransparent"); mx = N("ShaderNodeMixShader")
    if kind == "blob":
        al = N("ShaderNodeMath"); al.operation = "MULTIPLY_ADD"; al.inputs[1].default_value = 1.6; al.inputs[2].default_value = 0.30; al.use_clamp = True
        Ln(tex.outputs["Alpha"], al.inputs[0]); alpha = al.outputs[0]
    else:
        alpha = tex.outputs["Alpha"]
    Ln(alpha, mx.inputs[0]); Ln(tp.outputs[0], mx.inputs[1]); Ln(src, mx.inputs[2]); Ln(mx.outputs[0], out.inputs["Surface"])
    m.diffuse_color = (*col_gain, 1.0)
    return m


# ------------------------------------------------------------------ geometry nodes instancing
def gn_instance(o, coll):
    """Instance the variants of `coll` on the points of o: pick by 'variant', Euler (lean_x, lean_y, yaw), scale vector 'sv' (includes mirroring)."""
    ng = bpy.data.node_groups.new(o.name + "_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes.new; L = ng.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    ci = N("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = coll
    ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    ip = N("GeometryNodeInstanceOnPoints"); ip.inputs["Pick Instance"].default_value = True
    def attr(name, ty):
        a = N("GeometryNodeInputNamedAttribute"); a.data_type = ty; a.inputs["Name"].default_value = name; return a.outputs["Attribute"]
    eu = N("ShaderNodeCombineXYZ")
    sx = N("ShaderNodeSeparateXYZ"); L(attr("rot", "FLOAT_VECTOR"), sx.inputs[0])
    for ax in ("X", "Y", "Z"):
        L(sx.outputs[ax], eu.inputs[ax])
    rot = N("FunctionNodeEulerToRotation"); L(eu.outputs[0], rot.inputs[0])
    L(gi.outputs[0], ip.inputs["Points"]); L(ci.outputs["Instances"], ip.inputs["Instance"])
    L(attr("variant", "INT"), ip.inputs["Instance Index"]); L(rot.outputs[0], ip.inputs["Rotation"]); L(attr("sv", "FLOAT_VECTOR"), ip.inputs["Scale"])
    L(ip.outputs["Instances"], go.inputs[0])
    o.modifiers.new("Trees", "NODES").node_group = ng


# ------------------------------------------------------------------ terrain, wood mask
class Ground:
    """Room-local helpers on the hills terrain: (u, v) = outward from the window wall, lateral."""
    def __init__(s, B, room):
        assert "hills" in sys.modules and hasattr(sys.modules["hills"], "terrain_height"), "--ext hills must run before --ext trees"
        s.H = sys.modules["hills"]; s.B = B
        s.x0 = -B.RX / 2 - B.WALL_T
        cp = [float(t_) for t_ in os.environ["CAM_POSE"].split(",")] if os.environ.get("CAM_POSE") else list(B.CAM_POSE_DEFAULT)
        s.cam = (s.x0 - cp[0], cp[1]); s.eye = cp[2]
        du = -s.cam[0]                                                           # camera to window plane
        s.wb = tuple(math.degrees(math.atan2(y - s.cam[1], du)) for y in (B.WIN_Y0, B.WIN_Y1))   # bearings the window frames (deg from the window normal)
        _CAM[0] = s.cam
        ho = bpy.data.objects["Hills"]
        n = len(ho.data.vertices); co = np.empty(n * 3, np.float32); ho.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
        cov = np.empty(n * 4, np.float32); ho.data.color_attributes["Cover"].data.foreach_get("color", cov); cov = cov.reshape(-1, 4)
        u = s.x0 - co[:, 0]
        keep = (u > 5) & (u < Q["far"] + 300)
        from scipy.spatial import cKDTree
        s.kd = cKDTree(np.stack([u[keep], co[keep, 1]], 1)); s.wood_v = cov[keep, 0].astype(np.float32); s.rock_v = cov[keep, 1].astype(np.float32)

    def knoll(s, u0, v0, h, sig):
        """Raise the Hills mesh and hills.terrain_height by a gaussian bump (modules that run after this one see it); clear the painted wood on it."""
        ho = bpy.data.objects["Hills"]; me = ho.data; n = len(me.vertices)
        co = np.empty(n * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
        r2 = ((s.x0 - co[:, 0] - u0) ** 2 + (co[:, 1] - v0) ** 2) / sig ** 2
        m = r2 < 16.0
        co[m, 2] += (h * np.exp(-r2[m])).astype(np.float32)
        me.vertices.foreach_set("co", co.ravel()); me.update()
        cov = me.color_attributes["Cover"]; c = np.empty(n * 4, np.float32); cov.data.foreach_get("color", c); c = c.reshape(-1, 4)
        c[m, 0] *= np.clip(r2[m] / 2.2, 0, 1).astype(np.float32)
        cov.data.foreach_set("color", c.ravel())
        col = me.color_attributes["Col"]; k = np.empty(n * 4, np.float32); col.data.foreach_get("color", k); k = k.reshape(-1, 4)
        w = np.exp(-r2[m] / 1.8).astype(np.float32)[:, None]                  # meadow grass over the knoll
        k[m, :3] = k[m, :3] * (1 - w) + np.array([0.060, 0.092, 0.016], np.float32) * w * (0.85 + 0.3 * np.random.default_rng(3).random((int(m.sum()), 1)).astype(np.float32))
        col.data.foreach_set("color", k.ravel())
        orig = s.H.terrain_height; x0 = s.x0
        def terrain_height(x, y, micro=True):
            x, y = np.asarray(x, float), np.asarray(y, float)
            return orig(x, y, micro) + h * np.exp(-(((x0 - x - u0) ** 2 + (y - v0) ** 2) / sig ** 2))
        s.H.terrain_height = terrain_height
        s.knoll_xy = (u0, v0, sig)

    def build_brow(s, bmin=-75.0, bmax=105.0, db=0.25):
        """Skyline of the ground from the window camera: brow[b, d] = max elevation angle (deg) of the terrain nearer than d along bearing b."""
        cam, eye = s.cam, s.eye
        s.bmin, s.db = bmin, db
        s.ds = np.concatenate([np.arange(4.0, 400.0, 2.0), np.arange(400.0, Q["far"] + 300.0, 10.0)])
        s.bs = np.arange(bmin, bmax + db, db)
        BB, DD = np.meshgrid(s.bs, s.ds, indexing="ij")
        Z = s.z(cam[0] + DD * np.cos(np.radians(BB)), cam[1] + DD * np.sin(np.radians(BB)))
        s.brow = np.maximum.accumulate(np.degrees(np.arctan2(Z - eye, DD)), axis=1)

    def visible(s, u, v, height, margin=0.5):
        """True where the top of an object `height` m tall at (u, v) clears the nearer ground skyline (margin deg)."""
        u, v = np.asarray(u, float), np.asarray(v, float)
        d = np.hypot(u - s.cam[0], v - s.cam[1]); b = np.degrees(np.arctan2(v - s.cam[1], u - s.cam[0]))
        ib = np.clip(np.round((b - s.bmin) / s.db).astype(int), 0, len(s.bs) - 1)
        idd = np.clip(np.searchsorted(s.ds, d) - 1, 0, len(s.ds) - 1)
        return (np.degrees(np.arctan2(s.z(u, v) + height - s.eye, d)) > s.brow[ib, idd] + margin) & (b > s.bmin) & (b < s.bmin + s.db * (len(s.bs) - 1))

    def z(s, u, v):
        return s.H.terrain_height(s.x0 - np.asarray(u, float), np.asarray(v, float), micro=False)

    def wood(s, u, v):
        _, i = s.kd.query(np.stack([np.ravel(u), np.ravel(v)], 1)); return s.wood_v[i].reshape(np.shape(u))

    def slope(s, u, v, d=6.0):
        u, v = np.asarray(u, float), np.asarray(v, float)
        gu = (s.z(u + d, v) - s.z(u - d, v)) / (2 * d); gv = (s.z(u, v + d) - s.z(u, v - d)) / (2 * d)
        return np.hypot(gu, gv), gu, gv

    def south(s, u, v):
        sl_, south = s.H.slope_aspect(s.x0 - np.asarray(u, float), np.asarray(v, float)); return south

    def rel(s, u, v, d=60.0):
        z0 = s.z(u, v); zn = np.mean([s.z(u + d * np.cos(a), v + d * np.sin(a)) for a in np.arange(0, 6.28, 1.0472)], axis=0)
        return z0 - zn


def blocked(u, v, B):
    """True where trees must stay out: vineyard parcels, cedar knoll, ridge village, house meadow."""
    u, v = np.asarray(u, float), np.asarray(v, float)
    bad = (u < 42) | (np.hypot(u - _KN[0], v - _KN[1]) < 70.0) | (np.hypot(u - VILLAGE[0], v - VILLAGE[1]) < VILLAGE[2])
    for (cu, cv, a, b, head) in VINE_PARCELS:
        h = math.radians(head); du, dv = u - cu, v - cv
        al = du * math.cos(h) + dv * math.sin(h); be = -du * math.sin(h) + dv * math.cos(h)
        bad |= (al / (a * 1.05 + 8)) ** 2 + (be / (b * 1.05 + 8)) ** 2 < 1.0
    return bad


def bearing(u, v, cam=None):
    cam = cam or _CAM[0]
    return np.degrees(np.arctan2(np.asarray(v) - cam[1], np.asarray(u) - cam[0]))


def poisson(rng, U, V, rmin):
    """Greedy blue-noise thinning: points in the given order are kept if no kept point is within rmin(u, v)."""
    cell, keep = {}, []
    for i, (u, v) in enumerate(zip(U, V)):
        d = float(rmin[i]); ci, cj = int(u // d), int(v // d)
        ok = True
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for (pu, pv, pd) in cell.get((ci + a, cj + b), ()):
                    if (pu - u) ** 2 + (pv - v) ** 2 < (0.5 * (d + pd)) ** 2:
                        ok = False; break
                if not ok:
                    break
            if not ok:
                break
        if ok:
            cell.setdefault((ci, cj), []).append((u, v, d)); keep.append(i)
    return np.array(keep, int)


def stream_paths(G, rng, n=3):
    """Steepest-descent thalwegs from high points in the view cone to the lowest ground; each >= 350 m."""
    du = 14.0
    us = np.arange(60.0, 2400.0, du); vs = np.arange(-1800.0, 2200.0, du)
    UU, VV = np.meshgrid(us, vs, indexing="ij")
    ok = (bearing(UU, VV) > CONE[0]) & (bearing(UU, VV) < CONE[1])
    Z = G.z(UU, VV)
    from scipy.ndimage import gaussian_filter
    Zs = gaussian_filter(Z, 2.0)
    gu, gv = np.gradient(Zs, du, axis=0), np.gradient(Zs, du, axis=1)
    paths = []
    tries = 0
    while len(paths) < n and tries < 3000:
        tries += 1
        r = rng.uniform(380, 1100); th = math.radians(rng.uniform(G.wb[0] - 4, G.wb[1] + 4))
        p = np.array([r * math.cos(th) + G.cam[0], r * math.sin(th) + G.cam[1]])
        pts = [p.copy()]; vel = np.zeros(2)
        for _ in range(400):
            i = int(np.clip((p[0] - us[0]) / du, 0, len(us) - 1)); j = int(np.clip((p[1] - vs[0]) / du, 0, len(vs) - 1))
            g = np.array([gu[i, j], gv[i, j]]); ng = np.linalg.norm(g)
            if ng < 2e-3:
                break
            vel = 0.7 * vel + 0.3 * (-g / ng)
            p = p - 0.0 + vel / np.linalg.norm(vel) * 9.0
            if p[0] < 60 or p[0] > 2300 or abs(p[1]) > 1700 or not (CONE[0] < bearing(p[0], p[1]) < CONE[1]):
                break
            pts.append(p.copy())
        pts = np.array(pts)
        if len(pts) > 40 and all(np.linalg.norm(pts[0] - q[0]) > 250 for q in paths) and True:   # no visibility requirement: the NEAR_SLOPE 0.04 terrace hides the 250-1500 m valley floor; poplars stay visibility-filtered. 'no stream found' still asserts >= 1 path
            paths.append(pts)
    return paths


# ------------------------------------------------------------------ window aperture coverage
def apertures(B, x0, cam_pose):
    """Window aperture as seen from (x, y, z) room-local cameras: bearing range (deg from the window normal) and elevation range (deg), plus the camera's (u, v)."""
    out = []
    for (cx, cy, cz) in cam_pose:
        du = cx - x0
        out.append(dict(cam=(x0 - cx, cy), eye=cz, b=(math.degrees(math.atan2(B.WIN_Y0 - cy, du)), math.degrees(math.atan2(B.WIN_Y1 - cy, du))),
                        e=(math.degrees(math.atan2(B.SILL - cz, du)), math.degrees(math.atan2(B.WIN_TOP - cz, du)))))
    return out


def cover(ap, u, v, zb, h, w, above=False):
    """Fraction of the window aperture (angular rectangle) covered by the crown rectangle of trees at (u, v), base z zb, height h, crown width w
    (crown from 0.25 h up). above=True counts only the part above the horizon (elevation > 0)."""
    u, v, zb, h, w = (np.asarray(a, float) for a in (u, v, zb, h, w))
    d = np.hypot(u - ap["cam"][0], v - ap["cam"][1]); b = np.degrees(np.arctan2(v - ap["cam"][1], u - ap["cam"][0]))
    hb = np.degrees(np.arctan2(w / 2, d))
    lo = np.degrees(np.arctan2(zb + 0.25 * h - ap["eye"], d)); hi = np.degrees(np.arctan2(zb + h - ap["eye"], d))
    if above:
        lo = np.maximum(lo, 0.0)
    wb = np.clip(np.minimum(b + hb, ap["b"][1]) - np.maximum(b - hb, ap["b"][0]), 0, None)
    we = np.clip(np.minimum(hi, ap["e"][1]) - np.maximum(lo, ap["e"][0]), 0, None)
    return wb * we / ((ap["b"][1] - ap["b"][0]) * (ap["e"][1] - ap["e"][0]))


WALK = (1.7, -0.1, 1.4)                # walk-volume centre (room-local x, y, z) that must also see the vista
MAX_ONE, MAX_ABOVE = 0.02, 0.10        # one tree <= 2 % of the aperture; all trees above the horizon <= 10 %


# ------------------------------------------------------------------ apply
def apply(B, room, el, az):
    import time as _t
    t0 = _t.time()
    bpy.context.view_layer.update()
    for o in [o for o in bpy.data.objects if o.name.startswith(("Cedar", "Tree_", "TreeProto_"))]:
        bpy.data.objects.remove(o, do_unlink=True)
    rng = np.random.default_rng(2026)
    G = Ground(B, room); x0 = G.x0
    G.build_brow()
    if os.environ.get("CEDAR_UV"):
        cu0, cv0 = (float(t_) for t_ in os.environ["CEDAR_UV"].split(","))
    else:                                                                       # window-edge placement: the vista stays clear (see CEDAR_MAX_ABOVE)
        cp = [float(t_) for t_ in os.environ["CAM_POSE"].split(",")] if os.environ.get("CAM_POSE") else list(B.CAM_POSE_DEFAULT)
        aps = apertures(B, x0, [(cp[0], cp[1], cp[2]), WALK])
        for frac in np.arange(-0.60, 0.30, 0.005):                                # sweep in from the left until the main camera sees 2-3 % of the aperture
            bc = G.wb[0] + frac * (G.wb[1] - G.wb[0])
            cu0, cv0 = G.cam[0] + CEDAR_D * math.cos(math.radians(bc)), G.cam[1] + CEDAR_D * math.sin(math.radians(bc))
            zc = float(G.z(cu0, cv0)) + 3.0                                     # + knoll (<= ~3 m on the stack terrain)
            cc = [float(cover(ap, cu0, cv0, zc, 25.0, 16.0)) for ap in aps]
            if cc[0] >= CEDAR_BAND[0]:
                break
        ca = [float(cover(ap, cu0, cv0, zc, 25.0, 16.0, above=True)) for ap in aps]
        assert CEDAR_BAND[0] <= cc[0] <= CEDAR_BAND[1] and ca[0] <= CEDAR_MAX_ABOVE and ca[1] <= CEDAR_MAX_ABOVE_WALK, (frac, cc, ca)
        print(f"trees: cedar window fraction {frac:.3f}; aperture cover main camera {cc[0] * 100:.1f} %, walk centre {cc[1] * 100:.1f} %; above the horizon {ca[0] * 100:.1f} % / {ca[1] * 100:.1f} %", flush=True)
    _KN[:] = [cu0, cv0]
    d_c = math.hypot(cu0 - G.cam[0], cv0 - G.cam[1]); b_c = math.degrees(math.atan2(cv0 - G.cam[1], cu0 - G.cam[0]))
    brow = G.brow[int(round((b_c - G.bmin) / G.db)), int(np.searchsorted(G.ds, d_c)) - 1]
    z0 = float(G.z(cu0, cv0)); need = G.eye + d_c * math.tan(math.radians(brow + 1.5)) - z0         # base must clear the nearer skyline by 1.5 deg
    kh = float(np.clip(need, 0.0, 34.0))
    print(f"trees: cedar at u={cu0:.0f} v={cv0:.0f} d={d_c:.0f} m bearing {b_c:.1f} (window {G.wb[0]:.1f}..{G.wb[1]:.1f}), ground {z0:.1f} m, skyline {brow:.1f} deg, knoll {kh:.1f} m", flush=True)
    G.knoll(cu0, cv0, kh, KNOLL[1])
    G.build_brow()
    L_HAZE = float(os.environ.get("HILLS_HAZE_L", 50000.0))
    NV = Q["NV"]

    # ---- textures / materials
    heights = {k: bark_height(B, BARK[k][0]) for k in BARK}
    barkm = {k: bark_material(B, f"TreeBark_{k}", BARK[k][0], BARK[k][2], L_HAZE) for k in BARK}
    leafm = {}
    for k in ("oak", "hornbeam", "poplar", "hazel", "walnut", "hedge"):
        at = LT.atlas(k, Q["leaf_tile"])
        ac = LT.atlas(k + "_clump", Q["leaf_tile"])
        leafm[k] = (leaf_material(B, f"TreeLeaf_{k}", at, (1.2, 1.28, 1.2), L_HAZE, trans=0.5), leaf_material(B, f"TreeBlob_{k}", ac, (0.85, 0.92, 0.85), L_HAZE, "blob", trans=0.5),
                    leaf_material(B, f"TreeClump_{k}", ac, (1.2, 1.28, 1.2), L_HAZE, trans=0.5))
    cat = LT.atlas("cedar", Q["cedar_tile"])
    cedar_leaf = leaf_material(B, "CedarNeedles", cat, (0.85, 0.95, 0.9), L_HAZE, trans=0.35)
    cedar_blob = leaf_material(B, "CedarCore", cat, (0.30, 0.35, 0.35), L_HAZE, "blob", trans=0.2)

    # ---- prototypes (skeleton variants x LODs)
    qual = dict(bark_amp=Q["bark_amp"], ring0=Q["ring0"], ring1=Q["ring1"], leaf_mult=Q["leaf_mult"])
    protos = {}
    for si, (k, sp) in enumerate(TG.SP.items()):
        protos[k] = []
        for j in range(NV):
            r_ = np.random.default_rng(1000 + 37 * si + j)
            accs = TG.build_tree(sp, r_, (0, 1, 2), qual, heights[sp["bark"]], BARK[sp["bark"]][1])
            ms = {lod: to_mesh(f"Tree_{k}{j}_{lod}", a) for lod, a in accs.items()}
            for lod, me in ms.items():
                me.materials.append(barkm[sp["bark"]]); me.materials.append(leafm[k][0]); me.materials.append(leafm[k][1]); me.materials.append(leafm[k][2])
            protos[k].append(ms)
    print(f"trees: prototypes {_t.time() - t0:.1f}s", flush=True)

    # ---- placement: (species, u, v, scale)
    items = []
    cone_r = np.sqrt(rng.uniform(70.0 ** 2, Q["far"] ** 2, 600000)); cone_t = rng.uniform(CONE[0], CONE[1], 600000)
    # the camera sits ~3 m behind the wall; sample polar around it, thinning with distance (more trees close in)
    cu_ = cone_r * np.cos(np.radians(cone_t)) + G.cam[0]; cv_ = cone_r * np.sin(np.radians(cone_t)) + G.cam[1]
    sp_r = np.clip(8.0 + cone_r / 260.0, 8.0, 17.0) * Q["dens"] ** -0.5          # crown spacing grows from 8 to 17 m
    w = G.wood(cu_, cv_)
    p_acc = np.clip((w - 0.30) / 0.45, 0, 1) ** 1.2
    vis14 = G.visible(cu_, cv_, 14.0)
    for lo, hi in ((60, 150), (150, 300), (300, 600), (600, 1200), (1200, 2600), (2600, 4000)):
        mm = (cone_r >= lo) & (cone_r < hi)
        print(f"trees: visible (14 m trees) {lo}-{hi} m: {vis14[mm].mean() if mm.any() else float('nan'):.2f}  wood candidates {int((mm & (p_acc > 0.1)).sum())}", flush=True)
    keep = (rng.random(len(cu_)) < p_acc) & ~blocked(cu_, cv_, B) & (vis14 | (not TREE_LOD))
    cu_, cv_, sp_r, cone_r = cu_[keep], cv_[keep], sp_r[keep], cone_r[keep]
    order = np.argsort(cone_r + rng.normal(0, 40, len(cone_r)))               # near first: they win the blue-noise competition
    cu_, cv_, sp_r = cu_[order], cv_[order], sp_r[order]
    kp = poisson(rng, cu_, cv_, sp_r * 0.95)
    wu, wv = cu_[kp], cv_[kp]
    rel = G.rel(wu, wv); south = G.south(wu, wv); sl = G.slope(wu, wv)[0]
    for i in range(len(wu)):
        valley = rel[i] < -2.0
        k = "hornbeam" if (valley and rng.random() < 0.6) or (south[i] < -0.2 and rng.random() < 0.45) or rng.random() < 0.25 else "oak"
        sc = rng.lognormal(0.0, 0.16) * (1.15 if valley else 1.0) * (0.85 if south[i] > 0.3 else 1.0)
        items.append((k, wu[i], wv[i], float(np.clip(sc, 0.55, 1.5))))
    n_wood = len(items)

    # Lombardy poplars on both banks of the streams
    sps = stream_paths(G, rng)
    assert sps, "no stream found"
    for sp_ in sps:
        seg = np.hypot(*np.diff(sp_, axis=0).T); s_ = np.concatenate([[0], np.cumsum(seg)])
        for s in np.arange(0, s_[-1], 8.5):
            i = min(np.searchsorted(s_, s), len(sp_) - 2); t = sp_[i + 1] - sp_[i]; t = t / (np.linalg.norm(t) + 1e-9); nn = np.array([-t[1], t[0]])
            for side in (-1, 1):
                if rng.random() < 0.82:
                    q = sp_[i] + nn * side * rng.uniform(5.0, 9.0) + t * rng.uniform(-2.5, 2.5)
                    if not blocked(q[0], q[1], B) and G.visible(q[0], q[1], 20.0):
                        items.append(("poplar", q[0], q[1], rng.uniform(0.75, 1.15)))
    n_pop = len(items) - n_wood
    for sp_ in sps:
        print(f"trees: stream {len(sp_)} pts from (u,v)=({sp_[0, 0]:.0f},{sp_[0, 1]:.0f}) to ({sp_[-1, 0]:.0f},{sp_[-1, 1]:.0f}) bearing {bearing(sp_[0, 0], sp_[0, 1]):.0f}..{bearing(sp_[-1, 0], sp_[-1, 1]):.0f}", flush=True)

    # hazelnut orchards: 5 x 5 m grids on gentle, non-wooded, not-south-facing ground
    orch = []; fail = {}
    for stage in range(5):                                                      # strict first; widen the bearing / radius band and relax visibility and stream distance until >= 3 sites exist
        tries = 0
        marg, rmax, hid, sdist, sep = 14 + 12 * stage, 1300 + 500 * stage, 0.5 - 0.08 * stage, 40 - 8 * stage, 100 - 12 * stage
        while len(orch) < 9 and tries < 6000:
            tries += 1
            r = rng.uniform(230 - 20 * stage, rmax); th = math.radians(rng.uniform(G.wb[0] - marg, G.wb[1] + marg))
            u0, v0 = r * math.cos(th) + G.cam[0], r * math.sin(th) + G.cam[1]
            rot = rng.uniform(-0.6, 0.6); nu_, nv_ = int(rng.integers(10, 26)), int(rng.integers(8, 20))
            ca, sa = math.cos(rot), math.sin(rot)
            ii, jj = np.meshgrid(np.arange(nu_), np.arange(nv_), indexing="ij")
            U = u0 + ii.ravel() * 5.0 * ca - jj.ravel() * 5.0 * sa; V = v0 + ii.ravel() * 5.0 * sa + jj.ravel() * 5.0 * ca
            bl = blocked(U, V, B)
            why = "hidden" if G.visible(U, V, 4.0, 0.2).mean() < hid else "blocked" if bl.mean() > 0.15 else "wood" if G.wood(U, V).mean() > 0.3 else "slope" if np.percentile(G.slope(U, V)[0], 90) > 0.22 else "south" if G.south(U, V).mean() > 0.6 else None
            fail[why] = fail.get(why, 0) + 1
            if why or any(np.hypot(u0 - o[0], v0 - o[1]) < sep for o in orch) or any(np.min(np.hypot(sp_[:, 0] - u0, sp_[:, 1] - v0)) < sdist for sp_ in sps):
                continue
            orch.append((u0, v0, U[~bl], V[~bl]))
        if len(orch) >= 3:
            break
    assert len(orch) >= 3, f"only {len(orch)} orchard sites {fail}"
    for (_, _, U, V) in orch:
        vm = G.visible(U, V, 4.0, 0.2)
        for u, v in zip(U[vm], V[vm]):
            items.append(("hazel", u + rng.normal(0, 0.25), v + rng.normal(0, 0.25), rng.uniform(0.85, 1.15) * rng.choice([1.0, 1.0, 0.8])))
    n_haz = len(items) - n_wood - n_pop
    for (u0, v0, U, V) in orch:
        print(f"trees: orchard at (u,v)=({u0:.0f},{v0:.0f}) d {math.hypot(u0 - G.cam[0], v0 - G.cam[1]):.0f} m bearing {bearing(u0, v0):.0f}  {len(U)} trees", flush=True)

    # walnuts by the house and hedgerows along contour field boundaries and the meadow edge
    items += [("walnut", cu0 + 14.0, cv0 + 19.0, 1.0), ("walnut", cu0 - 8.0, cv0 + 27.0, 0.88)]      # farmstead walnuts on the cedar knoll, right of the cedar
    def hedge_line(p0, d0, length, curl, step=4.6, standard_every=11):
        p = np.array(p0, float); d = np.array(d0, float)
        for i in range(int(length / step)):
            if rng.random() < 0.10:
                p = p + d * step; continue                                       # gaps
            if not blocked(p[0], p[1], B) and CONE[0] < bearing(p[0], p[1]) < CONE[1] and 50 < p[0] < 2200 and G.visible(p[0], p[1], 4.0):
                if i % standard_every == 5:
                    items.append((rng.choice(["oak", "hornbeam"]), p[0], p[1], rng.uniform(0.40, 0.58)))
                else:
                    items.append(("hedge", p[0] + rng.normal(0, 0.4), p[1] + rng.normal(0, 0.4), rng.uniform(0.8, 1.3)))
            p = p + d * step
            sl, gu, gv = G.slope(p[0], p[1])                                     # follow the contour (perpendicular to the fall line)
            cd = np.array([-gv, gu]) / max(float(np.hypot(gu, gv)), 1e-6)
            if np.dot(cd, d) < 0:
                cd = -cd
            d = (d + 0.25 * (cd if float(sl) > 0.03 else d) + rng.normal(0, curl, 2)); d /= np.linalg.norm(d)
    n_h0 = len(items)
    for k_ in range(60):
        r = rng.uniform(220, 1200); th = math.radians(rng.uniform(G.wb[0] - 10, G.wb[1] + 10))
        hedge_line((r * math.cos(th) + G.cam[0], r * math.sin(th) + G.cam[1]), (math.cos(rng.uniform(0, 6.3)), math.sin(rng.uniform(0, 6.3))), rng.uniform(140, 420), 0.05)
    for (a, b) in (((48.0, -330.0), (48.0, -70.0)), ((48.0, 90.0), (48.0, 300.0))):                # meadow edge in front of the vines
        hedge_line(a, (0.0, 1.0), b[1] - a[1], 0.0, 6.0, 10 ** 6)
    n_hedge = len(items) - n_h0
    assert len(items) > 1500, len(items)

    # ---- keep the vista clear: drop trees whose crown covers > 2 % of the aperture from either camera, near trees over the central part of the view above the horizon, then thin until <= 8 % above the horizon
    aps = apertures(B, x0, [(x0 - G.cam[0], G.cam[1], G.eye), WALK])
    IT = np.array([(u, v) for (_, u, v, _) in items]); ZB = G.z(IT[:, 0], IT[:, 1])
    HH = np.array([TG.SP[k]["H"] * sc for (k, _, _, sc) in items]); WW = np.array([TG.SP[k]["H"] * TG.SP[k]["W"] * sc for (k, _, _, sc) in items])
    keep_i = np.ones(len(items), bool)
    for ap in aps:
        keep_i &= cover(ap, IT[:, 0], IT[:, 1], ZB, HH, WW) <= MAX_ONE
        d_ = np.hypot(IT[:, 0] - ap["cam"][0], IT[:, 1] - ap["cam"][1]); b_ = np.degrees(np.arctan2(IT[:, 1] - ap["cam"][1], IT[:, 0] - ap["cam"][0]))
        third = (ap["b"][1] - ap["b"][0]) / 3
        central = (b_ > ap["b"][0] + third) & (b_ < ap["b"][1] - third)
        keep_i &= ~((d_ < 400.0) & central & (np.degrees(np.arctan2(ZB + HH - ap["eye"], d_)) > 0.0))
    for _ in range(100000):
        tot = [cover(ap, IT[keep_i, 0], IT[keep_i, 1], ZB[keep_i], HH[keep_i], WW[keep_i], above=True).sum() for ap in aps]
        if max(tot) <= MAX_ABOVE - CEDAR_MAX_ABOVE:
            break
        idx = np.where(keep_i)[0]
        worst = max(range(len(aps)), key=lambda i: tot[i])
        keep_i[idx[int(np.argmax(cover(aps[worst], IT[idx, 0], IT[idx, 1], ZB[idx], HH[idx], WW[idx], above=True)))]] = False
    assert max(tot) <= MAX_ABOVE, tot
    print(f"trees: view-cone filter kept {keep_i.sum()} of {len(items)}; above-horizon aperture coverage {tot[0] * 100:.1f} % (camera) {tot[1] * 100:.1f} % (walk centre) + cedar", flush=True)
    items = [it for it, k_ in zip(items, keep_i) if k_]

    # ---- instances: one geometry-nodes "instance on points" object per (species, LOD)
    cam_u, cam_v = G.cam
    pts = {}
    for idx, (k, u, v, sc) in enumerate(items):
        d = math.hypot(u - cam_u, v - cam_v)
        lod = 0 if (not TREE_LOD or d < Q["lod"][0]) else (1 if d < Q["lod"][1] else 2)
        z = float(G.z(u, v)) - 0.25 * sc
        lean = rng.normal(0, 0.035 if k != "hedge" else 0.02, 2) * (1.6 if k in ("oak", "walnut") else 1.0)
        asp = np.exp(rng.normal(0, 0.06, 2)); sgn = rng.choice([-1.0, 1.0])
        sv = (sc * asp[0] * sgn, sc * asp[0] * asp[1] / asp[0] * 1.0, sc * np.exp(rng.normal(0, 0.05)))
        pts.setdefault((k, lod), []).append((x0 - u, v, z, lean[0], lean[1], rng.uniform(0, 6.2832), *sv, int(rng.integers(0, NV))))
    n = {0: 0, 1: 0, 2: 0}
    for (k, lod), P in pts.items():
        P = np.array(P, np.float32)
        assert np.isfinite(P).all() and (np.abs(P[:, 6:9]) > 0.2).all() and (np.abs(P[:, 6:9]) < 2.5).all(), (k, lod)
        coll = bpy.data.collections.new(f"TreeVariants_{k}_{lod}")                    # not linked to the scene: only the node group instances it
        for j in range(NV):
            coll.objects.link(bpy.data.objects.new(f"TreeVar_{k}{j}_{lod}", protos[k][j][lod]))
        pm = bpy.data.meshes.new(f"TreePts_{k}_{lod}")
        pm.vertices.add(len(P)); pm.vertices.foreach_set("co", P[:, :3].ravel())
        at = pm.attributes.new("rot", "FLOAT_VECTOR", "POINT"); at.data.foreach_set("vector", P[:, [3, 4, 5]].ravel())
        at = pm.attributes.new("sv", "FLOAT_VECTOR", "POINT"); at.data.foreach_set("vector", P[:, 6:9].ravel())
        at = pm.attributes.new("variant", "INT", "POINT"); at.data.foreach_set("value", P[:, 9].astype(np.int32))
        o = B.new_obj(f"Tree_{k}_{lod}", pm, room)
        gn_instance(o, coll)
        n[lod] += len(P)

    # ---- hero cedar on the crest: off (2026-12-20, user: too big and clearly not real; the far trees and the town stay in view)
    if HERO_CEDAR:
        u, v = cu0, cv0
        z = float(G.z(u, v)) - 0.4
        acc = TG.build_cedar(np.random.default_rng(11), 25.0, qual | dict(cedar_card=Q["cedar_card"], cedar_dens=Q["cedar_dens"]), heights["cedar"], BARK["cedar"][1])
        Vc = np.concatenate(acc.V)
        assert 23.0 < Vc[:, 2].max() < 27.5 and np.isfinite(Vc).all(), (Vc[:, 2].max(), "hero cedar height")
        me = to_mesh("CedarHero", acc)
        me.materials.append(barkm["cedar"]); me.materials.append(cedar_leaf); me.materials.append(cedar_blob)
        B.new_obj("CedarHero", me, room, (x0 - u, v, z), (0.04, -0.035, 0.7))      # trunk leans ~3 deg
    print(f"trees: {sum(n.values())} instances LOD0/1/2 = {n[0]}/{n[1]}/{n[2]}  woods {n_wood} poplars {n_pop} hazel {n_haz} ({len(orch)} orchards) hedge {n_hedge}"
          f"  + hero cedar {len(me.polygons) if HERO_CEDAR else 0} quads, {_t.time() - t0:.1f}s [{QUALITY}] peak RSS {__import__('resource').getrusage(__import__('resource').RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB")
