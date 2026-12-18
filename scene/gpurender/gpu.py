# Switch the open scene to GPU Cycles (OptiX, else CUDA). Fails loudly if no GPU is found, if OSL is on without OptiX, and if
# VRAM fills up: Cycles then silently maps host memory (no switch for it in this build) and renders ~10x slower.
# Env: ALLOW_HOST_MEM=1 lets a render spill into host memory (WARNING only); VRAM_FULL=0.97 = the fraction of VRAM treated as full.
import os, subprocess, sys, threading, time
import bpy


def vram():
    """(used GB, total GB) of GPU 0 from nvidia-smi."""
    u, t = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"], text=True).splitlines()[0].split(",")
    return float(u) / 1024, float(t) / 1024


PEAK = [0.0]


def _watch(full, allow):
    warned = False
    while True:
        u, t = vram(); PEAK[0] = max(PEAK[0], u)
        if u >= full * t and not warned:
            msg = f"VRAM full ({u:.1f} of {t:.1f} GB): Cycles is spilling into host memory and will run ~10x slower"
            if allow:
                print("WARNING:", msg, "(ALLOW_HOST_MEM=1)", flush=True); warned = True
            else:
                print("FATAL:", msg + ". Use a bigger GPU, or ALLOW_HOST_MEM=1 to accept it.", file=sys.stderr, flush=True); os._exit(3)
        time.sleep(1.0)


def enable(scene=None):
    S = scene or bpy.context.scene
    p = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        p.compute_device_type = kind
        p.get_devices()
        devs = [d for d in p.devices if d.type == kind]
        if devs: break
    assert devs, "no OptiX/CUDA GPU visible to Cycles"
    assert kind == "OPTIX" or not S.cycles.shading_system, "OSL (polish_ext hills_fp) renders on OptiX only, never CUDA: fix the driver or build with POLISH_OSL=0"
    for d in p.devices: d.use = d.type == kind
    S.cycles.device = "GPU"
    threading.Thread(target=_watch, args=(float(os.environ.get("VRAM_FULL", 0.97)), os.environ.get("ALLOW_HOST_MEM") == "1"), daemon=True).start()
    print("GPU", kind, [d.name for d in devs], "| VRAM watchdog on", flush=True)
    return kind
