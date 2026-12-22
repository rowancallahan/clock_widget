"""Photo / render crops of the vegetation: python veg_sbs.py <render.png> <out_dir> [tag]   (render = the photo camera, any size).
Writes <out_dir>/<crop>[_tag].jpg (photo left or top, render right or bottom, same photo pixels) and prints region means against the photo."""
import os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "ref", "Park_Lake_5145.jpg")
# name: (box in photo px, scale, side by side?)
CROPS = {"tree": ((0, 0, 600, 530), 1.3, True), "twigs": ((270, 30, 590, 330), 2.4, True), "treetop": ((0, 0, 260, 330), 2.4, True),
         "reeds": ((90, 395, 1090, 520), 1.4, False), "reeds_mid": ((640, 390, 960, 510), 2.4, True), "willow_left": ((40, 250, 230, 500), 2.6, True),
         "willow_centre": ((480, 340, 670, 480), 3.0, True), "willow_right": ((880, 100, 1280, 500), 1.9, True), "lawn": ((0, 470, 1280, 853), 1.0, False),
         "lawn_near": ((500, 680, 1000, 853), 1.8, False)}
REG = {"reeds_L": (215, 432, 500, 500), "reeds_R": (650, 420, 890, 485), "lawn_near": (520, 690, 1280, 853), "lawn_mid": (0, 626, 1280, 652), "lawn_dapple": (120, 520, 1280, 610),
       "willow_L": (75, 300, 195, 440), "willow_C": (525, 365, 625, 450), "willow_R": (1090, 200, 1280, 450)}


def one(n, crop, out, tag=""):
    """Side-by-side of the photo box CROPS[n] and an image that holds just that box."""
    os.makedirs(out, exist_ok=True); box, s, horiz = CROPS[n]; size = (int((box[2] - box[0]) * s), int((box[3] - box[1]) * s))
    a, b = Image.open(REF).convert("RGB").crop(box).resize(size, Image.LANCZOS), crop.convert("RGB").resize(size, Image.LANCZOS)
    im = Image.new("RGB", (2 * a.width + 6, a.height) if horiz else (a.width, 2 * a.height + 6), (255, 255, 255))
    im.paste(a, (0, 0)); im.paste(b, (a.width + 6, 0) if horiz else (0, a.height + 6))
    im.save(os.path.join(out, n + (f"_{tag}" if tag else "") + ".jpg"), quality=82)


def main(png, out, tag=""):
    ref = Image.open(REF).convert("RGB"); ren = Image.open(png).convert("RGB").resize(ref.size, Image.LANCZOS)
    for n, (box, _, _) in CROPS.items():
        one(n, ren.crop(box), out, tag)
    A, B = (np.asarray(im, float) for im in (ref, ren))
    for n, (x0, y0, x1, y1) in REG.items():
        p, q = A[y0:y1, x0:x1].reshape(-1, 3), B[y0:y1, x0:x1].reshape(-1, 3)
        print(f"{n:12s} photo {p.mean(0).round().astype(int)} std {p.mean(1).std():.0f}   render {q.mean(0).round().astype(int)} std {q.mean(1).std():.0f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
