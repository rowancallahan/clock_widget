# Proof that the split equals one full render, on a small CPU render. usage: python split_check.py [W=360] [N=64] [OUT=scene/previews/plate_split_check.png]
# Builds the scene once, renders full (seed 0 and seed 1 = noise floor), plate, interior, matte with identical settings (no denoise,
# no adaptive sampling), composites, and writes full | split | |diff| x8 | noise floor |full0-full1| x8 with the error numbers.
import subprocess, sys, os, json
import numpy as np
from PIL import Image, ImageDraw
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PY = sys.executable
W = int(sys.argv[1]) if len(sys.argv) > 1 else 360; N = int(sys.argv[2]) if len(sys.argv) > 2 else 64
OUT = sys.argv[3] if len(sys.argv) > 3 else f"{R}/previews/plate_split_check.png"
H = round(W * 1864 / 2880); assert W >= 120
D = f"{R}/out/split_check"; os.makedirs(D, exist_ok=True)
env = {**os.environ, "LAYOUT": "headon2", "EXT_QUALITY": "final", "DENOISE": "0", "ADAPTIVE": "0", "PASSES": "0", "GPU": "0"}
run = lambda *a, **e: subprocess.run([PY, *a], check=True, env={**env, **e}, stdout=subprocess.DEVNULL)
if not os.path.exists(f"{D}/s.blend"):
    run(f"{R}/build.py", "--time", "15:00", "--quality", "final", "--clouds", "1", "--atmos", "--no-render", "--out", f"{D}/s.png")
sp = lambda part, out, **e: os.environ.get("REUSE") and os.path.exists(f"{D}/{out}") or run(f"{R}/gpurender/split.py", part, f"{D}/s.blend", f"{D}/{out}", str(N), str(W), str(H), **e)
sp("full", "full0.exr"); sp("full", "full1.exr", SEED="1"); sp("plate", "plate.exr"); sp("interior", "interior.exr"); sp("matte", "matte.exr")
run(f"{R}/gpurender/composite.py", f"{D}/s.blend", f"{D}/plate.exr", f"{D}/interior_beauty.exr", f"{D}/matte.exr", f"{D}/split.png", f"{D}/split_lin.exr")
run(f"{R}/gpurender/composite.py", f"{D}/s.blend", "--post-only", f"{D}/full0.exr", f"{D}/full0.png")
run(f"{R}/gpurender/composite.py", f"{D}/s.blend", "--post-only", f"{D}/full1.exr", f"{D}/full1.png")
ld = lambda f: np.asarray(Image.open(f"{D}/{f}").convert("RGB"), np.float32)
f0, f1, sc = ld("full0.png"), ld("full1.png"), ld("split.png"); assert f0.shape == sc.shape == (H, W, 3)
dsplit, dnoise = np.abs(f0 - sc), np.abs(f0 - f1)
stat = lambda d: {"max": float(d.max()), "mean": round(float(d.mean()), 3), "p99.9": round(float(np.percentile(d, 99.9)), 1)}
res = {"W": W, "H": H, "spp": N, "split_vs_full_8bit": stat(dsplit), "noise_floor_seed0_vs_seed1_8bit": stat(dnoise)}
print(json.dumps(res))
amp = lambda d: np.clip(d * 8, 0, 255)
tiles = [f0, sc, amp(dsplit), amp(dnoise)]; names = ["full render", "plate + interior composite", f"|difference| x8  max {dsplit.max():.0f}/255, mean {dsplit.mean():.2f}", f"noise floor: full seed 0 vs 1 x8  max {dnoise.max():.0f}, mean {dnoise.mean():.2f}"]
sheet = Image.new("RGB", (W * 2, (H + 16) * 2)); dr = ImageDraw.Draw(sheet)
for i, (t, nm) in enumerate(zip(tiles, names)):
    x, y = (i % 2) * W, (i // 2) * (H + 16); sheet.paste(Image.fromarray(t.astype(np.uint8)), (x, y + 16)); dr.text((x + 3, y + 2), nm, fill=(255, 255, 255))
os.makedirs(os.path.dirname(OUT), exist_ok=True); sheet.resize((W * 4, (H + 16) * 4), Image.NEAREST).save(OUT)
