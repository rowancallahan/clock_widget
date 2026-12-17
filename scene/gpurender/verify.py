# Assert every expected output exists with the right size. usage: python verify.py   (env O, W, H, KEYS_LIMIT as in run.sh)
import os, json, sys
from PIL import Image
O = os.environ.get("O", "scene/out/gpu"); W = int(os.environ.get("W", 2880)); H = int(os.environ.get("H", 1864))
full = (W, H) == (2880, 1864)
KEYS = ["0900", "1100", "1300", "1500", "1700", "1900", "2030", "2100"][:int(os.environ.get("KEYS_LIMIT", 8))]
def size(f, lo):
    assert os.path.isfile(f), f"missing {f}"; n = os.path.getsize(f); assert n >= (lo if full else 1), f"{f} too small: {n}"; return n
for k in KEYS:
    size(f"{O}/frames/{k}.exr", 5_000_000); size(f"{O}/frames/{k}.png", 2_000_000)
    assert Image.open(f"{O}/frames/{k}.png").size == (W, H), k
    for part in ("plate", "interior", "interior_beauty", "matte", "beauty"):   # split-render parts (plate is W*SS wide, alpha = glass aperture)
        size(f"{O}/parts/{k}.{part}.exr", 100_000)
assert not [f for f in os.listdir(f"{O}/frames") if ".part" in f], "leftover .part files"
extra = {f[:-4] for f in os.listdir(f"{O}/frames") if f.endswith(".png")} - set(KEYS)
print("frames ok:", len(KEYS), "keys" + (f" (+{len(extra)} extra)" if extra else ""))
if os.path.isdir(f"{O}/web"):
    S = f"{O}/web/sprites"; M = json.load(open(f"{S}/meta.json")); assert (M["W"], M["H"]) == (W, H), M["W"]
    assert {k: len(L["angles"]) for k, L in M["layers"].items()} == {"pendulum": 16, "hour": 48, "minute": 60, "second": 60} or not full, "crop counts"
    size(f"{S}/base.jpg", 300_000); size(f"{O}/web/index.html", 1000)
    for k, L in M["layers"].items():
        x0, y0, x1, y1 = L["box"]; n = len(L["angles"]); im = Image.open(f"{S}/{k}.png")
        assert im.size == ((x1 - x0) * n, y1 - y0) and im.mode == "RGBA", (k, im.size, im.mode); size(f"{S}/{k}.png", 10_000)
        print("sprites ok:", k, n, "crops", im.size)
    assert not [f for f in os.listdir(f"{O}/sprites") if ".part" in f], "leftover .part files"
else:
    sys.exit("web/ missing: run sprites")
tgz = os.path.expanduser("~/study_render.tgz")
if os.path.exists(tgz): print("tarball", round(os.path.getsize(tgz) / 1e6), "MB")
print("verify ok")
