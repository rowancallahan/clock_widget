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
    fr8 = sorted(f[6:10] for f in os.listdir(f"{O}/movie/png8") if f.startswith("frame_") and f.endswith(".png")) if os.path.isdir(f"{O}/movie/png8") else []
    MJ = json.loads(open(f"{S}/movie.js").read().split("=", 1)[1].split(";", 1)[0]); notes = set(json.load(open(f"{O}/sprites/live_geo.json"))["notes"]["quads"])
    if fr8:   # notes ink per movie frame (run.sh movie, stage notes): every frame and note in notes_ref's output and in the packed app
        IK = json.load(open(f"{O}/sprites/notes_ink_movie.json")); assert sorted(IK) == fr8 and all(set(v) == notes for v in IK.values()), "notes_ink_movie.json: not every movie frame / note"
        assert MJ and sorted(x["name"] for x in MJ["frames"]) == fr8, "web/ has not the movie's frames: rerun run.sh movie notes"
        used = set(fr8) | {x.replace(":", "") for v in (MJ["blend"] or {}).values() for x in v[:2]}; K = M["notes"].get("inkkeys", {})
        assert used <= set(K) and all(set(K[n]) == notes for n in used), f"meta notes.inkkeys misses frames {sorted(used - set(K))}: rerun run.sh movie notes"
        assert all(os.path.isfile(f"{S}/movie/{n}.js") for n in fr8), "web/sprites/movie/*.js"
        print("notes ink ok:", len(fr8), "movie frames x", len(notes), "notes")
    else:
        assert MJ is None and "inkkeys" not in M["notes"], "no movie but web/ has one"; print("no movie: notes ink from the base frame")
else:
    sys.exit("web/ missing: run sprites")
tgz = os.path.expanduser("~/study_render.tgz")
if os.path.exists(tgz):   # what upload ships: the web/ just checked
    import tarfile
    with tarfile.open(tgz) as t:
        names = set(t.getnames()); assert json.load(t.extractfile("web/sprites/meta.json")) == M, "tarball web/sprites/meta.json differs from web/: rerun upload"
    assert {f"web/sprites/movie/{n}.js" for n in fr8} <= names, "tarball misses movie frames"
    print("tarball", round(os.path.getsize(tgz) / 1e6), "MB, web/ as verified" + (f", {len(fr8)} movie frames + notes ink" if fr8 else ""))
print("verify ok")
