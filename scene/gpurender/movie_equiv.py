# Movie path vs direct build: the 15:00 base blend moved to HH:MM by timeofday.apply (the movie's code path) must look like a blend built directly at HH:MM.
#   python movie_equiv.py base_1500.blend HH:MM [HH:MM ...]        direct builds are made on demand into scene/out/eq_HHMM.blend (one Blender at a time, ~10 min each)
# Per time: exterior plate and interior pass at 720 px, 64 spp, denoised, same seed for direct and movie; a second direct render with another seed gives the noise floor.
# Display space = exposure (timeofday.exposure(el), the same for all three) then the sRGB curve; the metric is the absolute difference of the display values (0..1).
# Assert per pass: mean |movie - direct| <= max(1/255, 1.5 x floor mean) and p99 <= max(8/255, 1.5 x floor p99), where floor = |direct seed1 - direct seed2|.
# The plate is compared where the glass aperture is (alpha > 0.5), the interior over the whole window region.
import sys, os, subprocess, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); SC = os.path.dirname(HERE); OUT = os.path.join(SC, "out")
sys.path.insert(0, SC)
PY = sys.executable; W, H, N = 720, 466, 64


def run(args, env=None):
    subprocess.run(args, check=True, env={**os.environ, **(env or {})}, stdout=subprocess.DEVNULL)


def direct_blend(hhmm):
    b = os.path.join(OUT, f"eq_{hhmm.replace(':', '')}.blend")
    if not os.path.exists(b):
        run([PY, os.path.join(SC, "build.py"), "--time", hhmm, "--approved", "--no-render", "--samples", "32", "--out", os.path.join(OUT, "eq_tmp.png")], {"LADDER_CHECK": "0", "LAYOUT": "headon2", "WAINSCOT": "b", "RES_W": "2880"})
        os.replace(os.path.join(OUT, "eq_tmp.blend"), b)
    return b


def render(part, blend, out, seed, tod=None):
    env = {"DENOISE": "1", "ADAPTIVE": "0", "SEED": str(seed), "PASSES": "0", "LAYOUT": "headon2", "GPU": "0"}
    if tod:
        env["TOD"] = tod
    run([PY, os.path.join(HERE, "split.py"), part, blend, out, str(N), str(W), str(H)], env)
    return out


def display(path, ev):
    from gpurender import splitlib as L
    a = L.read_exr(path)
    return np.clip(np.clip(a[..., :3] * 2.0 ** ev, 0, 1) ** (1 / 2.2), 0, 1), a[..., 3]


def stats(x, y, mask):
    d = np.abs(x - y).max(-1)[mask]; return float(d.mean()), float(np.percentile(d, 99))


if __name__ == "__main__":
    from gpurender import timeofday, sun
    base, times = sys.argv[1], sys.argv[2:]; rows = []; ok = True
    for T in times:
        ev = timeofday.exposure(sun.at(T)["el"]); K = T.replace(":", ""); db = direct_blend(T)
        for part in ("plate", "interior"):
            d1 = render(part, db, f"{OUT}/eq_{K}_{part}_d1.exr", 1); d2 = render(part, db, f"{OUT}/eq_{K}_{part}_d2.exr", 2)
            m = render(part, base, f"{OUT}/eq_{K}_{part}_m.exr", 1, tod=T)
            (x1, a1), (x2, _), (xm, _) = display(d1, ev), display(d2, ev), display(m, ev)
            mask = a1 > 0.5 if part == "plate" else np.ones(a1.shape, bool)
            fm, fp = stats(x1, x2, mask); mm, mp = stats(x1, xm, mask)
            good = mm <= max(1 / 255, 1.5 * fm) and mp <= max(8 / 255, 1.5 * fp); ok &= good
            rows.append((T, part, ev, mm * 255, mp * 255, fm * 255, fp * 255, good)); print(f"{T} {part:8s} ev {ev:.2f}  movie-direct mean {mm * 255:5.2f} p99 {mp * 255:5.1f} | noise floor mean {fm * 255:5.2f} p99 {fp * 255:5.1f} /255  {'PASS' if good else 'FAIL'}", flush=True)
    json.dump(rows, open(f"{OUT}/movie_equiv.json", "w"))
    assert ok, "movie path differs from a direct build beyond the noise floor"
