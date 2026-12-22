"""CPU bake of a seamless reed wind loop (numpy).  bake_gpu.py is the same pipeline on CuPy.

    python scene/sunlakes/wind/bake.py --synthetic 2000 --season july            # prototype patch, no Blender needed
    python scene/sunlakes/wind/bake.py --stems out/veg/reed_stems.npz             # stems from veg_reeds.export_stems()
    python scene/sunlakes/wind/bake.py --seamstudy                                # seam error against warm-up length

Writes (name = reed_loop_<season>):
    out/wind/<name>.npz            the bake veg_reeds reads (bake_to_exr): tip float16 (F, S, 2), fps; plus tip2, dz, T, stem_id, meta
    data/cache/wind/<name>_full.npz  every segment: q float16 (F, S, N, 2), seg_len (S,), sgn (S,), q_rest (S, N, 2), pivot (S, 3)
    out/wind/<name>.json           timing, seam error, fit residuals, sizes
Format details and how to apply it: README.md.
"""
import argparse, json, math, os, time
import numpy as np
import reedsim as R

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "out", "wind")
CACHE = os.path.join(HERE, "..", "data", "cache", "wind")
SAG_MAX = 12.0     # deg


def smooth(x):
    return x * x * (3 - 2 * x)


def close_loop(rec, F, tip_of):
    """rec: (F + nx, ...) frames of a T-periodic forcing.  Returns (loop (F, ...), metrics).  The first nx loop frames are blended from the
    frames one period later (weight 1 at frame 0), so frame F - 1 -> frame 0 continues the simulation exactly."""
    nx = len(rec) - F
    assert 0 < nx < F - 1, "the crossfade must be shorter than the loop"
    a = smooth(np.arange(nx) / nx).reshape((-1,) + (1,) * (rec.ndim - 1)).astype(rec.dtype)
    loop = rec[:F].copy()
    loop[:nx] = (1 - a) * rec[F:] + a * rec[:nx]
    t_rec, t_loop = tip_of(rec), tip_of(loop)                                  # (frames, S, 2) tip positions (m)
    rms = lambda d: float(np.sqrt((d ** 2).sum(-1).mean()))
    step = rms(np.diff(t_rec[:F], axis=0))                                     # typical tip motion per frame
    mis = t_rec[F:] - t_rec[:nx]                                               # state one period apart: 0 on a perfect limit cycle
    # error of each frame-to-frame step of the loop against the simulation's own step (the seam step F-1 -> 0 is exact by construction)
    ring = np.concatenate([t_loop[-1:], t_loop[:nx + 1]])
    ref = np.concatenate([t_rec[F - 1:F + 1], t_rec[1:nx + 1]])
    added = np.diff(ring, axis=0) - np.diff(ref, axis=0)
    added_per_frame = np.sqrt((added ** 2).sum(-1).mean(-1))
    return loop, dict(frame_step_rms_m=step, seam_plain_cut_rms_m=rms(mis[0]), seam_plain_cut_max_m=float(np.linalg.norm(mis[0], axis=-1).max()),
                      seam_plain_cut_over_frame_step=rms(mis[0]) / step, period_mismatch_rms_m=rms(mis), period_mismatch_max_m=float(np.linalg.norm(mis, axis=-1).max()),
                      crossfade_frames=int(nx), crossfade_step_error_worst_frame_rms_m=float(added_per_frame.max()),
                      crossfade_step_error_over_frame_step=float(added_per_frame.max()) / step, seam_step_error_crossfaded_m=float(added_per_frame[0]))


def fit_modes(X, X0, hgt):
    """Node displacements -> the veg_reeds bend curve.  offset_xy(sway) = tip * sway^2 + tip2 * sway^2 (1 - sway)   (tip = exact tip displacement).
    Returns tip, tip2 (F, S, 2), dz (F, S) = tip height change, and RMS residuals (m) over all nodes of the 1- and 2-mode fits."""
    N = X.shape[2]
    s = (np.arange(N) + 1) / N
    D = X[..., :2] - X0[None, ..., :2]
    tip = D[:, :, -1]
    r1 = D - tip[:, :, None] * (s ** 2)[None, None, :, None]
    p2 = s ** 2 * (1 - s)
    tip2 = (r1 * p2[None, None, :, None]).sum(2) / (p2 ** 2).sum()
    r2 = r1 - tip2[:, :, None] * p2[None, None, :, None]
    dz = X[:, :, -1, 2] - X0[None, :, -1, 2]
    dz_model = -0.5 * (tip ** 2).sum(-1) / np.maximum(hgt, 0.3)[None]
    dzn = X[..., 2] - X0[None, ..., 2]
    rms = lambda d: float(np.sqrt((d ** 2).mean()))
    return tip, tip2, dz, dict(resid_1mode_rms_m=rms(r1), resid_2mode_rms_m=rms(r2), resid_1mode_max_m=float(np.abs(r1).max()),
                               resid_2mode_max_m=float(np.abs(r2).max()), dz_rms_m=rms(dz), dz_vs_veg_formula_rms_m=rms(dz - dz_model),
                               dz_nodes_vs_tipdz_sway2_rms_m=rms(dzn - dz[:, :, None] * s ** 2), dz_nodes_vs_tipdz_sway3_rms_m=rms(dzn - dz[:, :, None] * s ** 3))


def simulate(stems, season, T, fps, sub, warm, xfade, U, dir_deg, seed, nseg=8, xp=np, free=None, gust=1.5, log=print, hc=None):
    stems0_stiff = stems["stiff"]
    stems = dict(stems); stems["stiff"] = np.array(stems["stiff"], float)
    t0 = time.time()
    for it in range(10):       # stems that would lodge under their own weight (rest pose sagging > SAG_MAX from the root direction) are stiffened
        rod = R.rods(stems, season, nseg)
        wind = R.Wind(rod["piv"][:, :2], T=T, U=U, dir_deg=dir_deg, seed=seed, gust=gust, xp=xp)
        sim = R.Sim(rod, wind, xp=xp, dtype=np.float32, free=free, hc=hc)
        X0 = sim.relax(4.0, 1 / 120)
        X0 = np.asarray(X0.get() if hasattr(X0, "get") else X0, np.float64)
        cosang = (X0[:, -1] * rod["droot"]).sum(-1) / np.linalg.norm(X0[:, -1], axis=-1)
        bad = ~(cosang >= math.cos(math.radians(SAG_MAX))) & (rod["sgn"] > 0)       # hanging twigs are meant to hang; a stem that fell over is NaN: bad too
        if log:
            log(f"  relax pass {it}: {int(bad.sum())} of {rod['S']} stems sag more than {SAG_MAX} deg")
        if not bad.any():
            break
        stems["stiff"][bad] *= 1.6
    assert not bad.any() and np.isfinite(X0).all()
    q0 = np.asarray(sim.q0.get() if hasattr(sim.q0, "get") else sim.q0)
    t1 = time.time()
    rec = R.run_loop(sim, T, fps, sub, warm, xfade, log=(lambda f, q: log(f"  frame {f:5d}  max|q| {q:.3f}  {time.time() - t1:6.1f} s")) if log else None)
    t2 = time.time()
    steps = round((warm + T + xfade) * fps * sub)
    timing = dict(stems=rod["S"], nseg=nseg, dt=1 / (fps * sub), steps=steps, relax_s=t1 - t0, sim_wall_s=t2 - t1, ms_per_step=(t2 - t1) / steps * 1e3,
                  us_per_stem_step=(t2 - t1) / steps / rod["S"] * 1e6, wall_per_sim_second=(t2 - t1) / (warm + T + xfade))
    timing["stiffened_stems"] = int((stems["stiff"] != np.asarray(stems0_stiff, float)).sum())
    return rod, wind, X0, q0, rec, timing


def bake(stems, name, season="july", T=16.0, fps=30, sub=8, warm=8.0, xfade=1.0, U=3.5, dir_deg=200.0, seed=1, xp=np, free=None, gust=1.5, log=print, hc=None):
    rod, wind, X0, q0, rec, timing = simulate(stems, season, T, fps, sub, warm, xfade, U, dir_deg, seed, xp=xp, free=free, gust=gust, log=log, hc=hc)
    F = round(T * fps)
    loop, seam = close_loop(rec, F, lambda q: R.positions(q, rod)[:, :, -1, :2])
    X = R.positions(loop, rod)
    tip, tip2, dz, fit = fit_modes(X, X0, rod["hgt"])
    lean = np.degrees(np.arctan2(np.linalg.norm(tip, axis=-1), rod["hgt"][None]))
    amp = np.sqrt(tip.var(0).sum(-1)); mean = np.linalg.norm(tip.mean(0), axis=-1)
    by_kind = {R.KIND_NAMES[k]: dict(n=int((rod["kind"] == k).sum()), mean_tip_disp_m=float(mean[rod["kind"] == k].mean()), sway_std_m=float(amp[rod["kind"] == k].mean()),
                                     lean_deg_p95=float(np.percentile(lean[:, rod["kind"] == k], 95)), f1_hz=float(np.median(rod["f1"][rod["kind"] == k])))
               for k in np.unique(rod["kind"])}
    stats = dict(by_kind=by_kind, tip_disp_mean_m=[float(v) for v in tip.mean((0, 1))], tip_disp_std_m=float(np.sqrt(tip.var(0).sum(-1).mean())),
                 tip_disp_abs_p50_p95_max_m=[float(v) for v in np.percentile(np.linalg.norm(tip, axis=-1), [50, 95, 100])],
                 tip_lean_deg_p50_p95_max=[float(v) for v in np.percentile(lean, [50, 95, 100])],
                 f1_hz_p5_p50_p95=[float(v) for v in np.percentile(rod["f1"], [5, 50, 95])],
                 wind=dict(U=U, dir_deg=dir_deg, T=T, ustar=wind.ustar, sigma_uv=wind.sigma, sigma_uv_kaimal_full=wind.sigma_kaimal, modes=int(wind.E.shape[1])))
    meta = dict(season=season, T=T, fps=fps, sub=sub, warm=warm, xfade=xfade, U=U, dir_deg=dir_deg, seed=seed, nseg=rod["N"], gust=gust, free=free)
    os.makedirs(OUT, exist_ok=True); os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(OUT, name + ".npz"); pf = os.path.join(CACHE, name + "_full.npz")
    sid = np.asarray(stems["stem_id"], np.int32)
    np.savez_compressed(p, tip=tip.astype(np.float16), tip2=tip2.astype(np.float16), dz=dz.astype(np.float16), fps=np.float32(fps), T=np.float32(T),
                        stem_id=sid, meta=json.dumps(meta))
    np.savez_compressed(pf, q=loop.astype(np.float16), q_rest=q0.astype(np.float32), seg_len=rod["l"].astype(np.float32), sgn=rod["sgn"].astype(np.float32),
                        pivot=rod["piv"].astype(np.float32), kind=rod["kind"], hgt=rod["hgt"].astype(np.float32), fps=np.float32(fps), T=np.float32(T),
                        stem_id=sid, meta=json.dumps(meta))
    S = rod["S"]
    k20 = 20000 / S / 1e6
    size = dict(tip_only_raw_MB_20k=F * 20000 * 2 * 2 / 1e6, tip_tip2_dz_npz_MB=os.path.getsize(p) / 1e6, tip_tip2_dz_npz_MB_20k=os.path.getsize(p) * k20,
                full_npz_MB=os.path.getsize(pf) / 1e6, full_npz_MB_20k=os.path.getsize(pf) * k20, full_raw_MB_20k=F * 20000 * rod["N"] * 2 * 2 / 1e6)
    rep = dict(name=name, meta=meta, timing=timing, seam=seam, fit=fit, stats=stats, size=size, files=[os.path.relpath(p, HERE), os.path.relpath(pf, HERE)])
    json.dump(rep, open(os.path.join(OUT, name + ".json"), "w"), indent=1)
    return rep


def seamstudy(season="july", n=500, T=16.0, warms=(1.0, 2.0, 4.0, 8.0, 16.0)):
    """Mismatch of the state one period apart against the warm-up length: how fast the stems reach the wind's limit cycle."""
    stems = R.synthetic_stems(n, x_range=(-1.5, 1.5))
    rows = []
    for w in warms:
        rod, wind, X0, q0, rec, _ = simulate(stems, season, T, 30, 8, w, 1.0, 3.5, 200.0, 1, log=None)
        _, seam = close_loop(rec, round(T * 30), lambda q: R.positions(q, rod)[:, :, -1, :2])
        rows.append(dict(warm=w, **seam)); print(rows[-1])
    json.dump(rows, open(os.path.join(OUT, f"seamstudy_{season}.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stems"); ap.add_argument("--synthetic", type=int, default=2000); ap.add_argument("--twigs", type=int, default=0)
    ap.add_argument("--season", default="july"); ap.add_argument("--T", type=float, default=16.0); ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--sub", type=int, default=8); ap.add_argument("--warm", type=float, default=8.0); ap.add_argument("--xfade", type=float, default=1.0)
    ap.add_argument("--U", type=float, default=3.5); ap.add_argument("--dir", type=float, default=200.0); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--gust", type=float, default=1.5)
    ap.add_argument("--name"); ap.add_argument("--seamstudy", action="store_true")
    a = ap.parse_args()
    if a.seamstudy:
        seamstudy(a.season)
    else:
        if a.twigs:
            stems, name, free = R.twig_stems(a.twigs), a.name or f"twig_loop_{a.season}", 0.5
        else:
            stems, free = (dict(np.load(a.stems)) if a.stems else R.synthetic_stems(a.synthetic)), None
            name = a.name or f"reed_loop_{a.season}"
        rep = bake(stems, name, a.season, a.T, a.fps, a.sub, a.warm, a.xfade, a.U, a.dir, a.seed, free=free, gust=a.gust)
        print(json.dumps({k: rep[k] for k in ("timing", "seam", "fit", "stats", "size")}, indent=1))
