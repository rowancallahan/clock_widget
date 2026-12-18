# Movie path vs direct build: the 15:00 base blend moved to HH:MM by timeofday.apply (the movie's code path) must look like a blend built directly at HH:MM.
#   python movie_equiv.py base_1500.blend HH:MM [HH:MM ...]        direct builds are made on demand into scene/out/eq_HHMM.blend (one Blender at a time, ~10 min each)
# Per time: exterior plate and interior pass at 720 px, 32 spp, denoised, SAME seed for direct and movie (an identical scene gives identical pixels); the plate also gets a second direct seed = noise floor.
# Display space = exposure (timeofday.exposure(el), the same for all three) then the sRGB curve; the metric is the absolute difference of the display values (0..1).
# Assert per pass: mean |movie - direct| <= 1.5 x the two-seed noise floor |direct seed1 - direct seed2| (mean and p99), AND mean < 1/255 and p99 < 8/255 unless the floor itself is above that. Direct builds use SUN_SRC=noaa.
# The plate is compared where the glass aperture is (alpha > 0.5), the interior over the whole window region.
import sys, os, subprocess, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); SC = os.path.dirname(HERE); OUT = os.path.join(SC, "out")
sys.path.insert(0, SC)
PY = sys.executable; W, H, N = 720, 466, 32


def run(args, env=None):
    subprocess.run(args, check=True, env={**os.environ, **(env or {})}, stdout=subprocess.DEVNULL)


def direct_blend(hhmm):
    b = os.path.join(OUT, f"eq_{hhmm.replace(':', '')}.blend")
    if not os.path.exists(b):
        run([PY, os.path.join(SC, "build.py"), "--time", hhmm, "--approved", "--no-render", "--samples", "32", "--out", os.path.join(OUT, "eq_tmp.png")], {"LADDER_CHECK": "0", "LAYOUT": "headon2", "WAINSCOT": "b", "RES_W": "2880", "SUN_SRC": "noaa"})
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
            d1 = render(part, db, f"{OUT}/eq_{K}_{part}_d1.exr", 1)
            m = render(part, base, f"{OUT}/eq_{K}_{part}_m.exr", 1, tod=T)   # same seed: identical scenes give identical pixels, so the difference is the scene difference
            (x1, a1), (xm, _) = display(d1, ev), display(m, ev)
            mask = a1 > 0.5 if part == "plate" else np.ones(a1.shape, bool)
            mm, mp = stats(x1, xm, mask)
            d2 = render(part, db, f"{OUT}/eq_{K}_{part}_d2.exr", 2); fm, fp = stats(x1, display(d2, ev)[0], mask)   # noise floor: the same direct scene, another seed
            tight = mm < 1 / 255 and mp < 8 / 255            # absolute rule
            floor = mm <= 1.5 * fm and mp <= 1.5 * fp         # relative rule (path-traced interior: any tiny change decorrelates the noise, so its floor can exceed 1/255 itself)
            good = floor and (tight or max(fm, fp / 8) > 1 / 255); ok &= good
            rows.append((T, part, ev, mm * 255, mp * 255, fm * 255, fp * 255, good)); print(f"{T} {part:8s} ev {ev:.2f}  movie-direct mean {mm * 255:5.2f} p99 {mp * 255:5.1f} | noise floor mean {fm * 255:5.2f} p99 {fp * 255:5.1f} /255  {'PASS' if good else 'FAIL'}", flush=True)
    json.dump(rows, open(f"{OUT}/movie_equiv.json", "w"))
    assert ok, "movie path differs from a direct build beyond the noise floor"
