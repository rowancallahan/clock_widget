# Fluid Compute job: the whole GPU run as one script, from the uploaded repo folder (no SSH, no git clone).
#   fluid run scene/gpurender/fluid_job.py --chip L40S --mem 64 --project clock -d --json -- preflight   (~45 min test)
#   fluid run scene/gpurender/fluid_job.py --chip L40S --mem 64 --project clock -d --json -- full        (~10 h)
# Then: fluid pull JOB out/   (preflight: fluid_out/*.png; full: fluid_out/study_render.tgz for mac/install.sh)
# Stops at the first failing step (check=True, asserts); every run.sh stage is itself asserted and resumable.
import os, shutil, subprocess, sys
stage = sys.argv[1]
assert stage in ("preflight", "full"), "usage: fluid_job.py preflight|full"
root = os.getcwd()
assert os.path.isfile("scene/build.py") and os.path.isfile("scene/gpurender/run.sh"), "run from the repo root"
private = [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs if f == "ical.txt" or f.endswith(".ics") or f == "replies.json"]
assert not private, f"private files in the upload, refusing to run: {private}"
xlibs = os.path.expanduser("~/x11libs/lib")   # X11/GL libraries setup.sh fetches when there is no root (Fluid jobs)
out = os.path.join(root, "fluid_out"); os.makedirs(out, exist_ok=True)
netlog = os.path.join(out, "netlog.txt")   # every web request Python makes in this job (scene/gpurender/netlog); non-downloads are blocked
pre = lambda k, v: v + (":" + os.environ[k] if os.environ.get(k) else "")
env = dict(os.environ, REPO=root, BUDGET_H="8", PY=os.path.expanduser("~/bpyenv/bin/python"), NETLOG=netlog,
           LD_LIBRARY_PATH=pre("LD_LIBRARY_PATH", xlibs), PYTHONPATH=pre("PYTHONPATH", os.path.join(root, "scene/gpurender/netlog")))
def sh(cmd):
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True, env=env, cwd=root)
sh("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv; free -g; df -h .")
sh("bash scene/gpurender/setup.sh")
sh("bash scene/gpurender/run.sh preflight")
if stage == "preflight":
    for n in ("plate", "interior"):   # small PNG previews of the two test renders for the pull
        sh(f"$PY -c \"import bpy; i=bpy.data.images.load('scene/out/preflight/{n}.exr'); i.scale(1440, 932); i.file_format='PNG'; i.filepath_raw='{out}/{n}.png'; i.save()\"")
    shutil.copy("scene/out/budget.json", out)
else:
    for s in ("keys", "sprites", "movie", "verify", "all"):
        sh(f"bash scene/gpurender/run.sh {s}")
    shutil.copy(os.path.expanduser("~/study_render.tgz"), out)
sh(f"ls -lh {out}; df -h .")
sh(f"echo 'web requests by host:'; grep -o 'host=.*' {netlog} | sort | uniq -c | sort -rn")
print("fluid_job ok:", stage, flush=True)
