# Fluid Compute job: the GPU run from the uploaded repo folder (no SSH, no git clone).
#   fluid run scene/gpurender/fluid_job.py --chip L40S --mem 64 --project clock --env FLUID_CARRY_OUTSIDE=1 -d --json -- STAGE
#   (FLUID_CARRY_OUTSIDE=1: a suspend/move also carries the home directory, so the Blender venv is not reinstalled)
#   gputest    ~5 min   setup only (venv, X11 libs, OptiX libs)
#   preflight  ~55 min  test renders -> fluid_out/{plate,interior}.png, budget.json; movie path on 2 frames at 1 spp -> fluid_out/smoke/
#   full       ~15 h    preflight, sprites (lit at the 8 light keys), movie (fluid_out/frames_full/ as
#                       they finish), encode, pack -> fluid_out/study_render.tgz (for mac/install.sh), movie_*.mp4
#   (no split into two jobs: the final verify needs the keys' parts/ on the same disk, and they exceed the 500 MB upload cap)
# Then: fluid pull JOB out/
# Pausable: the work is a Python loop of short steps (one key frame, or one movie stage over a batch of frames: ~10-30 min each).
# Fluid can pause between two steps; after a resume the loop goes on at the step it was at, and every run.sh / movie.py
# step skips what is already on disk. Tested (CPU-1, suspend + resume): the loop goes on at its step on another machine,
# the working directory (repo, scene/cache, scene/out) is carried, the home directory is NOT: setup is redone there.
# A failed step ends the job at once (Fluid cannot pause a job that sleeps in a wait loop: tested), after copying every
# scene/out/**/*.log into fluid_out/failed_logs/ so the pull holds the cause.
# POLISH_OSL=0: the GPU run uses the node-based hill detail. OSL on OptiX caps a shader's group data at 2048 bytes and 57
# exterior materials need 2064-3616 (preflight 2026-12-20 crashed with -11 in the plate render), so no OSL on the GPU.
import os, shutil, subprocess, sys
stage = sys.argv[1]
assert stage in ("gputest", "preflight", "full"), "usage: fluid_job.py gputest|preflight|full"
SHARD = os.environ.get("SHARD")   # "a:b": this job renders movie frames a..b-1 of the 354 only (several jobs side by side); merge_shards.py joins the pulls
SPRITES = not SHARD or os.environ.get("SPRITES") == "1"   # exactly one shard also makes the sprites
if SHARD:
    a, b = map(int, SHARD.split(":")); assert stage == "full" and 0 <= a < b <= 354, SHARD
    assert all(os.environ.get(k) for k in ("NP", "NI", "MS")), "SHARD: pin NP, NI, MS (each job's own timing would give each part a different sample count)"
root = os.getcwd()
assert os.path.isfile("scene/build.py") and os.path.isfile("scene/gpurender/run.sh"), "run from the repo root"
private = [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs if f == "ical.txt" or f.endswith(".ics") or f == "replies.json"]
assert not private, f"private files in the upload, refusing to run: {private}"
DRY = os.environ.get("FJ_DRY") == "1"   # local CPU rehearsal of this exact script: FJ_DRY=1 FJ_PY=<venv python> W=288 H=186 GPU=0 N=4 NP=4 NI=4 MS=4 SS=1
PY = os.environ["FJ_PY"] if DRY else os.path.expanduser("~/bpyenv/bin/python")
xlibs = os.path.expanduser("~/x11libs/lib")   # X11/GL libraries setup.sh fetches when there is no root (Fluid jobs)
out = os.path.join(root, "fluid_out"); os.makedirs(out, exist_ok=True)
netlog = os.path.join(out, "netlog.txt")   # every web request Python makes in this job (scene/gpurender/netlog); non-downloads are blocked
pre = lambda k, v: v + (":" + os.environ[k] if os.environ.get(k) else "")
env = dict(os.environ, REPO=root, LAYOUT="headon2", TILES="1x1", BUDGET_H=os.environ.get("BUDGET_H", "8"), POLISH_OSL="0", GLARE_GATE="warn", BANDING_GATE="warn", MIN_FREE_GB="60",   # Fluid L40S disk: 96 GB, 93 free before setup (2026-12-20); BUDGET_H: --env BUDGET_H=6 to lower
           PATH=os.path.expanduser("~/ffenv/bin") + ":" + os.environ["PATH"], PY=PY, NETLOG=netlog,
           LD_LIBRARY_PATH=pre("LD_LIBRARY_PATH", xlibs), PYTHONPATH=pre("PYTHONPATH", os.path.join(root, "scene/gpurender/netlog")))
O = "scene/out/gpu"


def sh(cmd, **extra):
    print("+", " ".join(f"{k}={v}" for k, v in extra.items()), cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True, env=dict(env, **extra), cwd=root)


def ready():   # True when this machine has the venv and the X11 libs (a resume can land on a fresh machine)
    if DRY: return True
    ff = os.path.isfile(os.path.expanduser("~/ffenv/bin/ffmpeg"))
    if not os.path.isfile(PY) or os.geteuid() == 0: return os.path.isfile(PY) and ff   # root (e.g. RunPod): apt X11 libs, conda ffmpeg
    optix = any(os.path.exists(p) for p in ("/usr/lib/x86_64-linux-gnu/libnvoptix.so.1", "/usr/lib64/libnvoptix.so.1", os.path.join(xlibs, "libnvoptix.so.1")))
    return os.path.isfile(os.path.join(xlibs, "libXrender.so.1")) and optix and ff


def step(cmd, **extra):   # one short unit of work; the gap between two calls is where Fluid can pause the job
    if not ready(): sh("bash scene/gpurender/setup.sh", MIN_FREE_GB="10")   # mid-run: the disk already holds tens of GB
    try:
        return sh(cmd, **extra)
    except subprocess.CalledProcessError:
        d = os.path.join(out, "failed_logs"); os.makedirs(d, exist_ok=True)
        for dp, _, fs in os.walk("scene/out"):
            for f in fs:
                if f.endswith(".log"): shutil.copy(os.path.join(dp, f), os.path.join(d, dp.replace("/", "_") + "_" + f))
        print(f"STEP FAILED: {cmd}\n  logs copied to fluid_out/failed_logs/", flush=True); raise


if not DRY:
    sh("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv; free -g; df -h .")
    sh("bash scene/gpurender/setup.sh")
assert ready(), "setup.sh finished but the venv or X11 libs are missing"
sh("ls -l ~/x11libs/lib | grep -i -E 'nvoptix|nvidia' || true; ls /usr/lib/x86_64-linux-gnu /usr/lib64 2>/dev/null | grep -i -E 'nvoptix|nvidia|libcuda' || true")
if stage == "gputest":
    print("fluid_job ok: gputest", flush=True); sys.exit(0)
if os.path.isdir("carry/gpu"):   # finished keys + sprites of an earlier job, uploaded with the code: moved into place so `keys` skips them and `sprites` is not rerun
    os.makedirs(O, exist_ok=True)
    for n in os.listdir("carry/gpu"):
        assert not os.path.exists(f"{O}/{n}"), f"carry: {O}/{n} already exists"
        shutil.move(f"carry/gpu/{n}", f"{O}/{n}")
    fr = os.listdir(f"{O}/frames")
    assert sum(f.endswith(".png") for f in fr) == 8 and sum(f.endswith(".exr") for f in fr) == 8, f"carry: frames incomplete {sorted(fr)}"
    print("carry: keys and sprites moved into", O, flush=True)
SPRITES_DONE = all(os.path.exists(f"{O}/{p}") for p in ("sprites.blend", "sprites/live_geo.json", "sprites/dial.js", "web"))
assert SPRITES_DONE or not os.path.isdir("carry"), "carry: sprites incomplete"
print("sprites:", "carried, not rerun" if SPRITES_DONE else "will render", flush=True)
step("bash scene/gpurender/run.sh preflight", REUSE="1")   # a retry after a failure keeps the 36-min test build (same code within one job)
shutil.copy("scene/out/budget.json", out)
TB = "scene/out/preflight/t.blend"   # preflight's build: the same command as the movie base and the sprites scene (15:00, final, clouds 1, --approved)
names = subprocess.run([PY, "-c", "import sys; sys.path.insert(0, 'scene'); from gpurender import schedule as SC; print(','.join(SC.name(m) for m in SC.frames('B')))"],
                       check=True, env=env, cwd=root, capture_output=True, text=True).stdout.strip().splitlines()[-1].split(",")
assert len(names) == 354, f"schedule B should have 354 frames, got {len(names)}"


def base_from_preflight(dst, *prep):   # dst appears only when complete; prep: commands run on the .part copy
    if os.path.isfile(dst): return
    part = dst[:-6] + ".part.blend"; os.makedirs(os.path.dirname(dst), exist_ok=True)   # re-save, not copy: texture paths are relative (//../../cache/...) and must be remapped for the deeper folder
    step(f"$PY -c \"import bpy; bpy.ops.wm.open_mainfile(filepath='{os.path.abspath(TB)}'); bpy.ops.wm.save_as_mainfile(filepath='{os.path.abspath(part)}', relative_remap=True)\"")
    step(f"$PY -c \"import bpy, os; bpy.ops.wm.open_mainfile(filepath='{os.path.abspath(part)}'); m = [i.filepath for i in bpy.data.images if i.source == 'FILE' and i.packed_file is None and not os.path.exists(bpy.path.abspath(i.filepath))]; assert not m, m[:3]; print('base copy: all textures found')\"")
    for c in prep: step(c.format(b=part))
    os.replace(part, dst)


def smoke_test():   # movie path on the GPU, 2 frames at 1 spp (~5-10 min): GPU-only failures in movie.py (tiles, 2x interior, compositor) show here, not hours into `full`
    so = "scene/out/smoke"; smoke = dict(O=so, NP="1", NI="1", MS="1")
    base_from_preflight(f"{so}/movie/base.blend", "$PY scene/gpurender/txcache.py {b}")
    pick = ",".join(dict.fromkeys([n for n in names if n in ("0000", "0600", "1500", "2110")] or [names[0], names[-1]]))
    step("bash scene/gpurender/run.sh movie frames", **smoke); step("bash scene/gpurender/run.sh movie matte", **smoke)
    for st in ("interiors", "plates", "compose", "post"): step(f"bash scene/gpurender/run.sh movie {st}", FRAMES=pick, **smoke)
    os.makedirs(f"{out}/smoke", exist_ok=True)
    for f in os.listdir(f"{so}/movie/png8"): shutil.copy(f"{so}/movie/png8/{f}", f"{out}/smoke/{f}")
    assert len(os.listdir(f"{out}/smoke")) == len(pick.split(",")), "movie smoke test: not every test frame reached png8"


for n in ("plate", "interior"):   # small PNG previews of the two test renders for the pull (every stage)
    sh(f"$PY -c \"import bpy; i=bpy.data.images.load('scene/out/preflight/{n}.exr'); i.scale(1440, 932); i.file_format='PNG'; i.filepath_raw='{out}/{n}.png'; i.save()\"")
smoke_test()   # preflight and full: GPU-only movie failures stop the job in its first hour, not after keys + sprites

if SHARD:
    names = names[a:b]; print(f"shard {SHARD}: {len(names)} frames {names[0]}..{names[-1]}, sprites: {SPRITES}", flush=True)
if stage == "full":   # one job: keys, sprites, movie, pack (no hand-over between jobs: every file the final verify needs is on this disk)
    # no key-frame stills: the app draws its background from the movie stills; the 8 light keys still light the sprites (run.sh sprites, own renders)
    os.makedirs(f"{O}/frames", exist_ok=True)   # empty: tar and verify (KEYS_LIMIT=0) expect the folder
    if SPRITES and not SPRITES_DONE: step("bash scene/gpurender/run.sh sprites")   # carried sprites (an earlier job): ~3 h saved
    base_from_preflight(f"{O}/movie/base.blend", "$PY scene/check_dims.py {b}", "$PY scene/gpurender/gate.py {b}", "$PY scene/gpurender/txcache.py {b}")
    shutil.copy("scene/out/smoke/movie/frames.json", f"{O}/movie"); shutil.copytree("scene/out/smoke/movie/masks", f"{O}/movie/masks", dirs_exist_ok=True)   # same base scene, all 354 frames: `movie frames` (17 min of CPU work) is not run twice
    shutil.rmtree("scene/out/smoke")   # the smoke test's movie outputs: not needed past here
    free = shutil.disk_usage(".").free / 1e9; print(f"disk free before the movie: {free:.0f} GB", flush=True); assert free >= 45, f"only {free:.0f} GB free for ~40 GB of movie outputs"
    if SHARD: step(f"$PY scene/gpurender/notes_crop.py check {O}/movie")   # the notes lie inside the crop kept for the merge: checked before the long part
    step("bash scene/gpurender/run.sh movie matte")   # one matte for every frame
    os.makedirs(f"{out}/frames_full", exist_ok=True)
    for st, n in (("interiors", 30), ("plates", 15), ("compose", 60), ("post", 60)):   # frames per step: ~10-25 min of work each (every step reloads base.blend)
        for i in range(0, len(names), n):
            step(f"bash scene/gpurender/run.sh movie {st}", FRAMES=",".join(names[i:i + n]))
            if st == "post":   # each finished full-resolution frame goes to the output at once: a later failure keeps them
                for f in os.listdir(f"{O}/movie/png8"): shutil.copy(f"{O}/movie/png8/{f}", f"{out}/frames_full/{f}")
    if SHARD:   # the joining steps (notes ink, pack, verify, encode) need every frame: merge_shards.py does them from the pulls
        step(f"$PY scene/gpurender/notes_crop.py {O}/movie {out}/notes_exr")
        os.makedirs(f"{out}/movie", exist_ok=True); step(f"cd {O}/movie && find . -maxdepth 2 \\( -name '*.json' -o -name '*mask*' \\) | tar cf - -T - | tar xf - -C {out}/movie")
        if SPRITES: step(f"cp -r {O}/sprites.blend {O}/sprites {O}/sprites_k {O}/web {out}/")
        done = sorted(f[6:10] for f in os.listdir(f"{out}/frames_full") if f.endswith(".png")); assert done == sorted(names), f"shard: {len(done)} frames, want {len(names)}"
        assert sorted(f[6:10] for f in os.listdir(f"{out}/notes_exr")) == done, "shard: notes_exr incomplete"
    else:
        step("bash scene/gpurender/run.sh movie notes")
        step(f"tar czf ~/study_render.tgz -C {O} frames web && cp ~/study_render.tgz {out}/ && bash scene/gpurender/run.sh verify", KEYS_LIMIT="0")   # one step (a resume gives a fresh home); before encode, so an encode failure keeps the app package
        step("bash scene/gpurender/run.sh movie encode")
        for n in ("movie_hevc10.mp4", "movie_av1_10.mp4"): shutil.copy(f"{O}/movie/{n}", out)
        assert len([f for f in os.listdir(f"{out}/frames_full") if f.endswith(".png")]) == 354, "frames_full: not all 354 movie frames"

for d in () if DRY else ("scene/cache", "scene/terrain/cache", "scene/out"):   # success only: drop caches and intermediates so `fluid pull` fetches ~fluid_out/ alone
    if os.path.isdir(d): shutil.rmtree(d)
sh(f"ls -lh {out}; du -sh {root}; df -h .")
sh(f"echo 'web requests by host:'; grep -o 'host=.*' {netlog} | sort | uniq -c | sort -rn")
print("fluid_job ok:", stage, flush=True)
