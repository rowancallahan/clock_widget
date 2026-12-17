"""Render the lens options sheet: build once (draft), then re-pose the saved blend per preset and render at 1440 px.
usage: LAYOUT=headon2 python lens_options.py [samples=24] [preset ...]   -> out/lens_<preset>.png and previews/lens_options.png"""
import os, sys, subprocess
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import camera_fx as C   # no bpy scene needed for the preset table
if __name__ == "__main__":
    spp = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    names = sys.argv[2:] or list(C.PRESETS)     # presets to (re)render; the sheet always shows all of them
    assert os.environ.get("LAYOUT") == "headon2"
    blend = os.path.join(HERE, "out", "base.blend")
    assert os.path.exists(blend), "run: LAYOUT=headon2 python build.py --quality draft --out out/base.png first"
    for n in names:
        out = os.path.join(HERE, "out", f"lens_{n}.png")
        subprocess.run([sys.executable, os.path.join(HERE, "lens_render_one.py"), blend, out, str(spp), "1440", n], check=True)
    names = list(C.PRESETS)
    ims = [Image.open(os.path.join(HERE, "out", f"lens_{n}.png")).convert("RGB") for n in names]
    w, h = ims[0].size; tw, th = w // 2, h // 2
    sheet = Image.new("RGB", (tw * 2, th * ((len(ims) + 1) // 2)), "black")
    for i, (n, im) in enumerate(zip(names, ims)):
        t = im.resize((tw, th), Image.LANCZOS); d = ImageDraw.Draw(t)
        p = C.PRESETS[n]; d.rectangle((0, 0, 330, 22), fill=(0, 0, 0))
        d.text((6, 5), f"{n}: {p['hfov']:.0f} deg ({18 / np.tan(np.radians(p['hfov'] / 2)):.0f} mm) cam x {p['x']:.2f} z {p['z']:.2f} f/{p['fstop']}", fill="white")
        sheet.paste(t, ((i % 2) * tw, (i // 2) * th))
    sheet.save(os.path.join(HERE, "previews", "lens_options.png"))
