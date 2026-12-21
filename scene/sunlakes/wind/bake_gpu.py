"""GPU entry point for the production bake: the same kernel (reedsim.Sim) on CuPy.  NOT run in this prototype (no GPU jobs allowed here).

    python scene/sunlakes/wind/bake_gpu.py --stems out/veg/reed_stems.npz --season july --T 16

Everything in reedsim.Sim.step is array code on `xp`: cumsum, gather (s.nbr), one complex mat-vec for the wind and one batched
16 x 16 solve per step (cupy.linalg.solve batches through cuSOLVER/cuBLAS getrf/getrs). Port notes for Warp / Taichi: one kernel per
stem; the 16 x 16 system is symmetric positive definite, so use an in-kernel Cholesky; the neighbour gather reads the previous
step's X, V (double buffer); the wind is either the same mode sum or a (x, y, t) texture precomputed by one inverse FFT per loop.
"""
import argparse, json
import numpy as np
import bake as B
import reedsim as R

if __name__ == "__main__":
    import cupy as cp
    ap = argparse.ArgumentParser()
    ap.add_argument("--stems", required=True); ap.add_argument("--season", default="july"); ap.add_argument("--T", type=float, default=16.0)
    ap.add_argument("--fps", type=int, default=30); ap.add_argument("--warm", type=float, default=8.0); ap.add_argument("--U", type=float, default=3.5)
    ap.add_argument("--dir", type=float, default=200.0); ap.add_argument("--gust", type=float, default=1.5); ap.add_argument("--name")
    a = ap.parse_args()
    rep = B.bake(dict(np.load(a.stems)), a.name or f"reed_loop_{a.season}", a.season, a.T, a.fps, 8, a.warm, 1.0, a.U, a.dir, 1, xp=cp, gust=a.gust)
    print(json.dumps({k: rep[k] for k in ("timing", "seam", "fit", "stats", "size")}, indent=1))
