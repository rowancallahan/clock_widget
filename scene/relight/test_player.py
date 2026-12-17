"""End-to-end check of the browser path. usage: python test_player.py workdir today.json hour
workdir: base.exr base.png truth.png geo.json tone.json (see test_relight.py). Exports crops, builds a minimal sprite set, runs
scene/live/player_rig.html in headless Chromium (clock faked to hour:00), then compares its patched base layer with the Python relight and the truth."""
import json, os, shutil, subprocess, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import relight as R, today as T
wd, tj, hour = sys.argv[1], sys.argv[2], int(sys.argv[3]); pl = f"{wd}/pl"; shutil.rmtree(pl, ignore_errors=True); os.makedirs(f"{pl}/sprites")
geo = json.load(open(f"{wd}/geo.json")); W, H = geo["W"], geo["H"]
subprocess.run([sys.executable, f"{HERE}/crops.py", "export", f"{wd}/geo.json", f"{wd}/tone.json", f"{pl}/sprites/relight", f"{hour:02d}:00", f"{hour:02d}:00={wd}/base.exr"], check=True)
Image.open(f"{wd}/base.png").convert("RGB").save(f"{pl}/sprites/base.jpg", quality=98)
Image.fromarray(np.zeros((4, 4, 4), np.uint8)).save(f"{pl}/sprites/blank.png")
for k in ("pendulum", "hour", "minute", "second"): shutil.copy(f"{pl}/sprites/blank.png", f"{pl}/sprites/{k}.png")
json.dump({"W": W, "H": H, "amp": 4, "relight": "relight/meta.json", "layers": {k: {"box": [0, 0, 4, 4], "angles": [0]} for k in ("pendulum", "hour", "minute", "second")}}, open(f"{pl}/sprites/meta.json", "w"))
shutil.copy(f"{HERE}/../overlay/Caveat.ttf", f"{pl}/sprites/Caveat.ttf"); shutil.copy(f"{HERE}/../live/player_rig.html", f"{pl}/index.html")
subprocess.run(["node", f"{HERE}/test_player.js", pl, os.path.abspath(tj), f"{wd}/browser.png"], check=True, cwd=HERE)
ld = lambda n: np.asarray(Image.open(f"{wd}/{n}.png").convert("RGB"), np.float32)
br, py, base = ld("browser"), ld("relit"), ld("base"); rm = lambda a, b, m: float(np.sqrt(((a - b)[m] ** 2).mean()))
P = R.read_exr(f"{wd}/base.exr"); inm = {n: R.crypto_mask(P, n) > 0.5 for n in ("Clock_Body", "Note_0", "Note_1")}
lin = R.relight(P, R.albedos_for(geo, T.load(tj), hour)); ch = np.abs(lin - P["beauty"]).max(-1) > 1e-4;   # same "changed" definition as test_relight.py
dial = ch & inm["Clock_Body"]; notes = ch & (inm["Note_0"] | inm["Note_1"])
print("browser path (8 bit crops + LUT tone + JPEG base) vs python relight:")
for n, m in (("dial changed", dial), ("notes changed", notes), ("whole frame", np.ones(ch.shape, bool))): print(f"  {n:14s} RMSE {rm(br, py, m):.2f}")
if os.path.exists(f"{wd}/truth.png"):
    tr = ld("truth"); print("browser path vs true re-render:")
    for n, m in (("dial changed", dial), ("notes changed", notes), ("whole frame", np.ones(ch.shape, bool))): print(f"  {n:14s} RMSE {rm(br, tr, m):.2f}   (python relight {rm(py, tr, m):.2f}, no relight {rm(base, tr, m):.2f})")
