# Proof that the production split equals one full render, on a small CPU render at a time of day the scene was NOT built for.
# usage: python split_check.py [W=320] [N=48] [OUT=scene/previews/plate_split_check.png]     env TOD=20:30
# Builds the scene once (15:00), then at TOD: full render (seed 0 and seed 1 = noise floor) vs the movie path (movie.py matte / interiors / plates in 2x2
# tiles with margin / compose / post, i.e. timeofday.apply + persistent session + fixed per-pass seeds), identical samples, no denoise, no adaptive sampling.
# Output sheet: full | split | |diff| x8 | noise floor, with max / mean / p99.9 error (8-bit scale) and the same after an 8x8 box low-pass (noise averaged out).
import subprocess, sys, os, json
import numpy as np
from PIL import Image, ImageDraw
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PY = sys.executable
W = int(sys.argv[1]) if len(sys.argv) > 1 else 320; N = int(sys.argv[2]) if len(sys.argv) > 2 else 48
OUT = sys.argv[3] if len(sys.argv) > 3 else f"{R}/previews/plate_split_check.png"; TOD = os.environ.get("TOD", "20:30"); NM = TOD.replace(":", "")
H = round(W * 1864 / 2880); assert W >= 120
sys.path.insert(0, R); from gpurender import timeofday, sun
D = os.environ.get("SC_DIR", f"{R}/out/split_check"); os.makedirs(D, exist_ok=True)
env = {**os.environ, "LAYOUT": "headon2", "EXT_QUALITY": "final", "DENOISE": "0", "ADAPTIVE": "0", "PASSES": "0", "GPU": "0", "TOD": TOD,
       "W": str(W), "H": str(H), "SS": "2", "NP": str(N), "NI": str(N), "MS": str(N), "TILES": "2x2", "MARGIN": "16", "FRAMES": NM, "SCHED": "B"}
run = lambda *a, **e: subprocess.run([PY, *a], check=True, env={**env, **e}, stdout=subprocess.DEVNULL)
if not os.path.exists(f"{D}/s.blend"):
    run(f"{R}/build.py", "--time", "15:00", "--quality", "final", "--clouds", "1", "--no-render", "--approved", "--out", f"{D}/s.png")
    run(f"{R}/gpurender/txcache.py", f"{D}/s.blend")   # split.py streams textures from the .tx cache
have = lambda f: os.environ.get("REUSE") and os.path.exists(f"{D}/{f}")
for f, seed in (("full0.exr", "0"), ("full1.exr", "1")):
    have(f) or run(f"{R}/gpurender/split.py", "full", f"{D}/s.blend", f"{D}/{f}", str(N), str(W), str(H), SEED=seed)
for st in ("matte", "interiors", "plates", "compose", "post"):
    have("movie/png16/frame_%s.png" % NM) or run(f"{R}/gpurender/movie.py", st, f"{D}/s.blend", f"{D}/movie")
ev = timeofday.exposure(sun.at(TOD)["el"])
for k in ("0", "1"):
    run(f"{R}/gpurender/composite.py", f"{D}/s.blend", "--post-only", f"{D}/full{k}.exr", f"{D}/full{k}.png", str(ev), "16")
def ld(f):   # 16-bit PNG -> 8-bit scale (0..255), top row first. PIL would silently read 16-bit RGB as 8-bit, so Blender reads it.
    import bpy
    im = bpy.data.images.load(f"{D}/{f}", check_existing=False); im.colorspace_settings.name = "Non-Color"; w, h = im.size
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1, :, :3] * 255.0
f0, f1, sc = ld("full0.png"), ld("full1.png"), ld(f"movie/png16/frame_{NM}.png"); assert f0.shape == sc.shape == (H, W, 3), (f0.shape, sc.shape)
assert f0.max() > 150 and sc.max() > 150 and f0.mean() > 8, ("black or blank frame: the check would pass vacuously", f0.mean(), sc.mean())
lp = lambda a: a[:H // 8 * 8, :W // 8 * 8].reshape(H // 8, 8, W // 8, 8, 3).mean((1, 3))
dsplit, dnoise = np.abs(f0 - sc), np.abs(f0 - f1)
stat = lambda d: {"max": round(float(d.max()), 1), "mean": round(float(d.mean()), 3), "p99.9": round(float(np.percentile(d, 99.9)), 1)}
blk = lambda a: a[:H // 3 * 3, :W // 4 * 4].reshape(3, H // 3, 4, W // 4, 3).mean((1, 3))   # 3x4 grid of block means: noise averages out, a bias would not
res = {"blocks3x4_max_abs_mean_diff": {"split_vs_full": round(float(np.abs(blk(f0) - blk(sc)).max()), 2), "noise_floor": round(float(np.abs(blk(f0) - blk(f1)).max()), 2)},
       "signed_mean_diff_split_minus_full": round(float((sc - f0).mean()), 3), "signed_mean_diff_seed1_minus_seed0": round(float((f1 - f0).mean()), 3), "time": TOD, "W": W, "H": H, "spp": N, "split_vs_full_8bit": stat(dsplit), "noise_floor_seed0_vs_seed1_8bit": stat(dnoise),
       "lowpass8_split_vs_full": stat(np.abs(lp(f0) - lp(sc))), "lowpass8_noise_floor": stat(np.abs(lp(f0) - lp(f1)))}
print(json.dumps(res)); json.dump(res, open(OUT[:-4] + ".json", "w"), indent=1)
amp = lambda d: np.clip(d * 8, 0, 255)
tiles = [f0, sc, amp(dsplit), amp(dnoise)]
names = [f"full render {TOD}, {N} spp (no denoise)", "movie path: plate (2x2 tiles) + interior + matte, composite + post",
         f"|difference| x8  MAX {dsplit.max():.0f}/255, mean {dsplit.mean():.2f}; 8x8 low-pass max {res['lowpass8_split_vs_full']['max']:.1f}",
         f"noise floor: full seed 0 vs 1 x8  max {dnoise.max():.0f}, mean {dnoise.mean():.2f}; low-pass max {res['lowpass8_noise_floor']['max']:.1f}; 3x4 block-mean diff split {res['blocks3x4_max_abs_mean_diff']['split_vs_full']} vs floor {res['blocks3x4_max_abs_mean_diff']['noise_floor']}"]
sheet = Image.new("RGB", (W * 2, (H + 16) * 2)); dr = ImageDraw.Draw(sheet)
for i, (t, nm) in enumerate(zip(tiles, names)):
    x, y = (i % 2) * W, (i // 2) * (H + 16); sheet.paste(Image.fromarray(np.clip(t, 0, 255).astype(np.uint8)), (x, y + 16)); dr.text((x + 3, y + 2), nm, fill=(255, 255, 255))
os.makedirs(os.path.dirname(OUT), exist_ok=True); sheet.resize((W * 4, (H + 16) * 4), Image.NEAREST).save(OUT)
