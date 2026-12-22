"""Four full-size Sun Lakes stills on one OptiX GPU. NOT APPROVED TO RUN ON A GPU until the user says yes; it launches and uploads nothing itself.

    python gpu_stills.py                                              2880x1864, 256 spp -> out/stills/<name>.exr, <name>_eye_srgb_8.png, <name>_eye_p3_16.png
    python gpu_stills.py --res 288x186 --spp 2 --cpu-rehearsal        the same path on the CPU (the only way to run without a GPU)
    python gpu_stills.py --files                                      print the input files and their size, and stop
Order: check inputs -> build both seasons -> first still at 1 spp (thrown away) -> the four stills, each in a fresh process, saved as soon as it is done.
The horizontal field of view is the photo camera's; 2880x1864 is wider than the photo's 3:2, so the photo's top and bottom are cropped, nothing is gained.
The look is pinned: LOOK holds the git hashes of the approved plant files (lawn as in 9703c90, newer tree and willow, no stub). Any other version stops the job.
"""
import argparse, hashlib, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); SCENE = os.path.dirname(HERE); OUT = os.path.join(HERE, "out", "stills")
STILLS = {"photo": ("photo", -1), "july_1010": ("july", 610), "july_1300": ("july", 780), "july_2015": ("july", 1215)}   # season, minute (-1: the photo's sun)
LOOK = {"veg.py": "dc828b8d90af838bd493e1dc0b13cdb149c46db7", "veg_common.py": "b950244e80c70c7477c3f82baa6460a27611b636", "veg_lawn.py": "e92dc7be619ed4a1ec4b355ccf36c06593867e4b",
        "veg_tree.py": "afd6a10aee278043e85f647557c95416388af08e", "veg_reeds.py": "1e074e31c728e3d443004b567ed55dfc84a1fcd3", "veg_trace.py": "b840870a531a5b0ee6b3f96c81406657acd85f5c",
        "data/tree_trace.json": "56fc46b53ecd9fb7354530080a5abcf658d6d789"}
PH = {"aerial_grass_rock": ("Diffuse", "nor_gl"), "dark_rock_02": ("Diffuse", "Displacement", "Rough", "nor_gl"), "lichen_rock": ("Diffuse", "Rough", "nor_gl"), "rocks_ground_02": ("Diffuse", "Rough", "nor_gl")}
FILES = ([f"sunlakes/{f}" for f in LOOK] + [f"sunlakes/{m}.py" for m in ("gpu_stills", "build", "camera", "terrain", "cliffs", "water", "ground", "cabin", "resort", "sky_tod", "eyepost")]
         + [f"sunlakes/data/{f}" for f in ("camera.json", "dem.npz", "cliffs_1m.npz", "cliffs_far_3m.npz", "sky_tod_cal.json", "skyline_ref.json", "cache/stars/bsc5.json")]
         + [f"sunlakes/data/cache/veg/bark_brown_02_{m}.jpg" for m in ("Diffuse_2k", "Rough_2k", "nor_gl_2k", "Displacement_1k")]
         + [f"sunlakes/data/cache/ph/{a}.json" for a in PH] + [f"sunlakes/data/cache/ph/{a}_{m}_2k.jpg" for a, ms in PH.items() for m in ms]
         + ["gpurender/" + f for f in ("__init__.py", "gpu.py", "viewpost.py", "timeofday.py", "splitlib.py", "sun.py", "schedule.py", "budget.py")] + ["exterior/nightsky.py", "exterior/stars.py", "exterior/sky.py", "exterior/treegen.py", "terrain/dem.py", "sunlakes/cliffs_lidar.py"])


def check_inputs():
    size = [os.path.getsize(os.path.join(SCENE, f)) for f in FILES]; assert all(s > 0 or f.endswith("__init__.py") for f, s in zip(FILES, size)), "empty input file"   # a missing file raises here, before anything slow, and nothing is downloaded later
    return size


def check_look():
    for f, h in LOOK.items():
        b = open(os.path.join(HERE, f), "rb").read(); got = hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
        assert got == h, f"{f} is not the approved version (branch sunlakes-mix)"


def build_season(season, res, spp):
    import bpy, build
    S = build.build(season, 610 if season == "july" else None, res, spp, 512, 5.0)   # lod and cliff grid as in preview.py
    assert set(build.status.values()) == {"REAL"}, build.status
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, season + ".blend"), compress=False); build.mem("build " + season)


def log_preview(out, png, w=1200):
    """A small JPEG as base64 lines in the log: the only way to see a picture before the job ends (log_pics.py takes them out again)."""
    import base64, io, textwrap
    from PIL import Image
    im = Image.open(png).convert("RGB"); im.thumbnail((w, w)); b = io.BytesIO(); im.save(b, "JPEG", quality=85)
    print(f"PIC {out} BEGIN", *textwrap.wrap(base64.b64encode(b.getvalue()).decode(), 1000), f"PIC {out} END", sep="\n", flush=True)


def still(name, res, spp, cpu, out):
    """Fresh process: load the season's scene, set the time, render, save EXR and eye post."""
    import bpy, build, sky_tod, eyepost as E   # build first: gpurender.timeofday would otherwise import scene/build.py
    from gpurender import gpu, splitlib
    season, minute = STILLS[name]; bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, season + ".blend")); S = bpy.context.scene; assert S["season"] == season
    if minute >= 0: sky_tod.apply(S, minute, season)
    S.render.resolution_x, S.render.resolution_y = res; S.render.resolution_percentage = 100; assert S.camera.data.sensor_fit == "HORIZONTAL"
    S.cycles.samples = spp; S.cycles.use_denoising = True; S.cycles.denoiser = "OPENIMAGEDENOISE"; S.cycles.denoising_use_gpu = False   # the same denoiser as the previews
    if cpu: print("CPU REHEARSAL: no GPU is used", flush=True)
    else: assert gpu.enable(S) == "OPTIX" and S.cycles.device == "GPU"; idle = gpu.vram()[0]
    S.render.image_settings.file_format = "OPEN_EXR"; S.render.image_settings.color_depth = "32"; f = os.path.join(OUT, out); S.render.filepath = f + ".exr"
    t = time.time(); bpy.ops.render.render(write_still=True); t = time.time() - t
    if not cpu: assert gpu.PEAK[0] - idle > 0.5, f"GPU memory rose only {gpu.PEAK[0] - idle:.2f} GB: the GPU did not render this"; print(f"VRAM peak {gpu.PEAK[0]:.1f} GB", flush=True)
    a = splitlib.read_exr(f + ".exr")[..., :3]; assert a.shape == (res[1], res[0], 3) and abs(a).max() < 1e9 and a.std() > 1e-3, (a.shape, a.std())   # NaN fails too
    E.write(E.eye(a * 2.0 ** S.view_settings.exposure, float(S["sl_sun_el"])), f + "_eye_p3_16.png", f + "_eye_srgb_8.png")
    log_preview(out, f + "_eye_srgb_8.png")
    build.mem(out); print(f"STILL {out}: {res[0]}x{res[1]}, {spp} spp, {t:.0f} s render, sun el {S['sl_sun_el']:.1f}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--res", default="2880x1864"); ap.add_argument("--spp", type=int, default=256); ap.add_argument("--cpu-rehearsal", action="store_true")
    ap.add_argument("--only", default=",".join(STILLS)); ap.add_argument("--files", action="store_true"); ap.add_argument("--stage", default="")   # --stage is internal: build:SEASON or still:NAME:SPP:OUT
    a = ap.parse_args(); res = tuple(int(v) for v in a.res.split("x")); size = check_inputs(); sys.path[:0] = [HERE]; sys.path.append(SCENE); os.makedirs(OUT, exist_ok=True)
    if a.files:
        print("\n".join(f"{s:>10} scene/{f}" for f, s in zip(FILES, size)) + f"\n{len(size)} files, {sum(size) / 1e6:.1f} MB"); sys.exit()
    check_look(); st = a.stage.split(":")
    if st[0] == "build": build_season(st[1], res, a.spp); sys.exit()
    if st[0] == "still": still(st[1], res, int(st[2]), a.cpu_rehearsal, st[3]); sys.exit()
    names = a.only.split(","); assert set(names) <= set(STILLS), names; t0 = time.time()
    run = lambda stage: subprocess.run([sys.executable, os.path.abspath(__file__), "--res", a.res, "--spp", str(a.spp), "--stage", stage] + ["--cpu-rehearsal"] * a.cpu_rehearsal, check=True)
    if not a.cpu_rehearsal:   # fail before the builds, not after
        import bpy; from gpurender import gpu; assert gpu.enable() == "OPTIX"
    for s in sorted({STILLS[n][0] for n in names}, reverse=True): run("build:" + s)
    run(f"still:{names[0]}:1:test_1spp")
    for n in names: run(f"still:{n}:{a.spp}:{n}")
    print(f"ALL DONE: {len(names)} stills in {time.time() - t0:.0f} s, in {OUT}", flush=True)
