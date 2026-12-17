"""Water rings (coffee-ring effect) and sun-fade gradients.

Coffee ring (Deegan et al., Nature 389, 827 (1997)): evaporation pins the contact line and drives outward flow, so solute piles up at
the rim: thickness(r) = film + rim * (r/R)^p inside R, cut off sharply at R(theta) (wobbly, fbm). Implemented from that description.
Sun fade: UV-embrittled / bleached finish ~ cumulative dose = max(n . sun, 0) * exp(-depth / L) from the window plane. Original.
"""
import numpy as np
from common import MapSet, rng, fbm, smoothstep
import bake


def water_ring(ms, seed, center_mm, radius_mm=33.0, tone="white", strength=1.0, rings=2, wrap=False):
    """Glass-base rings on a surface (centre in mm from the map's lower-left, ring radius = glass foot). tone 'white' = bloomed varnish /
    mineral deposit (lighter, rougher); 'dark' = water stain in wood (darker, slightly rougher)."""
    r = rng(seed, "ring")
    h, w, tu = ms.h, ms.w, ms.texel_um
    yy, xx = np.mgrid[0:h, 0:w]
    X, Y = (xx + 0.5) * tu / 1000.0, (h - yy - 0.5) * tu / 1000.0
    total = np.zeros((h, w), np.float32)
    for k in range(rings):
        cx, cy = center_mm[0] + (r.normal(0, 3.0) if k else 0), center_mm[1] + (r.normal(0, 3.0) if k else 0)
        R = radius_mm * (1 + 0.03 * k)
        th = np.arctan2(Y - cy, X - cx)
        wob = fbm((1, 64), r, 6, 3, wrap=True)[0]
        Rt = R * (1 + 0.02 * np.interp(th, np.linspace(-np.pi, np.pi, 64), wob, period=2 * np.pi))
        d = np.hypot(X - cx, Y - cy)
        inside = 1 - smoothstep(Rt - 0.12, Rt + 0.12, d)                           # sharp pinned edge
        prof = 0.12 + 0.88 * np.clip(d / Rt, 0, 1) ** 8                            # film + rim pile-up
        gran = np.clip(0.55 + 0.45 * fbm((h, w), r, int(np.clip(w * tu / 1000 / 1.5, 8, w // 2)), 3, wrap=False), 0, 1.4)   # mineral granularity / gaps
        total = np.maximum(total, (inside * prof * gran * (0.9 if k == 0 else 0.55)).astype(np.float32))
    s = np.clip(total * strength, 0, 1.5)
    sign = 1 if tone == "white" else -1
    ms.add(height=1.5 * s, rough=0.18 * s, spec=-0.12 * s, color=(sign * 0.07 * s)[..., None] * np.array([1.0, 1.0, 1.0], np.float32))
    return s


def sun_fade(ms, mesh, seed, sun_dir, window_point, window_normal, L=1.2, field_res=192, strength=1.0, bleach=0.08):
    """Fade map on an object's UVs: sun_dir = unit vector pointing TOWARDS the sun; window_plane given by a point + inward normal (room side).
    Returns the 0..1 fade map; adds a lightening/desaturating colour delta and a small roughness rise (embrittled finish)."""
    pos, nrm, mask = bake.field_grid(mesh, field_res)
    sun = np.asarray(sun_dir, float) / np.linalg.norm(sun_dir)
    wn = np.asarray(window_normal, float) / np.linalg.norm(window_normal)
    depth = (pos - np.asarray(window_point)) @ wn                                        # metres into the room
    dose = np.clip(nrm @ sun, 0, 1) * np.exp(-np.clip(depth, 0, None) / L)
    D = np.clip(bake.upsample_field(dose, mask, ms.w), 0, 1)
    r = rng(seed, "fade")
    D = np.clip(D * (0.85 + 0.15 * fbm((ms.h, ms.w), r, 6, 3, wrap=False)) * strength, 0, 1).astype(np.float32)
    ms.add(color=D[..., None] * np.array([bleach, bleach * 0.9, bleach * 0.7], np.float32), rough=0.06 * D, spec=-0.03 * D)
    return D
