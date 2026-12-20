"""Per-kind layer stacks: turn a target + mesh into a MapSet. All randomness derives from (seed, target name)."""
import numpy as np
from scipy import ndimage as ndi
from common import MapSet, fbm, rng
import bake, scratches, touch, dust, fingerprints, stains, crazing

SUN = np.array([0.45, -0.35, 0.82]); WINDOW_PT = np.array([0.0, 2.0, 1.5]); WINDOW_N = np.array([0.0, -1.0, 0.0])   # headon2: window wall at +Y (edit to the real scene)


def hotspots_world(mesh, hot):
    lo, hi = mesh.v.min(0), mesh.v.max(0)
    f = lambda p: lo + np.asarray(p, float) * (hi - lo)
    return [dict(p0=f(h["p0"]), p1=f(h.get("p1", h["p0"])), r=h["r"], w=h.get("w", 1.0)) for h in hot]


def build(t, mesh, res, seed):
    name, kind = t["name"], t["kind"]
    uvm = mesh.uv_m
    ms = MapSet(res, res, (uvm, uvm))
    sd = (seed, name)
    hs = hotspots_world(mesh, t["hot"])
    mat = {"brass": "brass", "varnish": "varnish", "leather": "leather", "glass": "glass"}[kind]
    if kind == "brass":
        scratches.scratch_field(ms, sd, wrap=False, density_per_cm2=25, width_um=(5, 30), dominant=0.0, spread=0.25, rough_gain=0.5)
        scratches.swirl_field(ms, sd, wrap=False, centers_per_cm2=0.15, radius_mm=(3, 12), arcs_per_center=60)
    elif kind == "varnish":
        scratches.scratch_field(ms, sd, wrap=False, density_per_cm2=2.0, width_um=(8, 50), spread=1.2, rough_gain=0.4, color=(0.05, 0.05, 0.05), aniso_gain=2.0)
        age = np.clip(0.5 + 0.5 * np.tanh(1.5 * fbm((res, res), rng(sd, "age"), 3, 3, wrap=False)), 0, 1)
        if crazing.resolvable(ms, "varnish"):
            crazing.craquelure(ms, sd, "varnish", wrap=False, mask=age * t.get("craze", 1.0))
        else:
            print(f"  {name}: craquelure SKIPPED, {ms.texel_um:.0f} um/texel too coarse (needs --final)")
    elif kind == "leather":
        if crazing.resolvable(ms, "leather"):
            crazing.craquelure(ms, sd, "leather", wrap=False, mask=np.full((res, res), t.get("craze", 1.0), np.float32))
        else:
            print(f"  {name}: craquelure SKIPPED, {ms.texel_um:.0f} um/texel too coarse (needs --final)")
    else:
        scratches.scratch_field(ms, sd, wrap=False, density_per_cm2=1.5, width_um=(5, 25), spread=1.5, rough_gain=0.3, color=(0.03, 0.03, 0.03), aniso_gain=1.5)
    C, _ = touch.touch_maps(ms, mesh, hs, mat, sd)
    if kind in ("brass", "glass"):
        w = ndi.gaussian_filter(C, res / 12) + 1e-3
        fingerprints.fingerprint_field(ms, sd, wrap=False, count=t.get("fp", 3), mode=kind if kind == "glass" else "brass", weight=w, min_gap_mm=10)
    if "ring" in t:
        c = t["ring"]["center"]                                   # bbox-normalised (x, y) on the top face
        lo, hi = mesh.v.min(0), mesh.v.max(0)
        u, v = bake.uv_of_point(mesh, lo + np.array([c[0], c[1], 1.0]) * (hi - lo))
        stains.water_ring(ms, sd, (u * uvm * 1000, v * uvm * 1000), t["ring"]["radius_mm"], tone="white")
    if kind in ("varnish", "leather") and t.get("fade"):
        stains.sun_fade(ms, mesh, sd, SUN, WINDOW_PT, WINDOW_N, strength=t["fade"])
    if t.get("dust", 0) > 0:
        dust.dust_maps(ms, mesh, sd, wiped=C, age=t["dust"])
    return ms
