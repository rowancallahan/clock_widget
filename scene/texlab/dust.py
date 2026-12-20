"""Dust deposition: gravity settling x occlusion-weighted sky exposure, reduced where wiped and near edges.

Exposure(p) = mean over cosine-weighted rays around world-up (dust falls from above) of [unoccluded] * max(n . d, 0), divided by the
value for an open up-facing plane (2/3). So: up-facing open = 1, vertical walls ~0.28, undersides 0, shelves under others ~0.
thickness = age * K * exposure * edge_brush * (1 - wiped) * clump, K in um; stored as t/DUST_MAX_UM.
Response (documented in README): roughness += 0.55 d, specular -= 0.5 d, colour += 0.05 d * (1, .95, .85) (+ the map for shaders).
Original model; nothing adapted.
"""
import numpy as np
from common import MapSet, rng, fbm, smoothstep, UP
import bake


def exposure(points, normals, tris, r, n_rays=48):
    d = bake.cosine_dirs(np.broadcast_to(UP, normals.shape).copy(), r, n_rays)        # (n, k, 3)
    w = np.maximum(np.einsum("nkj,nj->nk", d, normals), 0)
    o = (points + normals * 1e-4)
    hit = np.zeros(w.shape, bool)
    if tris is not None and len(tris):
        for k in range(n_rays):
            hit[:, k] = bake.raycast_hit(o, d[:, k], np.full(len(o), 1e3), tris)
    return np.clip((w * ~hit).mean(1) / (2 / 3), 0, 1.2)


def dust_maps(ms, mesh, seed, scene_tris=None, wiped=None, field_res=192, n_rays=48, age=1.0, edge_mm=4.0, k_um=55.0, strokes=()):
    """scene_tris: (m,3,3) occluders incl. the object itself (default: its own mesh). wiped: (h,w) 0..1 in the object's UV (e.g. touch core).
    strokes: list of (u0,v0,u1,v1,width_uv) wipe strokes in UV (rows: v=1 on top)."""
    assert ms.h == ms.w
    r = rng(seed, "dust")
    pos, nrm, mask = bake.field_grid(mesh, field_res)
    pos2, _, _ = bake.rasterize(mesh, field_res)
    ex = exposure(pos, nrm, mesh.tris if scene_tris is None else scene_tris, r, n_rays)
    edge = bake.island_edge_distance_m(mask, pos2)[mask]
    t = ex * smoothstep(0.0, edge_mm * 1e-3, edge) ** 0.7
    T = np.clip(bake.upsample_field(t, mask, ms.w), 0, None)
    clump = np.exp(0.35 * fbm((ms.h, ms.w), r, 14, 5, wrap=False) + 0.12 * fbm((ms.h, ms.w), r, 160, 2, wrap=False))
    wipe = np.zeros((ms.h, ms.w), np.float32) if wiped is None else np.clip(wiped, 0, 1)
    for (u0, v0, u1, v1, wd) in strokes:
        yy, xx = np.mgrid[0:ms.h, 0:ms.w]
        p = np.stack([(xx + 0.5) / ms.w, 1 - (yy + 0.5) / ms.h], -1) - [u0, v0]
        s = np.array([u1 - u0, v1 - v0])
        tt = np.clip((p @ s) / (s @ s), 0, 1)
        dd = np.linalg.norm(p - tt[..., None] * s, axis=-1)
        wipe = np.maximum(wipe, smoothstep(wd, 0.5 * wd, dd) * (0.6 + 0.4 * np.clip(fbm((ms.h, ms.w), r, 30, 3, wrap=False) * 0.5 + 0.5, 0, 1)))
    d = np.clip(age * k_um * T * clump * (1 - wipe) / MapSet.DUST_MAX_UM, 0, 1).astype(np.float32)
    ms.add(dust=d, rough=0.55 * d, spec=-0.5 * d, color=0.05 * d[..., None] * np.array([1.0, 0.95, 0.85], np.float32))
    return d
