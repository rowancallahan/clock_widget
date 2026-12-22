"""The 16 s loop for the whole reed band (veg_reeds.export_stems) on the CPU: the band is cut along x into --parts pieces with equal stem
counts, one process each (stems only feel their 6 nearest neighbours; the wind field is the same function of place everywhere), then merged.

    python bake_band.py --stems ../out/veg/reed_stems_july.npz --season july [--parts 4]
Culms lying flatter than LODGED deg do not sway (the rod coordinates cannot describe them): their displacement is 0 in the merged file.
Writes ../out/wind/reed_band_<season>.npz (the format of bake.py, stem order = stem_id) and .json."""
import argparse, json, os, subprocess, sys, time
import numpy as np
import bake as B

LODGED = 50.0


def part(stems, name, season, i, n):
    d = dict(np.load(stems)); lean = np.degrees(np.arccos(np.cos(d["rot"][:, 0]) * np.cos(d["rot"][:, 1])))
    up = np.nonzero(lean < LODGED)[0]; up = up[np.argsort(d["pivot"][up, 0])]
    k = np.sort(np.array_split(up, n)[i]); hc = float(np.percentile(d["hgt"][up], 85))
    rep = B.bake({q: v[k] for q, v in d.items()}, f"{name}_p{i}", season, hc=hc)
    print(f"part {i}: {len(k)} stems, {rep['timing']['sim_wall_s']:.0f} s")


def merge(stems, name, n):
    d = np.load(stems); N = len(d["stem_id"]); P = [np.load(os.path.join(B.OUT, f"{name}_p{i}.npz")) for i in range(n)]
    F = P[0]["tip"].shape[0]; out = {k: np.zeros((F, N) + P[0][k].shape[2:], np.float16) for k in ("tip", "tip2", "dz")}
    seen = np.zeros(N, int)
    for p in P:
        seen[p["stem_id"]] += 1
        for k in out:
            out[k][:, p["stem_id"]] = p[k]
    assert seen.max() == 1 and all(np.isfinite(v).all() for v in out.values())
    np.savez_compressed(os.path.join(B.OUT, name + ".npz"), fps=P[0]["fps"], T=P[0]["T"], stem_id=np.arange(N, dtype=np.int32), meta=P[0]["meta"], **out)
    R = [json.load(open(os.path.join(B.OUT, f"{name}_p{i}.json"))) for i in range(n)]
    tip = out["tip"][:, seen > 0].astype(np.float32); step = np.sqrt((np.diff(np.concatenate([tip, tip[:1]]), axis=0) ** 2).sum(-1).mean(-1)); amp = np.linalg.norm(tip, axis=-1)
    rep = dict(stems=N, still=int((seen == 0).sum()), frames=F, frame_step_rms_mm=float(step[:-1].mean() * 1e3), seam_step_rms_mm=float(step[-1] * 1e3),
               seam_plain_cut_rms_mm=max(r["seam"]["seam_plain_cut_rms_m"] for r in R) * 1e3, tip_disp_p50_p95_max_m=[float(v) for v in np.percentile(amp, [50, 95, 100])],
               sway_std_m=float(np.sqrt(tip.var(0).sum(-1)).mean()), resid_1mode_rms_mm=max(r["fit"]["resid_1mode_rms_m"] for r in R) * 1e3, npz_MB=os.path.getsize(os.path.join(B.OUT, name + ".npz")) / 1e6)
    json.dump(rep, open(os.path.join(B.OUT, name + ".json"), "w"), indent=1); print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--stems", required=True); ap.add_argument("--season", required=True); ap.add_argument("--parts", type=int, default=4); ap.add_argument("--part", type=int)
    a = ap.parse_args(); name = "reed_band_" + a.season; t = time.time()
    if a.part is not None:
        part(a.stems, name, a.season, a.part, a.parts); sys.exit(0)
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    ps = [subprocess.Popen([sys.executable, os.path.abspath(__file__), "--stems", a.stems, "--season", a.season, "--parts", str(a.parts), "--part", str(i)], env=env) for i in range(a.parts)]
    assert all(p.wait() == 0 for p in ps), "a part failed"
    merge(a.stems, name, a.parts); print(f"total {time.time() - t:.0f} s")
