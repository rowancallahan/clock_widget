"""Before/after grid from props_crops.py output. usage: python props_compare.py out_dir out.png  (rows: desk/shelf x 15:00/20:30; cols: before | after)"""
import sys
from PIL import Image, ImageDraw
d, out = sys.argv[1], sys.argv[2]
W, H = 640, 400
rows = [(t, k) for t in ("1500", "2030") for k in ("desk", "shelf")]
img = Image.new("RGB", (2 * W, len(rows) * H), "black")
for r, (t, k) in enumerate(rows):
    for c, v in enumerate(("before", "after")):
        im = Image.open(f"{d}/{v}_{t}_{k}.png").convert("RGB").resize((W, H), Image.LANCZOS)
        ImageDraw.Draw(im).text((8, 6), f"{v}  {t[:2]}:{t[2:]}  {k}", fill="white")
        img.paste(im, (c * W, r * H))
img.save(out)
