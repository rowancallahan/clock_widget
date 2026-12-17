# Checks before spending GPU time: GPU visible, scene builds, sizes pass, one small timed render -> time estimate.
# usage: python preflight.py   (env LAYOUT, CAM_POSE are passed through to build.py)
import subprocess, sys, os, time, json
W, H = int(os.environ.get("W", 2880)), int(os.environ.get("H", 1864)); N = int(os.environ.get("N", 1024)); PW, PH, PN = max(W // 2, 1), max(H // 2, 1), 64
os.environ.setdefault("LAYOUT", "headon2"); assert os.environ["LAYOUT"] == "headon2", "LAYOUT must be headon2"
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PY = sys.executable; O = f"{R}/out/preflight"
os.makedirs(O, exist_ok=True)
run = lambda *a: subprocess.run([PY, *a], check=True)
print("OSL on GPU:", subprocess.run([PY, f"{R}/gpurender/osl_gpu_test.py"], capture_output=True, text=True).stdout.strip() or "FAILED (no GPU or OSL not executed): run osl_gpu_test.py for the assert", flush=True)   # report only, does not stop the preflight
run(f"{R}/build.py", "--time", "15:00", "--quality", "final", "--clouds", "1", "--atmos", "--no-render", "--out", f"{O}/t.png")
assert os.path.getsize(f"{O}/t.blend") > 1_000_000
run(f"{R}/check_dims.py", f"{O}/t.blend")
os.environ.setdefault("GPU", "1")
t = time.time(); run(f"{R}/render_blend.py", f"{O}/t.blend", f"{O}/t.png", str(PN), str(PW), str(PH))
assert os.path.getsize(f"{O}/t.png") > 0; dt = time.time() - t
est = dt * (W * H) / (PW * PH) * N / PN   # scale test (half size, 64 spl) to a final frame
print(json.dumps({"test_s": round(dt, 1), "est_final_frame_min": round(est / 60, 1), "est_keys_h": round(est * 8 / 3600, 2)}), flush=True)
print("preflight ok: look at", f"{O}/t.png")
