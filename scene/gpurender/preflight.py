# Checks before spending GPU time: GPU visible, scene builds, sizes pass, quality gate, small timed renders of the three parts -> spp per frame and $ for L4 / 4090 / L40S.
# usage: python preflight.py   (env LAYOUT, SS=2, BUDGET_H=5 GPU-hours for the whole one-time render, SCHED=B|A|keys, TILES=3x2, EXT, GPU_KIND=L4|4090|L40S (else from nvidia-smi), SPEED_4090=3.0)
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
def t(part, n):   # wall time of one half-size render; for the plate also the peak GPU memory (nvidia-smi polled once a second)
    t0 = time.time(); os.environ["PASSES"] = "0"
    if os.environ["GPU"] == "1":
        pr = subprocess.Popen([PY, f"{R}/gpurender/split.py", part, f"{O}/t.blend", f"{O}/{part}.exr", str(n), str(PW), str(PH), str(SS)], stdout=subprocess.DEVNULL)
        while pr.poll() is None:
            peak[part] = max(peak.get(part, 0), float(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).split()[0]) / 1024); time.sleep(1)
        assert pr.returncode == 0; return time.time() - t0
    run(f"{R}/gpurender/split.py", part, f"{O}/t.blend", f"{O}/{part}.exr", str(n), str(PW), str(PH), *([str(SS)] if part == "plate" else [])); return time.time() - t0
sec = {}
for part in ("plate", "interior", "matte"):   # slope between 16 and 48 spp removes the scene-load / BVH overhead
    a, b = t(part, 16), t(part, 48); assert b > 0.9 * a, (part, a, b)   # the matte is so cheap that load time dominates and the slope can be ~0
    sec[part] = max(b - a, 0.032) / 32 * 4   # half-size -> full size (x4 pixels); the plate test already ran at SS
print(json.dumps({"sec_per_spp_full_size": {k: round(v, 4) for k, v in sec.items()}}), flush=True)
if os.environ["GPU"] == "1":
    name = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True).splitlines()[0]
    kind = os.environ.get("GPU_KIND") or next((k for k in budget.PRICE if k in name), None); assert kind, f"unknown GPU '{name}': set GPU_KIND=L4|4090|L40S"
    vram = float(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], text=True).split()[0]) / 1024
    px_extra = (W * H - PW * PH) * 200 / 1e9   # ESTIMATE: full-size framebuffer + denoiser buffers ~200 B/px more than the half-size test (plate: SS^2, window box only, same order)
    rss = {q: float(open(f"{O}/{q}.rss").read()) for q in ("plate", "interior", "matte")}
    ram = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
    extra = float(os.environ.get("EXT_EXTRA_GB", 3.0)); ram_stack = float(os.environ.get("STACK_RAM_GB", 50.0))   # trees add ~3 GB VRAM (other agent's figure); full exterior stack 30-50 GB RAM (their estimate): plan for the top
    print(f"memory budget (VRAM measured at half size + {px_extra:.1f} GB framebuffer estimate; RAM = peak RSS of the process):")
    for q in ("plate", "interior", "matte"):
        v = extra + peak[q] + px_extra * (SS * SS if q == "plate" else 1) * (0.5 if q == "plate" else 1)
        print(f"  {q:8s} VRAM {peak[q]:.1f} measured + {extra:.0f} trees -> ~{v:.1f} GB at full size | RAM {rss[q]:.1f} GB | fits: " + ", ".join(f"{g} GB {'yes' if v < 0.85 * g and rss[q] < 0.85 * ram else 'NO'}" for g in (24, 48, 80)))
    print(f"full exterior stack: plan for {ram_stack:.0f} GB RAM (machine has {ram:.0f}); VRAM target 48 GB (L40S)")
    assert extra + max(peak.values()) + px_extra * SS * SS / 2 < 0.85 * vram and max(rss.values()) + extra < 0.85 * ram and ram >= min(ram_stack, 64), f"does not fit this machine ({vram:.0f} GB VRAM, {ram:.0f} GB RAM): use a bigger GPU (L40S 48 GB / A6000) or lower exterior module density"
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
else:
    print("CPU dry run: seconds above are CPU seconds; no $ estimate (needs a GPU measurement)")
print("preflight ok: look at", f"{O}/plate.exr and {O}/interior.exr")
