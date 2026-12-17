"""Micro-scratch fields (random-walk + cubic Bezier) and circular polishing swirls.

Physical model: each scratch is a V-groove of width w (5-50 um) and depth d = depth_ratio*w, cross-section area A = w*d/2.
Rasterisation conserves groove *volume*: samples along the path deposit A*ds into a splat buffer, which is blurred with
sigma = max(FWHM/2.355, 0.6 texel). Sub-texel scratches therefore get shallower/wider in the map (correct pre-filtering,
no aliasing sparkle) while their anisotropic reflection (direction map, coverage) stays intact.
Original implementation; no third-party code adapted.
"""
import numpy as np
from scipy import ndimage as ndi
from common import MapSet, rng


def _walk(r, p0, theta, length_tx, turn, step=0.5):
    n = max(2, int(length_tx / step))
    th = theta + np.cumsum(r.normal(0, turn, n)) * np.sqrt(step)
    return p0 + np.cumsum(np.stack([np.cos(th), np.sin(th)], 1) * step, 0)


def _bezier(r, p0, theta, length_tx, bend, step=0.5):
    d = np.array([np.cos(theta), np.sin(theta)]); nrm = np.array([-d[1], d[0]])
    P = [p0, p0 + d * length_tx / 3 + nrm * r.normal(0, bend) * length_tx, p0 + d * 2 * length_tx / 3 + nrm * r.normal(0, bend) * length_tx, p0 + d * length_tx]
    n = max(4, int(length_tx / step))
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3]


def _samples(p, width, area, tu):
    seg = np.diff(p, axis=0); ds = np.linalg.norm(seg, axis=1); t = np.arctan2(seg[:, 1], seg[:, 0]); m = 0.5 * (p[1:] + p[:-1])
    wc = width / tu * ds                                       # covered area in texel^2
    return m[:, 0], m[:, 1], area * ds / tu, wc, np.cos(2 * t) * wc, np.sin(2 * t) * wc   # height-sum per sample: see header


def render_paths(ms, paths, width_um, area_um2, wrap, nbins=6):
    """Rasterise polylines (texel coords x,y) -> (height_um, coverage 0..1, direction vec (h,w,2) = sum cov*(cos2t,sin2t))."""
    h, w, tu = ms.h, ms.w, ms.texel_um
    width_um = np.asarray(width_um); area_um2 = np.asarray(area_um2)
    edges = np.geomspace(width_um.min() * 0.999, width_um.max() * 1.001, nbins + 1)
    bin_of = np.clip(np.searchsorted(edges, width_um) - 1, 0, nbins - 1)
    hgt, cov, dirv = np.zeros((h, w), np.float32), np.zeros((h, w), np.float32), np.zeros((h, w, 2), np.float32)
    mode = "wrap" if wrap else "constant"
    for b in range(nbins):
        idx = np.nonzero(bin_of == b)[0]
        if len(idx) == 0:
            continue
        P = [np.concatenate(a) for a in zip(*[_samples(paths[i], width_um[i], area_um2[i], tu) for i in idx])]
        X, Y = P[0], P[1]
        sig = max(float(np.sqrt(edges[b] * edges[b + 1])) / 2.355 / tu, 0.6)
        x0, y0 = np.floor(X).astype(int), np.floor(Y).astype(int); fx, fy = X - x0, Y - y0
        acc = np.zeros((4, h, w), np.float32)
        for dx, dy, wt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
            xi, yi = x0 + dx, y0 + dy
            if wrap:
                xi, yi, ok = xi % w, yi % h, np.ones(len(xi), bool)
            else:
                ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
            lin = yi[ok] * w + xi[ok]
            for k in range(4):
                acc[k] += np.bincount(lin, weights=(P[2 + k] * wt)[ok], minlength=h * w).reshape(h, w)
        hgt += ndi.gaussian_filter(acc[0], sig, mode=mode); cov += ndi.gaussian_filter(acc[1], sig, mode=mode)
        dirv[..., 0] += ndi.gaussian_filter(acc[2], sig, mode=mode); dirv[..., 1] += ndi.gaussian_filter(acc[3], sig, mode=mode)
    return -hgt, np.clip(cov, 0, 1), dirv


def _finish(ms, hgt, cov, dirv, rough_gain, color, aniso_gain):
    mag = np.sqrt(dirv[..., 0] ** 2 + dirv[..., 1] ** 2) + 1e-12
    dirn = dirv / mag[..., None]
    strength = np.clip(cov * aniso_gain, 0, 1) * np.clip(mag / (cov + 1e-12), 0, 1)
    ms.add(height=hgt, rough=rough_gain * cov, aniso=(dirn * strength[..., None]).astype(np.float32), color=cov[..., None] * np.asarray(color, np.float32))
    return ms


def scratch_field(ms, seed, wrap=True, density_per_cm2=30.0, width_um=(5, 50), depth_ratio=0.35, length_mm=(1.5, 25.0),
                  dominant=0.0, spread=0.35, bezier_frac=0.4, rough_gain=0.5, color=(0.02, 0.02, 0.015), aniso_gain=6.0, turn=0.05):
    """Random scratches. dominant = mean direction (rad, +x = U), spread = std of direction (rad; ~1.8 = isotropic)."""
    r = rng(seed, "scratch")
    area_cm2 = ms.size_m[0] * ms.size_m[1] * 1e4
    n = int(density_per_cm2 * area_cm2)
    assert 0 < n < 400000, n
    tu = ms.texel_um
    wu = np.exp(r.uniform(np.log(width_um[0]), np.log(width_um[1]), n))
    L = np.exp(r.uniform(np.log(length_mm[0]), np.log(length_mm[1]), n)) * 1000 / tu
    th = r.normal(dominant, spread, n)
    p0 = r.uniform(0, 1, (n, 2)) * [ms.w, ms.h]
    paths = [(_bezier(r, p0[i], th[i], L[i], 0.05) if r.random() < bezier_frac else _walk(r, p0[i], th[i], L[i], turn)) for i in range(n)]
    area = 0.5 * wu * (depth_ratio * wu)
    return _finish(ms, *render_paths(ms, paths, wu, area, wrap), rough_gain, color, aniso_gain)


def swirl_field(ms, seed, wrap=True, centers_per_cm2=0.5, radius_mm=(4, 18), arcs_per_center=120, width_um=(5, 12), depth_ratio=0.2,
                rough_gain=0.25, aniso_gain=5.0, color=(0.01, 0.01, 0.008)):
    """Circular polishing (rotary buffing): many concentric arcs around random centres; tangent direction circles the centre."""
    r = rng(seed, "swirl")
    area_cm2 = ms.size_m[0] * ms.size_m[1] * 1e4
    nc = max(1, int(round(centers_per_cm2 * area_cm2)))
    assert nc * arcs_per_center < 400000
    tu = ms.texel_um
    paths, wu = [], []
    for c in r.uniform(0, 1, (nc, 2)) * [ms.w, ms.h]:
        R = r.uniform(*radius_mm) * 1000 / tu
        for _ in range(arcs_per_center):
            rad = R * np.sqrt(r.uniform(0.02, 1))
            a0, span = r.uniform(0, 2 * np.pi), r.uniform(0.3, 2.5)
            n = max(4, int(rad * span / 0.5))
            a = a0 + np.linspace(0, span, n)
            paths.append(c + rad * np.stack([np.cos(a), np.sin(a)], 1))
            wu.append(np.exp(r.uniform(np.log(width_um[0]), np.log(width_um[1]))))
    wu = np.array(wu)
    return _finish(ms, *render_paths(ms, paths, wu, 0.5 * wu * depth_ratio * wu, wrap), rough_gain, color, aniso_gain)
