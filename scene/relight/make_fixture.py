"""Build the small committed test sprite set scene/live/fixture/sprites from a PASSES=1 render of the blank scene.
usage: python make_fixture.py workdir      (workdir: base.exr base.png geo.json tone.json, as in test_relight.py). No hands/pendulum sprites: blank strips."""
import json, os, shutil, subprocess, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); wd = sys.argv[1]; out = os.path.join(HERE, "..", "live", "fixture", "sprites")
shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
geo = json.load(open(f"{wd}/geo.json"))
subprocess.run([sys.executable, f"{HERE}/crops.py", "export", f"{wd}/geo.json", f"{wd}/tone.json", f"{out}/relight", "15:00", f"15:00={wd}/base.exr"], check=True)
Image.open(f"{wd}/base.png").convert("RGB").save(f"{out}/base.jpg", quality=85)
for k in ("pendulum", "hour", "minute", "second"): Image.fromarray(np.zeros((4, 4, 4), np.uint8)).save(f"{out}/{k}.png")
json.dump({"W": geo["W"], "H": geo["H"], "amp": 4, "relight": "relight/meta.json", "layers": {k: {"box": [0, 0, 4, 4], "angles": [0]} for k in ("pendulum", "hour", "minute", "second")}}, open(f"{out}/meta.json", "w"))
shutil.copy(f"{HERE}/../overlay/Caveat.ttf", f"{out}/Caveat.ttf")
