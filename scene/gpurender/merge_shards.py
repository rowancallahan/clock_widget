# Join the pulls of the sharded movie jobs (fluid_job.py full with SHARD=a:b) on any CPU machine: notes ink, app package, verify, encode.
# usage: PY=<venv python> python merge_shards.py OUT PULL1/fluid_out PULL2/fluid_out ...   -> OUT/movie/*.mp4, OUT/web, ~/study_render.tgz
import json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); PY = os.environ.get("PY", sys.executable)
O, parts = os.path.abspath(sys.argv[1]), [os.path.abspath(p) for p in sys.argv[2:]]; MV = f"{O}/movie"; assert not os.path.exists(O), f"{O} exists"
os.makedirs(f"{MV}/png8"); os.makedirs(f"{MV}/exr"); os.makedirs(f"{O}/frames")
sp = [p for p in parts if os.path.exists(f"{p}/sprites.blend")]; assert len(sp) == 1, "exactly one part must hold the sprites"
F = [json.load(open(f"{p}/movie/frames.json")) for p in parts]
strip = lambda d: {k: v for k, v in d.items() if k != "meta"}
assert all(strip(f) == strip(F[0]) for f in F), "the parts' frames.json differ: not the same scene"
for n in ("sprites", "sprites_k", "web"): shutil.copytree(f"{sp[0]}/{n}", f"{O}/{n}")
shutil.copy(f"{sp[0]}/sprites.blend", O); shutil.copytree(f"{sp[0]}/movie", MV, dirs_exist_ok=True)
for p in parts:
    for src, dst in (("frames_full", "png8"), ("notes_exr", "exr")):
        for f in os.listdir(f"{p}/{src}"):
            assert not os.path.exists(f"{MV}/{dst}/{f}"), f"{f} is in two parts"
            os.link(f"{p}/{src}/{f}", f"{MV}/{dst}/{f}")
n = len(F[0]["frames"]); assert len(os.listdir(f"{MV}/png8")) == len(os.listdir(f"{MV}/exr")) == n, f"{len(os.listdir(f'{MV}/png8'))} of {n} frames"
from notes_crop import BOX
G = json.load(open(f"{O}/sprites/live_geo.json")); W, H = G["W"], G["H"]
for nm, q in G["notes"]["quads"].items():
    for x, y in q["px"][:4]: assert BOX[0] * W + 2 < x < BOX[2] * W - 2 and BOX[1] * H + 2 < y < BOX[3] * H - 2, f"{nm} is outside the notes crop"
env = dict(os.environ, PY=PY, O=O, GPU="0", BANDING_GATE="warn", KEYS_LIMIT="0", NP="1", NI="1", W=str(W), H=str(H)); run = lambda c: subprocess.run(c, shell=True, check=True, env=env)
run("bash scene/gpurender/run.sh movie notes")
run(f"tar czf ~/study_render.tgz -C {O} frames web && bash scene/gpurender/run.sh verify")
run("bash scene/gpurender/run.sh movie encode")
print("merge ok:", n, "frames", flush=True)
