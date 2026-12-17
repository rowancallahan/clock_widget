"""Regenerate the map cache:  python scene/texlab/make.py [--final] [--max-res N] [--only NAME] [--force] [--seed N]

Resolution per target = next pow2 of (screen_px * pack), clamped to [256, max-res]; default max-res 2048 (draft, a few seconds each),
--final raises it to 8192 (needs ~8 GB RAM per hero map, minutes). Output: scene/texlab/out/<name>/<name>_<map>.png + <name>.json.
A target is skipped when its cache key (params + resolution + seed + all texlab sources) is unchanged.
"""
import argparse, glob, hashlib, json, os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common, bake, pipeline, scratches, crazing, fingerprints, stains
from targets import TARGETS

SRC = sorted(glob.glob(os.path.join(common.HERE, "*.py")))


def src_hash():
    return hashlib.sha256(b"".join(open(p, "rb").read() for p in SRC if not p.endswith(("demo.py", "export_meshes.py")))).hexdigest()[:16]


def mesh_for(t):
    p = os.path.join(common.OUT, "meshes", t["name"] + ".npz")
    return bake.Mesh.load(p) if os.path.exists(p) else bake.box_mesh(t["proxy"])


def tiles(max_res):
    """Tileable material sets (wrap=True), 10 cm physical tile: reusable for any surface that has no per-object map."""
    return [("tile_brass", lambda ms, s: (scratches.scratch_field(ms, s, density_per_cm2=40, width_um=(5, 30), spread=0.25),
                                          scratches.swirl_field(ms, s, centers_per_cm2=0.5))),
            ("tile_varnish", lambda ms, s: (crazing.craquelure(ms, s, "varnish"), scratches.scratch_field(ms, s, density_per_cm2=3, spread=1.2))),
            ("tile_leather", lambda ms, s: crazing.craquelure(ms, s, "leather", stretch=1.0)),
            ("tile_glass", lambda ms, s: (scratches.scratch_field(ms, s, density_per_cm2=2, width_um=(5, 25), spread=1.5),
                                          fingerprints.fingerprint_field(ms, s, wrap=True, count=3, mode="glass")))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", action="store_true"); ap.add_argument("--max-res", type=int); ap.add_argument("--only"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    max_res = a.max_res or (8192 if a.final else 2048)
    assert max_res in (256, 512, 1024, 2048, 4096, 8192)
    sh = src_hash()
    jobs = []
    for t in TARGETS:
        res = common.res_for_coverage(t["screen_px"] * t["pack"], hi=max_res)
        jobs.append((t["name"], res, dict(t=t), lambda t=t, res=res: (pipeline.build(t, mesh_for(t), res, a.seed), False)))
    tres = min(max_res, 2048)
    for n, f in tiles(max_res):
        jobs.append((n, tres, dict(tile=n), lambda n=n, f=f: (_tile(f, (a.seed, n), tres), True)))
    for name, res, params, fn in jobs:
        if a.only and a.only != name:
            continue
        folder = os.path.join(common.OUT, name)
        key = hashlib.sha256(json.dumps([params, res, a.seed, sh], sort_keys=True, default=str).encode()).hexdigest()[:16]
        kf = os.path.join(folder, "cache.key")
        if not a.force and os.path.exists(kf) and open(kf).read() == key:
            print(f"{name}: cached"); continue
        t0 = time.time()
        ms, wrap = fn()
        ms.save(folder, name, wrap, meta=dict(seed=a.seed, key=key))
        open(kf, "w").write(key)
        print(f"{name}: {res}px, {ms.texel_um:.1f} um/texel, {time.time() - t0:.1f}s")


def _tile(f, seed, res):
    ms = common.MapSet(res, res, (0.1, 0.1)); f(ms, seed); return ms


if __name__ == "__main__":
    main()
