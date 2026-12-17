# Checks before spending GPU time: GPU visible, scene builds, sizes pass, small timed renders of the three parts -> spp split and $ estimate.
# usage: python preflight.py   (env LAYOUT, SS=2, BUDGET=5, EXT, GPU_KIND=L4|4090 (else read from nvidia-smi), SPEED_4090=3.0)
import subprocess, sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import budget
W, H = int(os.environ.get("W", 2880)), int(os.environ.get("H", 1864)); SS = int(os.environ.get("SS", 2)); BUDGET = float(os.environ.get("BUDGET", 5))
PW, PH = max(W // 2, 1), max(H // 2, 1)
os.environ.setdefault("LAYOUT", "headon2"); assert os.environ["LAYOUT"] == "headon2", "LAYOUT must be headon2"
os.environ["EXT_QUALITY"] = "final"; os.environ.setdefault("GPU", "1")
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PY = sys.executable; O = f"{R}/out/preflight"
os.makedirs(O, exist_ok=True)
run = lambda *a: subprocess.run([PY, *a], check=True, stdout=subprocess.DEVNULL if a[0].endswith("split.py") else None)
run(f"{R}/build.py", "--time", "15:00", "--quality", "final", "--clouds", "1", "--atmos", "--no-render", "--ext", os.environ.get("EXT", ""), "--out", f"{O}/t.png")
assert os.path.getsize(f"{O}/t.blend") > 1_000_000
run(f"{R}/check_dims.py", f"{O}/t.blend")
def t(part, n):   # wall time of one half-size render
    t0 = time.time(); os.environ["PASSES"] = "0"
    run(f"{R}/gpurender/split.py", part, f"{O}/t.blend", f"{O}/{part}.exr", str(n), str(PW), str(PH), *([str(SS)] if part == "plate" else [])); return time.time() - t0
sec = {}
for part in ("plate", "interior", "matte"):   # slope between 16 and 48 spp removes the scene-load / BVH overhead
    a, b = t(part, 16), t(part, 48); assert b > 0.9 * a, (part, a, b)   # the matte is so cheap that load time dominates and the slope can be ~0
    sec[part] = max(b - a, 0.032) / 32 * 4   # half-size -> full size (x4 pixels); the plate test already ran at SS
print(json.dumps({"sec_per_spp_full_size": {k: round(v, 4) for k, v in sec.items()}}), flush=True)
if os.environ["GPU"] == "1":
    name = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True).splitlines()[0]
    kind = os.environ.get("GPU_KIND") or next((k for k in budget.PRICE if k in name), None); assert kind, f"unknown GPU '{name}': set GPU_KIND=L4|4090"
    est = budget.estimate(sec, kind, BUDGET, {"4090": float(os.environ["SPEED_4090"])} if "SPEED_4090" in os.environ else None)
    budget.show(est, BUDGET)
    e = est[kind]; json.dump({"NP": e["plate_spp"], "NI": e["interior_spp"], "MS": e["matte_spp"], "SS": SS}, open(f"{R}/out/budget.json", "w"))
else:
    print("CPU dry run: seconds above are CPU seconds; no $ estimate (needs a GPU measurement)")
print("preflight ok: look at", f"{O}/plate.exr and {O}/interior.exr")
