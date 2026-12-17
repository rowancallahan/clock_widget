"""Volumetric clouds for Cycles (docs/clouds-volumetric.md). Replaces the cotton-ball sphere clouds.

`--ext clouds_vol` : apply(B, room, el, az) deletes the built-in "Cloud*" objects (the old cumulus/cirrus) and adds
  distant towering cumulus over the Alps, altocumulus patches (3-5 km), evening cumulus remnants (1.6 km) and a cirrus sheet (9 km).
Densities are numpy Perlin-Worley fbm x type-specific height profile, curl-warped, baked to a 16-bit 3D texture atlas (PNG, scene/cache/clouds_vol/)
because pyopenvdb/openvdb are not pip-installable and Blender cannot write VDB; a Cycles volume shader samples it with manual trilinear
interpolation, adds procedural erosion (fine detail without memory) and shades with Mie / dual-lobe Henyey-Greenstein scattering.
World frame: +Y north, +X east, z up, z=0 is the house; azimuth clockwise from north. Env: CLOUDS_VOL_RES=draft|mid|final.
Only numpy / scipy / bpy (+ pillow for the atlas); no third-party code adapted.
"""
import itertools, math, os
import numpy as np
from scipy import ndimage as ndi

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache", "clouds_vol")


# ----------------------------------------------------------------------------- noise
def _fade(t):
    return t * t * t * (t * (t * 6 - 15) + 10)


def _setup(shape, cells, wrap):
    cells = np.broadcast_to(np.asarray(cells, np.float32), 3)
    L, idx, frac = [], [], []
    for s, c in zip(shape, cells):
        x = (np.arange(s, dtype=np.float32) + 0.5) * c / s
        i0 = np.floor(x).astype(np.int64)
        if wrap:
            assert abs(c - round(c)) < 1e-6, "periodic noise needs integer cell counts"
        L.append(int(round(c)) if wrap else int(i0.max()) + 3)
        idx.append(i0); frac.append((x - i0).astype(np.float32))
    return L, idx, frac


def perlin(shape, cells, rng, wrap=False, chunk=16):
    """3D gradient noise, ~[-0.8, 0.8]; `cells` = lattice cells per axis over the grid (float unless wrap)."""
    L, idx, f = _setup(shape, cells, wrap)
    g = rng.normal(size=(*L, 3)).astype(np.float32); g /= np.linalg.norm(g, axis=-1, keepdims=True)
    out = np.empty(shape, np.float32)
    ux, uy = _fade(f[0])[:, None, None], _fade(f[1])[None, :, None]
    for z0 in range(0, shape[2], chunk):
        iz, fz = idx[2][z0:z0 + chunk], f[2][z0:z0 + chunk]
        uz = _fade(fz)[None, None, :]
        v = {}
        for dx, dy, dz in itertools.product((0, 1), repeat=3):
            gv = g[np.ix_((idx[0] + dx) % L[0], (idx[1] + dy) % L[1], (iz + dz) % L[2])]
            v[dx, dy, dz] = gv[..., 0] * (f[0] - dx)[:, None, None] + gv[..., 1] * (f[1] - dy)[None, :, None] + gv[..., 2] * (fz - dz)[None, None, :]
        lx = lambda a, b: a + (b - a) * ux
        ly = lambda a, b: a + (b - a) * uy
        a0 = ly(lx(v[0, 0, 0], v[1, 0, 0]), lx(v[0, 1, 0], v[1, 1, 0]))
        a1 = ly(lx(v[0, 0, 1], v[1, 0, 1]), lx(v[0, 1, 1], v[1, 1, 1]))
        out[:, :, z0:z0 + chunk] = a0 + (a1 - a0) * uz
    return out


def worley(shape, cells, rng, wrap=False, chunk=16):
    """1 - F1 cellular noise in ~[0, 1]: bright billows with creases between cells."""
    L, idx, f = _setup(shape, cells, wrap)
    J = rng.random((*L, 3), dtype=np.float32)
    out = np.empty(shape, np.float32)
    for z0 in range(0, shape[2], chunk):
        iz, fz = idx[2][z0:z0 + chunk], f[2][z0:z0 + chunk]
        best = np.full((shape[0], shape[1], len(iz)), 9.0, np.float32)
        for dx, dy, dz in itertools.product((-1, 0, 1), repeat=3):
            p = J[np.ix_((idx[0] + dx) % L[0], (idx[1] + dy) % L[1], (iz + dz) % L[2])]
            d2 = (p[..., 0] + dx - f[0][:, None, None]) ** 2 + (p[..., 1] + dy - f[1][None, :, None]) ** 2 + (p[..., 2] + dz - fz[None, None, :]) ** 2
            np.minimum(best, d2, out=best)
        out[:, :, z0:z0 + chunk] = 1.0 - np.clip(np.sqrt(best) / 0.9, 0, 1)
    return out


def norm01(a):
    lo, hi = np.percentile(a[::3, ::3, ::2], (1, 99))
    return np.clip((a - lo) / (hi - lo), 0, 1)


def lowres(fn, shape, cells, rng, wrap, spc=7):
    """Evaluate `fn` with only ~spc samples per lattice cell (where the grid is finer) and trilinearly upsample: the coarse octaves are cheap."""
    cs = tuple(int(min(s, max(2, math.ceil(c * spc)))) for s, c in zip(shape, cells))
    if cs == tuple(shape):
        return fn(shape, cells, rng, wrap=wrap)
    a = fn(cs, cells, rng, wrap=wrap)
    return ndi.zoom(a, [s / k for s, k in zip(shape, cs)], order=1, mode="grid-wrap" if wrap else "nearest", grid_mode=True)


def fbm(fn, shape, cells, octaves, rng, gain=0.5, wrap=False):
    cells = np.asarray(cells, np.float32)
    tot, amp, nrm = 0, 1.0, 0.0
    for o in range(octaves):
        c = np.minimum(cells * 2 ** o, np.asarray(shape) / 2.0)      # never finer than 2 voxels per lattice cell
        if wrap:
            c = np.round(c)
        tot = tot + amp * lowres(fn, shape, c, rng, wrap); nrm += amp; amp *= gain
    return norm01(tot / nrm)


def perlin_worley(shape, cells, rng, octaves=4, wrap=False):
    """Schneider/Vos 2015: Worley billows dilated by Perlin: w + p (1 - w), in [0, 1]."""
    p = fbm(perlin, shape, cells, octaves, rng, wrap=wrap)
    w = fbm(worley, shape, cells, max(2, octaves - 1), rng, wrap=wrap)
    return w + p * (1 - w)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def curl_warp(D, strength, cells, rng, chunk=32):
    """Advect D along a divergence-free (curl of 3 Perlin potentials) displacement of up to `strength` voxels."""
    psi = [fbm(perlin, D.shape, cells, 3, rng) for _ in range(3)]
    g = [np.gradient(p) for p in psi]                       # g[i][j] = d psi_i / d x_j
    c = np.stack([g[2][1] - g[1][2], g[0][2] - g[2][0], g[1][0] - g[0][1]]).astype(np.float32)
    c *= strength / np.abs(c).max()
    out = np.empty_like(D)
    ys, zs = np.meshgrid(np.arange(D.shape[1], dtype=np.float32), np.arange(D.shape[2], dtype=np.float32), indexing="ij")
    for x0 in range(0, D.shape[0], chunk):
        xs = np.arange(x0, min(x0 + chunk, D.shape[0]), dtype=np.float32)[:, None, None]
        co = np.stack([xs + c[0, x0:x0 + chunk], ys[None] + c[1, x0:x0 + chunk], zs[None] + c[2, x0:x0 + chunk]])
        out[x0:x0 + chunk] = ndi.map_coordinates(D, co, order=1, mode="nearest")
    return out


# ----------------------------------------------------------------------------- cloud types
# Each returns the PRE-THRESHOLD shape field f/FMAX in [0, 1] (size in metres). The threshold, edge width and procedural erosion are applied in the
# shader (volume_material), so edge crispness and fine detail are independent of the grid resolution.
FMAX = 2.0
VERSION = 1   # bump when a generator changes: part of the cache key
def _axes(n, size):
    return [((np.arange(k, dtype=np.float32) + 0.5) / k * s)[tuple(slice(None) if j == i else None for j in range(3))] for i, (k, s) in enumerate(zip(n, size))]


def _fade_edges(D, vox=3):
    """Zero the outer `vox` voxels so the volume never has a hard cut at its bounding box."""
    for ax in range(3):
        w = np.minimum(np.arange(D.shape[ax]), np.arange(D.shape[ax])[::-1]).astype(np.float32)
        D = D * smooth(0, vox, w)[tuple(slice(None) if j == ax else None for j in range(3))]
    return D.astype(np.float32)


def cumulus(n, size, seed, decay=0.0, tower=False):
    """Mound of overlapping lobes (compact kernels) with a flat base, cauliflower Perlin-Worley rim, denser core.
    decay 0..1: evening dissipation (smaller, raggedy, thin). tower: stacked column with a cap, for congestus over the Alps."""
    rng = np.random.default_rng(seed)
    x, y, z = _axes(n, size); Lx, Ly, Lz = size
    S = np.zeros(n, np.float32)
    K = 26 if tower else 20; lobes = []
    for k in range(K):
        if tower:
            h = rng.uniform(0.08, 0.82) ** 0.9
            R = Lx * (0.17 - 0.07 * h) * rng.uniform(0.7, 1.15)
            cx, cy = rng.normal(0, 0.05 * Lx, 2) * (0.4 + h); cz = h * Lz; Rz = R * 1.15
        else:
            r = 0.30 * math.sqrt(rng.random()); a = rng.uniform(0, 2 * math.pi)
            cx, cy = r * Lx * math.cos(a), r * Ly * math.sin(a)
            hk = (1 - (r / 0.30) ** 1.6) * rng.uniform(0.35, 1.0)
            cz = Lz * (0.16 + 0.55 * hk); R = Lx * rng.uniform(0.10, 0.22) * (1.15 - 0.5 * cz / Lz); Rz = R * 0.9
        lobes.append((cx, cy, cz, R, Rz))
    gen = list(lobes)
    for g_ in range(2):                                      # 2nd / 3rd generation: small bubbles on the upper surface of each lobe (cauliflower)
        nxt = []
        for cx, cy, cz, R, Rz in gen:
            for _ in range((5 if tower else 6) if g_ == 0 else 4):
                u = rng.normal(size=3); u /= np.linalg.norm(u); u[2] = abs(u[2]) * 0.8 + 0.1
                r2 = R * rng.uniform(0.28, 0.45)
                nxt.append((cx + u[0] * R * 0.85, cy + u[1] * R * 0.85, cz + u[2] * Rz * 0.85, r2, r2))
        lobes += nxt; gen = nxt
    ax = [np.arange(k, dtype=np.float32) * s_ / k + 0.5 * s_ / k for k, s_ in zip(n, size)]
    for cx, cy, cz, R, Rz in lobes:                          # accumulate each compact lobe only inside its bounding box
        c0 = (cx + Lx / 2, cy + Ly / 2, cz); rr = (R, R, Rz)
        sl = tuple(slice(max(0, int((c - r) / s_ * k) - 1), min(k, int((c + r) / s_ * k) + 2)) for c, r, s_, k in zip(c0, rr, size, n))
        if any(q.start >= q.stop for q in sl):
            continue
        xs, ys, zs = (ax[i][sl[i]] for i in range(3))
        d2 = ((xs - c0[0])[:, None, None] ** 2 + (ys - c0[1])[None, :, None] ** 2) / R ** 2 + ((zs - c0[2]) ** 2)[None, None, :] / Rz ** 2
        S[sl] += np.clip(1 - d2, 0, None) ** 2
    zn = z / Lz
    S = S * (1 - 0.35 * decay) * smooth(0.025, 0.09, zn)                  # flat condensation base
    cells = np.array([Lx, Ly, Lz]) / (Lx / (4.0 if tower else 5.0))
    pw = perlin_worley(n, cells, rng, octaves=5)
    f = S * (1 + (1.6 + 0.8 * decay) * (pw - 0.45)) + 0.12 * (pw - 0.5) * smooth(0, 0.25, S)
    f = curl_warp(f, 2.5 + 3 * decay, cells * 1.5, rng)
    return _fade_edges(np.clip(f / FMAX, 0, 1))


def altocumulus(n, size, seed, cell_m=380.0, rows=1.7, cover=0.5):
    """Patch of 100-600 m cloudlets (altocumulus castellanus / stratocumulus lenticularis rows): 2D Worley cells elongated
    across the wind, modulated by large-scale coverage, thin flat-based layer with rounded tops, ragged edge."""
    rng = np.random.default_rng(seed)
    x, y, z = _axes(n, size); Lx, Ly, Lz = size
    cells = np.array([Lx / cell_m, Ly / (cell_m * rows), 3.0])
    w = fbm(worley, n, cells, 2, rng, gain=0.4)
    pw = perlin_worley(n, cells * 1.7, rng, octaves=4)
    big = fbm(perlin, n, np.array([2.5, 2.5, 1.0]), 3, rng)
    zn = z / Lz
    rx, ry = (x / Lx - 0.5) * 2, (y / Ly - 0.5) * 2
    edge = smooth(1.0, 0.8, np.maximum(abs(rx), abs(ry)))                                # always zero at the box border
    patch = smooth(0.42, 0.66, big + 0.12 * (pw - 0.5)) * edge                           # irregular cloud-field outline from large-scale noise
    prof = smooth(0.0, 0.15, zn) * (1 - smooth(0.4, 1.0, zn))                            # thin layer, flat base, rounded tops
    f = (0.65 * w + 0.35 * pw) * (0.75 + 0.5 * big) * patch * prof * 1.3 * (0.6 + 0.8 * cover)
    f = curl_warp(f, 3.0, cells * 0.8, rng)
    return _fade_edges(np.clip(f / FMAX, 0, 1))


def cirrus(n, size, seed, streak=7.0):
    """Wind-stretched fibrous sheet (x is the wind axis), sheared with height, thin (optical depth 0.1-0.6), strongly curl-warped."""
    rng = np.random.default_rng(seed)
    x, y, z = _axes(n, size); Lx, Ly, Lz = size
    zn = z / Lz
    cells = np.array([3.0, 3.0 * streak, 2.0])
    p = fbm(perlin, n, cells, 5, rng, gain=0.55)
    w = fbm(worley, n, cells * np.array([1, 2, 1]), 3, rng)
    cov = fbm(perlin, n, np.array([2.0, 2.0, 1.0]), 3, rng)
    prof = np.exp(-(((zn - 0.5) / 0.28) ** 2))
    f = (0.7 * p + 0.3 * w) * (0.25 + 1.3 * cov ** 1.5) * prof
    f = curl_warp(f, 6.0, cells * 1.2, rng)
    return _fade_edges(np.clip(f / FMAX, 0, 1))


SHADE = {"cumulus": (0.42, 0.06, (0.45, 1.7)), "tower": (0.42, 0.10, (0.45, 1.7)), "alto": (0.70, 0.30, (0.35, 1.2)), "cirrus": (0.42, 0.55, (0.15, 1.0))}   # threshold, edge width (f units), (core floor, f at full core)
TYPES = {"cumulus": cumulus, "tower": lambda n, s, seed, **k: cumulus(n, s, seed, tower=True, **k),
         "alto": altocumulus, "cirrus": cirrus}


# ----------------------------------------------------------------------------- atlas
def atlas_shape(n):
    cols = int(math.ceil(math.sqrt(n[2] * n[1] / n[0] * 1.0)))
    cols = max(1, min(cols, n[2]))
    return cols, int(math.ceil(n[2] / cols))


def bake(kind, n, size, seed, **kw):
    """-> path of the 16-bit atlas PNG (cached)."""
    from PIL import Image
    key = f"v{VERSION}_{kind}_{seed}_{n[0]}x{n[1]}x{n[2]}_{int(size[0])}x{int(size[1])}x{int(size[2])}_" + "_".join(f"{k}{v}" for k, v in sorted(kw.items()))
    path = os.path.join(CACHE, key + ".png")
    if os.path.exists(path):
        return path
    os.makedirs(CACHE, exist_ok=True)
    D = TYPES[kind](n, size, seed, **kw)
    assert D.shape == tuple(n) and D.dtype == np.float32 and 0 <= D.min() and D.max() <= 1.0 + 1e-5, (D.shape, D.min(), D.max())
    assert D.max() * FMAX > 0.9 and (D > 0.1).mean() > 0.003, f"{kind} {seed}: empty cloud"
    assert D[0].max() == 0 and D[-1].max() == 0 and D[:, 0].max() == 0 and D[:, -1].max() == 0 and D[:, :, 0].max() == 0 and D[:, :, -1].max() == 0, "cloud touches the bounding box"
    cols, rows = atlas_shape(n)
    A = np.zeros((rows * n[1], cols * n[0]), np.float32)                  # bottom-origin rows
    for k in range(n[2]):
        r, c = divmod(k, cols)
        A[r * n[1]:(r + 1) * n[1], c * n[0]:(c + 1) * n[0]] = D[:, :, k].T
    Image.fromarray(np.round(np.flipud(A) * 65535).astype(np.uint16)).save(path)
    return path


# ----------------------------------------------------------------------------- Blender
def volume_material(name, path, n, size, sigma, erosion, ero_m, thr, wid, core, phase="MIE", droplet_um=18.0, albedo=0.995, tint=(1, 1, 1)):
    """sigma: peak extinction (1/m). erosion 0..1 strength of procedural fine detail at scale ero_m (metres)."""
    import bpy
    cols, rows = atlas_shape(n)
    nx, ny, nz = n
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = "Non-Color"; img.alpha_mode = "NONE"
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    for nd in list(nt.nodes):
        if nd.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(nd)
    N, Lk = nt.nodes.new, nt.links.new

    def val(x, node, i):
        if isinstance(x, (int, float)):
            node.inputs[i].default_value = x
        elif x is not None:
            Lk(x, node.inputs[i])

    def M(op, a, b=None, c=None, clamp=False):
        nd = N("ShaderNodeMath"); nd.operation = op; nd.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            val(v, nd, i)
        return nd.outputs[0]

    tc = N("ShaderNodeTexCoord"); sep = N("ShaderNodeSeparateXYZ"); Lk(tc.outputs["Generated"], sep.inputs[0])
    gx, gy, gz = sep.outputs
    cx = M("MINIMUM", M("MAXIMUM", gx, 0.5 / nx), 1 - 0.5 / nx)
    cy = M("MINIMUM", M("MAXIMUM", gy, 0.5 / ny), 1 - 0.5 / ny)
    zf = M("MINIMUM", M("MAXIMUM", M("SUBTRACT", M("MULTIPLY", gz, nz), 0.5), 0.0), nz - 1.0)
    k0 = M("FLOOR", zf); t = M("SUBTRACT", zf, k0); k1 = M("MINIMUM", M("ADD", k0, 1.0), nz - 1.0)

    def slab(k):
        col = M("FLOORED_MODULO", k, float(cols)); row = M("FLOOR", M("DIVIDE", k, float(cols)))
        cv = N("ShaderNodeCombineXYZ")
        Lk(M("DIVIDE", M("ADD", col, cx), float(cols)), cv.inputs[0]); Lk(M("DIVIDE", M("ADD", row, cy), float(rows)), cv.inputs[1])
        it = N("ShaderNodeTexImage"); it.image = img; it.interpolation = "Linear"; it.extension = "EXTEND"
        Lk(cv.outputs[0], it.inputs["Vector"])
        sc_ = N("ShaderNodeSeparateColor"); Lk(it.outputs["Color"], sc_.inputs[0])
        return sc_.outputs[0]

    v0, v1 = slab(k0), slab(k1)
    f = M("MULTIPLY", M("ADD", v0, M("MULTIPLY", M("SUBTRACT", v1, v0), t)), FMAX)    # shape field, trilinear
    def SS(x, lo, hi):
        mr = N("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"; mr.clamp = True
        for nm, v in (("Value", x), ("From Min", lo), ("From Max", hi)):
            if isinstance(v, (int, float)):
                mr.inputs[nm].default_value = v
            else:
                Lk(v, mr.inputs[nm])
        return mr.outputs[0]
    if erosion > 0:   # Nubis-style: procedural fine noise shifts the iso-surface, so detail exists at every scale down to ero_m
        mp = N("ShaderNodeMapping"); mp.inputs["Scale"].default_value = tuple(size)
        Lk(tc.outputs["Generated"], mp.inputs[0])
        nz_ = N("ShaderNodeTexNoise"); nz_.noise_dimensions = "3D"; nz_.noise_type = "FBM"; nz_.normalize = True
        nz_.inputs["Scale"].default_value = 1.0 / ero_m; nz_.inputs["Detail"].default_value = 6.0
        nz_.inputs["Roughness"].default_value = 0.6; nz_.inputs["Distortion"].default_value = 0.0
        Lk(mp.outputs[0], nz_.inputs["Vector"])
        f = M("SUBTRACT", f, M("MULTIPLY", M("SUBTRACT", nz_.outputs["Fac"], 0.5), erosion))
    d = SS(f, thr, thr + wid)
    d = M("MULTIPLY", d, M("ADD", core[0], M("MULTIPLY", SS(f, thr, core[1]), 1 - core[0])))
    sig = M("MULTIPLY", d, sigma)
    if phase == "MIE":
        s1 = N("ShaderNodeVolumeScatter"); s1.phase = "MIE"; s1.inputs["Diameter"].default_value = droplet_um
        sc_out = s1.outputs[0]; s1.inputs["Color"].default_value = (*tint, 1)
        Lk(M("MULTIPLY", sig, albedo), s1.inputs["Density"])
    else:   # dual-lobe HG: forward g=0.85 (65 %) + back g=-0.25 (35 %), Kallweit et al. 2017 / Wrenninge
        mix = N("ShaderNodeMixShader"); mix.inputs[0].default_value = 0.35
        for i, g in enumerate((0.85, -0.25)):
            s = N("ShaderNodeVolumeScatter"); s.phase = "HENYEY_GREENSTEIN"; s.inputs["Anisotropy"].default_value = g
            s.inputs["Color"].default_value = (*tint, 1); Lk(M("MULTIPLY", sig, albedo), s.inputs["Density"]); Lk(s.outputs[0], mix.inputs[1 + i])
        sc_out = mix.outputs[0]
    ab = N("ShaderNodeVolumeAbsorption"); Lk(M("MULTIPLY", sig, 1 - albedo), ab.inputs["Density"])
    ad = N("ShaderNodeAddShader"); Lk(sc_out, ad.inputs[0]); Lk(ab.outputs[0], ad.inputs[1])
    Lk(ad.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    m.cycles.volume_sampling = "DISTANCE"; m.cycles.volume_interpolation = "LINEAR"
    return m


def _bake_job(a):
    return bake(*a[:4], **a[4])


def add_volume(name, kind, loc, yaw_deg, n, size, seed, sigma, erosion, ero_m, step_rate=1.0, **kw):
    import bpy
    bk = {k: v for k, v in kw.items() if k in ("decay", "cell_m", "rows", "cover", "streak")}
    path = bake(kind, n, size, seed, **bk)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = tuple(size); o.rotation_euler[2] = math.radians(yaw_deg)
    o.location = (loc[0], loc[1], loc[2] + size[2] / 2)
    thr, wid, core = SHADE[kind]; dc = kw.get("decay", 0.0)
    mat = volume_material(name, path, n, size, sigma, erosion, ero_m, thr + 0.3 * dc, wid + 0.14 * dc, core, **{k: v for k, v in kw.items() if k in ("phase", "droplet_um", "albedo", "tint")})
    mat.cycles.volume_step_rate = step_rate
    o.data.materials.append(mat)
    o.visible_diffuse = o.visible_glossy = False
    return o


def add_cloud_sun(B, el, az):
    """The scene's Sun is tuned for the interior (about 1.5 W/m2 at el 6) and is weak next to the unscaled sky; a real low sun is ~8x the
    diffuse sky. A second sun, with ray visibility restricted to volume scatter (light linking does not reach volumes), restores that ratio without touching the room or terrain."""
    import bpy
    ld = bpy.data.lights.new("CloudSun", "SUN"); ld.angle = math.radians(0.53)
    ld.energy = float(os.environ.get("CLOUD_SUN", 25.0)) * max(0.0, math.sin(math.radians(max(el, 0.5)))) ** 0.35
    k = min(1, max(0, el / 25.0)); k = k * k * (3 - 2 * k)
    ld.color = (1.0, 0.55 + 0.42 * k, 0.30 + 0.58 * k)      # same warm ramp as build_sky's Sun
    o = bpy.data.objects.new("CloudSun", ld); bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = B.sun_vec(el, az).to_track_quat("Z", "Y").to_euler()
    o.visible_diffuse = o.visible_glossy = o.visible_transmission = bool(os.environ.get("VISALL"))   # light ray visibility: this sun only lights volume scattering
    assert o.visible_volume_scatter


RES = {"draft": 0.45, "mid": 0.75, "final": 1.0}


def layout(res_key):
    """name, kind, azimuth, distance m, base altitude m above the house, size (W along bearing, D, H) m, grid (full-res), seed, extra."""
    return [
        # towering cumulus / congestus decaying over the Alps, ~120 km out, tops ~11 km
        ("TowerA", "tower", 266, 85e3, 2600, (20e3, 20e3, 11e3), (384, 384, 384), 11, dict(sigma=0.012, erosion=0.55, ero_m=400, decay=0.15)),
        ("TowerB", "tower", 280, 110e3, 2600, (16e3, 16e3, 8.5e3), (320, 320, 320), 12, dict(sigma=0.012, erosion=0.6, ero_m=350, decay=0.3)),
        # evening cumulus remnants, base ~1.7 km AGL, 6-12 km away
        ("CuA", "cumulus", 277, 7.5e3, 1500, (1500, 1500, 850), (448, 448, 256), 21, dict(sigma=0.1, erosion=0.9, ero_m=28, decay=0.35)),
        ("CuB", "cumulus", 303, 11e3, 1500, (1800, 1800, 800), (448, 448, 224), 22, dict(sigma=0.07, erosion=0.6, ero_m=50, decay=0.5)),
        ("CuC", "cumulus", 289, 15e3, 1600, (1500, 1500, 600), (384, 384, 160), 23, dict(sigma=0.06, erosion=0.65, ero_m=50, decay=0.65)),
        # altocumulus patches 3-4.5 km
        ("AltoA", "alto", 292, 18e3, 3300, (22e3, 16e3, 900), (576, 416, 64), 31, dict(sigma=0.03, erosion=0.5, ero_m=50, cell_m=420, cover=0.5)),
        ("AltoB", "alto", 268, 34e3, 3800, (40e3, 22e3, 1000), (640, 352, 64), 32, dict(sigma=0.03, erosion=0.5, ero_m=70, cell_m=480, cover=0.25)),
        ("AltoC", "alto", 308, 36e3, 4300, (40e3, 24e3, 1000), (640, 384, 64), 33, dict(sigma=0.03, erosion=0.5, ero_m=70, cell_m=520, rows=2.2, cover=0.2)),
        # cirrus, ~9 km
        ("Cirrus", "cirrus", 285, 40e3, 8800, (70e3, 50e3, 1400), (576, 416, 32), 41, dict(sigma=0.0009, erosion=0.45, ero_m=300, phase="HG", streak=7.0, yaw=75)),
    ]


def apply(B, room, el, az):
    import bpy
    quality = os.environ.get("CLOUDS_VOL_RES") or ("final" if B.A["quality"] == "final" else "draft")
    k = RES[quality]
    sel = os.environ.get("CLOUDS_VOL_ONLY")
    for o in [o for o in bpy.data.objects if o.name.startswith("Cloud") or o.name.startswith("Cirrus") or o.name.startswith("Cumulus")]:
        bpy.data.objects.remove(o, do_unlink=True)
    todo = []
    for name, kind, caz, dist, base, size, n_full, seed, ex in layout(quality):
        if sel and name not in sel.split(","):
            continue
        todo.append((name, kind, caz, dist, base, size, n_full, seed, ex))
    import multiprocessing as mp   # bake missing grids on all cores (fork: numpy only, no bpy calls in the workers)
    jobs = [(kd, tuple(max(16, int(round(v * k / 8)) * 8) for v in nf), sz, sd, {q: w for q, w in e_.items() if q in ("decay", "cell_m", "rows", "cover", "streak")}) for _, kd, _, _, _, sz, nf, sd, e_ in todo]
    with mp.get_context("fork").Pool(min(4, os.cpu_count())) as pool:
        pool.map(_bake_job, jobs, chunksize=1)
    for name, kind, caz, dist, base, size, n_full, seed, ex in todo:
        ex = {**dict(phase=os.environ.get("CLOUDS_PHASE", "MIE"), droplet_um=float(os.environ.get("CLOUDS_DROP", 18))), **ex} if kind != "cirrus" else ex
        n = tuple(max(16, int(round(v * k / 8)) * 8) for v in n_full)
        caz = float(os.environ.get("CLOUDS_VOL_AZ", caz))
        a = math.radians(caz)
        loc = (math.sin(a) * dist, math.cos(a) * dist, base)
        o = add_volume("Cloud_" + name, kind, loc, ex.get("yaw", 90 - caz + 180), n, size, seed, step_rate=1.0, **ex)
        print("clouds_vol", name, n, flush=True)
    sc = bpy.context.scene
    add_cloud_sun(B, el, az)
    sc.cycles.volume_bounces = int(os.environ.get("CLOUDS_BOUNCES", 24 if quality == "final" else 8))
    sc.cycles.volume_max_steps = 4096
    sc.cycles.volume_step_rate = float(os.environ.get("CLOUDS_STEP", 1.0))
    sc.cycles.volume_preview_step_rate = sc.cycles.volume_step_rate
