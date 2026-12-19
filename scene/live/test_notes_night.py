# Notes ink per light key: app (test_app.js TEST_ONLY=notesnight on the notes_night.py movie) vs the NOTE_TEXT=1 render at that key.
# Per note: ink/paper = ink mass (darkening vs the blank, inside the note) over the mean blank paper there. The app's strokes carry more ink than
# the render's at every key (suite: ink mass app/render ~1.5-1.7 at 15:00, the stroke weight, not the light), so each key is taken relative to
# the 15:00 frame: asserts (app K / app 15:00) / (render K / render 15:00) within 10 %. The absolute app/render is printed.
# usage: python3 test_notes_night.py webdir shotsdir spritedir keysdir moviedir
import sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
web, sd, d, kd, md = sys.argv[1:6]
R = json.load(open(f"{sd}/shots.json"))["shots"]; G = json.load(open(f"{d}/live_geo.json")); x0, y0, x1, y1 = json.load(open(f"{d}/notes/ref.json"))["box"]
img = lambda f: np.asarray(Image.open(f).convert("RGB"), float)
lum = lambda a: a @ [0.2126, 0.7152, 0.0722]
masks = {}
for nm, q in G["notes"]["quads"].items():
    m = Image.new("L", (x1 - x0, y1 - y0), 0); ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in q["px"][:4]], fill=1)
    masks[nm] = np.asarray(m.filter(ImageFilter.MinFilter(7))) > 0   # 3 px inside the edge
keys = sorted({s["light"] for s in R if s["kind"] == "notesnight"}); assert "15:00" in keys and len(keys) > 1, f"notesnight shots at {keys}: need 15:00 and a key"
mass = {}
for hm in keys:
    n = hm.replace(":", ""); sh = {s["name"].rsplit("_", 1)[0]: s for s in R if s.get("light") == hm}
    assert sh["notes_app"]["notesKey"].startswith(n + "|") and sh["notes_app"]["notesKey"].endswith("|0.000"), f"{hm}: app ink key {sh['notes_app']['notesKey']} is not frame {n}"
    fb = img(f"{md}/png8/frame_{n}.png")[y0:y1, x0:x1]; rr = img(f"{kd}/ref_{n}.png")
    ab, aa = img(sh["notes_blank"]["file"])[y0:y1, x0:x1], img(sh["notes_app"]["file"])[y0:y1, x0:x1]
    eb = np.abs(ab - fb).mean(); assert eb < 1.5, f"{hm}: app background vs movie frame {eb:.2f}/255 (max 1.5)"
    for nm, mk in masks.items():
        mass[hm, nm] = [(lum(b) - lum(i))[mk].clip(0).sum() / lum(b)[mk].mean() for b, i in ((fb, rr), (ab, aa))]   # render, app
bad = []
for hm in keys[1:] if keys[0] == "15:00" else [k for k in keys if k != "15:00"]:
    for nm in masks:
        (r, a), (r0, a0) = mass[hm, nm], mass["15:00", nm]; e = (a / a0) / (r / r0) - 1
        print(f"notes ink {hm} {nm}: vs 15:00 render {r / r0:.3f} app {a / a0:.3f}, app/render {e:+.1%} (absolute app/render {a / r:.2f}, at 15:00 {a0 / r0:.2f})")
        if abs(e) > 0.10: bad.append(f"{hm} {nm} {e:+.1%}")
assert not bad, f"notes ink per key, app vs render beyond 10 %: {bad}"
print("notes ink per light key ok:", " ".join(keys))
