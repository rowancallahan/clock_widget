# Checks before spending GPU time: GPU visible, scene builds, sizes pass, quality gate, small timed renders of the three parts -> spp per frame and $ for L4 / 4090 / L40S.
# usage: python preflight.py   (env REUSE=1 keeps out/preflight/t.blend, LAYOUT, SS=2, BUDGET_H=5 GPU-hours for the whole one-time render, SCHED=B|A|keys, TILES=3x2, EXT, GPU_KIND=L4|4090|L40S (else from nvidia-smi), SPEED_4090=3.0)
import subprocess, sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import budget, schedule
W, H = int(os.environ.get("W", 2880)), int(os.environ.get("H", 1864)); SS = int(os.environ.get("SS", 2)); BUDGET_H = float(os.environ.get("BUDGET_H", 5))
SCHED = os.environ.get("SCHED", "B"); TILES = os.environ.get("TILES", "3x2"); ntiles = int(TILES.split("x")[0]) * int(TILES.split("x")[1])
PW, PH = max(W // 2, 1), max(H // 2, 1)
os.environ.setdefault("LAYOUT", "headon2"); assert os.environ["LAYOUT"] == "headon2", "LAYOUT must be headon2"
os.environ["EXT_QUALITY"] = "final"; os.environ.setdefault("GPU", "1")
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PY = sys.executable; O = f"{R}/out/preflight"
os.makedirs(O, exist_ok=True)
run = lambda *a: subprocess.run([PY, *a], check=True, stdout=subprocess.DEVNULL if a[0].endswith("split.py") else None)
if not (os.environ.get("REUSE") == "1" and os.path.exists(f"{O}/t.blend")):   # REUSE=1: keep the last test build (same code only)
    run(f"{R}/build.py", "--time", "15:00", "--quality", "final", "--clouds", "1", "--no-render", "--approved", "--out", f"{O}/t.png")
assert os.path.getsize(f"{O}/t.blend") > 1_000_000
run(f"{R}/check_dims.py", f"{O}/t.blend")
run(f"{R}/gpurender/txcache.py", f"{O}/t.blend")   # split.py streams textures from the .tx cache
run(f"{R}/gpurender/gate.py", f"{O}/t.blend")   # quality gate (no-op until gpurender/quality_gate.py exists), before any timing
peak = {}   # part -> peak GPU memory GB
# instancing check: exterior meshes must share data (collection instances / linked duplicates / geometry nodes), not be realised copies
import bpy
bpy.ops.wm.open_mainfile(filepath=f"{O}/t.blend")
ext = [o for o in bpy.data.objects if o.get("exterior") and o.type == "MESH"]
total = sum(len(o.data.polygons) for o in ext); uniq = sum(len(m.polygons) for m in {o.data for o in ext})
print(f"exterior: {len(ext)} objects, {total / 1e6:.1f} M polys, {uniq / 1e6:.1f} M unique mesh data (instancing ratio {total / max(uniq, 1):.1f}x)")
assert uniq <= float(os.environ.get("MAX_UNIQUE_EXT_MPOLY", 60)) * 1e6, f"{uniq / 1e6:.0f} M unique exterior polys: scatter must be instanced; lower the module density (meadow K, vineyard LOD) or raise MAX_UNIQUE_EXT_MPOLY"
if os.environ["GPU"] == "1" and os.environ.get("POLISH_OSL", "1") != "0":   # OSL (polish_ext hills_fp) must match the CPU on OptiX before any GPU time is spent
    if subprocess.run([PY, f"{R}/gpurender/osl_parity.py", "gpu"]).returncode != 0:
        sys.exit("FATAL: OSL on OptiX does not match the CPU (osl_parity.py gpu). Fallback: rebuild with POLISH_OSL=0 (node-based hill detail, no OSL), "
                 "i.e. POLISH_OSL=0 bash scene/gpurender/run.sh preflight")
def t(part, n):   # wall time of one half-size render; on the GPU also the peak VRAM (nvidia-smi polled once a second)
    t0 = time.time(); os.environ["PASSES"] = "0"
    a = [PY, f"{R}/gpurender/split.py", part, f"{O}/t.blend", f"{O}/{part}.exr", str(n), str(PW), str(PH), *([str(SS)] if part == "plate" else [])]
    pr = subprocess.Popen(a, stdout=open(f"{O}/{part}.log", "w"), env={**os.environ, "CYCLES_STATS": "1", "ADAPTIVE": "0"})   # as the movie (movie.py: ADAPTIVE default 0); split.py defaults it on
    while pr.poll() is None:
        if os.environ["GPU"] == "1": peak[part] = max(peak.get(part, 0), gpu_used())
        time.sleep(1)
    assert pr.returncode == 0, f"{part} test render failed ({pr.returncode}; 3 = VRAM full, see the FATAL line)"; return time.time() - t0
gpu_used = lambda: float(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).split()[0]) / 1024
sec, wall = {}, {}
LO, HI = (16, 1024) if os.environ["GPU"] == "1" else (16, 48)   # GPU: 48 spp took 48 s, nearly all scene load (2026-12-20): too short a slope to trust
for part in ("plate", "interior", "matte"):   # slope between LO and HI spp removes the scene-load / BVH overhead
    t(part, 1)   # warm-up, discarded: a first render also compiles OptiX kernels for the scene's features (plate: 196 s at 16 spp vs 48 s at 48 spp, 2026-12-20)
    a, b = t(part, LO), t(part, HI)
    if part != "matte": assert b - a >= (5 if os.environ["GPU"] == "1" else 0.5), (part, a, b, "slope too small to measure: the spp plan would be wrong")   # the matte is so cheap its slope can be ~0
    sec[part] = max(b - a, 0.032) / (HI - LO) * 4; wall[part] = a + b   # half-size -> full size (x4 pixels); the plate test already ran at SS
print(json.dumps({"sec_per_spp_full_size": {k: round(v, 4) for k, v in sec.items()}}), flush=True)
print(f"test renders: plate {wall['plate'] / sum(wall.values()):.0%} of the wall time ({', '.join(f'{k} {v:.0f} s' for k, v in wall.items())})")
import re
st = open(f"{O}/plate.log").read(); mb = lambda k: float(re.search(k + r" image memory: ([0-9.]+)([KMG])", st).group(1)) * {"K": 1e-3, "M": 1, "G": 1e3}[re.search(k + r" image memory: ([0-9.]+)([KMG])", st).group(2)]
full_mb, tiled_mb = mb("Full"), mb("Tiled")
print(f"texture cache on this device ({'GPU' if os.environ['GPU'] == '1' else 'CPU'}): tiled {tiled_mb:.0f} MB, whole images {full_mb:.0f} MB -> " +
      ("streams .tx tiles (whole: packed maps + sky only)" if tiled_mb > 0 and full_mb < 1000 else "loads textures WHOLE (up to ~29 GB; the VRAM report below decides)"))
rss = {q: float(open(f"{O}/{q}.rss").read()) for q in ("plate", "interior", "matte")}
ram = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
print(f"host RAM: peak RSS {max(rss.values()):.1f} GB ({', '.join(f'{k} {v:.1f}' for k, v in rss.items())}) of {ram:.0f} GB = {max(rss.values()) / ram:.0%} (limit 85 %)")
assert max(rss.values()) < 0.85 * ram, f"peak RSS {max(rss.values()):.1f} GB is over 85 % of the {ram:.0f} GB RAM: use a bigger box"
if os.environ["GPU"] == "1":
    name = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True).splitlines()[0]
    vram = float(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], text=True).split()[0]) / 1024
    kind = os.environ.get("GPU_KIND") or budget.kind_of(name, vram); assert kind, f"unknown GPU '{name}': set GPU_KIND=" + "|".join(budget.PRICE)
    px_extra = (W * H - PW * PH) * 200 / 1e9   # ESTIMATE: full-size framebuffer + denoiser buffers ~200 B/px more than the half-size test
    full = {q: peak[q] + px_extra * (SS * SS / 2 if q == "plate" else 1) for q in peak}
    print(f"VRAM ({name}, {vram:.0f} GB): measured at half size " + ", ".join(f"{q} {peak[q]:.1f}" for q in peak) +
          f" GB; at full size ~{max(full.values()):.1f} GB (+{px_extra:.1f} GB framebuffer estimate) = {max(full.values()) / vram:.0%} (limit 85 %)")
    if vram < 48: print(f"WARNING: {vram:.0f} GB VRAM is under the 48 GB target (L40S / RTX 6000 Ada / A6000); measured peak ~{max(full.values()):.1f} GB")
    assert max(full.values()) < 0.85 * vram, f"VRAM peak ~{max(full.values()):.1f} GB is over 85 % of {vram:.0f} GB: Cycles would spill to host memory; use a bigger GPU"
    speed = {"4090": float(os.environ["SPEED_4090"])} if "SPEED_4090" in os.environ else None
    plans = {}
    for opt in ("B", "A"):
        fr = schedule.frames(opt); ni = len(schedule.interior_keys(fr))
        for k in budget.PRICE:
            plans[(opt, k)] = budget.plan(sec, BUDGET_H, len(fr), ni, k, ntiles, kind, speed, strict=False)
    print(f"measured on {name}; the other GPU is scaled by SPEED (4090 = {budget.SPEED["4090"]}x, L40S = {budget.SPEED["L40S"]}x L4: ASSUMPTIONS)")
    budget.show_plans(plans, BUDGET_H, schedule.sizes)
    if SCHED == "keys":   # old 8-key-frame flow (run.sh keys/all): the whole budget over 8 frames
        plans[("keys", kind)] = budget.plan(sec, BUDGET_H, 8, 8, kind, 1, kind, speed); print("keys:", plans[("keys", kind)])
    e = plans[(SCHED, kind)]; assert not e["too_few_spp"], "the chosen GPU is too slow for this budget"; json.dump({"NP": e["plate_spp"], "NI": e["interior_spp"], "MS": e["matte_spp"], "SS": SS, "TILES": TILES, "SCHED": SCHED, "BUDGET_H": BUDGET_H}, open(f"{R}/out/budget.json", "w"))
    print(f"this GPU ({kind}, measured), schedule {SCHED}: plate {e['plate_s_per_frame']:.0f} s/frame x {e['n_plate']} + interior {e['interior_s_per_key']:.0f} s/key x {e['n_int']} "
          f"-> whole plan {e['plate_h'] + e['interior_h']:.2f} GPU-h (plates {e['plate_share']:.0%}; sprites/relight extra)")
else:
    print("CPU dry run: seconds above are CPU seconds; no $ estimate (needs a GPU measurement)")
du = lambda d: sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(d) for f in fs) / 1e9 if os.path.isdir(d) else 0.0
print("caches (keep this disk across a pause, or download them first): " + ", ".join(f"{d} {du(d):.1f} GB" for d in
      (f"{R}/cache", f"{R}/terrain/cache", os.environ.get("O", f"{R}/out"))) + f"; budget {R}/out/budget.json")
print("preflight ok: look at", f"{O}/plate.exr and {O}/interior.exr")
