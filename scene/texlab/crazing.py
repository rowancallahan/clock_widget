"""Craquelure for old varnish and leather: Voronoi crack network + a crack-propagation sim.

Stage 1: jittered-grid Voronoi (nearest 2 seeds via scipy cKDTree, periodic when tileable). Distance to the cell border ~ (F2-F1)/2.
Edges are kept with probability p (hash of the symmetric cell pair), so the network has dead ends like real craquelure
(cf. Worley 1996, "A cellular texture basis function", SIGGRAPH, for the F1/F2 formulation).
Stage 2 (propagation sim): from each dead-end vertex a crack grows as a persistent random walk, heading across the cell, and stops on
meeting an existing crack (T-junction) or after max length; a stress-shadow disc around finished cracks inhibits new seeds
(Bahr/Hofmann-style desiccation-crack morphology: cracks meet existing cracks at ~90 degrees). Original implementation.
"""
import numpy as np
from scipy.spatial import cKDTree
from scipy import ndimage as ndi
from common import MapSet, rng, fbm, smoothstep
import scratches

PRESETS = {
    "varnish": dict(cell_mm=4.0, keep=0.7, width_um=18.0, depth_um=12.0, profile="v", stretch=1.0, plateau_rough=0.0, crack_rough=0.35, crack_dark=0.04, sim_cracks=0.6),
    "leather": dict(cell_mm=2.2, keep=0.85, width_um=140.0, depth_um=45.0, profile="soft", stretch=2.2, plateau_rough=-0.08, crack_rough=0.12, crack_dark=0.07, sim_cracks=0.3),
}


def voronoi_border(shape, r, cell_px, wrap, stretch=1.0):
    h, w = shape
    nx, ny = max(2, int(round(w / cell_px))), max(2, int(round(h / cell_px)))
    gx, gy = np.meshgrid(np.arange(nx), np.arange(ny))
    pts = np.stack([(gx + r.uniform(0.1, 0.9, gx.shape)) * w / nx, (gy + r.uniform(0.1, 0.9, gx.shape)) * h / ny], -1).reshape(-1, 2)
    tree = cKDTree(pts, boxsize=(w, h) if wrap else None)
    yy, xx = np.mgrid[0:h, 0:w]
    q = np.stack([xx.ravel() + 0.5, yy.ravel() + 0.5], 1)
    amp = 0.07 * cell_px                                           # domain warp: cracks meander instead of running straight
    q = q + amp * np.stack([fbm((h, w), r, max(2, int(w / cell_px * 1.5)), 2, wrap=wrap).ravel(), fbm((h, w), r, max(2, int(w / cell_px * 1.5)), 2, wrap=wrap).ravel()], 1)
    if wrap:
        q %= [w, h]
    if stretch != 1.0:
        assert not wrap, "stretched craquelure is per-object (non-tiling)"
        tree = cKDTree(pts * [1.0, stretch]); q = q * [1.0, stretch]
    d, i = tree.query(q, k=2, workers=-1)
    border = ((d[:, 1] - d[:, 0]) * 0.5).reshape(h, w).astype(np.float32)
    a, b = np.minimum(i[:, 0], i[:, 1]), np.maximum(i[:, 0], i[:, 1])
    hh = ((a * 73856093) ^ (b * 19349663) ^ int(r.integers(1 << 30))) & 0xFFFF
    return border, (hh / 65535.0).reshape(h, w).astype(np.float32), pts


def resolvable(ms, kind):
    return PRESETS[kind]["cell_mm"] * 1000 / ms.texel_um >= 6


def craquelure(ms, seed, kind="varnish", wrap=True, mask=None, **over):
    """mask: optional (h,w) 0..1 limiting where cracks exist (e.g. only on spines / aged patches)."""
    P = dict(PRESETS[kind]); P.update(over)
    r = rng(seed, "craze", kind)
    tu = ms.texel_um
    cell_px = P["cell_mm"] * 1000 / tu
    assert cell_px >= 6, f"{kind}: cells {cell_px:.1f} px - map too coarse for this craquelure"
    border, hsh, pts = voronoi_border((ms.h, ms.w), r, cell_px, wrap, P["stretch"])
    sig_px = max(P["width_um"] / 2.355 / tu * (1 if P["profile"] == "v" else 1.0), 0.7)
    border_um = border * tu
    keep = (hsh < P["keep"]).astype(np.float32)
    crack = np.exp(-0.5 * (border_um / (sig_px * tu)) ** 2) * keep
    # propagation sim: dead-end seeds near border where the edge was dropped
    sim = np.zeros((ms.h, ms.w), np.float32)
    occ = crack > 0.5
    if P["sim_cracks"] > 0:
        cand = np.argwhere((border < 0.8) & (keep < 0.5) & (crack < 0.5))
        n = int(P["sim_cracks"] * len(pts))
        sel = cand[r.choice(len(cand), min(n, len(cand)), replace=False)] if len(cand) else cand
        paths, wu = [], []
        shadow = np.zeros_like(occ)
        for (y, x) in sel:
            if shadow[y, x]:
                continue
            th = r.uniform(0, 2 * np.pi); p = np.array([x, y], float); pts_ = [p.copy()]
            for s in range(int(cell_px * 1.6 / 0.7)):
                th += r.normal(0, 0.12)
                p = p + 0.7 * np.array([np.cos(th), np.sin(th)])
                xi, yi = int(p[0]) % ms.w if wrap else int(p[0]), int(p[1]) % ms.h if wrap else int(p[1])
                if not (0 <= xi < ms.w and 0 <= yi < ms.h):
                    break
                pts_.append(p.copy())
                if s > 4 and occ[yi, xi]:
                    break                                           # T-junction: stop on an existing crack
            if len(pts_) > 6:
                paths.append(np.array(pts_)); wu.append(P["width_um"] * r.uniform(0.5, 0.9))
                for q in pts_[::3]:
                    occ[int(q[1]) % ms.h if wrap else int(np.clip(q[1], 0, ms.h - 1)), int(q[0]) % ms.w if wrap else int(np.clip(q[0], 0, ms.w - 1))] = True
                shadow[max(0, y - int(cell_px * .15)):y + int(cell_px * .15) + 1, max(0, x - int(cell_px * .15)):x + int(cell_px * .15) + 1] = True
        if paths:
            wu = np.array(wu)
            hg, cv, _ = scratches.render_paths(ms, paths, wu, 0.5 * wu * (P["depth_um"] / P["width_um"]) * wu, wrap, nbins=3)
            sim = np.clip(cv, 0, 1)
    c = np.clip(crack + sim, 0, 1)
    if mask is not None:
        c = c * np.clip(mask, 0, 1)
    plateau = smoothstep(0, 1, border / (cell_px * 0.5)) * (1 if mask is None else np.clip(mask, 0, 1))       # cell interiors
    depth = P["depth_um"] * (c if P["profile"] == "v" else ndi.gaussian_filter(c, sig_px))
    ms.add(height=-depth.astype(np.float32), rough=(P["crack_rough"] * c + P["plateau_rough"] * plateau).astype(np.float32),
           spec=(-0.1 * c).astype(np.float32), color=(-P["crack_dark"] * c)[..., None] * np.array([1.0, 1.1, 1.25], np.float32),
           coat=(-0 * c).astype(np.float32))
    return c
