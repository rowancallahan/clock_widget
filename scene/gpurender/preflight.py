# Checks before spending GPU time: GPU visible, scene builds, sizes pass, one small timed render -> time estimate.
# usage: python preflight.py   (env LAYOUT, CAM_POSE are passed through to build.py)
import subprocess, sys, os, time, json
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PY = sys.executable; O = f"{R}/out/preflight"
os.makedirs(O, exist_ok=True)
run = lambda *a: subprocess.run([PY, *a], check=True)
run(f"{R}/build.py", "--time", "15:00", "--quality", "final", "--clouds", "1", "--no-render", "--out", f"{O}/t.png")
run(f"{R}/check_dims.py", f"{O}/t.blend")
os.environ.setdefault("GPU", "1")
t = time.time(); run(f"{R}/render_blend.py", f"{O}/t.blend", f"{O}/t.png", "64", "1440", "932"); dt = time.time() - t
# a final frame is 4x the pixels and ~16x the samples (1024) of this test
est = dt * 4 * 16
print(json.dumps({"test_s": round(dt, 1), "est_final_frame_min": round(est / 60, 1)}), flush=True)
print("preflight ok: look at", f"{O}/t.png")
