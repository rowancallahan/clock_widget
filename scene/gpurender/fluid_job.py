# Fluid Compute job: the GPU run from the uploaded repo folder (no SSH, no git clone).
#   fluid run scene/gpurender/fluid_job.py --chip L40S --mem 64 --project clock --env FLUID_CARRY_OUTSIDE=1 -d --json -- STAGE
#   (FLUID_CARRY_OUTSIDE=1: a suspend/move also carries the home directory, so the Blender venv is not reinstalled)
#   gputest    ~10 min  setup + OptiX/OSL check (osl_parity.py gpu); every stage runs this check before its long work
#   preflight  ~45 min  test renders -> fluid_out/{plate,interior}.png, budget.json
#   keys       ~3 h     preflight + the 8 key times -> fluid_out/keys_preview/*.png and fluid_out/carry/ (frames + budget.json)
#   rest       ~10 h    needs carry/ (from the keys job's pull, copied into the upload root): sprites, movie, verify
#                       -> fluid_out/study_render.tgz (for mac/install.sh), frames_full/*.png, movie_*.mp4
#   full       ~13 h    everything in one job
# Then: fluid pull JOB out/
# Pausable: the work is a Python loop of short steps (one key frame, or one movie stage over a batch of frames: ~10-30 min each).
# Fluid can pause between two steps; after a resume the loop goes on at the step it was at, and every run.sh / movie.py
# step skips what is already on disk. Tested (CPU-1, suspend + resume): the loop goes on at its step on another machine,
# the working directory (repo, scene/cache, scene/out) is carried, the home directory is NOT: setup is redone there.
# A failed step does not end the job at once: it waits WAIT_MIN minutes (pausable) so it can be suspended with all it built;
# a resume retries that step. Otherwise it ends (check=True, asserts).
import os, shutil, socket, subprocess, sys, time
WAIT_MIN = 20   # after a failed step: minutes to wait for a suspend before the job ends
stage = sys.argv[1]
assert stage in ("gputest", "preflight", "keys", "rest", "full"), "usage: fluid_job.py gputest|preflight|keys|rest|full"
root = os.getcwd()
assert os.path.isfile("scene/build.py") and os.path.isfile("scene/gpurender/run.sh"), "run from the repo root"
private = [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs if f == "ical.txt" or f.endswith(".ics") or f == "replies.json"]
assert not private, f"private files in the upload, refusing to run: {private}"
PY = os.path.expanduser("~/bpyenv/bin/python")
xlibs = os.path.expanduser("~/x11libs/lib")   # X11/GL libraries setup.sh fetches when there is no root (Fluid jobs)
out = os.path.join(root, "fluid_out"); os.makedirs(out, exist_ok=True)
netlog = os.path.join(out, "netlog.txt")   # every web request Python makes in this job (scene/gpurender/netlog); non-downloads are blocked
pre = lambda k, v: v + (":" + os.environ[k] if os.environ.get(k) else "")
env = dict(os.environ, REPO=root, BUDGET_H="8", PY=PY, NETLOG=netlog,
           LD_LIBRARY_PATH=pre("LD_LIBRARY_PATH", xlibs), PYTHONPATH=pre("PYTHONPATH", os.path.join(root, "scene/gpurender/netlog")))
O = "scene/out/gpu"


def sh(cmd, **extra):
    print("+", " ".join(f"{k}={v}" for k, v in extra.items()), cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True, env=dict(env, **extra), cwd=root)


def ready():   # True when this machine has the venv and the X11 libs (a resume can land on a fresh machine)
    if not os.path.isfile(PY) or os.geteuid() == 0: return os.path.isfile(PY)
    optix = any(os.path.exists(p) for p in ("/usr/lib/x86_64-linux-gnu/libnvoptix.so.1", "/usr/lib64/libnvoptix.so.1", os.path.join(xlibs, "libnvoptix.so.1")))
    return os.path.isfile(os.path.join(xlibs, "libXrender.so.1")) and optix


def step(cmd, **extra):   # one short unit of work; the gap between two calls is where Fluid can pause the job
    while True:
        if not ready(): sh("bash scene/gpurender/setup.sh")
        try:
            return sh(cmd, **extra)
        except subprocess.CalledProcessError as e:   # keep what is built: wait (pausable) so the job can be suspended with its disk, and a resume retries
            print(f"STEP FAILED (exit {e.returncode}): {cmd}\n  waiting up to {WAIT_MIN} min: `fluid suspend JOB` keeps the disk (3 days); `fluid resume JOB` retries this step", flush=True)
            host, t0, resumed = socket.gethostname(), time.time(), False
            while time.time() - t0 < WAIT_MIN * 60:
                a = time.time(); time.sleep(10)
                if socket.gethostname() != host or time.time() - a > 120: resumed = True; break   # restored after a suspend: the clock jumped or the machine changed
            if not resumed: raise
            print("resumed after STEP FAILED: retrying", cmd, flush=True)


sh("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv; free -g; df -h .")
sh("bash scene/gpurender/setup.sh")
assert ready(), "setup.sh finished but the venv or X11 libs are missing"
sh("ls -l ~/x11libs/lib | grep -i -E 'nvoptix|nvidia' || true; ls /usr/lib/x86_64-linux-gnu /usr/lib64 2>/dev/null | grep -i -E 'nvoptix|nvidia|libcuda' || true")
step("$PY scene/gpurender/osl_parity.py gpu", O="fluid_out")   # minutes in, before any long build: OptiX present, OSL on OptiX matches the CPU
if stage == "gputest":
    print("fluid_job ok: gputest", flush=True); sys.exit(0)
if stage == "rest":   # resume from the keys job: its frames and the preflight budget, no second preflight
    assert os.path.isfile("carry/budget.json") and len([f for f in os.listdir("carry/frames") if f.endswith(".png")]) == 8, "carry/ from the keys job is missing or incomplete"
    os.makedirs(f"{O}/frames", exist_ok=True)
    for f in os.listdir("carry/frames"): shutil.copy(f"carry/frames/{f}", f"{O}/frames/{f}")
    shutil.copy("carry/budget.json", "scene/out/budget.json")
else:
    step("bash scene/gpurender/run.sh preflight", REUSE="1")   # a retry after a failure keeps the 36-min test build (same code within one job)
    shutil.copy("scene/out/budget.json", out)

if stage == "preflight":
    for n in ("plate", "interior"):   # small PNG previews of the two test renders for the pull
        sh(f"$PY -c \"import bpy; i=bpy.data.images.load('scene/out/preflight/{n}.exr'); i.scale(1440, 932); i.file_format='PNG'; i.filepath_raw='{out}/{n}.png'; i.save()\"")

if stage in ("keys", "full"):
    for k in range(1, 9): step("bash scene/gpurender/run.sh keys", KEYS_LIMIT=str(k))   # one new key frame per step (finished ones are skipped)
    os.makedirs(f"{out}/keys_preview", exist_ok=True); os.makedirs(f"{out}/carry/frames", exist_ok=True)
    sh(f"$PY -c \"import glob,os; from PIL import Image; [Image.open(p).resize((1440, 932)).save('{out}/keys_preview/' + os.path.basename(p)) for p in sorted(glob.glob('{O}/frames/*.png'))]\"")
    for f in os.listdir(f"{O}/frames"):
        if f.endswith((".png", ".exr")) and ".part" not in f: shutil.copy(f"{O}/frames/{f}", f"{out}/carry/frames/{f}")
    shutil.copy("scene/out/budget.json", f"{out}/carry/budget.json")

if stage in ("rest", "full"):
    step("bash scene/gpurender/run.sh sprites")
    step("bash scene/gpurender/run.sh movie frames")   # builds the movie scene once (base.blend) + frames.json
    names = subprocess.run([PY, "-c", "import sys; sys.path.insert(0, 'scene'); from gpurender import schedule as SC; print(','.join(SC.name(m) for m in SC.frames('B')))"],
                           check=True, env=env, cwd=root, capture_output=True, text=True).stdout.strip().splitlines()[-1].split(",")
    assert len(names) == 354, f"schedule B should have 354 frames, got {len(names)}"
    step("bash scene/gpurender/run.sh movie matte")   # one matte for every frame
    for s, n in (("interiors", 30), ("plates", 15), ("compose", 60), ("post", 60)):   # frames per step: ~10-25 min of work each (every step reloads base.blend)
        for i in range(0, len(names), n):
            step(f"bash scene/gpurender/run.sh movie {s}", FRAMES=",".join(names[i:i + n]))
    step("bash scene/gpurender/run.sh movie notes"); step("bash scene/gpurender/run.sh movie encode")
    step(f"tar czf ~/study_render.tgz -C {O} frames web && bash scene/gpurender/run.sh verify")   # one step: a resume gives a fresh home (no tarball); verify checks it too; no upload
    shutil.copy(os.path.expanduser("~/study_render.tgz"), out)
    shutil.copytree(f"{O}/movie/png8", f"{out}/frames_full", dirs_exist_ok=True)   # every movie frame as a full-resolution 8-bit sRGB PNG (~3.5 GB)
    for n in ("movie_hevc10.mp4", "movie_av1_10.mp4"): shutil.copy(f"{O}/movie/{n}", out)

for d in ("scene/cache", "scene/terrain/cache", "scene/out"):   # success only: drop caches and intermediates so `fluid pull` fetches ~fluid_out/ alone
    if os.path.isdir(d): shutil.rmtree(d)
sh(f"ls -lh {out}; du -sh {root}; df -h .")
sh(f"echo 'web requests by host:'; grep -o 'host=.*' {netlog} | sort | uniq -c | sort -rn")
print("fluid_job ok:", stage, flush=True)
