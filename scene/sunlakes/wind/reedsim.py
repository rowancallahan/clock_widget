"""Reed (and hanging willow twig) wind dynamics: discrete elastic rods in a turbulent, time-periodic wind field.  See README.md.

Pure array code on a module `xp` (numpy here, cupy on the GPU: bake_gpu.py); no bpy. Coordinates are the CGF of veg_common
(x right of the photo view, y view heading, z up, metres). Stem tables use the schema of veg_reeds.export_stems().

ROD. A stem is a chain of N rigid segments of length l = hgt / N, clamped at its pivot along `droot`. Generalised coordinates:
q[s, j] = (u, v) = horizontal components of the unit direction d_j of segment j (absolute, not relative), d_j = (u, v, w),
w = sgn * sqrt(1 - u^2 - v^2) (sgn = +1 upright reeds, -1 hanging twigs). So the rod is exactly inextensible, and twist is ignored.
Node i (the top of segment i) is x_i = pivot + sum_{j<=i} l d_j and carries the lumped mass m_i (culm + leaves + seed head).
    M(q) qdd = Q,   M[(j,a),(k,b)] = l^2 mu_max(j,k) (delta_ab + g_ja g_kb),  g = q / w,  mu_i = sum_{n>=i} m_n
    Q = J^T (F - m a_c) - dV/dq - beta K qd,   J^T G = l * revcumsum(G_xy - g G_z)
    V = 1/2 sum_j k_j |d_j - d_{j-1}|^2,  k_j = EI(s_j) / l,  EI = E I0 (d(s) / d0)^4       (straight natural shape, d_{-1} = droot)
    F_i = m_i g_vec + 1/2 rho CdA_i |U_n| U_n + contact,   U_n = normal part of (wind - node velocity)
Time stepping is linearly implicit in the bending stiffness and the material damping (A = M + (dt beta + dt^2) K), explicit in the rest.
WIND. U(x, y, z, t) = prof(z) * (Ubar + u'(x, y, t)): a mean wind plus Kaimal-spectrum gusts as a sum of travelling plane waves whose
frequencies are all multiples of 1 / T, so the field is exactly periodic in time with period T (see Wind).
CONTACT. Each node is dragged towards the mean velocity / displacement of the same node on its K nearest stems (a gather; no collision).
"""
import math
import numpy as np

RHO, GRAV = 1.15, 9.81        # air density at 30 C / 340 m, kg/m3
N_PROTO_PHRAG, N_PROTO_CAT = 6, 4          # veg_reeds: idx < 6 phragmites, < 10 cattail, else broken phragmites
FRONT = ((-7.2, 14.8), (8.3, 20.9))        # veg_common.FRONT (copied: this package must import without bpy)

# Per kind and season. d0: base diameter (m) at hgt = href; tip: tip/base diameter; hollow: I factor; E (Pa); rho_t: tissue density (kg/m3);
# leaf_m (kg/m) and leaf_w (m, extra drag width) between s = leaf_s[0] and leaf_s[1]; head_m (kg), head_cda (m2) at s = head_s; zeta: material damping.
KINDS = {
    "phrag": dict(href=1.8, d0=0.009, tip=0.45, hollow=0.87, area=0.64, cd=1.1, leaf_s=(0.2, 0.95), head_s=1.0, sgn=1.0,
                  july=dict(E=5e9, rho_t=700.0, leaf_m=0.010, leaf_w=0.022, head_m=0.003, head_cda=0.008, zeta=0.04),
                  photo=dict(E=9e9, rho_t=350.0, leaf_m=0.003, leaf_w=0.015, head_m=0.0015, head_cda=0.006, zeta=0.025)),
    "cattail": dict(href=1.5, d0=0.012, tip=0.5, hollow=1.0, area=1.0, cd=1.1, leaf_s=(0.0, 0.9), head_s=0.9, sgn=1.0,
                    july=dict(E=1.0e9, rho_t=350.0, leaf_m=0.030, leaf_w=0.060, head_m=0.020, head_cda=0.004, zeta=0.06),
                    photo=dict(E=1.5e9, rho_t=200.0, leaf_m=0.008, leaf_w=0.035, head_m=0.008, head_cda=0.004, zeta=0.04)),
    "broken": dict(href=1.6, d0=0.009, tip=0.6, hollow=0.87, area=0.64, cd=1.1, leaf_s=(0.2, 0.95), head_s=1.0, sgn=1.0,
                   july=dict(E=5e9, rho_t=700.0, leaf_m=0.008, leaf_w=0.025, head_m=0.0, head_cda=0.0, zeta=0.05),
                   photo=dict(E=9e9, rho_t=350.0, leaf_m=0.003, leaf_w=0.012, head_m=0.0, head_cda=0.0, zeta=0.03)),
    "twig": dict(href=1.0, d0=0.003, tip=0.35, hollow=1.0, area=1.0, cd=1.1, leaf_s=(0.1, 1.0), head_s=1.0, sgn=-1.0,     # hanging willow branchlet
                 july=dict(E=3e9, rho_t=800.0, leaf_m=0.012, leaf_w=0.012, head_m=0.0, head_cda=0.0, zeta=0.05),
                 photo=dict(E=3e9, rho_t=800.0, leaf_m=0.001, leaf_w=0.008, head_m=0.0, head_cda=0.0, zeta=0.05)),
}
KIND_NAMES = list(KINDS)


def kind_of_idx(idx):
    return np.where(idx < N_PROTO_PHRAG, 0, np.where(idx < N_PROTO_PHRAG + N_PROTO_CAT, 1, 2)).astype(np.int32)


def synthetic_stems(n=2000, seed=8, x_range=(-6.0, 6.0), depth=(-0.25, 6.5)):
    """A patch of the reed band in the export_stems schema (statistics copied from veg_reeds.stem_points), for runs without Blender."""
    rng = np.random.default_rng(seed)
    f0, f1 = np.array(FRONT[0]), np.array(FRONT[1])
    t_ = (f1 - f0) / np.linalg.norm(f1 - f0); nrm = np.array([-t_[1], t_[0]])
    a = rng.uniform(x_range[0], x_range[1], n) / t_[0]; s = depth[0] + (depth[1] - depth[0]) * rng.random(n)
    P = f0 + a[:, None] * t_ + s[:, None] * nrm
    sm = np.clip((s + 0.3) / 2.8, 0, 1); sm = sm * sm * (3 - 2 * sm)
    u = rng.random(n)
    idx = np.where(u < 0.50, rng.integers(0, 6, n), np.where(u < 0.82, 6 + rng.integers(0, 4, n), 10 + rng.integers(0, 3, n))).astype(np.int32)
    Hs = np.concatenate([rng.uniform(1.6, 2.0, 6), rng.uniform(1.3, 1.7, 4), rng.uniform(1.4, 1.8, 3)])
    hfac = (0.65 + 0.45 * sm) * rng.uniform(0.8, 1.15, n)
    lean = rng.normal(0, 0.10, (n, 2)) + np.array([0.0, -0.04])
    z = -0.010 * P[:, 1] - 0.95 * np.clip((s + 0.3) / 4.8, 0, 1) ** 2 - 0.03
    return dict(pivot=np.stack([P[:, 0], P[:, 1], z], -1).astype(np.float32), idx=idx, rot=np.stack([lean[:, 0], lean[:, 1], rng.uniform(0, 2 * np.pi, n)], -1),
                scl=np.stack([hfac, hfac, hfac], -1), phase=rng.uniform(0, 2 * np.pi, n), stiff=rng.uniform(0.6, 1.6, n) * (0.8 + 0.4 * (kind_of_idx(idx) == 1)),
                hgt=Hs[idx] * hfac, rnd=rng.random(n), stem_id=np.arange(n, dtype=np.int32))


def twig_stems(n=400, seed=3, centre=(9.5, 21.0, 5.5), radius=3.0):
    """Hanging willow branchlets on a crown shell (stretch goal: the same kernel with sgn = -1)."""
    rng = np.random.default_rng(seed)
    az = rng.uniform(0, 2 * np.pi, n); r = radius * np.sqrt(rng.random(n))
    piv = np.stack([centre[0] + r * np.cos(az), centre[1] + r * np.sin(az), centre[2] - 0.25 * r * r / radius + rng.normal(0, 0.2, n)], -1)
    return dict(pivot=piv.astype(np.float32), kind=np.full(n, 3, np.int32), rot=np.concatenate([rng.normal(0, 0.15, (n, 2)), np.zeros((n, 1))], -1),
                stiff=rng.uniform(0.7, 1.4, n), hgt=rng.uniform(0.6, 1.5, n), stem_id=np.arange(n, dtype=np.int32))


def rods(stems, season="july", nseg=8, contact_k=6):
    """Rod constants (numpy, float64) from a stem table."""
    assert season in ("photo", "july"), season
    hgt = np.asarray(stems["hgt"], float); S = len(hgt); N = nseg
    kind = np.asarray(stems["kind"]) if "kind" in stems else kind_of_idx(np.asarray(stems["idx"]))
    stiff = np.asarray(stems["stiff"], float)
    g = lambda key: np.array([KINDS[k].get(key, KINDS[k][season].get(key)) for k in KIND_NAMES])[kind]      # per-stem parameter
    l = hgt / N
    sm = (np.arange(N) + 0.5) / N; sj = np.arange(N) / N                     # segment mids, joints
    sc = hgt / g("href")
    d0 = g("d0") * sc
    dia = lambda s: d0[:, None] * (1 - (1 - g("tip")[:, None]) * s[None])
    EI = (g("E") * g("hollow") * math.pi / 64 * stiff)[:, None] * dia(sj) ** 4
    ls = np.array([KINDS[k]["leaf_s"] for k in KIND_NAMES])[kind]
    leafy = (sm[None] >= ls[:, :1]) & (sm[None] <= ls[:, 1:])
    mu = g("rho_t")[:, None] * g("area")[:, None] * math.pi / 4 * dia(sm) ** 2 + g("leaf_m")[:, None] * leafy          # kg/m per segment
    mseg = mu * l[:, None]
    m = 0.5 * mseg; m[:, :-1] += 0.5 * mseg[:, 1:]; m[:, -1] += 0.25 * mseg[:, -1]        # node i: half of the segment below and above
    cda = g("cd")[:, None] * (dia(sm) + g("leaf_w")[:, None] * leafy) * l[:, None]
    ih = np.clip(np.round(g("head_s") * N).astype(int) - 1, 0, N - 1)
    m[np.arange(S), ih] += g("head_m") * sc ** 2; cda[np.arange(S), ih] += g("head_cda") * sc ** 2
    sgn = g("sgn")
    a, b, yaw = np.asarray(stems["rot"], float).T                            # Euler XYZ: z axis -> Rz(yaw) (cos a sin b, -sin a, cos a cos b)
    dx, dy = np.cos(a) * np.sin(b), -np.sin(a)
    droot = np.stack([np.cos(yaw) * dx - np.sin(yaw) * dy, np.sin(yaw) * dx + np.cos(yaw) * dy, np.cos(a) * np.cos(b)], -1) * sgn[:, None]
    k = EI / l[:, None]
    K = np.zeros((S, N, N)); i = np.arange(N)
    K[:, i, i] = k; K[:, i[:-1], i[:-1]] += k[:, 1:]; K[:, i[:-1], i[1:]] = -k[:, 1:]; K[:, i[1:], i[:-1]] = -k[:, 1:]
    mut = np.cumsum(m[:, ::-1], 1)[:, ::-1]
    Lmu = (l * l)[:, None, None] * mut[:, np.maximum(i[:, None], i[None])]
    w1 = np.sqrt(np.linalg.eigvals(np.linalg.solve(Lmu, K)).real.min(1))     # fundamental (rad/s), upright, no gravity
    beta = 2 * g("zeta") / w1
    piv = np.asarray(stems["pivot"], float)
    from scipy.spatial import cKDTree
    kk = min(contact_k, S - 1)
    nbr = cKDTree(piv[:, :2]).query(piv[:, :2], kk + 1)[1][:, 1:]
    return dict(S=S, N=N, l=l, m=m, cda=cda, k=k, K=K, Lmu=Lmu, beta=beta, droot=droot, sgn=sgn, piv=piv, nbr=nbr, hgt=hgt, f1=w1 / (2 * math.pi), kind=kind)


class Wind:
    """Time-periodic gust field at canopy-top height.  wind(t) -> (S, 2) horizontal velocity (CGF x, y) at each stem pivot.

    Along-wind u' and cross-wind v' are sums of plane waves a cos(k . x - omega t + phi) with omega = 2 pi m / T, m = 1..fmax T:
    amplitudes from the Kaimal surface-layer spectra S_u, S_v at height zref (a^2 = 2 S df / nsub), frozen-turbulence streamwise
    wavenumber k_s = omega / Uc, and nsub cross-wind wavenumbers per frequency drawn from the Lorentzian that gives the Davenport
    coherence exp(-c_y f dy / Uc). Energy below f = 1 / T (slow changes of the mean) is not represented."""

    def __init__(s, xy, T=16.0, U=3.5, dir_deg=200.0, zref=2.0, z0=0.03, fmax=3.0, nsub=6, c_y=6.0, seed=1, gust=1.0, xp=np, dtype=np.float32):
        rng = np.random.default_rng(seed)
        s.T, s.U, s.xp = T, U, xp
        s.ustar = 0.4 * U / math.log(zref / z0)
        mm = np.repeat(np.arange(1, int(fmax * T) + 1), nsub); f = mm / T; n = f * zref / U
        Su = s.ustar ** 2 * 105 * (zref / U) / (1 + 33 * n) ** (5 / 3); Sv = s.ustar ** 2 * 17 * (zref / U) / (1 + 9.5 * n) ** (5 / 3)
        a = math.radians(dir_deg); e1 = np.array([math.cos(a), math.sin(a)]); e2 = np.array([-e1[1], e1[0]])
        s.mean = xp.asarray(U * e1, dtype)
        s.omega = xp.asarray(2 * np.pi * f)
        E = []
        for Sx in (Su, Sv):
            amp = gust * np.sqrt(2 * Sx / T / nsub)
            ks = 2 * np.pi * f / U
            kc = c_y * f / U * np.tan(np.pi * 0.8 * (rng.random(len(f)) - 0.5))        # Lorentzian, tails cut at 3.1 half-widths
            th = (xy @ e1)[:, None] * ks[None] + (xy @ e2)[:, None] * kc[None] + rng.uniform(0, 2 * np.pi, len(f))[None]
            E.append(amp[None] * np.exp(1j * th))
        E = E[0][:, None, :] * e1[None, :, None] + E[1][:, None, :] * e2[None, :, None]            # (S, 2, M) complex
        s.E = xp.asarray(E.reshape(len(xy) * 2, -1), np.complex64 if dtype == np.float32 else np.complex128)
        s.sigma = (float(np.sqrt((gust ** 2 * Su / T / nsub).sum())), float(np.sqrt((gust ** 2 * Sv / T / nsub).sum())))   # realised std of u', v'
        s.sigma_kaimal = (math.sqrt(105 / 33 * 1.5) * s.ustar, math.sqrt(17 / 9.5 * 1.5) * s.ustar)

    def __call__(s, t):
        xp = s.xp
        return s.mean[None] + (s.E @ xp.exp(-1j * s.omega * t).astype(s.E.dtype)).real.reshape(-1, 2)


class Sim:
    """State q, v (S, N, 2).  step(t, dt) advances one step with the wind at time t."""

    def __init__(s, rod, wind, xp=np, dtype=np.float64, hc=None, atten=2.0, cv=3.0, kc=6.0, damp_extra=0.0, free=None):
        s.xp, s.wind, s.dtype = xp, wind, dtype
        A = lambda a: xp.asarray(a, dtype)
        s.S, s.N = rod["S"], rod["N"]
        s.l, s.m, s.cda, s.k = A(rod["l"])[:, None], A(rod["m"]), A(rod["cda"]), A(rod["k"])[..., None]
        s.K, s.Lmu, s.beta = A(rod["K"]), A(rod["Lmu"]), A(rod["beta"])
        s.droot, s.sgn = A(rod["droot"]), A(rod["sgn"])[:, None]
        s.nbr = xp.asarray(rod["nbr"])
        s.hc = float(np.percentile(rod["hgt"], 85)) if hc is None else hc      # canopy height for the wind profile
        s.free = free                                                           # not None: no canopy profile, wind * free (willow crown)
        s.atten, s.cv, s.kc, s.damp_extra = atten, cv, kc, damp_extra
        s.cw = A(np.linspace(0.3, 1.0, s.N))[None, :, None]                      # contact acts mostly on the upper stem
        s.eye = xp.eye(2, dtype=dtype)
        s.Lmu2 = xp.repeat(xp.repeat(s.Lmu, 2, 1), 2, 2)
        s.q = xp.repeat(s.droot[:, None, :2], s.N, 1).copy(); s.v = xp.zeros_like(s.q)
        s.X0 = None; s._A = {}

    def kin(s):
        xp, q, v = s.xp, s.q, s.v
        w = s.sgn * xp.sqrt(1 - (q * q).sum(-1))
        wd = -(q * v).sum(-1) / w
        d = xp.concatenate([q, w[..., None]], -1); dd = xp.concatenate([v, wd[..., None]], -1)
        return w, wd, d, xp.cumsum(s.l[..., None] * d, 1), xp.cumsum(s.l[..., None] * dd, 1)

    def step(s, t, dt, windscale=1.0):
        xp, q, v = s.xp, s.q, s.v
        w, wd, d, X, V = s.kin()
        g = q / w[..., None]
        ac = xp.cumsum(s.l * (-((v * v).sum(-1) + wd * wd) / w), 1)
        zr = xp.clip(X[..., 2] / s.hc, 0.02, None)                             # height above the stem's own pivot / canopy height
        prof = xp.where(zr < 1, xp.exp(s.atten * (zr - 1)), 1 + 0.3 * xp.log(zr)) if s.free is None else xp.full_like(zr, s.free)
        rel = -V
        rel[..., :2] += (windscale * s.wind(t)).astype(s.dtype)[:, None, :] * prof[..., None]
        reln = rel - (rel * d).sum(-1, keepdims=True) * d
        F = (0.5 * RHO * s.cda * xp.sqrt((reln * reln).sum(-1)))[..., None] * reln
        if s.cv or s.kc:
            Xd = X - s.X0
            F += s.m[..., None] * s.cw * (s.cv * (V[s.nbr].mean(1) - V) + s.kc * (Xd[s.nbr].mean(1) - Xd))
        F[..., 2] -= s.m * (GRAV + ac)
        F -= s.damp_extra * s.m[..., None] * V
        R = xp.cumsum(F[:, ::-1], 1)[:, ::-1]
        Q = s.l[..., None] * (R[..., :2] - g * R[..., 2:])
        ke = s.k * (d - xp.concatenate([s.droot[:, None], d[:, :-1]], 1))
        Tn = ke - xp.concatenate([ke[:, 1:], xp.zeros_like(ke[:, :1])], 1)
        Kv = s.K @ v
        Q -= Tn[..., :2] - g * Tn[..., 2:] + s.beta[:, None, None] * Kv
        n2 = 2 * s.N
        if dt not in s._A:        # constant part of A = M + (dt beta + dt^2) K, rows/cols interleaved (j, a) -> 2 j + a
            s._A = {dt: ((s.Lmu + s.K * (dt * s.beta + dt * dt)[:, None, None])[:, :, None, :, None] * s.eye[None, None, :, None, :]).reshape(s.S, n2, n2)}
        gf = g.reshape(s.S, n2)
        A = s._A[dt] + s.Lmu2 * (gf[:, :, None] * gf[:, None, :])
        dv = xp.linalg.solve(A, (dt * (Q - dt * Kv)).reshape(s.S, n2, 1))
        s.v = v + dv.reshape(s.S, s.N, 2)
        s.q = q + dt * s.v
        return X

    def relax(s, seconds=4.0, dt=1 / 240):
        """Static no-wind equilibrium under gravity (the rest pose = the Blender prototype); defines X0 for displacement outputs."""
        s.X0 = s.kin()[3]
        cv, kc, de = s.cv, s.kc, s.damp_extra
        s.cv = s.kc = 0.0; s.damp_extra = 8.0
        for _ in range(int(seconds / dt)):
            s.step(0.0, dt, windscale=0.0)
        s.cv, s.kc, s.damp_extra = cv, kc, de
        s.v[:] = 0
        s.X0 = s.kin()[3]
        s.q0 = s.q.copy()
        return s.X0


def run_loop(sim, T, fps=30, sub=8, warm=8.0, extra=1.0, log=None):
    """Simulate `warm` s, then record T + extra s of frames.  The recorded window starts at wind time 0 (the wind has period T).
    Returns q frames (F + Fx, S, N, 2) float32 as numpy; frame f is the state at t = f / fps."""
    xp = sim.xp
    dt = 1.0 / (fps * sub)
    F = round(T * fps); assert abs(F - T * fps) < 1e-9, "T * fps must be an integer"
    nw, nx = round(warm * fps), round(extra * fps)
    out = np.empty((F + nx, sim.S, sim.N, 2), np.float32)
    for f in range(-nw, F + nx):
        if f >= 0:
            out[f] = np.asarray(sim.q.get() if hasattr(sim.q, "get") else sim.q)
        ramp = min(1.0, (f + nw) / max(1.0, 0.25 * nw))                    # wind fades in over the first quarter of the warm-up
        for i in range(sub):
            sim.step((f + i / sub) / fps, dt, windscale=ramp if f < 0 else 1.0)
        qmax = float(xp.abs(sim.q).max())
        assert qmax < 0.97 and math.isfinite(qmax), f"stem bent past the q chart (|q| = {qmax}) at frame {f}"
        if log and f % fps == 0:
            log(f, qmax)
    return out


def positions(qf, rod):
    """q frames (..., S, N, 2) -> node positions relative to the pivot (..., S, N, 3)."""
    w = rod["sgn"][:, None] * np.sqrt(1 - (qf.astype(np.float64) ** 2).sum(-1))
    return np.cumsum(rod["l"][:, None, None] * np.concatenate([qf, w[..., None]], -1), -2)
