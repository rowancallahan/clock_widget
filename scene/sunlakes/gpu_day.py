"""One July day from the photo camera as stills, dense at both ends of the day, for a crossfaded day video (day_video.py). One process keeps the scene
loaded (persistent data): between two times only the sun, sky, stars, exposure and the water's phase change. Launch on a GPU only after the user's yes.
    python gpu_day.py [--res 2880x1864] [--spp 256] [--only 300,610] [--cpu-rehearsal]      -> out/day/HHMM.png (P3, 16 bit)
    python gpu_day.py --list                                                                print the times and stop"""
import argparse, os, sys, time
import gpu_stills as G
OUT = os.path.join(G.HERE, "out", "day")
BANDS = ((180, 250, 10), (250, 390, 3), (390, 480, 5), (480, 1110, 10), (1110, 1170, 5), (1170, 1330, 3), (1330, 1420, 10))   # minutes of the day: from, to, step


def minutes():
    m = sorted({t for a, b, s in BANDS for t in range(a, b, s)} | {BANDS[-1][1]}); assert all(b - a <= 10 for a, b in zip(m, m[1:])); return m


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--res", default="2880x1864"); ap.add_argument("--spp", type=int, default=256); ap.add_argument("--only", default=""); ap.add_argument("--list", action="store_true")
    ap.add_argument("--cpu-rehearsal", action="store_true"); ap.add_argument("--no-persist", action="store_true"); ap.add_argument("--out", default=OUT); a = ap.parse_args()
    M = minutes(); T = [int(v) for v in a.only.split(",")] if a.only else M; assert set(T) <= set(M), T
    if a.list: print(len(M), " ".join(f"{t // 60:02d}{t % 60:02d}" for t in M)); sys.exit()
    G.check_inputs(); sys.path[:0] = [G.HERE]; sys.path.append(G.SCENE); G.check_look(); os.makedirs(a.out, exist_ok=True); os.makedirs(G.OUT, exist_ok=True); res = tuple(int(v) for v in a.res.split("x"))
    import bpy, build, sky_tod, water, eyepost as E
    from gpurender import gpu, splitlib
    if not a.cpu_rehearsal: assert gpu.enable() == "OPTIX"
    G.build_season("july", res, a.spp); S = bpy.context.scene
    if not a.cpu_rehearsal: assert gpu.enable(S) == "OPTIX" and S.cycles.device == "GPU"; idle = gpu.vram()[0]
    r = S.render; r.resolution_x, r.resolution_y = res; r.resolution_percentage = 100; r.use_persistent_data = not a.no_persist; r.image_settings.file_format = "OPEN_EXR"; r.image_settings.color_depth = "32"
    S.cycles.samples = a.spp; S.cycles.use_denoising = True; S.cycles.denoiser = "OPENIMAGEDENOISE"; S.cycles.denoising_use_gpu = not a.cpu_rehearsal; r.filepath = f = os.path.join(a.out, "scratch.exr")
    for i, t in enumerate(T):
        t0 = time.time(); q = sky_tod.apply(S, t, "july"); water.set_phase(M.index(t) * 0.13 % 1.0); n = f"{t // 60:02d}{t % 60:02d}"; bpy.ops.render.render(write_still=True); t1 = time.time()
        x = splitlib.read_exr(f)[..., :3]; assert x.shape == (res[1], res[0], 3) and abs(x).max() < 1e9 and x.std() > 0, (n, x.shape, x.std())
        png = os.path.join(a.out, n); E.write(E.eye(x * 2.0 ** S.view_settings.exposure, float(S["sl_sun_el"])), png + ".png", png + "_s.png")
        if not a.cpu_rehearsal: assert gpu.PEAK[0] - idle > 0.5, gpu.PEAK
        if i % 8 == 0 or len(T) < 9: G.log_preview("d" + n, png + "_s.png", 900)
        os.remove(png + "_s.png"); print(f"DAY {n} {i + 1}/{len(T)}: render {t1 - t0:.1f} s, post {time.time() - t1:.1f} s, sun el {q['sun_el']:.1f}, ev {q['exposure']:.2f}", flush=True)
    os.remove(f); print(f"ALL DONE: {len(T)} times", flush=True)
