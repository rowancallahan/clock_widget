"""Close-ups at final quality: small windows of the photo camera's view, rendered at their own resolution (not upscaled), through the eye post, beside the same window of the photo.

    python details.py BLEND_TAG OUT_TAG SPP [name ...] [--raw]     -> out/build/<OUT_TAG>_<name>.png   (--raw: no denoising)
"""
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE]; sys.path.append(os.path.dirname(HERE))
WIN = {"lawn": (620, 769, 250), "reeds": (330, 440, 200), "mesa": (740, 295, 190), "bark": (75, 300, 130), "willow": (1120, 260, 180)}   # centre x, y and width in photo px
RES = (720, 480)

if __name__ == "__main__":
    import bpy, eyepost as E
    from PIL import Image
    from gpurender import splitlib
    a = [v for v in sys.argv[1:] if v != "--raw"]; tag, out, spp = a[0], a[1], int(a[2]); B = os.path.join(HERE, "out", "build")
    bpy.ops.wm.open_mainfile(filepath=os.path.join(B, tag + "_photo.blend")); S = bpy.context.scene; c = S.camera.data; lens, sx, sy = c.lens, c.shift_x, c.shift_y
    S.render.resolution_x, S.render.resolution_y = RES; S.cycles.samples = spp; S.cycles.use_denoising = "--raw" not in sys.argv; S.cycles.adaptive_threshold = 0.01
    S.render.image_settings.file_format = "OPEN_EXR"; S.render.image_settings.color_depth = "32"; photo = Image.open(os.path.join(HERE, "ref", "Park_Lake_5145.jpg")).convert("RGB")
    for n in a[3:] or WIN:
        x, y, w = WIN[n]; h = w * RES[1] / RES[0]; k = 1280 / w; assert w / 2 <= x <= 1280 - w / 2 and h / 2 <= y <= 853 - h / 2, n; t = time.time()
        c.lens, c.shift_x, c.shift_y = lens * k, sx * k + (x / 1280 - 0.5) * k, sy * k + (0.5 - y / 853) * (853 / 1280) * k
        f = os.path.join(B, f"{out}_{n}"); S.render.filepath = f + ".exr"; bpy.ops.render.render(write_still=True)
        E.write(E.eye(splitlib.read_exr(f + ".exr")[..., :3] * 2.0 ** S.view_settings.exposure, float(S["sl_sun_el"])), None, f + "_r.png")
        s = Image.new("RGB", (2 * RES[0] + 6, RES[1])); s.paste(photo.crop((round(x - w / 2), round(y - h / 2), round(x + w / 2), round(y + h / 2))).resize(RES, Image.LANCZOS), (0, 0)); s.paste(Image.open(f + "_r.png").convert("RGB"), (RES[0] + 6, 0)); s.save(f + ".png")
        print(f"DETAIL {n}: {spp} spp, {time.time() - t:.0f} s", flush=True)
