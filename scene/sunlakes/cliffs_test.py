"""Cliffs-only renders from the photo camera under the scene's real sky, eye post and sun, next to the same crop of the photo.

    python cliffs_test.py TAG [band] [left] [mesa] [far] [close] [orbit] [--w 2880] [--spp 48] [--season photo] [--sun 98,26] [--haze 1]
Photo shots render a border of the full photo frame at --w px wide. The frame outside the border is filled with the linearised photo,
so the eye post adapts as it does in the full scene. Out: out/cliffs/TAG_<shot>.png (render) and TAG_<shot>_side.png (photo above, render below).
Prints the SPEC region colours, hf and std of L*, and the skyline difference against the DEM ray-cast."""
import argparse, math, os, sys, time
import numpy as np
from PIL import Image
import build as B, compare, cliffs as C      # sunlakes/build.py: run from this directory
import bpy
from gpurender import splitlib
import eyepost, sky_tod

OUT = C.OUT
SHOTS = {"band": (190, 190, 1060, 400), "left": (200, 200, 560, 400), "mesa": (460, 250, 900, 400), "far": (840, 300, 1060, 400)}


def scene(season, lod=512, sun=None, haze=1.0, **kw):
    """sun=(az, el) and haze (airlight factor) override sky_tod for tests only."""
    if sun: sky_tod.photo_sun = lambda *a: sun
    sky_tod.AIRLIGHT_K *= haze
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = bpy.context.scene
    c, cam, _ = B.camera(S); rect = B.cliff_rect(cam)
    _, zf = B.terrain(S, cam, lod, rect, False)
    b0 = C.build; C.build = lambda *a, **k: b0(*a, **k, **kw); B.cliffs(S, season, zf, rect, 5.0); C.build = b0
    lk = B.lake(S, False); B.water(S, lk, season)
    B.sky(S, None if season == "photo" else 19 * 60, season)
    S.render.engine = "CYCLES"; S.cycles.device = "CPU"; S.cycles.use_denoising = True; S.cycles.max_bounces = 4
    S.cycles.dicing_rate = 1.0; S.cycles.offscreen_dicing_scale = 16.0
    S.render.image_settings.file_format = "OPEN_EXR"; S.render.image_settings.color_depth = "32"
    return S, c


def render(S, name):
    S.render.filepath = os.path.join(OUT, name + ".exr"); t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"rendered {name} {time.time() - t:.0f}s"); B.mem(name)
    return splitlib.read_exr(S.render.filepath)[..., :3] * 2.0 ** S.view_settings.exposure


def photo_shot(S, tag, name, w, spp):
    x0, y0, x1, y1 = SHOTS[name]; k = w / 1280; W, H = w, round(853 * k)
    r = S.render; r.resolution_x, r.resolution_y, S.cycles.samples = W, H, spp
    r.use_border = r.use_crop_to_border = True
    r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = x0 / 1280, x1 / 1280, 1 - y1 / 853, 1 - y0 / 853
    a = render(S, f"{tag}_{name}")
    P = Image.open(C.REF).convert("RGB").resize((W, H), Image.LANCZOS)
    F = eyepost.srgb_to_lin(np.asarray(P, np.float32) / 255).astype(np.float32)
    i0, j0 = round(y0 * k), round(x0 * k); F[i0:i0 + a.shape[0], j0:j0 + a.shape[1]] = a
    f = os.path.join(OUT, f"{tag}_{name}")
    eyepost.write(eyepost.eye(F, S["sl_sun_el"]), f + "_p3.png", f + "_full.png"); os.remove(f + "_p3.png")
    R = Image.open(f + "_full.png").convert("RGB"); box = (j0, i0, j0 + a.shape[1], i0 + a.shape[0])
    side(P.crop(box), R.crop(box), f + "_side.png"); R.crop(box).save(f + ".png")
    stats(R, (x0, y0, x1, y1))


def side(p, r, path):
    m = Image.new("RGB", (p.width, p.height * 2 + 6), "white"); m.paste(p, (0, 0)); m.paste(r, (0, p.height + 6)); m.save(path)


def stats(R, box):
    from scipy.ndimage import gaussian_filter
    M = compare.measure
    R = np.asarray(R.resize((1280, 853), Image.LANCZOS), float); P = np.asarray(Image.open(C.REF).convert("RGB"), float)
    lr, lp = M.lab(R), M.lab(P); hr, hp = [l[..., 0] - gaussian_filter(l[..., 0], 2) for l in (lr, lp)]
    for k in [k for k in M.REGIONS if k.startswith(("cliffL_", "mesa_", "far_"))]:
        m = M.mask(M.REGIONS[k]); y, x = np.nonzero(m)
        if x.min() < box[0] or x.max() > box[2] or y.min() < box[1] or y.max() > box[3]: continue
        rgb = lambda a: "%3.0f,%3.0f,%3.0f" % tuple(a[m].mean(0))
        print(f"{k:20s} render {rgb(R)}  photo {rgb(P)}  L* {lr[m][:, 0].mean():5.1f}/{lp[m][:, 0].mean():5.1f}  b* {lr[m][:, 2].mean():5.1f}/{lp[m][:, 2].mean():5.1f}"
              f"  hf {hr[m].std():4.1f}/{hp[m].std():4.1f}  std {lr[m][:, 0].std():4.1f}/{lp[m][:, 0].std():4.1f}")
    if box[0] <= 200 and box[2] >= 1040:
        g, gp = compare.geometry(R), compare.geometry(P)
        print("skyline A1 rms/max %.2f/%.0f (photo's own %.2f)  A2 %s" % (g["A1_skyline_rms"], g["A1_skyline_max"], gp["A1_skyline_rms"], g["A2_y300_640_900"]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("tag"); ap.add_argument("shots", nargs="+"); ap.add_argument("--w", type=int, default=2880)
    ap.add_argument("--spp", type=int, default=48); ap.add_argument("--season", default="photo")
    ap.add_argument("--sun", type=lambda t: tuple(map(float, t.split(",")))); ap.add_argument("--haze", type=float, default=1.0); a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    S, c = scene(a.season, sun=a.sun, haze=a.haze)
    for s in a.shots:
        photo_shot(S, a.tag, s, a.w, a.spp)
