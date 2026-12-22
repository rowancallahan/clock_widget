"""Small hand-off sheets from finished preview runs: python sheets.py PHOTO_TAG JULY_TAG [TAG_WITH_THE_OLD_SUN] -> handoff/build/*.jpg."""
import os, sys
from PIL import Image, ImageDraw
H = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(H, "out", "build"); O = os.path.join(H, "handoff", "build"); os.makedirs(O, exist_ok=True)
eye = lambda t: Image.open(os.path.join(B, t + "_eye_srgb_8.png")).convert("RGB").resize((1280, 853), Image.LANCZOS); photo = Image.open(os.path.join(H, "ref", "Park_Lake_5145.jpg")).convert("RGB")


def sheet(name, ims, cols, w):
    ims = [(t, im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)) for t, im in ims]; h = max(im.height for _, im in ims); rows = -(-len(ims) // cols)
    s = Image.new("RGB", (cols * (w + 6) - 6, rows * (h + 22)), (18, 18, 18)); d = ImageDraw.Draw(s)
    for i, (t, im) in enumerate(ims):
        x, y = i % cols * (w + 6), i // cols * (h + 22); d.text((x + 4, y + 5), t, fill=(230, 230, 230)); s.paste(im, (x, y + 22))
    s.save(os.path.join(O, name + ".jpg"), quality=88); print(name, s.size)


p, j = sys.argv[1:3]; R = eye(p + "_photo"); sheet("photo_side", [("photo", photo), ("render, photo season", R)], 2, 960)
crop = lambda im, b: im.crop(b)
for n, b in (("lake", (200, 340, 1040, 430)), ("cabin_shadow", (0, 600, 640, 853)), ("cliffs", (180, 190, 1040, 400))):
    sheet("crop_" + n, [("photo", crop(photo, b)), ("render", crop(R, b))], 1, 1200)
sheet("orbit", [(n, Image.open(os.path.join(B, p + "_photo_orbit", n + ".png")).convert("RGB")) for n in ("side40", "cabin", "reverse", "site", "above150")], 2, 480)
sheet("july", [(t, eye(k)) for t, k in (("19 July 10:10", j + "_july"), ("13:00", j + "_1300_july"), ("20:15", j + "_2015_july"), ("21:15", j + "_2115_july"))], 2, 800)
sheet("details", [(n + ": photo | render, 256 spp (plants slightly newer than 9703c90)", Image.open(os.path.join(B, f"det_{n}.png")).convert("RGB")) for n in ("lawn", "reeds", "mesa", "bark", "willow")], 1, 1446)   # from: details.py PHOTO_TAG det 256
if len(sys.argv) > 3:
    b = (300, 190, 1000, 400); sheet("sun_check", [("photo", crop(photo, b)), ("render, old sun 118 / 40.8", crop(eye(sys.argv[3] + "_photo"), b)), ("render, sun 97.8 / 26.1 (camera.json now)", crop(R, b))], 1, 1000)
