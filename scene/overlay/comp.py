# 2D live overlay demo: to-do text warped onto notes, event arcs on the clock dial.
# usage: python3 comp.py render.png geo.json out.png
import json, sys, math
from PIL import Image, ImageDraw, ImageFont
src, geo, out = sys.argv[1:4]
G = json.load(open(geo)); im = Image.open(src).convert("RGB"); W, H = im.size
assert (W, H) == (G["W"], G["H"]), (W, H)
TODO = {"Note_0": "call\nvet", "Note_2": "pay\nrent", "Note_5": "book\ntrain", "Note_10": "gym\n6pm"}
font = ImageFont.truetype(__import__("os").path.join(__import__("os").path.dirname(__file__), "Caveat.ttf"), 150)
def coeffs(dst, S):   # perspective: output quad -> source square SxS
    import numpy as np
    src = [(0, S), (S, S), (S, 0), (0, 0)]   # note verts: (-,-),(+,-),(+,+),(-,+) in x,z -> bottom-left first
    A, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]; b += [u, v]
    return list(np.linalg.solve(np.array(A, float), np.array(b, float)))
S = 400
for name, txt in TODO.items():
    q = G["notes"][name]
    tile = Image.new("L", (S, S), 0); d = ImageDraw.Draw(tile)
    d.multiline_text((S / 2, S / 2), txt, font=font, fill=255, anchor="mm", align="center", spacing=-10)
    ink = tile.transform((W, H), Image.PERSPECTIVE, coeffs(q, S), Image.BICUBIC)
    # ink colour = dark blue scaled by the note's local light (sampled from the render at the note centre)
    cx = sum(p[0] for p in q) / 4; cy = sum(p[1] for p in q) / 4
    lum = sum(im.getpixel((int(cx), int(cy)))) / 3 / 255
    col = tuple(int(c * (0.4 + 0.6 * lum)) for c in (25, 35, 90))
    im.paste(Image.new("RGB", (W, H), col), (0, 0), ink.point(lambda v: int(v * 0.9)))
# events as coloured arcs on the dial ring (12-hour positions)
EV = [(9.0, 10.0, (200, 60, 50)), (13.5, 14.0, (40, 120, 200)), (16.0, 17.5, (60, 150, 70))]
ring = G["dial"]["0.13"]   # 121 points, every 3 degrees from 12 o'clock clockwise
d = ImageDraw.Draw(im, "RGBA")
for h0, h1, c in EV:
    i0, i1 = round((h0 % 12) * 30 / 3), round((h1 % 12) * 30 / 3)
    pts = [tuple(ring[i % 120]) for i in range(i0, i1 + 1)]
    d.line(pts, fill=c + (210,), width=5, joint="curve")
im.save(out)
