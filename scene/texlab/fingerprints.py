"""Procedural fingerprints: oriented-sinusoid ridge field with phase singularities (minutiae) as oily smudges.

Ridge pattern = 0.5 + 0.5 cos(2 pi phi(x,y)); phi = elliptic radius (whorl) / arch bump (arch) / blend (loop), plus fbm phase warp.
Each minutia adds s * atan2(y-yk, x-xk) / 2pi to phi (s = +-1): a unit phase dislocation, which is exactly a ridge ending or
bifurcation (cf. the phase-portrait view of fingerprints, Larkin & Fletcher 2007, Pattern Recognition 40(1)). Idea only; code original.
Ridge pitch 0.5 mm; print ~14 x 18 mm. Pitch < 4 texels is band-limited (blurred) so low-res maps degrade to a smudge, not noise.
"""
import numpy as np
from scipy import ndimage as ndi
from common import MapSet, rng, fbm, smoothstep


def _patch(r, texel_um, kind, pitch_um=500.0, size_um=(14000, 18000)):
    pw, ph = int(size_um[0] / texel_um) | 1, int(size_um[1] / texel_um) | 1
    assert pw >= 8 and ph >= 8, "map too coarse for fingerprints"
    y, x = (np.mgrid[0:ph, 0:pw] - [[[ph // 2]], [[pw // 2]]]) * texel_um / 1000.0          # mm, centred
    pitch = pitch_um / 1000.0
    warp = 0.5 * fbm((ph, pw), r, 4, 3, wrap=False)
    if kind == "whorl":
        phi = np.hypot(x / 1.0, y / 1.25) / pitch
    elif kind == "arch":
        phi = (y + 4.5 * np.exp(-(x / 4.0) ** 2) * 1.0) / pitch
    else:   # loop: whorl core on the upper part blending into arches below
        wh = np.hypot(x / 1.1, np.minimum(y + 2, 0) / 1.4) / pitch
        phi = np.where(y > -2, (y + 4.0 * np.exp(-(x / 3.5) ** 2)) / pitch * 0.6 + wh * 0.4, wh)
    phi = phi + warp
    for _ in range(r.integers(5, 12)):
        xk, yk = r.uniform(-5, 5), r.uniform(-7, 7)
        phi += r.choice([-1, 1]) * np.arctan2(y - yk, x - xk) / (2 * np.pi)
    ridge = 0.5 + 0.5 * np.cos(2 * np.pi * phi)
    ridge = smoothstep(0.35, 0.65, ridge)
    if pitch_um / texel_um < 4:
        ridge = ndi.gaussian_filter(ridge, 0.5 * (4 * texel_um / pitch_um))
    env = np.clip(1.15 - np.hypot(x / 7.0, y / 9.0) ** 3, 0, 1)                                 # contact-pressure envelope
    broken = smoothstep(-0.9, 0.3, fbm((ph, pw), r, 5, 3, wrap=False) + 1.3 * env - 0.3)         # uneven pressure / skipped ridges
    return (ridge * env * broken).astype(np.float32)


def fingerprint_field(ms, seed, wrap=True, count=6, mode="brass", weight=None, min_gap_mm=12.0, opacity=(0.25, 0.9)):
    """Sparse prints. weight: optional (h,w) map; positions sampled ~ weight (e.g. touch halo), else uniform.
    mode 'brass' lowers roughness (oil fills micro-grooves); 'glass' leaves a slightly rougher film (visible by transmission/reflection contrast)."""
    r = rng(seed, "fp")
    oil = np.zeros((ms.h, ms.w), np.float32)
    gap = min_gap_mm * 1000 / ms.texel_um
    placed = []
    p = None if weight is None else (weight.ravel() + 1e-9) / (weight.sum() + 1e-9 * weight.size)
    tries = 0
    while len(placed) < count and tries < 500:
        tries += 1
        i = r.choice(ms.h * ms.w, p=p) if p is not None else r.integers(ms.h * ms.w)
        c = np.array([i % ms.w, i // ms.w], float)
        if any(np.hypot(*(c - q)) < gap for q in placed):
            continue
        placed.append(c)
        pat = _patch(r, ms.texel_um * r.uniform(0.85, 1.15), r.choice(["whorl", "loop", "loop", "arch"]))
        pat = ndi.rotate(pat, r.uniform(0, 360), reshape=True, order=1)
        pat = pat * r.uniform(*opacity)
        ph, pw = pat.shape
        ys, xs = (np.arange(ph) + int(c[1]) - ph // 2), (np.arange(pw) + int(c[0]) - pw // 2)
        if wrap:
            ys, xs = ys % ms.h, xs % ms.w
        else:
            ky, kx = (ys >= 0) & (ys < ms.h), (xs >= 0) & (xs < ms.w)
            ys, xs, pat = ys[ky], xs[kx], pat[np.ix_(ky, kx)]
        sub = oil[np.ix_(ys, xs)]
        oil[np.ix_(ys, xs)] = 1 - (1 - sub) * (1 - pat)
    assert len(placed) >= 1, "no fingerprint could be placed"
    rg = -0.18 if mode == "brass" else 0.06
    ms.add(height=0.8 * oil, rough=rg * oil, spec=-0.04 * oil, coat=0.8 * oil)
    return oil, len(placed)
