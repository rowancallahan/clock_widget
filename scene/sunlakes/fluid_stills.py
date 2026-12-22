"""Fluid job: the Sun Lakes stills (gpu_stills.py) on one GPU. Launch only after the user's yes. Run from the upload folder (repo layout, only the files of `gpu_stills.py --files` + UPLOAD_EXTRA):
    fluid run scene/sunlakes/fluid_stills.py --chip L40S --mem 48 ... -- [gpu_stills.py arguments]
Results: fluid_out/stills/*.exr, *.png and netlog.txt (every web request made)."""
import os, subprocess, sys
UPLOAD_EXTRA = ("scene/sunlakes/fluid_stills.py", "scene/gpurender/setup.sh", "scene/gpurender/netlog/sitecustomize.py", "requirements.txt")   # requirements.txt: only "requests==2.34.2", else Fluid guesses bpy and cannot install it
root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")); os.chdir(root); home = os.path.expanduser("~")
assert all(os.path.isfile(f) for f in UPLOAD_EXTRA), "upload incomplete"
bad = [f for _, _, fs in os.walk("scene") for f in fs if f == "ical.txt" or f == "replies.json" or f.endswith(".ics")]; assert not bad, f"private files in the upload: {bad}"
os.makedirs("fluid_out", exist_ok=True); PY = home + "/bpyenv/bin/python"; pre = lambda k, v: v + (":" + os.environ[k] if os.environ.get(k) else "")
env = dict(os.environ, REPO=root, MIN_FREE_GB="20", NETLOG=root + "/fluid_out/netlog.txt", PATH=f"{home}/ffenv/bin:{home}/.local/bin:" + os.environ["PATH"],
           LD_LIBRARY_PATH=pre("LD_LIBRARY_PATH", home + "/x11libs/lib"), PYTHONPATH=pre("PYTHONPATH", root + "/scene/gpurender/netlog"))
def sh(*cmd): print("+", *cmd, flush=True); subprocess.run(cmd, check=True, env=env)
sh("bash", "scene/gpurender/setup.sh")
sh("uv", "pip", "install", "-q", "-p", PY, "tifffile==2026.12.12", "imagecodecs==2026.11.11")
sh(PY, "-u", "scene/sunlakes/gpu_stills.py", *sys.argv[1:])
sh("mkdir", "-p", "fluid_out/stills"); sh("bash", "-c", "cp scene/sunlakes/out/stills/*.png scene/sunlakes/out/stills/*.exr fluid_out/stills/")
print("fluid_stills ok", flush=True)
