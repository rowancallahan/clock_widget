"""Ground around the photo camera, beyond veg's lawn patch: the irrigated resort lawn, the shrub-steppe behind it, talus and basalt rims, the shore bank.

    import ground; ground.apply(S, terrain_obj, cam, zf, season)      (build.py, after the terrain and veg, before sky_tod)

Reference: ref/Cabins_5148.jpg looks at this very shore from across the lake: a strip of mown lawn, sage on dry grass above it, long smooth
red-brown talus, and a columnar tan-brown rim on top.
1. Per-vertex signed fields on the "Terrain" mesh (metres; thresholded in the shader, so the borders are crisp although the cells grow with distance):
     g_lawn   > 0 inside the irrigated lawn (resort.lawn_sd);  g_road  distance to the edge of the resort loop road, > 0 on the asphalt;
     g_h      height above the lake;  g_slope  DEM slope (rise / run over 4 m or the cell size).
2. Material "GroundSteppe": lawn = veg's turf colours, so the patch border does not show; steppe = silty soil, straw, sage mottling and sage dots that
   carry on where the 3D scatter stops; talus by slope 0.45-0.62 (red-brown basalt scree with chutes); rim rock above ~0.8 (columns); shore silt and gravel.
3. Real plants and stones (instances, no cards): bunchgrass, cheatgrass, big sagebrush (twigs with leaves), basalt cobbles; nothing on the lawn or the road.
"""
import math
import numpy as np
import bpy

R_FAR = 270.0
COL = {   # linear albedo: straw, sage, soil, lawn dark / light (veg_lawn.turf_mat x thatch), dry-ground level as cliffs.SEASON["grass"]
    "photo": dict(straw=(0.185, 0.150, 0.088), sage=(0.090, 0.100, 0.074), soil=(0.135, 0.105, 0.075), lawn=((0.120, 0.125, 0.018), (0.195, 0.185, 0.034))),
    "july": dict(straw=(0.30, 0.235, 0.115), sage=(0.110, 0.120, 0.088), soil=(0.17, 0.135, 0.095), lawn=((0.036, 0.090, 0.014), (0.070, 0.135, 0.022))),
}
TALUS, ROCK = (0.105, 0.066, 0.054), (0.150, 0.112, 0.083)
DENS = {"bunch": 0.9, "cheat": 1.6, "sage": 0.11, "cobble": 0.10}   # per m2


def slope(zf, x, y, e):
    return np.hypot(zf(x + e, y) - zf(x - e, y), zf(x, y + e) - zf(x, y - e)) / (2 * e)


def attributes(me, cam, zf):
    import resort
    V = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", V); V = V.reshape(-1, 3).astype(float)
    u, v = cam.world_to_cgf(V[:, 0], V[:, 1]); r = np.hypot(u, v); inside = r < 14000
    sl = np.zeros(len(V)); sl[inside] = slope(zf, V[inside, 0], V[inside, 1], np.maximum(4.0, r[inside] * 0.012))
    F = {"g_lawn": resort.lawn_sd(u, v, V[:, 2]), "g_road": resort.road_sd(u, v), "g_h": V[:, 2], "g_slope": sl}
    for k, a in F.items():
        me.attributes.new(k, "FLOAT", "POINT").data.foreach_set("value", np.clip(a, -500, 500).astype(np.float32))
    print(f"ground: {len(V)} verts; lawn {np.mean(F['g_lawn'][r < 150] > 0):.2f} of the ring < 150 m; talus / rock share within 3 km {np.mean((sl > 0.5)[r < 3000]):.2f}", flush=True)


def material(season):
    import veg_common as C
    K = COL[season]; m, nt = C.new_mat("GroundSteppe")
    P = nt.n("ShaderNodeTexCoord").outputs["Object"]
    fac = lambda s, d=5, vec=P: nt.noise(vec, s, d).outputs["Fac"]
    add = lambda a, b: nt.math("ADD", a, b); mul = lambda a, b: nt.math("MULTIPLY", a, b)
    jit = lambda s, amp: mul(nt.math("SUBTRACT", fac(s), 0.5), amp)
    # dry steppe
    c = nt.mix(nt.maprange(fac(0.06), 0.42, 0.60), K["soil"], K["straw"])
    c = nt.mix(nt.maprange(fac(0.7, 6), 0.45, 0.62, 0.0, 0.7), c, tuple(0.72 * a for a in K["straw"]))
    vo = nt.n("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 0.42; nt.l(P, vo.inputs["Vector"])      # sage crowns, ~2.4 m apart, in drifts
    sg = mul(nt.maprange(vo.outputs["Distance"], 0.17, 0.30, 1.0, 0.0), nt.maprange(fac(0.035, 3), 0.40, 0.56))
    c = nt.mix(sg, c, K["sage"])
    c = nt.mix(nt.maprange(fac(11.0, 4), 0.35, 0.7, 0.0, 0.35), c, tuple(0.6 * a for a in K["soil"]))
    # talus and rim rock by slope, with chutes / columns from noise stretched in z
    sl = add(nt.attr("g_slope"), jit(0.05, 0.16))
    st = nt.n("ShaderNodeMapping"); st.inputs["Scale"].default_value = (1.0, 1.0, 0.12); nt.l(P, st.inputs["Vector"])
    tal = nt.ramp(fac(0.10, 6, st.outputs[0]), tuple(0.72 * a for a in TALUS), tuple(1.3 * a for a in TALUS), 0.35, 0.65)
    tal = nt.mix(nt.maprange(fac(1.6, 5), 0.5, 0.75, 0.0, 0.5), tal, tuple(0.55 * a for a in TALUS)); tal = nt.mix(mul(sg, 0.55), tal, K["sage"])
    rk = nt.ramp(fac(0.22, 6, st.outputs[0]), tuple(0.35 * a for a in ROCK), tuple(1.25 * a for a in ROCK), 0.38, 0.62)
    c = nt.mix(nt.maprange(sl, 0.45, 0.62), c, tal); c = nt.mix(nt.maprange(sl, 0.78, 0.95), c, rk)
    # shore bank, lawn, road
    h = add(nt.attr("g_h"), jit(0.5, 0.5))
    c = nt.mix(nt.maprange(h, 0.85, 0.35), c, nt.ramp(fac(3.0, 6), (0.075, 0.062, 0.046), (0.20, 0.175, 0.135), 0.35, 0.65))
    ln = nt.ramp(add(mul(fac(0.35, 3), 0.6), mul(fac(3.0, 6), 0.4)), *K["lawn"], 0.35, 0.65)
    ln = nt.mix(nt.maprange(fac(40.0, 4), 0.3, 0.7, 0.0, 0.35), ln, tuple(0.4 * a for a in K["lawn"][0]))
    c = nt.mix(nt.maprange(add(nt.attr("g_lawn"), jit(0.9, 1.6)), -0.25, 0.25), c, ln)
    rd = nt.attr("g_road")
    c = nt.mix(nt.maprange(add(rd, jit(2.0, 0.7)), -0.55, -0.35), c, nt.ramp(fac(25.0, 3), (0.10, 0.085, 0.065), (0.24, 0.21, 0.17), 0.35, 0.65))     # gravel shoulder
    c = nt.mix(nt.maprange(add(rd, jit(1.5, 0.12)), 0.0, 0.05), c, nt.ramp(add(mul(fac(60.0, 3), 0.5), mul(fac(0.4, 4), 0.5)), (0.045, 0.045, 0.047), (0.095, 0.093, 0.09), 0.35, 0.65))
    b = nt.n("ShaderNodeBsdfPrincipled", Roughness=0.95); b.inputs["Specular IOR Level"].default_value = 0.2; nt.l(c, b.inputs["Base Color"])
    bp = nt.n("ShaderNodeBump", Strength=0.7, Distance=0.05); nt.l(fac(5.0, 6), bp.inputs["Height"])
    b2 = nt.n("ShaderNodeBump", Strength=1.0, Distance=5.0); nt.l(mul(fac(0.12, 6, st.outputs[0]), nt.maprange(sl, 0.4, 0.9)), b2.inputs["Height"]); nt.l(bp.outputs[0], b2.inputs["Normal"])
    nt.l(b2.outputs[0], b.inputs["Normal"]); nt.l(b.outputs[0], nt.out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- prototypes
def _plant_mat(name, c0, c1, trans):
    import veg_common as C
    m, nt = C.new_mat(name); C.plant_surface(nt, nt.ramp(nt.attr("rnd"), c0, c1), trans=trans, rough=0.6, spec=0.2); return m


def ribbons(base, d, length, width, bend, rng, n=4):
    """Curved tapered blades: base (k, 3), horizontal direction angle d, length, width, bend (tip displacement / length). -> V, F (quads), rnd."""
    k = len(base); t = np.linspace(0, 1, n)[None, :, None]; dr = np.stack([np.cos(d), np.sin(d), np.zeros(k)], 1)[:, None]; sd = np.stack([-np.sin(d), np.cos(d), np.zeros(k)], 1)[:, None]
    L, b = np.asarray(length)[:, None, None], np.asarray(bend)[:, None, None]
    P = base[:, None] + dr * (L * b * t ** 2) + np.array([0, 0, 1.0]) * (L * t * np.sqrt(np.maximum(1 - (0.8 * b * t) ** 2, 0.04)))
    w = np.asarray(width)[:, None, None] * (1 - 0.92 * t ** 1.5) / 2
    V = np.stack([P - sd * w, P + sd * w], 2).reshape(-1, 3); i = np.arange(k)[:, None] * 2 * n + 2 * np.arange(n - 1)[None]
    return V, np.stack([i, i + 1, i + 3, i + 2], -1).reshape(-1, 4), np.repeat(rng.random(k), 2 * n)


def tuft(rng, n, h, w, r0, bend):
    a = rng.uniform(0, 2 * np.pi, n); r = r0 * np.sqrt(rng.random(n)); base = np.stack([r * np.cos(a), r * np.sin(a), np.full(n, -0.01)], 1)
    return ribbons(base, a + rng.normal(0, 0.6, n), h * rng.uniform(0.45, 1.1, n), np.full(n, w), rng.uniform(0.1, bend, n), rng)


def sagebrush(rng):
    """Big sagebrush, 0.7-1.1 m: gnarled stems, upswept twigs, ~2600 small folded leaves in tufts at the twig ends. -> wood (V, F, rnd), leaves (V, F, rnd)."""
    H = rng.uniform(0.7, 1.1); W, Lf = [], []; off = 0
    for _ in range(rng.integers(6, 10)):
        a = rng.uniform(0, 2 * np.pi); out = rng.uniform(0.15, 0.55) * H; top = np.array([np.cos(a) * out, np.sin(a) * out, H * rng.uniform(0.45, 0.72)])
        t = np.linspace(0, 1, 6)[:, None]; mid = rng.normal(0, 0.05, 3); path = top * t * [1, 1, 1] + np.sin(np.pi * t) * mid; path[:, 2] = top[2] * t[:, 0] ** 0.8
        W.append((path, 0.022 * (1 - 0.6 * t[:, 0])))
        for _ in range(9):
            s = path[rng.integers(3, 6)]; b = rng.uniform(0, 2 * np.pi); e = s + np.array([np.cos(b) * 0.16, np.sin(b) * 0.16, 0.22]) * rng.uniform(0.6, 1.2) * H
            q = np.linspace(0, 1, 4)[:, None]; tw = s + (e - s) * q + np.array([0, 0, -0.03]) * np.sin(np.pi * q); W.append((tw, 0.006 * (1 - 0.6 * q[:, 0])))
            k = 34; f = rng.uniform(0.25, 1.05, k)[:, None]; Lf.append(s + (e - s) * f + rng.normal(0, 0.028, (k, 3)))
    V, F = [], []
    for path, rad in W:   # 4-sided tubes
        n = len(path); ang = np.arange(4) * np.pi / 2; ring = np.stack([np.cos(ang), np.sin(ang), np.zeros(4)], 1)
        V.append((path[:, None] + ring[None] * np.asarray(rad)[:, None, None]).reshape(-1, 3)); i = np.arange(n - 1)[:, None] * 4 + np.arange(4)[None] + off; j = np.arange(n - 1)[:, None] * 4 + (np.arange(4)[None] + 1) % 4 + off
        F.append(np.stack([i, j, j + 4, i + 4], -1).reshape(-1, 4)); off += 4 * n
    V, F = np.concatenate(V), np.concatenate(F); B = np.concatenate(Lf); k = len(B)
    lv, lf, lr = ribbons(B, rng.uniform(0, 2 * np.pi, k), rng.uniform(0.022, 0.045, k), rng.uniform(0.008, 0.013, k), rng.uniform(0.1, 0.9, k), rng, 3)
    return (V, F, np.full(len(V), 0.5)), (lv, lf, lr)


def stone(rng):
    """Angular basalt cobble: a convex hull of a few points, 10-30 cm."""
    from scipy.spatial import ConvexHull
    p = rng.normal(size=(14, 3)); p /= np.linalg.norm(p, axis=1)[:, None]; p *= rng.uniform(0.75, 1.0, (14, 1)) * np.array([0.14, 0.10, 0.07]) * rng.uniform(0.6, 1.4)
    h = ConvexHull(p); F = h.simplices.copy(); c = p.mean(0)
    for i, f in enumerate(F):
        if np.dot(np.cross(p[f[1]] - p[f[0]], p[f[2]] - p[f[0]]), p[f[0]] - c) < 0:
            F[i] = f[::-1]
    return p, F


def protos(season, root):
    import veg_common as C
    K = COL[season]; rng = np.random.default_rng(7); sc = lambda c, k: tuple(k * v for v in c); out = {}
    M = {"bunch": _plant_mat("GroundBunchgrass", sc(K["straw"], 0.75), sc(K["straw"], 1.9), 0.3), "cheat": _plant_mat("GroundCheatgrass", (0.13, 0.12, 0.05) if season == "photo" else (0.30, 0.22, 0.11), sc(K["straw"], 1.7), 0.35),
         "sage": _plant_mat("GroundSage", sc(K["sage"], 1.3), sc(K["sage"], 2.4), 0.15), "wood": _plant_mat("GroundSageWood", (0.10, 0.08, 0.06), (0.10, 0.08, 0.06), 0.0),
         "cobble": _plant_mat("GroundBasalt", (0.05, 0.045, 0.04), (0.05, 0.045, 0.04), 0.0)}
    for kind in DENS:
        pc = C.proto_coll("GP_" + kind, root); out[kind] = pc
        for i in range(5):
            if kind == "bunch": geo = [(tuft(rng, 130, 0.42, 0.0035, 0.07, 0.75), "bunch")]
            elif kind == "cheat": geo = [(tuft(rng, 60, 0.17, 0.0022, 0.12, 0.9), "cheat")]
            elif kind == "sage": w, l = sagebrush(rng); geo = [(w, "wood"), (l, "sage")]
            else: v, f = stone(rng); geo = [((v, f, np.zeros(len(v))), "cobble")]
            off = np.cumsum([0] + [len(g[0][0]) for g in geo]); V = np.concatenate([g[0][0] for g in geo]); F = np.concatenate([g[0][1] + o for g, o in zip(geo, off)])
            me = C.mesh_from(f"GP_{kind}{i}", V, F, {"rnd": ("POINT", np.concatenate([g[0][2] for g in geo]))}, smooth=kind != "cobble", mat_idx=np.concatenate([np.full(len(g[0][1]), j) for j, g in enumerate(geo)]))
            for _, n in geo: me.materials.append(M[n])
            C.obj(me.name, me, pc).location = (0, 0, -500)
        C.exclude(pc)
    return out


def scatter(cam, zf, sub, coll):
    import resort, veg_common as C
    rng = np.random.default_rng(11); total = {}
    for kind, d in DENS.items():
        R = R_FAR if kind in ("sage", "bunch") else 170.0; n = int(np.pi * R * R * d); r = R * np.sqrt(rng.random(n)); a = rng.uniform(0, 2 * np.pi, n); u, v = r * np.cos(a), r * np.sin(a)
        x, y = resort.to_world(cam, u, v); z = zf(x, y); ok = (z > 0.55) & ((C.front_dist(u, v) < 0) | (z > 2.3)) & (resort.lawn_sd(u, v, z) < -0.5) & (resort.road_sd(u, v) < -0.6) & (rng.random(n) < np.clip((R - r) / 40, 0, 1))
        ok &= rng.random(n) < resort.drift(u, v, {"sage": 17.0, "bunch": 6.0}.get(kind, 9.0), {"sage": 1, "bunch": 2}.get(kind, 3))   # plants grow in drifts, not evenly
        x, y, z, n = x[ok], y[ok], z[ok], int(ok.sum()); s = np.exp(rng.normal(0, 0.25, n))[:, None] * np.ones((1, 3)); total[kind] = n
        C.instancer("Ground_" + kind, sub[kind], coll, np.stack([x, y, z - 0.02], 1), rng.integers(0, 5, n), np.stack([rng.normal(0, 0.06, n), rng.normal(0, 0.06, n), rng.uniform(0, 2 * np.pi, n)], 1), s)
    return total


def apply(S, ter, cam, zf, season):
    import veg_common as C
    assert season in COL, season
    attributes(ter.data, cam, zf); ter.data.materials.clear(); ter.data.materials.append(material(season))
    coll = C.coll("Ground"); print(f"ground: {season}, instances {scatter(cam, zf, protos(season, coll), coll)}", flush=True)
