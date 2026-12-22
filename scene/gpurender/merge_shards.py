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
import notes_crop; notes_crop.check(MV)
env = dict(os.environ, PY=PY, O=O, GPU="0", KEYS_LIMIT="0", LAYOUT="headon2", NOTE_TEXT="0", DIAL_EVENTS="0", GLARE_GATE="warn", BANDING_GATE="warn")
run = lambda *c: subprocess.run(c, check=True, env=env)   # the scripts directly: `run.sh movie` would first build the whole scene (no base.blend here)
run(PY, "scene/live/notes_ref.py", f"{O}/sprites.blend", f"{O}/sprites", "1", MV)
run(PY, "scene/gpurender/daylift.py", MV, f"{MV}/lift"); shutil.move(f"{MV}/lift/daylift.json", f"{MV}/daylift.json"); os.rename(f"{MV}/png8", f"{MV}/png8_raw"); os.rename(f"{MV}/lift", f"{MV}/png8")   # the room lighter by day (after the ink step, which compares png8 with the EXRs)
run(PY, "scene/gpurender/encode.py", MV)   # the videos keep the resting pendulum; the app's frames must not (it draws a swinging one)
run(PY, "scene/gpurender/nopendulum.py", O)
run(PY, "scene/live/pack.py", f"{O}/sprites", f"{O}/web", MV)
run("tar", "czf", os.path.expanduser("~/study_render.tgz"), "-C", O, "frames", "web"); run(PY, "scene/gpurender/verify.py")
print("merge ok:", n, "frames", flush=True)
