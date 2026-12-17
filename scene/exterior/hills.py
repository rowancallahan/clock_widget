"""Landform and far layers from the real DEM (scene/terrain/langhe_dem.npz): `--ext hills`.

Observer = La Morra ridge knoll (DEM centre 44.64155 N 7.93264 E, 500 m). One polar mesh (0.5 m .. 20 km, bearing -90..+110 deg
from the window normal, finest in the view) carries ground and the Langhe ridgelines to 20 km; no Alps (scene-ext-alps owns the skyline above ~20 km).
  * relief: heights below 1000 m are stretched x1.3 about 200 m (Langhe only; the Alps keep their real height)
  * colour from slope/aspect: vineyards on south slopes, woods on north/steep slopes, fields (hay/maize) in the valleys;
    alpine pasture/rock above 1700/2300 m, snow only above ~3000 m (July)
  * earth curvature with refraction k=0.13, aerial perspective via B.hazify
REPLACES built-ins: object "Terrain" (near mesh + its vineyard shader) and "Alps_Hills0-2", "Alps_Range" (deleted).
REMOVES VineRows too (vineyard.py replaces it). RE-SEATS (not removed): Cedar, Tree_* are moved vertically onto the new ground.

terrain_height(x, y): ground z (room-local, same frame as B.new_obj(..., room)) at room-local x, y (numpy arrays ok; -x is out of the
window). Valid after apply(); near the house it equals the built-in HOUSE_Z so walls still meet the ground.
slope_aspect(x, y) -> (slope = rise/run, south = +1 on a south-facing slope .. -1 north-facing) for other modules.
"""
import math, os, sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "terrain"))
import dem  # noqa: E402

R_EARTH, K_REF = 6371000.0, 0.13
QUALITY = os.environ.get("EXT_QUALITY", "preview")      # "final": 2.5x denser mesh, 4k textures, 3x micro-relief, true (Cycles) displacement
assert QUALITY in ("preview", "final"), QUALITY
FIN = QUALITY == "final"
GROUND_TEX = {"grass": "aerial_grass_rock", "wood": "forest_floor"}   # Poly Haven, CC0
EXAG, BASE = 1.3, 200.0
RMAX = 20000.0                          # mesh ends here: the Alps skyline (>20 km) belongs to the alps module
DROP = 38.0                             # m the near ground is lowered over 12..82 m from the house (ridge-crest cascina)                 # Langhe relief stretch about BASE m a.s.l.


def _ex2(h):
    """Stretch Langhe relief x1.3 about 200 m; the Alps (>1600 m) keep their real height."""
    h = np.asarray(h, float)
    w = np.clip((h - 900.0) / 700.0, 0, 1)
    w = w * w * (3 - 2 * w)
    hi = h + 0.075 * np.maximum(h - 2000.0, 0)                          # the 109 m DEM rounds off peaks (Monviso 3712 vs 3841 m)
    return (BASE + (h - BASE) * EXAG) * (1 - w) + hi * w


def _vnoise(E, N, s, seed):
    """Smooth value noise in [0,1], lattice spacing s metres (hash based, any array shape)."""
    x, y = np.asarray(E, float) / s, np.asarray(N, float) / s
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - i, y - j
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)

    def h(a, b):
        n = (a * 374761393 + b * 668265263 + seed * 1442695041) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFFFF) / float(0xFFFFFF)
    return (h(i, j) * (1 - fx) + h(i + 1, j) * fx) * (1 - fy) + (h(i, j + 1) * (1 - fx) + h(i + 1, j + 1) * fx) * fy


def apply(B, room, el, az):
    levels, center = dem.load()
    waz = math.radians(B.WALL_AZ)
    e_out = np.array([math.sin(waz), math.cos(waz)])                   # (E, N) of the window normal
    e_r = np.array([math.sin(waz + math.pi / 2), math.cos(waz + math.pi / 2)])
    wall = B.RX / 2 + B.WALL_T
    x0 = -wall
    P0 = -((B.CRATE_U + wall) * e_out + B.CRATE_V * e_r)               # room centre in ENU metres from the DEM centre (the cedar knoll)
    h_house = float(dem.sample(levels, P0[0], P0[1]))
    assert 450 < h_house < 520, h_house
    ex_house = float(_ex2(np.array(h_house)))
    cur = 1.0 / (2 * R_EARTH / (1 - K_REF))

    def enu(x, y):
        out = -np.asarray(x, float)
        v = np.asarray(y, float)
        return P0[0] + out * e_out[0] + v * e_r[0], P0[1] + out * e_out[1] + v * e_r[1], np.hypot(out, v)

    def raw_h(E, N):
        return dem.sample(levels, E, N)

    def height_enu(E, N, d, micro=True):
        h = raw_h(E, N)
        # fractal detail below the DEM pixel (13.6 m near, 54-109 m far), amplitude grows gently with distance
        amp = np.clip(0.8 + d / 1500.0, 0.8, 14.0) * np.clip(1.0 - np.maximum(h - 1500, 0) / 1500, 0.2, 1)
        det = (_vnoise(E, N, 140.0, 1) - 0.5) * 2 * amp + (_vnoise(E, N, 47.0, 2) - 0.5) * amp + (_vnoise(E, N, 15.0, 3) - 0.5) * amp * 0.5
        far = np.clip((d - 1500.0) / 3000.0, 0, 1)                       # far terrain must not look smoothed: pixel-scale ridges and gullies
        det = det + far * ((_vnoise(E, N, 60.0, 4) - 0.5) * 9.0 + (_vnoise(E, N, 24.0, 5) - 0.5) * 4.0) * np.clip(1.0 - np.maximum(h - 1800, 0) / 800, 0.3, 1)
        near = np.clip(1.0 - d / 250.0, 0, 1) * (3.0 if FIN else 1.0)    # micro-displacement in the geometry: clods, tussocks, furrows
        det = det + micro * near * ((_vnoise(E, N, 4.0, 6) - 0.5) * 0.5 + (_vnoise(E, N, 1.1, 7) - 0.5) * 0.14 + (_vnoise(E, N, 0.3, 8) - 0.5) * 0.04)
        return _ex2(h + det) - ex_house + B.HOUSE_Z - d ** 2 * cur

    def terrain_height(x, y, micro=True):
        """micro=False drops the sub-4 m clod/tussock octaves (smooth ground for long thin objects such as vine rows)."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        E, N, d = enu(x, y)
        z = height_enu(E, N, d, micro)
        # blend to the built-in level at the house so walls, meadow edge and window sills stay where build.py put them
        w = np.clip((d - 6.0) / 40.0, 0, 1)
        w = w * w * (3 - 2 * w)
        dd = np.clip((d - 12.0) / 70.0, 0, 1)                         # the ground falls away below the sill: look down and out
        z = z - DROP * dd * dd * (3 - 2 * dd)
        return B.HOUSE_Z * (1 - w) + z * w

    def slope_aspect(x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        d_ = np.maximum(15.0, np.hypot(x, y) * 0.01)
        E, N, _ = enu(x, y)
        gE = (raw_h(E + d_, N) - raw_h(E - d_, N)) / (2 * d_) * EXAG
        gN = (raw_h(E, N + d_) - raw_h(E, N - d_)) / (2 * d_) * EXAG
        sl = np.hypot(gE, gN)
        return sl, gN / np.maximum(sl, 1e-6)                           # terrain rises to the north => faces south

    me_ = sys.modules[__name__]
    me_.terrain_height, me_.slope_aspect = terrain_height, slope_aspect

    bpy = B.bpy
    for o in list(bpy.data.objects):                                    # built-ins this module replaces
        if o.name == "Terrain" or o.name.startswith(("Alps_Hills", "Alps_Range")):
            bpy.data.objects.remove(o, do_unlink=True)
    for o in bpy.data.objects:                                          # built-ins re-seated onto the new ground
        if o.parent == room and (o.name == "Cedar" or o.name.startswith("Tree_")) and o.type == "EMPTY":
            x, y = o.location.x, o.location.y
            o.location.z += float(terrain_height(x, y, micro=False)) - float(B.terrain_h(x0 - x, y))
    vr = bpy.data.objects.get("VineRows")
    if vr is not None:   # hidden: the vineyard module replaces the built-in rows
        bpy.data.objects.remove(vr, do_unlink=True)
    if False:
        v = np.empty(len(vr.data.vertices) * 3, np.float32)
        vr.data.vertices.foreach_get("co", v)
        v = v.reshape(-1, 3)
        v[:, 2] += terrain_height(v[:, 0], v[:, 1], micro=False) - B.terrain_h(x0 - v[:, 0], v[:, 1])
        vr.data.vertices.foreach_set("co", v.ravel())
        vr.data.update()

    # ---- polar mesh: rows = radius from the window wall (u), cols = bearing from the window normal
    r = [0.5]
    while r[-1] < RMAX:
        r.append(r[-1] + (min(r[-1] * 0.0100, 40.0) if r[-1] < 1000 else min(r[-1] * 0.0058, 110.0)) / (2.0 if FIN else 1.0))
    r = np.array(r)
    th = np.radians(np.concatenate([np.arange(-90, -50, 0.5), np.arange(-50, 40, 0.04 if FIN else 0.1), np.arange(40, 110.01, 0.5)]))
    RR, TH = np.meshgrid(r, th, indexing="ij")
    U, V = RR * np.cos(TH), RR * np.sin(TH)                              # outward from the wall, lateral
    X = x0 - U
    Z = terrain_height(X, V)
    E, N, D = enu(X, V)
    hh = raw_h(E, N)
    sl, south = slope_aspect(X, V)
    ny, nx = Z.shape
    print(f"hills: {ny}x{nx} = {ny * nx / 1e6:.2f} M verts, Z {Z.min():.0f}..{Z.max():.0f} m")

    # ---- land cover from slope / aspect / elevation (linear sRGB-ish albedos)
    n1, n2, n3 = _vnoise(E, N, 450.0, 11), _vnoise(E, N, 110.0, 12), _vnoise(E, N, 22.0, 13)
    parcel = _vnoise(E, N, 90.0, 14)
    low = np.clip((520 - hh) / 120, 0, 1)                                # Langhe zone
    flat = np.clip(1 - sl / 0.10, 0, 1)                                  # valley floors, ridge tops
    vine_ok = np.clip((south - 0.0) / 0.5, 0, 1) * np.clip((sl - 0.04) / 0.06, 0, 1) * np.clip(1 - (sl - 0.30) / 0.15, 0, 1) * low * np.clip((n1 - 0.30) / 0.2, 0, 1)
    wood = np.clip(np.clip((-south + 0.1) / 0.5, 0, 1) * np.clip((sl - 0.06) / 0.08, 0, 1) + np.clip((sl - 0.30) / 0.15, 0, 1) + 0.9 * np.clip((n1 - 0.78) / 0.1, 0, 1), 0, 1)
    wood = np.clip(wood * (0.75 + 0.5 * n2), 0, 1)
    wood = np.maximum(wood, np.clip((hh - 600) / 400, 0, 1) * np.clip((1750 - hh) / 250, 0, 1))
    c_green, c_hay, c_maize, c_till = (np.array(c) for c in ([0.040, 0.075, 0.012], [0.150, 0.115, 0.040], [0.050, 0.090, 0.014], [0.125, 0.090, 0.050]))
    st = lambda x, a_, b_: np.clip((x - a_) / (b_ - a_), 0, 1)          # soft step: no jagged parcel edges on the mesh
    w_hay, w_maize, w_till = (1 - st(parcel, 0.28, 0.38)) * np.clip(D / 400.0 - 0.1, 0, 1), st(parcel, 0.28, 0.38) * (1 - st(parcel, 0.50, 0.60)), st(parcel, 0.64, 0.70) * (1 - st(parcel, 0.76, 0.82))
    w_green = 1 - w_hay - w_maize - w_till
    fc = c_hay * w_hay[..., None] + c_maize * w_maize[..., None] + c_till * w_till[..., None] + c_green * w_green[..., None]
    vine_c = np.array([0.085, 0.105, 0.032]) * (0.8 + 0.4 * n3[..., None]) * 1.0 + np.array([0.04, 0.03, 0.01]) * (parcel[..., None] > 0.5)
    col = fc * (0.85 + 0.3 * n3[..., None])
    col = col * (1 - vine_ok[..., None]) + vine_c * vine_ok[..., None]
    wood_c = np.array([0.026, 0.045, 0.017]) * (0.7 + 0.6 * n3[..., None])
    col = col * (1 - wood[..., None]) + wood_c * wood[..., None]
    alp = np.clip((hh - 1700) / 500, 0, 1)[..., None]
    col = col * (1 - alp) + np.array([0.10, 0.105, 0.05]) * alp
    rock = np.clip((hh - 2200) / 500, 0, 1) * np.clip(0.35 + sl * 1.2, 0, 1)
    col = col * (1 - rock[..., None]) + np.array([0.15, 0.135, 0.12]) * rock[..., None]
    # July snow: only above ~3000 m, patchy, more on north slopes and flats
    snow = np.clip((hh - 3000) / 350, 0, 1) * np.clip(0.55 + 0.5 * (-south) + 0.6 * (n2 - 0.5) - sl * 0.25, 0, 1)
    snow = np.clip(snow * 1.4, 0, 1)
    assert not (snow[hh < 2950] > 1e-6).any(), "snow below 2950 m"
    col = col * (1 - snow[..., None]) + np.array([0.60, 0.63, 0.70]) * snow[..., None]
    col = col * (0.93 + 0.14 * n2[..., None])
    print(f"cover: vine {vine_ok.mean():.2f} wood {wood.mean():.2f} snow-px {(snow > 0.3).mean():.4f}; peak {hh.max():.0f} m")

    # ---- mesh (foreach_set, no python lists)
    me = bpy.data.meshes.new("Hills")
    idx = np.arange(ny * nx).reshape(ny, nx)
    quad = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    me.vertices.add(ny * nx)
    me.vertices.foreach_set("co", np.stack([X, V, Z], -1).astype(np.float32).ravel())
    me.loops.add(len(quad) * 4)
    me.polygons.add(len(quad))
    me.loops.foreach_set("vertex_index", quad.ravel().astype(np.int32))
    me.polygons.foreach_set("loop_start", (np.arange(len(quad)) * 4).astype(np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(quad), 4, np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(quad), bool))
    me.update(calc_edges=True)
    attr = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", np.concatenate([col.reshape(-1, 3), np.ones((ny * nx, 1))], -1).astype(np.float32).ravel())
    ca = me.color_attributes.new("Cover", "FLOAT_COLOR", "POINT")        # R = wood weight, G = bare rock/alpine, B = snow
    ca.data.foreach_set("color", np.concatenate([np.stack([wood, np.maximum(rock, alp[..., 0]), snow], -1).reshape(-1, 3), np.ones((ny * nx, 1))], -1).astype(np.float32).ravel())
    o = B.new_obj("Hills", me, room)
    m = bpy.data.materials.new("Hills")
    m.use_nodes = True
    bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = 0.95
    bs.inputs["Specular IOR Level"].default_value = 0.0
    at = m.node_tree.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "Col"
    nt = m.node_tree
    N_ = nt.nodes.new
    tc, cam = N_("ShaderNodeTexCoord"), N_("ShaderNodeCameraData")
    n1, n2 = N_("ShaderNodeTexNoise"), N_("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value, n1.inputs["Detail"].default_value = 1.3, 8.0
    n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value = 0.12, 4.0
    for n_ in (n1, n2):
        nt.links.new(tc.outputs["Object"], n_.inputs["Vector"])
    mr = N_("ShaderNodeMapRange")                                        # detail fades out with distance (no moire)
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 60.0, 700.0
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], mr.inputs["Value"])
    lum = N_("ShaderNodeMix"); lum.data_type = "FLOAT"
    nt.links.new(n1.outputs["Fac"], lum.inputs["A"]); nt.links.new(n2.outputs["Fac"], lum.inputs["B"]); lum.inputs["Factor"].default_value = 0.4
    gain = N_("ShaderNodeMath"); gain.operation = "MULTIPLY_ADD"; gain.inputs[1].default_value, gain.inputs[2].default_value = 1.1, 0.45
    nt.links.new(lum.outputs["Result"], gain.inputs[0])
    mx = N_("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"
    nt.links.new(mr.outputs["Result"], mx.inputs["Factor"]); nt.links.new(at.outputs["Color"], mx.inputs["A"]); nt.links.new(gain.outputs["Value"], mx.inputs["B"])
    # real ground photo scans (Poly Haven, CC0), box-projected on object coords; luminance normalised so the vertex albedo keeps the colour
    ca_n = N_("ShaderNodeAttribute"); ca_n.attribute_name = "Cover"

    def scan(key, size):
        mp = B.fetch.fetch_texture(GROUND_TEX[key], "final" if FIN else "draft")
        out = {}
        for k_, cs in (("Diffuse", "sRGB"), ("nor_gl", "Non-Color")):
            mpn = N_("ShaderNodeMapping"); mpn.inputs["Scale"].default_value = (1 / size,) * 3
            nt.links.new(tc.outputs["Object"], mpn.inputs["Vector"])
            im = N_("ShaderNodeTexImage"); im.image = bpy.data.images.load(mp[k_], check_existing=True); im.image.colorspace_settings.name = cs
            im.projection, im.projection_blend = "BOX", 0.25
            nt.links.new(mpn.outputs["Vector"], im.inputs["Vector"])
            out[k_] = im
        return out
    g_ = scan("grass", 3.0)
    w_ = scan("wood", 3.0)
    tmix = N_("ShaderNodeMix"); tmix.data_type = "RGBA"
    sep = N_("ShaderNodeSeparateColor")
    nt.links.new(ca_n.outputs["Color"], sep.inputs["Color"]); nt.links.new(sep.outputs["Red"], tmix.inputs["Factor"])
    nt.links.new(g_["Diffuse"].outputs["Color"], tmix.inputs["A"]); nt.links.new(w_["Diffuse"].outputs["Color"], tmix.inputs["B"])
    tcol = N_("ShaderNodeMix"); tcol.data_type = "RGBA"; tcol.blend_type = "MULTIPLY"
    tcol.inputs["Factor"].default_value = 1.0
    nt.links.new(mx.outputs["Result"], tcol.inputs["A"]); gs = N_("ShaderNodeVectorMath"); gs.operation = "SCALE"; gs.inputs["Scale"].default_value = 2.6   # scans average ~0.3: restore the vertex albedo
    nt.links.new(tmix.outputs["Result"], gs.inputs[0]); nt.links.new(gs.outputs["Vector"], tcol.inputs["B"])
    tfade = N_("ShaderNodeMapRange"); tfade.inputs["From Min"].default_value, tfade.inputs["From Max"].default_value = 30.0, 350.0
    tfade.inputs["To Min"].default_value, tfade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cam.outputs["View Distance"], tfade.inputs["Value"])
    tcol2 = N_("ShaderNodeMix"); tcol2.data_type = "RGBA"                  # texture only near the camera, plain vertex colour beyond
    nt.links.new(tfade.outputs["Result"], tcol2.inputs["Factor"]); nt.links.new(mx.outputs["Result"], tcol2.inputs["A"]); nt.links.new(tcol.outputs["Result"], tcol2.inputs["B"])
    nt.links.new(tcol2.outputs["Result"], bs.inputs["Base Color"])
    nmix = N_("ShaderNodeMix"); nmix.data_type = "RGBA"
    nt.links.new(sep.outputs["Red"], nmix.inputs["Factor"]); nt.links.new(g_["nor_gl"].outputs["Color"], nmix.inputs["A"]); nt.links.new(w_["nor_gl"].outputs["Color"], nmix.inputs["B"])
    nm = N_("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.8
    nt.links.new(nmix.outputs["Result"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bs.inputs["Normal"])
    if FIN:                                                              # true displacement on the dense mesh, from the scan-independent noise
        m.displacement_method = "BOTH"
        dn = N_("ShaderNodeDisplacement"); dn.inputs["Scale"].default_value, dn.inputs["Midlevel"].default_value = 0.35, 0.5
        nt.links.new(n1.outputs["Fac"], dn.inputs["Height"]); nt.links.new(dn.outputs["Displacement"], nt.nodes["Material Output"].inputs["Displacement"])
    o.data.materials.append(m)
    B.hazify(m, float(os.environ.get("HILLS_HAZE_L", 50000.0)), cap=0.88)
    return o
