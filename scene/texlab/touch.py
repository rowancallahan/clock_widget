"""Touch wear: polishing (lower roughness) in the contact core, grime build-up in a halo around it.

Hotspots are world-space segments (p0, p1, radius, weight): a point contact has p0 == p1, a rail/edge a segment. Heat at a
surface point = gaussian of the distance to the segment, gated by (a) the surface facing the hand (normal . to-hand > -0.1)
and (b) an unobstructed numpy raycast to the hand through `occluders` (other objects' triangles; not the object itself).
Model (original): polish = 1-exp(-3*core), grime = halo * (1 - polish^2) so dirt accumulates just outside the rubbed core.
"""
import numpy as np
from common import MapSet, rng, fbm, smoothstep
import bake

PRESETS = {   # per-material response: (rough_polish, rough_grime, spec_polish, spec_grime, color_polish RGB, color_grime RGB, coat_polish, coat_grime)
    "brass": (-0.14, 0.12, 0.10, -0.12, (0.05, 0.045, 0.03), (-0.06, -0.08, -0.10), 0.0, 0.25),
    "varnish": (-0.10, 0.08, 0.06, -0.06, (0.0, 0.0, 0.0), (-0.05, -0.06, -0.07), 0.15, 0.35),
    "leather": (-0.22, 0.10, 0.05, -0.05, (-0.03, -0.03, -0.025), (-0.05, -0.055, -0.06), 0.0, 0.2),
    "glass": (0.0, 0.04, 0.0, 0.0, (0, 0, 0), (-0.02, -0.02, -0.02), 0.0, 0.7),
}


def seg_dist(p, p0, p1):
    d = p1 - p0
    t = np.clip(((p - p0) @ d) / max(d @ d, 1e-12), 0, 1)
    c = p0 + t[:, None] * d
    return np.linalg.norm(p - c, axis=1), c


def heat(points, normals, hotspots, occluders=None):
    """-> (core, halo) in 0..1 per point. hotspots: list of dict(p0, p1 (opt), r, w (opt))."""
    core, halo = np.zeros(len(points)), np.zeros(len(points))
    for h in hotspots:
        p0 = np.asarray(h["p0"], float); p1 = np.asarray(h.get("p1", p0), float); r, w = h["r"], h.get("w", 1.0)
        d, c = seg_dist(points, p0, p1)
        sel = d < 3.5 * r
        to = c - points
        facing = np.einsum("ij,ij->i", to, normals) / np.maximum(d, 1e-9) > -0.1
        sel &= facing | (d < 1e-6)
        if occluders is not None and sel.any():
            idx = np.nonzero(sel & (d > 1e-4))[0]
            o = points[idx] + normals[idx] * 1e-4
            dirs = to[idx] / d[idx, None]
            blocked = bake.raycast_hit(o, dirs, d[idx] - 1e-3, occluders)
            sel[idx[blocked]] = False
        core[sel] += w * np.exp(-(d[sel] / r) ** 2)
        halo[sel] += w * np.exp(-(d[sel] / (2.5 * r)) ** 2)
    return np.clip(core, 0, 1), np.clip(halo, 0, 1)


def touch_maps(ms, mesh, hotspots, material, seed, field_res=256, occluders=None):
    """Bake to the object's UVs into `ms` (square UV space, ms.h == ms.w). Returns (core_full, vertex_core) for reuse by dust."""
    assert ms.h == ms.w and material in PRESETS
    pos, nrm, mask = bake.field_grid(mesh, field_res)
    core, halo = heat(pos, nrm, hotspots, occluders)
    C = np.clip(bake.upsample_field(core, mask, ms.w), 0, 1)
    H = np.clip(bake.upsample_field(halo, mask, ms.w), 0, 1)
    r = rng(seed, "touch", material)
    brk = 0.5 + 0.5 * np.tanh(0.8 * fbm((ms.h, ms.w), r, 24, 5, wrap=False))          # breakup so polish/grime are not smooth blobs
    polish = (1 - np.exp(-3 * C)) * np.clip(0.6 + 0.4 * brk, 0, 1)
    grime = np.clip(H - 0.35 * C, 0, 1) * (1 - polish ** 2) * np.clip(0.3 + 1.1 * brk, 0, 1)
    rp, rg, sp, sg, cp, cg, kp, kg = PRESETS[material]
    ms.add(rough=rp * polish + rg * grime, spec=sp * polish + sg * grime,
           color=polish[..., None] * np.array(cp, np.float32) + grime[..., None] * np.array(cg, np.float32),
           coat=kp * polish + kg * grime)
    vc, _ = heat(mesh.v, mesh.vn, hotspots, occluders)       # per-vertex attribute alternative (geometry attribute "texlab_touch")
    return C.astype(np.float32), vc
