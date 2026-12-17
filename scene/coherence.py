"""Coherence pass: setting = better-off Langhe villa/cascina, 15 July 1974 (a Monday), retired owner who reads and writes letters.
Small runtime fixes only (text, colours, hiding obviously anachronistic bits); bigger fixes are handed off in docs/coherence.md.

Hook: `--int furniture,...,coherence` (last) and/or `--ext ...,coherence` (last). apply() is idempotent and only touches what
exists, so it accepts both hook signatures: apply(B, room) and apply(B, room, el, az). Asserts only, no try/except."""
import calendar as _cal
import datetime
import math
import os

import bpy

YEAR, MONTH, DAY = 1974, 7, 15
assert datetime.date(YEAR, MONTH, DAY).weekday() == 0, "15 July 1974 must be a Monday (lunedi)"
MESI = ["GENNAIO", "FEBBRAIO", "MARZO", "APRILE", "MAGGIO", "GIUGNO", "LUGLIO", "AGOSTO", "SETTEMBRE", "OTTOBRE", "NOVEMBRE", "DICEMBRE"]
GIORNI = "LMMGVSD"   # lunedi .. domenica, Italian calendars start on Monday
# Post-1969 Roman calendar as printed on Italian popular calendars of the 1970s (1 July kept as the popular "Ss. Sangue").
SANTI = ["Ss. Sangue", "Ottone", "Tommaso", "Elisabetta", "Antonio M.", "Maria G.", "Claudio", "Elisabetta", "Veronica", "Felicita",
         "Benedetto", "Fortunato", "Enrico", "Camillo", "Bonaventura", "B.V. Carmelo", "Alessio", "Federico", "Vincenzo", "Elia",
         "Lorenzo", "M. Maddalena", "Brigida", "Cristina", "Giacomo", "Anna", "Pantaleone", "Nazario", "Marta", "Pietro C.", "Ignazio"]
assert len(SANTI) == _cal.monthrange(YEAR, MONTH)[1]
# Pinned notes: a letter-writer's reminders, Italian, short enough to fit the sheet (asserted when drawn).
NOTES = ["notaio\nore 11", "lettera\na Pina"]
NOTE_PAPER = [(0.80, 0.77, 0.66), (0.78, 0.76, 0.69)]   # carta da lettere, no US legal yellow
PIN_COLS = {"PinHead5": (0.70, 0.08, 0.06), "PinHead6": (0.92, 0.92, 0.88)}   # 1990s pink/orange -> red/white
PENCIL_COLS = {"PencilYellow": (0.05, 0.03, 0.02)}   # Italian school pencil: dark varnish, no ferrule/eraser
FONT_DIR = "/usr/share/fonts/truetype/liberation"


def _out(name):
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache", "coherence"); os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def _hide(o):
    o.hide_render = True; o.hide_viewport = True


def calendar_png(src_w=1200, src_h=1840):
    """July 1974 shop calendar from a stationer/bookshop in Alba (no farm-supply header, no spraying note).
    Same layout and pixel size as scene-details' calendar.png so its UVs still fit."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    f = lambda n, s: ImageFont.truetype(os.path.join(FONT_DIR, n), s)
    W, H = src_w, src_h; rng = np.random.default_rng(74)
    paper = np.ones((H, W, 3)) * np.array([236, 226, 200]) * (0.94 + 0.06 * rng.random((H // 40 + 1, W // 40 + 1)).repeat(40, 0).repeat(40, 1)[:H, :W])[..., None]
    im = Image.fromarray(paper.astype(np.uint8)).filter(ImageFilter.GaussianBlur(12)).convert("RGBA"); d = ImageDraw.Draw(im)
    ix0, iy0, ix1, iy1 = 70, 140, W - 70, 860   # litho print: hills, a hilltop village with a brick campanile
    ill = Image.new("RGB", (ix1 - ix0, iy1 - iy0)); di = ImageDraw.Draw(ill); iw, ih = ill.size
    for y in range(ih):
        t = y / ih; di.line((0, y, iw, y), fill=(int(150 + 90 * t), int(175 + 50 * t), int(200 - 20 * t)))
    for k, (base, col) in enumerate(((0.55, (120, 135, 150)), (0.62, (110, 140, 95)), (0.75, (95, 125, 60)), (0.9, (130, 120, 55)))):
        pts = [(0, ih)] + [(x, ih * base + 40 * math.sin(x / iw * (3 + k) + k * 1.7)) for x in range(0, iw + 10, 10)] + [(iw, ih)]
        di.polygon(pts, fill=col)
    di.rectangle((int(iw * 0.72), int(ih * 0.36), int(iw * 0.74), int(ih * 0.6)), fill=(150, 95, 70))
    di.polygon([(iw * 0.715, ih * 0.36), (iw * 0.73, ih * 0.31), (iw * 0.745, ih * 0.36)], fill=(140, 80, 60))
    im.paste(ill.filter(ImageFilter.GaussianBlur(1.2)), (ix0 + 2, iy0 - 1))
    d.rectangle((ix0, iy0, ix1, iy1), outline=(60, 50, 40), width=3)
    d.text((W / 2, 70), "CARTOLERIA  ·  LIBRERIA  ·  ARTICOLI DA REGALO  ·  ALBA", fill=(120, 30, 25), font=f("LiberationSerif-Bold.ttf", 26), anchor="mm")
    d.text((W / 2, 950), f"{MESI[MONTH - 1]}  {YEAR}", fill=(25, 22, 20), font=f("LiberationSerif-Bold.ttf", 110), anchor="mm")
    gx0, gy0, cw, ch = 95, 1060, (W - 190) / 7, 125
    for i, c in enumerate(GIORNI):
        d.text((gx0 + cw * (i + 0.5), gy0), c, fill=(150, 30, 25) if i == 6 else (40, 35, 30), font=f("LiberationSerif-Bold.ttf", 44), anchor="mm")
    first = datetime.date(YEAR, MONTH, 1).weekday()   # 0 = Monday
    for dn in range(1, len(SANTI) + 1):
        k = dn - 1 + first; col, row = k % 7, k // 7
        assert datetime.date(YEAR, MONTH, dn).weekday() == col
        cx, cy = gx0 + cw * (col + 0.5), gy0 + 90 + row * ch
        assert cy + 60 < H - 110, "grid runs into the footer"
        d.text((cx, cy), str(dn), fill=(160, 30, 25) if col == 6 else (30, 26, 22), font=f("LiberationSerif-Bold.ttf", 62), anchor="mm")
        d.text((cx, cy + 45), SANTI[dn - 1], fill=(90, 80, 70), font=f("LiberationSerif-Regular.ttf", 18), anchor="mm")
        if dn == DAY:   # pencil circle round today
            for p in range(2):
                pts = [(cx + (58 + 5 * p) * math.cos(t), cy + 8 + (48 + 4 * p) * math.sin(t + 0.05 * p)) for t in np.linspace(0.3, 6.6, 40)]
                d.line(pts, fill=(185, 40, 35, 210), width=5)
    d.text((W / 2, H - 70), "Corso Torino 14  ·  Telefono 23-17", fill=(80, 70, 60), font=f("LiberationSerif-Regular.ttf", 30), anchor="mm")
    p = _out(f"calendar_{YEAR}.png"); im.save(p); return p


def thermo_png():
    """Enamel thermometer face, same size as scene-details' thermo.png; Liberation Sans (Helvetica-metric, 1957 design) and no shop name."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = 225, 1100; f = ImageFont.truetype(os.path.join(FONT_DIR, "LiberationSans-Bold.ttf"), 26)
    im = Image.new("RGBA", (W, H), (240, 238, 228, 255)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((3, 3, W - 4, H - 4), 30, outline=(40, 60, 110), width=10)
    y0, y1 = 930, 170
    for t in range(-20, 51, 2):
        y = y0 + (y1 - y0) * (t + 20) / 70; big = t % 10 == 0
        for s in (1, -1):
            d.line((W / 2 + s * 22, y, W / 2 + s * (22 + (34 if big else 18)), y), fill=(30, 30, 30), width=3 if big else 2)
        if big: d.text((W / 2 + 62, y), str(t), fill=(30, 30, 30), font=f, anchor="lm")
    d.text((W / 2, 95), "°C", fill=(40, 60, 110), font=ImageFont.truetype(os.path.join(FONT_DIR, "LiberationSans-Bold.ttf"), 48), anchor="mm")
    p = _out("thermo_plain.png"); im.save(p); return p


def _swap_image(base, make):
    """Repoint an image datablock loaded from scene-details' details_tex/<base> to a regenerated file of the same size."""
    hits = [im for im in bpy.data.images if os.path.basename(im.filepath) == base]
    for im in hits:
        w, h = im.size; p = make(w, h) if make is calendar_png else make()
        im.filepath = p; im.reload()
        assert tuple(im.size) == (w, h), (base, tuple(im.size), (w, h))
    return len(hits)


def notes(B):
    from PIL import ImageFont
    f_ = ImageFont.truetype(os.path.join(B.HERE, "overlay", "Caveat.ttf"), 156)
    for ln in "\n".join(NOTES).split("\n"):
        assert f_.getlength(ln) < 432 * 0.86, f"note line too wide for the sheet: {ln!r}"
    B.NOTE_TODO[:] = NOTES
    for i, col in enumerate(NOTE_PAPER):
        m = bpy.data.materials.get(f"NoteInk_{i}")
        assert m is not None, f"NoteInk_{i} missing"
        B.add_note_text(m, i, col)   # new image node relinked into Base Color


def apply(B, room, *rest):
    n = {}
    if bpy.data.materials.get("NoteInk_0") and not getattr(B, "_coh_notes", False):
        notes(B); B._coh_notes = True; n["notes"] = 2
    for o in bpy.data.objects:
        nm = o.name
        if nm.startswith("Notebook_band") or (nm.startswith("Pencil_") and nm.endswith(("_eras", "_ferr"))):   # Moleskine band; US ferrule+eraser
            _hide(o); n["hidden_desk"] = n.get("hidden_desk", 0) + 1
        if nm.startswith("Tree_") and "pine_tree_01" in nm:   # umbrella pines: coastal, not Langhe
            _hide(o); n["hidden_pines"] = n.get("hidden_pines", 0) + 1
    for d_ in (PIN_COLS, PENCIL_COLS):
        for k, c in d_.items():
            m = bpy.data.materials.get(k)
            if m:
                m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*c, 1); m.diffuse_color = (*c, 1); n[k] = 1
    n["calendar"] = _swap_image("calendar.png", calendar_png)   # only when scene-details ran before this pass
    n["thermo"] = _swap_image("thermo.png", thermo_png)
    print("coherence", YEAR, n, flush=True)
