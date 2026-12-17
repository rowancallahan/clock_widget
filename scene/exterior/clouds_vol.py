"""Volumetric clouds for exterior/clouds.py: numpy density fields -> OpenVDB (via a geometry-nodes Volume Cube) -> Principled Volume.

Cloud modelling follows Schneider, "Real-Time Volumetric Cloudscapes of Horizon Zero Dawn" (SIGGRAPH 2015) / Nubis (2017):
a low-frequency base shape (lobes warped by fBm = Perlin-ish billows) times a height gradient (flat base, rounded top),
then eroded by Worley fBm, more at the edges (remap(base, erosion, 1, 0, 1)). Shading follows Wrenninge, "Production Volume
Rendering" (2012): dual-lobe Henyey-Greenstein (g 0.85 forward + g -0.30 back), high volume bounce count so the
multiple-scattering "glow" fills the cloud, silver lining from forward scatter at backlit edges. Aerial perspective after
Hillaire 2020: distant clouds are blended toward the horizon colour with an exponential transmittance (Volume Emission).
Units are metres in scene axes (+Y north, +X east, Z up).
"""
import math, os
import numpy as np
import bpy
from scipy.ndimage import zoom
from scipy.spatial import cKDTree
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
VDB = os.path.join(HERE, "..", "cache", "vdb")


def _noise(shape, cells, rng):
    g = rng.random([max(2, c) for c in cells]).astype(np.float32)
    out = zoom(g, [s / g.shape[i] for i, s in enumerate(shape)], order=3, mode="reflect")
    assert out.shape == tuple(shape), (out.shape, shape)
    return out


def fbm(shape, base, octaves, rng, gain=0.5):
    tot, amp, s = np.zeros(shape, np.float32), 1.0, 0.0
    for o in range(octaves):
        tot += amp * _noise(shape, [base * 2 ** o * sh // max(shape) + 2 for sh in shape], rng); s += amp; amp *= gain
    return tot / s


def worley(shape, cells, rng):
    """Inverted F1 Worley noise in [0,1] (1 = cell centre), jittered grid, computed at `shape` resolution."""
    cs = [max(2, int(cells * sh / max(shape))) for sh in shape]
    pts = np.stack(np.meshgrid(*[np.arange(c) for c in cs], indexing="ij"), -1).reshape(-1, 3) + rng.random((np.prod(cs), 3))
    pts = pts / np.array(cs) * np.array(shape)
    q = np.stack(np.meshgrid(*[np.arange(s) + .5 for s in shape], indexing="ij"), -1).reshape(-1, 3)
    d, _ = cKDTree(pts).query(q, workers=-1)
    d = d.reshape(shape) / (max(shape) / cells * 0.8)
    return np.clip(1 - d, 0, 1).astype(np.float32)


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def cumulus(seed, n=(224, 224, 128), tall=1.0, erode=0.6):
    """Density in [0,1], array [z][y][x], domain = unit cube (z up). Flat base at z~0.06.
    Hierarchical lobes (cauliflower: parents carry children carry grandchildren) warped by fBm, flat condensation level,
    Worley fBm erosion stronger at edges/top (Schneider remap)."""
    rng = np.random.default_rng(seed)
    nx, ny, nz = n
    z, y, x = np.meshgrid((np.arange(nz) + .5) / nz, (np.arange(ny) + .5) / ny, (np.arange(nx) + .5) / nx, indexing="ij")
    sh = (nz, ny, nx)
    w = [(fbm(sh, 3, 4, rng) - .5) * 0.10 for _ in range(3)]
    xw, yw, zw = x + w[0], y + w[1], z + w[2] * 0.6
    F = np.zeros(sh, np.float32)
    def blob(c, r, sq):
        e, ez = r * 1.7 + 0.07, r * sq * 1.7 + 0.07
        sl = tuple(slice(max(0, int((c[a] - ee) * m)), min(m, int((c[a] + ee) * m) + 1)) for a, ee, m in ((2, ez, nz), (1, e, ny), (0, e, nx)))
        s = ((xw[sl] - c[0]) ** 2 + (yw[sl] - c[1]) ** 2) / r ** 2 + ((zw[sl] - c[2]) / (r * sq)) ** 2
        np.maximum(F[sl], np.exp(-s * 2.2), out=F[sl])
    parents = []
    for i in range(rng.integers(5, 8)):
        cx, cy = rng.normal(0.5, 0.14, 2)
        d = math.hypot(cx - .5, cy - .5)
        r = max(rng.uniform(0.11, 0.18) * (1.3 - 1.3 * d), 0.06)
        zc = 0.06 + r * rng.uniform(0.8, 1.1)
        parents.append((np.array([cx, cy, zc]), r))
        for t in range(int(rng.integers(0, 3) * tall * (1.3 - 2 * d) + 0.5)):    # towers: stacked, shrinking lobes
            r = r * rng.uniform(0.7, 0.9); zc += r * rng.uniform(1.1, 1.5)
            parents.append((np.array([cx + rng.normal(0, 0.02), cy + rng.normal(0, 0.02), zc]), r))
    for c, r in parents:
        blob(c, r, 1.0)
        for j in range(rng.integers(7, 12)):               # children: upper hemisphere of the parent
            th, ph = rng.uniform(0, 2 * math.pi), math.acos(rng.uniform(0.0, 1.0) ** 0.7)
            off = r * 0.85 * np.array([math.sin(ph) * math.cos(th), math.sin(ph) * math.sin(th), math.cos(ph)])
            c1, r1 = c + off, r * rng.uniform(0.38, 0.55)
            blob(c1, r1, 0.95)
            for k in range(rng.integers(4, 7)):             # grandchildren
                th2, ph2 = rng.uniform(0, 2 * math.pi), math.acos(rng.uniform(-0.2, 1.0))
                off2 = r1 * 0.85 * np.array([math.sin(ph2) * math.cos(th2), math.sin(ph2) * math.sin(th2), math.cos(ph2)])
                blob(c1 + off2, r1 * rng.uniform(0.3, 0.5), 0.9)
    hi = fbm(sh, 14, 4, rng)
    base = _smooth(0.42, 0.62, F + 0.22 * (hi - 0.5))
    base *= _smooth(0.045, 0.085, z)                                         # flat condensation level
    wl = 0.55 * worley(sh, 14, rng) + 0.45 * worley(sh, 34, rng)
    er = np.clip(wl * erode * (1.15 - base) * (0.65 + 0.6 * z), 0, 1)
    d = np.clip((base - er) / np.maximum(1 - er, 1e-3), 0, 1)
    assert d.max() > 0.5 and np.isfinite(d).all()
    return d.astype(np.float32)


def altocumulus(seed, n=(256, 256, 24)):
    """Thin sheet of cloudlets (altocumulus floccus / stratocumulus): cellular, many small puffs, flat base. [z][y][x]"""
    rng = np.random.default_rng(seed)
    nx, ny, nz = n
    z, y, x = np.meshgrid((np.arange(nz) + .5) / nz, (np.arange(ny) + .5) / ny, (np.arange(nx) + .5) / nx, indexing="ij")
    sh = (nz, ny, nx)
    cov = fbm(sh, 2, 3, rng)                                                 # patchy coverage
    cell = worley(sh, 22, rng) * 0.65 + 0.35 * fbm(sh, 18, 3, rng)
    cell2 = worley(sh, 52, rng)
    edge = np.hypot(x - .5, y - .5) * 2
    m = _smooth(0.42, 0.62, cov * 0.7 + cell * 0.55 - 0.35 * edge)
    prof = _smooth(0.0, 0.18, z) * _smooth(1.0, 0.45, z + 0.25 * (1 - cell))
    d = np.clip(m * prof - 0.30 * cell2 * (1 - m), 0, 1)
    assert d.max() > 0.4
    return d.astype(np.float32)


def bake_vdb(arr, size_m, path):
    """[z][y][x] float array -> OpenVDB `density` grid of `size_m` metres, centred on x/y, z from 0.
    Goes through a geometry-nodes Volume Cube sampling an atlas image at voxel centres (no interpolation => exact)."""
    if os.path.exists(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    nz, ny, nx = arr.shape
    ncol = 16; nrow = -(-nz // ncol)
    W, Hh = ncol * nx, nrow * ny
    atlas = np.zeros((Hh, W), np.float32)
    for k in range(nz):
        r, c = divmod(k, ncol)
        atlas[r * ny:(r + 1) * ny, c * nx:(c + 1) * nx] = arr[k]
    img = bpy.data.images.new("atlas_" + os.path.basename(path), W, Hh, alpha=True, float_buffer=True, is_data=True)
    img.alpha_mode = "CHANNEL_PACKED"
    rgba = np.repeat(atlas[..., None], 4, -1)   # density in every channel incl. alpha
    img.pixels.foreach_set(rgba.ravel()); img.update()
    ng = bpy.data.node_groups.new("bake", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    out = N.new("NodeGroupOutput"); vc = N.new("GeometryNodeVolumeCube")
    sx, sy, sz = size_m
    vc.inputs["Min"].default_value = (-sx / 2, -sy / 2, 0); vc.inputs["Max"].default_value = (sx / 2, sy / 2, sz)
    vc.inputs["Resolution X"].default_value, vc.inputs["Resolution Y"].default_value, vc.inputs["Resolution Z"].default_value = nx, ny, nz
    pos = N.new("GeometryNodeInputPosition")
    def vm(op, a, b=None):
        n = N.new("ShaderNodeVectorMath"); n.operation = op; L.new(a, n.inputs[0])
        if b is not None:
            n.inputs[1].default_value = b
        return n.outputs[0]
    def sep(v):
        s = N.new("ShaderNodeSeparateXYZ"); L.new(v, s.inputs[0]); return s.outputs
    def mth(op, a, b=None, c=None):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, t in enumerate((a, b, c)):
            if t is None:
                continue
            if isinstance(t, (int, float)):
                n.inputs[i].default_value = t
            else:
                L.new(t, n.inputs[i])
        return n.outputs[0]
    p = vm("ADD", pos.outputs[0], (sx / 2, sy / 2, 0)); p = vm("DIVIDE", p, (sx, sy, sz))   # 0..1 over the box
    px, py, pz = sep(p)
    i = mth("FLOOR", mth("MULTIPLY", px, nx)); j = mth("FLOOR", mth("MULTIPLY", py, ny)); k = mth("FLOOR", mth("MULTIPLY", pz, nz))
    i, j, k = [mth("MINIMUM", mth("MAXIMUM", t, 0.0), m - 1) for t, m in ((i, nx), (j, ny), (k, nz))]
    col = mth("FLOORED_MODULO", k, ncol); row = mth("FLOOR", mth("DIVIDE", k, ncol))
    u = mth("DIVIDE", mth("ADD", mth("ADD", mth("MULTIPLY", col, nx), i), 0.5), W)
    v = mth("DIVIDE", mth("ADD", mth("ADD", mth("MULTIPLY", row, ny), j), 0.5), Hh)
    cx = N.new("ShaderNodeCombineXYZ"); L.new(u, cx.inputs[0]); L.new(v, cx.inputs[1])
    it = N.new("GeometryNodeImageTexture"); it.inputs["Image"].default_value = img; it.interpolation = "Closest"; it.extension = "EXTEND"
    L.new(cx.outputs[0], it.inputs["Vector"])
    L.new(it.outputs["Alpha"], vc.inputs["Density"]); L.new(vc.outputs[0], out.inputs[0])
    vol = bpy.data.volumes.new("bake"); ob = bpy.data.objects.new("bake", vol); bpy.context.scene.collection.objects.link(ob)
    ob.modifiers.new("gn", "NODES").node_group = ng
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    assert [g.name for g in ev.data.grids] == ["density"], [g.name for g in ev.data.grids]
    ev.data.grids.save(path)
    bpy.data.objects.remove(ob); bpy.data.volumes.remove(vol); bpy.data.node_groups.remove(ng); bpy.data.images.remove(img)
    assert os.path.getsize(path) > 10_000, path
    return path


def cloud_material(name, sigma, erode_scale, haze=(0.62, 0.70, 0.82), ap_dist=20000.0, ap_beta=1.2e-5, noise_scale=0.012, g=(0.85, -0.3), mix=0.3, procedural=None, albedo=0.92):
    """Principled Volume x2 (forward g, back g) mixed; shader erosion with a Noise texture; aerial perspective as Volume Emission."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        if n.type != "OUTPUT_MATERIAL":
            N.remove(n)
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "density"
    if procedural is None:
        d0 = at.outputs["Fac"]
    else:
        d0 = procedural(N, L)
    tc = N.new("ShaderNodeTexCoord")
    no = N.new("ShaderNodeTexNoise"); no.noise_dimensions = "3D"; no.inputs["Scale"].default_value = noise_scale
    no.inputs["Detail"].default_value, no.inputs["Roughness"].default_value = 10.0, 0.62
    L.new(tc.outputs["Object"], no.inputs["Vector"])
    # d = clamp(d0 - (1-d0)*erode*(noise), 0, 1) : fine cauliflower detail eating the edges only
    a = N.new("ShaderNodeMath"); a.operation = "SUBTRACT"; a.inputs[0].default_value = 1.0; L.new(d0, a.inputs[1])
    b = N.new("ShaderNodeMath"); b.operation = "MULTIPLY"; L.new(a.outputs[0], b.inputs[0]); L.new(no.outputs["Fac"], b.inputs[1])
    c = N.new("ShaderNodeMath"); c.operation = "MULTIPLY"; c.inputs[1].default_value = erode_scale; L.new(b.outputs[0], c.inputs[0])
    dd = N.new("ShaderNodeMath"); dd.operation = "SUBTRACT"; dd.use_clamp = True; L.new(d0, dd.inputs[0]); L.new(c.outputs[0], dd.inputs[1])
    dens = N.new("ShaderNodeMath"); dens.operation = "MULTIPLY"; dens.inputs[1].default_value = sigma; L.new(dd.outputs[0], dens.inputs[0])
    vols = []
    for gg in g:
        pv = N.new("ShaderNodeVolumePrincipled")
        pv.inputs["Color"].default_value = (albedo, albedo, albedo, 1); pv.inputs["Anisotropy"].default_value = gg
        L.new(dens.outputs[0], pv.inputs["Density"]); vols.append(pv)
    mx = N.new("ShaderNodeMixShader"); mx.inputs[0].default_value = mix
    L.new(vols[0].outputs[0], mx.inputs[1]); L.new(vols[1].outputs[0], mx.inputs[2])
    # aerial perspective: emission of the horizon colour proportional to extinction of the air path (1 - T) -> density * beta * dist
    em = N.new("ShaderNodeVolumePrincipled")
    em.inputs["Density"].default_value = 0.0
    em.inputs["Emission Color"].default_value = (*haze, 1)
    k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = (1.0 - math.exp(-ap_beta * ap_dist)) * float(os.environ.get("CLOUDS_AP", 0.03))
    L.new(dens.outputs[0], k.inputs[0])   # emission coefficient ~ extinction x air-path fraction (Principled emission is not density-scaled)
    L.new(k.outputs[0], em.inputs["Emission Strength"])
    ad = N.new("ShaderNodeAddShader"); L.new(mx.outputs[0], ad.inputs[0]); L.new(em.outputs[0], ad.inputs[1])
    L.new(ad.outputs[0], N["Material Output"].inputs["Volume"])
    return m


def add_volume(name, vdb, size_m, loc, rot_z, mat):
    vol = bpy.data.volumes.new(name)
    vol.filepath = vdb; vol.is_sequence = False
    vol.grids.load()
    assert [g.name for g in vol.grids] == ["density"], [g.name for g in vol.grids]
    ob = bpy.data.objects.new(name, vol); bpy.context.scene.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler[2] = math.radians(rot_z)
    vol.materials.append(mat)
    CLOUD_OBJS.append(ob)
    ob.visible_diffuse = ob.visible_glossy = False          # seen by camera / transmission, never bounced off (no noise on the room)
    return ob


CLOUD_OBJS = []


def add_cloud_sun(boost):
    """Second sun lamp, light-linked to the cloud objects only: sun-lit cloud tops/rims get the direct/sky ratio a real
    sunset has (the room's sun is calibrated for the interior, and the sky world fills a cloud with flat ambient)."""
    sun = bpy.data.objects["Sun"]
    ld = sun.data.copy(); ld.name = "CloudSun"; ld.energy = sun.data.energy * boost
    ob = bpy.data.objects.new("CloudSun", ld); bpy.context.scene.collection.objects.link(ob)
    ob.matrix_world = sun.matrix_world
    col = bpy.data.collections.new("CloudObjs")
    for o in CLOUD_OBJS:
        col.objects.link(o)
    bpy.context.scene.collection.children.link(col)
    ob.light_linking.receiver_collection = col
    assert ld.energy > 0


def _pos(az, dist, z):
    a = math.radians(az)
    return Vector((math.sin(a) * dist, math.cos(a) * dist, z))


def apply(B, room, el, az, hybrid):
    sc = bpy.context.scene
    sc.cycles.volume_bounces = 24 if B.A["quality"] == "draft" else 64
    sc.cycles.volume_max_steps = 4096
    # (az from north, distance, base altitude, size w, height, seed, kind) -- window sees az 312..342, el -24..27
    heroes = [
        (333.0, 16000.0, 1500.0, 2800.0, 1800.0, 3, "cu"),
        (318.0, 26000.0, 1600.0, 3200.0, 1500.0, 11, "cu"),
        (346.0, 22000.0, 1400.0, 2200.0, 1300.0, 7, "cu"),
    ]
    if hybrid:
        heroes = heroes[:2]
    haze = (0.55, 0.62, 0.78)
    for i, (a, dist, z0, w, h, seed, kind) in enumerate(heroes):
        n = (224, 224, 128)
        vdb = bake_vdb(cumulus(seed, n, tall=1.7), (w, w, h), os.path.join(VDB, f"cu_{seed}_{n[0]}.vdb"))
        mat = cloud_material(f"Cu{i}", sigma=0.045, erode_scale=0.9, haze=haze, ap_dist=dist, noise_scale=20.0 / w)
        add_volume(f"Cumulus{i}", vdb, (w, w, h), _pos(a, dist, z0), (seed * 37) % 360, mat)
    if not hybrid:
        n = (256, 256, 24)
        vdb = bake_vdb(altocumulus(5, n), (30000.0, 30000.0, 700.0), os.path.join(VDB, f"ac_5_{n[0]}.vdb"))
        mat = cloud_material("Ac", sigma=0.02, erode_scale=0.5, haze=haze, ap_dist=30000.0, noise_scale=20.0 / 3000)
        add_volume("Altocumulus", vdb, (30000.0, 30000.0, 700.0), _pos(327.0, 30000.0, 5200.0), 0, mat)
    print(f"clouds: {len(heroes)} volumetric cumulus" + ("" if hybrid else " + altocumulus"), flush=True)
