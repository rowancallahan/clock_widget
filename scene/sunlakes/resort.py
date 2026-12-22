"""The Sun Lakes resort around the photo camera, all of it outside the photo frame: more lawn, a loop road, a row of cabins, shade trees, the reed shore.

    import resort; resort.apply(S, cam, zf, season, cabin_objs)      (build.py, after veg, ground and cabin, before sky_tod)

Reference: ref/Cabins_5148.jpg (this shore from across the lake: small putty-walled cabins with terracotta roofs in a row on mown lawn, cottonwoods, willows, a
few bare trees in April, a reed fringe). Layout is plausible, not surveyed. Everything is given in the camera ground frame (CGF: u right, v forward, metres).
  lawn_sd, road_sd   signed distances (> 0 inside) used by ground.py's material and scatter
  lawn tiles         0.6 m mats of mown blades (veg's blade material), instanced on the lawn outside the wedge that veg_lawn fills, out to R_BLADES
  cabins             the photo cabin's meshes (cabin.py), linked copies
  trees              linked copies of veg's trees and their instanced leaves, turned and scaled
  reeds              veg's far reed clumps along the rest of the shore
Asserted: no copy (trees with their leaf points included) projects into the photo frame, and no copied tree or cabin shades the lawn in view under the photo sun.
"""
import math
import numpy as np
import bpy
from mathutils import Matrix, Vector

R_BLADES, TILE = 62.0, 0.60
CABINS = [(-31.0, 1.0, 4.0), (-50.0, -3.0, -6.0), (31.0, -16.0, 9.0), (50.0, -19.0, 2.0), (70.0, -17.0, -5.0)]   # u, v of the wall corner, extra turn (deg)
TREES = [   # source, u, v, scale xy, scale z, turn (deg)
    ("VegWillowRight", -58, -24, 1.7, 2.1, 40), ("VegWillowRight", -30, -31, 1.5, 1.9, 160), ("VegOldCottonwood", 14, -24, 0.95, 0.95, 120), ("VegWillowRight", 40, -36, 1.8, 2.2, 250),
    ("VegOldCottonwood", 63, -33, 0.9, 1.0, 30), ("VegWillowRight", 84, -22, 1.6, 2.0, 80), ("VegWillowRight", -80, -12, 1.8, 2.3, 300), ("VegOldCottonwood", -46, -52, 1.05, 1.0, 210),
    ("VegWillowRight", 8, -62, 1.7, 2.3, 10), ("VegWillowRight", 58, -66, 1.5, 2.2, 190), ("VegWillowRight", -22, -70, 1.9, 2.2, 95), ("VegWillowRight", 100, -48, 1.8, 2.3, 140),
    ("VegWillowRight", 30, -80, 0.55, 3.0, 20), ("VegWillowRight", 35, -81, 0.5, 2.8, 110), ("VegWillowRight", 40.5, -82, 0.55, 3.1, 230), ("VegWillowRight", -64, -76, 0.55, 3.0, 320),   # Lombardy poplars
    ("VegShrubRight", 52, 18, 1.2, 1.0, 60), ("VegWillowLeft", 66, 20, 1.6, 1.5, 200), ("VegWillowRight", 78, 14, 1.2, 1.4, 20), ("VegShrubRight", -58, 26, 1.3, 1.1, 170), ("VegWillowLeft", -76, 22, 1.5, 1.6, 40)]


# ---------------------------------------------------------------- layout fields
def to_world(cam, u, v):
    h = math.radians(cam.heading); return cam.x + u * math.cos(h) + v * math.sin(h), cam.y - u * math.sin(h) + v * math.cos(h)


def drift(u, v, L, seed):
    """Smooth 0..1 field with patches of size ~L (m)."""
    rng = np.random.default_rng(seed); s = 0
    for _ in range(7):
        a, k, p = rng.uniform(0, 2 * np.pi), 2 * np.pi / (L * rng.uniform(1.2, 4.0)), rng.uniform(0, 2 * np.pi); s = s + np.sin(k * (np.cos(a) * u + np.sin(a) * v) + p)
    return np.clip(0.45 + s / 5.0, 0, 1)


def lawn_sd(u, v, z):
    """Mown lawn: from the reed front (veg_common.front_line, continued along the shore) back to an uneven far edge ~95 m behind the camera, ~125 m to either side."""
    import veg_common as C
    w = 6 * np.sin(u / 23.0 + 1) + 4 * np.sin(u / 9.0) + 1.5 * np.sin(u / 3.1); w2 = 5 * np.sin(v / 17.0) + 2 * np.sin(v / 5.0)
    return np.minimum.reduce([(z - 0.62) * 8, -C.front_dist(u, v), v + 96 + w, 128 + w2 - np.abs(u)])


def road_sd(u, v):
    """5.2 m wide loop road behind the cabins."""
    c = -45 + 5 * np.sin(u / 37.0 + 0.6) + 0.0009 * u * u * np.sign(-1); s = 5 / 37.0 * np.cos(u / 37.0 + 0.6) - 0.0018 * u
    return np.minimum(2.6 - np.abs(v - c) / np.sqrt(1 + s * s), 170 - np.abs(u))


def visible(u, v, margin=1.0):
    """In (or within `margin` of) the photo camera's horizontal wedge."""
    return (v > -0.5) & (np.abs(u) < 0.605 * np.maximum(v, 0) + margin)


# ---------------------------------------------------------------- lawn mats
def lawn(S, cam, zf, season, blocks, foots):
    """blocks: (u, v, radius) kept free (tree bases); foots: ground-plan points (world) of the cabins, whose hulls are kept free."""
    from scipy.spatial import Delaunay
    import ground, veg_common as C
    m = bpy.data.materials["VegBlade_" + season]; coll = C.coll("ResortLawn"); pc = C.proto_coll("ResortTurf", coll); rng = np.random.default_rng(5)
    for i in range(6):
        n = 4200; base = np.stack([rng.uniform(-0.5, 0.5, n) * TILE * 1.15, rng.uniform(-0.5, 0.5, n) * TILE * 1.15, np.full(n, -0.012)], 1)
        V, F, r = ground.ribbons(base, rng.uniform(0, 2 * np.pi, n), rng.uniform(0.03, 0.065, n), rng.uniform(0.0035, 0.0055, n), rng.uniform(0.4, 1.2, n), rng, 4)
        me = C.mesh_from(f"ResortTurf{i}", V, F, {"bu": ("POINT", np.tile(np.repeat(np.linspace(0, 1, 4), 2), n)), "rnd": ("POINT", r), "dry": ("POINT", np.zeros(len(V)))}); me.materials.append(m); C.obj(me.name, me, pc).location = (0, 0, -500)
    C.exclude(pc)
    g = np.arange(-R_BLADES, R_BLADES, TILE); u, v = (a.ravel() for a in np.meshgrid(g, g)); u, v = u + rng.uniform(-0.07, 0.07, len(u)), v + rng.uniform(-0.07, 0.07, len(u))
    x, y = to_world(cam, u, v); z = zf(x, y); r = np.hypot(u, v)
    veg = (v > -2.5) & (v < 26) & (np.abs(u) < 1.2 + 0.78 * np.maximum(v, 0)) | (r < 2.2)          # veg_lawn's own blades
    ok = (lawn_sd(u, v, z) > 0.3) & (road_sd(u, v) < -0.9) & ~veg & (r < R_BLADES) & (rng.random(len(u)) < np.clip((R_BLADES - r) / 14, 0, 1))
    ok &= C.front_dist(u, v) < -0.4                                                              # not in the reeds
    for bu, bv, rad in blocks:
        ok &= np.hypot(u - bu, v - bv) > rad
    for q in foots:
        ok &= Delaunay(q[:, :2]).find_simplex(np.stack([x, y], 1)) < 0
    import cabin
    k = ok; n = int(k.sum()); go = cabin.ground_objs(S); down = Vector((0, 0, -1))             # on the meshes as built (their cells are up to 0.7 m here), highest of 5 points: no mat is buried
    H = np.array([[cabin._hit(go, Vector((a + p, b + q, 60.0)), down).z for p, q in ((0, 0), (0.25, 0), (-0.25, 0), (0, 0.25), (0, -0.25))] for a, b in zip(x[k], y[k])])
    z[k] = 0.5 * H.mean(1) + 0.5 * H.max(1); N = np.stack([(H[:, 2] - H[:, 1]) / 0.5, (H[:, 4] - H[:, 3]) / 0.5, np.ones(n)], 1); rot = np.stack([np.arctan(-N[:, 1]), np.arctan(N[:, 0]), rng.integers(0, 4, n) * np.pi / 2 + rng.normal(0, 0.1, n)], 1)
    C.instancer("ResortLawnTiles", pc, coll, np.stack([x, y, z + 0.012], 1)[k], rng.integers(0, 6, n), rot, np.ones((n, 3)) * rng.uniform(0.9, 1.15, (n, 1)))
    return n


# ---------------------------------------------------------------- linked copies
def _copy(S, objs, M, tag):
    """Linked copies of objs (world matrix M @ own); returns them."""
    out = []
    for o in objs:
        k = o.copy(); k.name = f"Resort_{tag}_{o.name}"; k.parent = None; S.collection.objects.link(k); k.matrix_world = M @ o.matrix_world; out.append(k)
    return out


def thin_leaves(o, keep=3):
    """Leaf-point mesh of a far copy: every `keep`-th shoot, each larger so that the leaf area stays (memory: Cycles needs ~1 kB per instance)."""
    name = f"Resort_{o.data.name}"
    if name in bpy.data.meshes:
        return bpy.data.meshes[name]
    n = len(o.data.vertices); k = np.arange(0, n, keep); me = bpy.data.meshes.new(name); me.vertices.add(len(k))
    for a in [a for a in o.data.attributes if not a.name.startswith(".")]:   # leading dot: editor selection state
        f, w = ("vector", 3) if a.data_type == "FLOAT_VECTOR" else ("value", 1); assert a.domain == "POINT" and a.data_type in ("FLOAT_VECTOR", "FLOAT", "INT"), (a.name, a.data_type)
        x = np.empty(n * w, np.int32 if a.data_type == "INT" else np.float32); a.data.foreach_get(f, x); x = x.reshape(n, w)[k] * (math.sqrt(keep) if a.name == "scl" else 1)
        (me.attributes.get(a.name) or me.attributes.new(a.name, a.data_type, "POINT")).data.foreach_set(f, x.astype(np.int32 if a.data_type == "INT" else np.float32).ravel())
    return me


def _points(o):
    V = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", V); A = np.array(o.matrix_world); return V.reshape(-1, 3) @ A[:3, :3].T + A[:3, 3]


def clear_of_frame(c, cam, sv, objs, tag):
    """No vertex in the photo frame; no shadow on lawn that the photo shows (the ground plane at the camera's foot)."""
    W = np.array(c.matrix_world.inverted()); f = c.data.lens / c.data.sensor_width * 1280
    for o in objs:
        P = _points(o); q = P @ W[:3, :3].T + W[:3, 3]; d = np.maximum(-q[:, 2], 1e-3); px, py = 640 + f * q[:, 0] / d, 426.5 - f * q[:, 1] / d
        bad = (q[:, 2] < 0) & (px > -6) & (px < 1286) & (py > -6) & (py < 859); assert not bad.any(), (tag, "in the photo frame", int(bad.sum()))
        t = (P[:, 2] - cam.foot) / sv[2]; u, v = cam.world_to_cgf(P[:, 0] - sv[0] * t, P[:, 1] - sv[1] * t); sh = visible(u, v, 0.3) & (v > 2) & (v < 25)
        assert not sh.any(), (tag, "shades the lawn in view", int(sh.sum()))


def reeds(S, cam, zf, season):
    import veg_common as C
    src = bpy.data.collections["VegReedProtos"]; far = [i for i, o in enumerate(src.objects) if int(o.name[12:14]) >= 13]; assert len(far) == 6, far
    rng = np.random.default_rng(9); n = 260000; u, v = rng.uniform(-95, 95, n), rng.uniform(5, 85, n); x, y = to_world(cam, u, v); z = zf(x, y)
    veg = (u > -14.5) & (u < 14.5) & (v < 40)
    ok = (z > 0.02) & (z < 2.1) & (C.front_dist(u, v) > 0.3) & ~veg & ~visible(u, v, 1.0) & (rng.random(n) < 0.45 + drift(u, v, 12.0, 4)); k = np.nonzero(ok)[0][:36000]; n = len(k)
    C.instancer("ResortReeds", src, C.coll("ResortShore"), np.stack([x, y, z - 0.03], 1)[k], np.array(far)[rng.integers(0, 6, n)], np.stack([rng.normal(0, 0.1, n), rng.normal(0, 0.1, n), rng.uniform(0, 6.28, n)], 1), rng.uniform(0.75, 1.15, (n, 1)) * np.ones((1, 3)))
    return n


def apply(S, c, cam, zf, season, cab, sun):
    import cabin
    a, e = (math.radians(t) for t in sun); sv = np.array([math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])
    bpy.context.view_layer.update(); blocks, foots = [], [_points(cab["Cabinskirt"])]
    O = next(iter(cab.values())).matrix_world.translation.copy(); go = cabin.ground_objs(S); foot = _points(cab["Cabinskirt"])
    for i, (u, v, turn) in enumerate(CABINS):
        x, y = to_world(cam, u, v); R = Matrix.Rotation(math.radians(turn), 4, "Z"); A = np.array(R)[:3, :3]
        q = (foot - np.array(O)) @ A.T + (x, y, 0); z = float(zf(q[:, 0], q[:, 1]).min()); M = Matrix.Translation((x, y, z)) @ R @ Matrix.Translation(-O)
        parts = [o for k, o in cab.items() if not k.startswith("CabinTable") or i % 2 == 0]; new = _copy(S, parts, M, f"cabin{i}"); bpy.context.view_layer.update(); clear_of_frame(c, cam, sv, new, f"cabin{i}")
        foots.append(q)
    for i, (src, u, v, sxy, sz, turn) in enumerate(TREES):
        o = S.objects[src]; kids = [k for k in S.objects if k.parent == o]; assert kids, src
        P = _points(o); low = P[P[:, 2] < P[:, 2].min() + 0.4].mean(0); x, y = to_world(cam, u, v); z = float(zf(np.array([x]), np.array([y]))[0])
        M = Matrix.Translation((x, y, z - 0.05)) @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Diagonal((sxy, sxy, sz, 1)) @ Matrix.Translation((-low[0], -low[1], -P[:, 2].min() - 0.15))
        new = _copy(S, [o, *kids], M, f"tree{i}")
        for k in new:
            if k.name.endswith("Leaves"): k.data = thin_leaves(k)
        bpy.context.view_layer.update(); clear_of_frame(c, cam, sv, new, f"tree{i} {src}"); blocks.append((u, v, 0.8))
    nl, nr = lawn(S, cam, zf, season, blocks, foots), reeds(S, cam, zf, season)
    print(f"resort: {len(CABINS)} cabins, {len(TREES)} trees, {nl} turf mats, {nr} reed clumps, all outside the photo frame", flush=True)
