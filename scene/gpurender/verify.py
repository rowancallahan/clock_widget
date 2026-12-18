# Assert every expected output exists with the right size. usage: python verify.py   (env O, W, H, KEYS_LIMIT as in run.sh)
import os, json, sys
from PIL import Image
O = os.environ.get("O", "scene/out/gpu"); W = int(os.environ.get("W", 2880)); H = int(os.environ.get("H", 1864))
full = (W, H) == (2880, 1864)
if os.environ.get("MOVIE") == "1":   # the movie: every frame in frames.json has all its files, nothing half written
    MV = f"{O}/movie"; d = json.load(open(f"{MV}/frames.json")); fr = d["frames"]; assert d["camera"]["resolution"] == [W, H] and len(fr) == d["meta"]["frames"]
    nm = lambda f: os.path.basename(f["file"])[len("frame_"):-4]
    for t, f in fr.items():
        for p, lo in ((f["file"], 1_000_000), (f"png16/frame_{nm(f)}.png", 500_000), (f"plate/{nm(f)}.exr", 100_000)):
            assert os.path.getsize(f"{MV}/{p}") >= (lo if full else 1), (t, p)
        assert os.path.isfile(f"{MV}/" + f["overlay"]["board"]["mask"])
    for k in d["meta"]["interior_keys"]:
        assert os.path.isfile(f"{MV}/interior/{k.replace(':', '')}.exr"), k
    assert os.path.isfile(f"{MV}/matte.exr") and len(d["blend"]) == 1440 and Image.open(f"{MV}/png16/frame_{nm(next(iter(fr.values())))}.png").size == (W, H)
    left = [os.path.join(r, x) for r, _, fs in os.walk(MV) for x in fs if ".part" in x]; assert not left, left
    vids = [x for x in ("movie_hevc10.mp4", "movie_av1_10.mp4") if os.path.isfile(f"{MV}/{x}")]
    print("movie ok:", len(fr), "frames,", len(d["meta"]["interior_keys"]), "interior keys, camera", d["camera"]["sha1"][:12], "videos", vids, "(missing encode)" if len(vids) < 2 else ""); sys.exit(0)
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
    for f in open(os.path.join(os.path.dirname(__file__), "web_files.txt")).read().split():   # shared with mac/install.sh
        size(f"{O}/web/{f}", 1)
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
