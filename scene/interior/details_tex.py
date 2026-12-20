"""Decal/print textures for details.py (PIL only). Run once; the PNGs are committed so the build needs no system fonts.
    python scene/interior/details_tex.py
Every texture is RGBA; alpha = coverage. Sizes are chosen for >= 2 px/mm at the close-ups."""
import math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "details_tex")
FONTS = os.path.join(HERE, "..", "fonts")   # vendored (scene/fonts): Fluid / GPU boxes have no system fonts
SERIF = os.path.join(FONTS, "LiberationSerif-Regular.ttf")
SERIFB = os.path.join(FONTS, "LiberationSerif-Bold.ttf")
SANSB = os.path.join(FONTS, "DejaVuSans-Bold.ttf")
HAND = os.path.join(HERE, "..", "overlay", "Caveat.ttf")
for f in (SERIF, SERIFB, SANSB, HAND):
    assert os.path.isfile(f), f


def save(im, name):
    assert im.mode == "RGBA", name
    im.save(os.path.join(OUT, name + ".png"), optimize=True)
    print(name, im.size)


def noise(w, h, scale, rnd, octaves=4):
    """Value noise in [0, 1] (numpy, bilinear octaves)."""
    acc, amp, tot = np.zeros((h, w)), 1.0, 0.0
    for o in range(octaves):
        s = max(2, int(scale * 2 ** o))
        g = Image.fromarray((np.array([[rnd.random() for _ in range(s)] for _ in range(s)]) * 255).astype(np.uint8))
        acc += amp * np.asarray(g.resize((w, h), Image.BICUBIC), float) / 255
        tot += amp; amp *= 0.5
    return acc / tot


def crack(seed, n=3, size=1024):
    """Hairline plaster crack: a main random walk with forks; dark core + faint lifted-lip highlight on one side (alpha only where cracked)."""
    rnd = random.Random(seed)
    core = Image.new("L", (size, size)); lip = Image.new("L", (size, size))
    dc, dl = ImageDraw.Draw(core), ImageDraw.Draw(lip)
    def walk(x, y, ang, L, w):
        for _ in range(L):
            ang += rnd.gauss(0, 0.10) + 0.04 * (-math.pi / 4 - ang)
            nx, ny = x + 6 * math.cos(ang), y + 6 * math.sin(ang)
            dc.line((x, y, nx, ny), fill=255, width=max(1, int(w)))
            dl.line((x + 2, y - 2, nx + 2, ny - 2), fill=110, width=max(1, int(w)))
            if rnd.random() < 0.02 and w > 1.6:
                walk(nx, ny, ang + rnd.choice((-1, 1)) * rnd.uniform(0.5, 1.0), int(L * 0.4), w * 0.6)
            x, y, w = nx, ny, max(0.8, w * 0.996)
    for i in range(n):
        walk(size * 0.02, size * (0.98 - 0.02 * i), -math.pi / 4 + rnd.gauss(0, 0.1), 220, 3.2 - i)
    core = core.filter(ImageFilter.GaussianBlur(0.7)); lip = lip.filter(ImageFilter.GaussianBlur(1.2))
    c, l = np.asarray(core, float) / 255, np.asarray(lip, float) / 255
    rgb = np.zeros((size, size, 3)); a = np.clip(c * 0.75 + l * 0.35, 0, 1)
    col = c[..., None] * np.array([70, 58, 46]) + (l * (1 - c))[..., None] * np.array([235, 225, 205])
    rgb = col / np.maximum(c + l * (1 - c), 1e-3)[..., None]
    save(Image.fromarray(np.dstack([rgb, a * 255]).astype(np.uint8), "RGBA"), f"crack{seed}")


def ghost():
    """Where a frame hung for decades: cleaner, less sun-yellowed rectangle + a grey dust line along the top edge and soft side shadows."""
    W, H = 460, 600; rnd = random.Random(5)
    a = np.zeros((H, W)); m = 20
    a[m:H - m, m:W - m] = 0.30
    n = noise(W, H, 5, rnd)
    a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6)), float) / 255 * (0.75 + 0.5 * n)
    rgb = np.ones((H, W, 3)) * np.array([250, 244, 228])
    top = np.zeros((H, W)); top[m - 3:m + 4, m:W - m] = 0.55
    top = np.asarray(Image.fromarray((top * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.5)), float) / 255 * (0.6 + 0.8 * n)
    rgb = rgb * (1 - top[..., None]) + np.array([90, 82, 70]) * top[..., None]
    a = np.clip(a + top, 0, 1)
    save(Image.fromarray(np.dstack([rgb, a * 255]).astype(np.uint8), "RGBA"), "ghost")


def hole():
    """Nail hole (dark, 2.5 mm in a 12 mm quad) with crumbled rim; and a filled-over hole: lighter, slightly proud filler blob."""
    S = 96; rnd = random.Random(2)
    im = Image.new("RGBA", (S, S)); d = ImageDraw.Draw(im)
    for _ in range(40):   # crumble
        r = rnd.uniform(6, 14); t = rnd.uniform(0, 6.283); rr = rnd.uniform(1.5, 4)
        x, y = S / 2 + r * math.cos(t), S / 2 + r * math.sin(t)
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(200, 190, 170, 90))
    d.ellipse((S / 2 - 11, S / 2 - 10, S / 2 + 10, S / 2 + 11), fill=(40, 32, 25, 255))
    d.ellipse((S / 2 - 6, S / 2 - 6, S / 2 + 6, S / 2 + 6), fill=(8, 6, 5, 255))
    save(im.filter(ImageFilter.GaussianBlur(0.8)), "hole")
    im = Image.new("RGBA", (S, S)); d = ImageDraw.Draw(im)
    pts = [(S / 2 + (26 + rnd.uniform(-8, 8)) * math.cos(t), S / 2 + (22 + rnd.uniform(-8, 8)) * math.sin(t)) for t in np.linspace(0, 6.283, 18)]
    d.polygon(pts, fill=(246, 240, 226, 46))     # filler blob: <= 8 % tone change, feathered edge (was a 150-alpha bright disc: read as a sticker)
    d.line(pts + pts[:1], fill=(236, 228, 210, 70), width=3)   # slightly proud, scraped rim
    save(im.filter(ImageFilter.GaussianBlur(4)), "patch")


def floorwear():
    """Strip in front of the clock + bookcase (0.28 x 2.3 m): dulled kneeling/foot-traffic patch, fine scratches, grit along the wall."""
    W, H = 256, 2048; rnd = random.Random(9)
    n = noise(W, H, 6, rnd)
    yy = np.linspace(0, 1, H)[:, None]; xx = np.linspace(0, 1, W)[None, :]
    wear = np.clip(1 - np.abs(xx - 0.55) * 2.2, 0, 1) * np.clip(np.sin(yy * math.pi) * 1.3, 0, 1) * (0.5 + 0.6 * n)
    a = wear * 0.28
    rgb = np.ones((H, W, 3)) * np.array([196, 176, 150])
    im = Image.fromarray(np.dstack([rgb, a * 255]).astype(np.uint8), "RGBA"); d = ImageDraw.Draw(im)
    for _ in range(260):   # scratches, mostly along the strip
        x, y = rnd.uniform(20, W - 20), rnd.uniform(0, H); L = rnd.uniform(10, 70); t = rnd.gauss(math.pi / 2, 0.5)
        d.line((x, y, x + L * math.cos(t), y + L * math.sin(t)), fill=(225, 210, 185, rnd.randint(40, 110)), width=1)
    for _ in range(900):   # grit/dust in the wall corner (x = 0 is the wall side)
        x = abs(rnd.gauss(0, 10)); y = rnd.uniform(0, H); r = rnd.uniform(0.6, 2.0)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(70, 60, 50, rnd.randint(80, 200)))
    for _ in range(6):     # black shoe/chair scuffs
        x, y = rnd.uniform(60, 200), rnd.uniform(100, H - 100)
        d.line((x, y, x + rnd.uniform(-20, 20), y + rnd.uniform(15, 45)), fill=(25, 20, 18, 150), width=3)
    save(im.filter(ImageFilter.GaussianBlur(0.6)), "floorwear")


def ink():
    S = 256; rnd = random.Random(4)
    im = Image.new("RGBA", (S, S)); d = ImageDraw.Draw(im)
    d.ellipse((90, 95, 160, 158), fill=(18, 20, 48, 235))
    for _ in range(14):   # splatter + a feathered rim
        r = rnd.uniform(4, 14); t = rnd.uniform(0, 6.283); dd = rnd.uniform(40, 90)
        x, y = 125 + dd * math.cos(t), 126 + dd * math.sin(t)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(22, 24, 55, 220))
    im = im.filter(ImageFilter.GaussianBlur(1.5))
    a = np.asarray(im, float); a[..., 3] = np.clip(a[..., 3] * 1.3, 0, 255)
    save(Image.fromarray(a.astype(np.uint8), "RGBA"), "ink")


def ring():
    """Wine-glass ring (Barbera/Barolo): darker rim where the film dried, pale interior, a drip blob; 9 cm decal."""
    S = 512; rnd = random.Random(8)
    yy, xx = np.mgrid[0:S, 0:S] / S - 0.5
    r = np.hypot(xx, yy); th = np.arctan2(yy, xx)
    R = 0.36 + 0.008 * np.sin(th * 7 + 1) + 0.005 * np.sin(th * 13)
    rim = np.exp(-((r - R) / 0.011) ** 2) * (0.55 + 0.45 * np.cos(th - 0.8) ** 2)
    film = np.clip((R - r) / 0.02, 0, 1) * 0.10
    blob = np.exp(-(((xx - 0.33) / 0.05) ** 2 + ((yy + 0.18) / 0.035) ** 2)) * 0.5
    a = np.clip(rim * 0.85 + film + blob, 0, 1)
    rgb = np.ones((S, S, 3)) * np.array([88, 30, 34])
    save(Image.fromarray(np.dstack([rgb, a * 255]).astype(np.uint8), "RGBA"), "ring")


def calendar():
    """Stationer's calendar, July 1974 (scene-coherence: Friday 19 July 1974): litho print of hills and vine rows, Monday-first grid,
    saints' line, red Sundays, today circled in red pencil; foxed, sun-faded paper. No farm-supply header, no spraying note."""
    import datetime
    YEAR, MONTH, DAY = 1974, 7, 19
    assert datetime.date(YEAR, MONTH, DAY).weekday() == 4   # Friday
    W, H = 1200, 1840; rnd = random.Random(74)
    paper = np.ones((H, W, 3)) * np.array([236, 226, 200]) * (0.93 + 0.07 * noise(W, H, 8, rnd))[..., None]
    for _ in range(30):   # foxing
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(3, 14)
        yy, xx = np.ogrid[0:H, 0:W]; m = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * r * r))
        paper -= m[..., None] * np.array([30, 45, 70]) * rnd.uniform(0.3, 0.8)
    im = Image.fromarray(np.clip(paper, 0, 255).astype(np.uint8)).convert("RGBA"); d = ImageDraw.Draw(im)
    # litho illustration: sky, hills, vine rows, a tower; 4-colour, slightly mis-registered
    ix0, iy0, ix1, iy1 = 70, 140, W - 70, 860
    ill = Image.new("RGB", (ix1 - ix0, iy1 - iy0)); di = ImageDraw.Draw(ill); iw, ih = ill.size
    for y in range(ih):
        t = y / ih; di.line((0, y, iw, y), fill=(int(150 + 90 * t), int(175 + 50 * t), int(200 - 20 * t)))
    for k, (base, col) in enumerate(((0.55, (120, 135, 150)), (0.62, (110, 140, 95)), (0.75, (95, 125, 60)), (0.9, (130, 120, 55)))):
        pts = [(0, ih)] + [(x, ih * base + 40 * math.sin(x / iw * (3 + k) + k * 1.7) + 15 * math.sin(x / 37.0 + k)) for x in range(0, iw + 10, 10)] + [(iw, ih)]
        di.polygon(pts, fill=col)
    for i in range(26):   # vine rows converging
        x0 = iw * (i / 25); di.line((x0, ih, iw * 0.5 + (x0 - iw * 0.5) * 0.25, ih * 0.78), fill=(60, 85, 35), width=5)
    di.rectangle((int(iw * 0.72), int(ih * 0.36), int(iw * 0.74), int(ih * 0.6)), fill=(150, 95, 70))
    di.polygon([(iw * 0.715, ih * 0.36), (iw * 0.73, ih * 0.31), (iw * 0.745, ih * 0.36)], fill=(140, 80, 60))
    ill = ill.filter(ImageFilter.GaussianBlur(1.2))
    im.paste(ill, (ix0 + 2, iy0 - 1))
    d.rectangle((ix0, iy0, ix1, iy1), outline=(60, 50, 40), width=3)
    f = lambda p, s: ImageFont.truetype(p, s)
    d.text((W / 2, 70), "CARTOLERIA  ·  LIBRERIA  ·  ARTICOLI DA REGALO  ·  ALBA", fill=(120, 30, 25), font=f(SERIFB, 26), anchor="mm")
    d.text((W / 2, 950), f"LUGLIO  {YEAR}", fill=(25, 22, 20), font=f(SERIFB, 110), anchor="mm")
    days = "LMMGVSD"; gx0, gy0, cw, ch = 95, 1060, (W - 190) / 7, 125
    for i, c in enumerate(days):
        d.text((gx0 + cw * (i + 0.5), gy0), c, fill=(150, 30, 25) if c == "D" and i == 6 else (40, 35, 30), font=f(SERIFB, 44), anchor="mm")
    saints = ["Ss. Sangue", "Ottone", "Tommaso", "Elisabetta", "Antonio M.", "Maria G.", "Claudio", "Elisabetta", "Veronica", "Felicita",
              "Benedetto", "Fortunato", "Enrico", "Camillo", "Bonaventura", "B.V. Carmelo", "Alessio", "Federico", "Vincenzo", "Elia",
              "Lorenzo", "M. Maddalena", "Brigida", "Cristina", "Giacomo", "Anna", "Pantaleone", "Nazario", "Marta", "Pietro C.", "Ignazio"]
    for dnum in range(1, 32):
        k = dnum - 1 + datetime.date(YEAR, MONTH, 1).weekday()   # 0 = Monday column
        assert datetime.date(YEAR, MONTH, dnum).weekday() == k % 7
        col, row = k % 7, k // 7
        cx, cy = gx0 + cw * (col + 0.5), gy0 + 90 + row * ch
        d.text((cx, cy), str(dnum), fill=(160, 30, 25) if col == 6 else (30, 26, 22), font=f(SERIFB, 62), anchor="mm")
        d.text((cx, cy + 45), saints[dnum - 1], fill=(90, 80, 70), font=f(SERIF, 18), anchor="mm")
        if dnum == DAY:   # red pencil circle (wobbly, two passes)
            for p in range(2):
                pts = [(cx + (58 + 5 * p + rnd.uniform(-3, 3)) * math.cos(t), cy + 8 + (48 + 4 * p + rnd.uniform(-3, 3)) * math.sin(t)) for t in np.linspace(0.3, 6.6, 40)]
                d.line(pts, fill=(185, 40, 35, 210), width=5)
    d.text((W / 2, H - 70), "Corso Torino 14  ·  Telefono 23-17", fill=(80, 70, 60), font=f(SERIF, 30), anchor="mm")
    a = np.asarray(im, float)
    vy = np.linspace(0, 1, H)[:, None, None]; a[..., :3] *= 1 - 0.10 * vy   # lower part a touch darker (handled)
    save(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA"), "calendar")
    # torn stubs of Jan-June under the binding strip
    st = Image.new("RGBA", (W, 60)); ds = ImageDraw.Draw(st)
    for k in range(6):
        y0 = 4 + k * 3; pts = [(0, y0)] + [(x, y0 + 26 + rnd.uniform(-10, 14)) for x in range(0, W + 30, 30)] + [(W, y0)]
        ds.polygon(pts, fill=(int(228 - 6 * k), int(218 - 6 * k), int(190 - 8 * k), 255))
    save(st, "calstub")


def santino():
    """Chromolithograph holy card (Madonna del Carmine): soft faded litho colours, stochastic litho grain + slight plate misregistration,
    embossed-gilt border (separate metallic mask santino_gilt), rubbed and frayed bottom-right corner."""
    W, H = 780, 1320; rnd = random.Random(31)
    im = Image.new("RGB", (W, H), (236, 226, 200)); d = ImageDraw.Draw(im)
    for y in range(90, 1060):   # night-blue to rose sky
        t = (y - 90) / 970; d.line((80, y, W - 80, y), fill=(int(70 + 150 * t), int(90 + 100 * t), int(150 + 40 * t)))
    for _ in range(60):
        x, y = rnd.uniform(90, W - 90), rnd.uniform(100, 500); d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(250, 240, 200))
    for k in range(5):           # clouds at the feet
        x = 150 + k * 120; d.ellipse((x - 110, 900, x + 110, 1060), fill=(232, 222, 215))
    cx = W / 2
    d.ellipse((cx - 150, 140, cx + 150, 440), fill=(250, 232, 160))                       # halo
    for k in range(12):          # crown of stars
        t = math.pi * (0.1 + 0.8 * k / 11); x, y = cx - 175 * math.cos(t), 300 - 175 * math.sin(t)
        d.polygon([(x + 12 * math.cos(a_), y + 12 * math.sin(a_)) for a_ in np.linspace(0, 6.283, 6)[:-1]], fill=(240, 210, 110))
    d.polygon([(cx, 200), (cx - 260, 960), (cx + 260, 960)], fill=(45, 80, 150))           # mantle
    for k in range(7):           # mantle folds
        x0 = cx - 200 + 65 * k; d.line((cx + (x0 - cx) * 0.15, 330, x0, 950), fill=(30, 60, 120), width=10)
    d.polygon([(cx, 330), (cx - 110, 960), (cx + 110, 960)], fill=(175, 90, 80))           # rose robe
    for k in range(4):
        d.line((cx - 60 + 40 * k, 420, cx - 80 + 55 * k, 950), fill=(150, 70, 65), width=6)
    d.ellipse((cx - 72, 210, cx + 72, 370), fill=(232, 200, 175))                         # face
    d.pieslice((cx - 95, 190, cx + 95, 420), 180, 360, fill=(230, 225, 215))              # white veil
    d.ellipse((cx - 58, 235, cx + 58, 365), fill=(232, 200, 175))
    for sx in (-1, 1): d.arc((cx + sx * 26 - 14, 280, cx + sx * 26 + 14, 296), 0, 180, fill=(120, 80, 60), width=3)   # lowered eyes
    d.line((cx - 10, 340, cx + 10, 340), fill=(170, 90, 90), width=4)
    d.ellipse((cx - 45, 520, cx + 45, 600), fill=(232, 200, 175))                         # joined hands
    d.rectangle((cx - 30, 610, cx + 30, 700), fill=(110, 70, 40))                         # scapular
    for k, x in enumerate((180, 300, 480, 600)):                                          # roses at the clouds
        d.ellipse((x - 22, 1000 - 10 * k % 2, x + 22, 1044), fill=(200, 70, 80)); d.ellipse((x - 9, 1012, x + 9, 1030), fill=(150, 40, 50))
    f = ImageFont.truetype(SERIFB, 46); d.text((cx, 1140), "MADONNA DEL CARMINE", fill=(95, 55, 35), font=f, anchor="mm")
    d.text((cx, 1205), "Ora pro nobis", fill=(95, 55, 35), font=ImageFont.truetype(SERIF, 42), anchor="mm")
    # gilt frame: outer band + inner bead line + corner fleurons
    gm = Image.new("L", (W, H)); dg = ImageDraw.Draw(gm)
    dg.rounded_rectangle((20, 20, W - 21, H - 21), 34, outline=255, width=26)
    dg.rectangle((80, 90, W - 80, 1060), outline=255, width=8)
    for x, y in ((80, 90), (W - 80, 90), (80, 1060), (W - 80, 1060)): dg.ellipse((x - 24, y - 24, x + 24, y + 24), fill=255)
    for k in range(0, W, 26): dg.ellipse((k, 1075, k + 10, 1085), fill=255)
    im = im.filter(ImageFilter.GaussianBlur(2.4))   # litho stones: soft painted transitions, no vector edges
    yy, xx = np.mgrid[0:H, 0:W]
    shade = 0.80 + 0.28 * np.exp(-(((xx - W * 0.42) / (W * 0.35)) ** 2 + ((yy - H * 0.35) / (H * 0.4)) ** 2))   # light from upper left
    a = np.asarray(im, float) * shade[..., None]
    g = np.asarray(gm, float)[..., None] / 255
    a = a * (1 - g) + np.array([200, 160, 80]) * g
    # fade: desaturate 35 %, lift, yellow the paper; litho: CMY misregistration + stochastic grain
    lum = a.mean(-1, keepdims=True); a = lum + (a - lum) * 0.65; a = a * 0.86 + np.array([30, 26, 12])
    a[..., 0] = np.roll(a[..., 0], 2, 1); a[..., 2] = np.roll(a[..., 2], -2, 0)
    a *= (0.90 + 0.10 * np.random.default_rng(3).random((H, W)))[..., None] * (0.94 + 0.06 * noise(W, H, 12, rnd, 3))[..., None]
    al = np.ones((H, W)) * 255
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot(np.clip(xx - (W - 70), 0, None), np.clip(yy - (H - 70), 0, None))         # rubbed, rounded corner
    al[r > 70] = 0
    wear = np.clip(1 - np.hypot(xx - W, yy - H) / 220, 0, 1) * (0.6 + 0.4 * np.random.default_rng(4).random((H, W)))
    a = a * (1 - wear[..., None] * 0.7) + np.array([245, 240, 228]) * wear[..., None] * 0.7  # fibres showing through
    mask = np.zeros((H, W), bool); mask[:, :] = True
    al[(xx < 1) | (yy < 1)] = 255
    im = Image.fromarray(np.dstack([np.clip(a, 0, 255), al]).astype(np.uint8), "RGBA").filter(ImageFilter.GaussianBlur(0.6))
    save(im, "santino")
    gm = Image.fromarray((g[..., 0] * (1 - wear) * 255).astype(np.uint8)).convert("RGBA")
    save(gm, "santino_gilt")


def soot():
    """Faint grey-brown plume of decades of lamp/heat staining on plaster above the desk lamp (0.40 x 1.0 m)."""
    W, H = 256, 640; rnd = random.Random(17)
    yy, xx = np.mgrid[0:H, 0:W] / np.array([H, W])[:, None, None]
    t = 1 - yy                      # 0 at the bottom (lamp), 1 at the top
    wid = 0.10 + 0.28 * t
    a = np.exp(-((xx - 0.5 - 0.04 * np.sin(t * 5)) / wid) ** 2) * np.clip(t * 6, 0, 1) * (1 - 0.55 * t) * (0.6 + 0.6 * noise(W, H, 4, rnd))
    rgb = np.ones((H, W, 3)) * np.array([70, 60, 50])
    save(Image.fromarray(np.dstack([rgb, np.clip(a * 0.32, 0, 1) * 255]).astype(np.uint8), "RGBA"), "soot")


def grease():
    """Hand-grease halo round a switch (0.16 m): darker, shinier band biased to the hand side, with a few finger smears."""
    S = 384; rnd = random.Random(23)
    yy, xx = np.mgrid[0:S, 0:S] / S - 0.5
    r = np.hypot(xx * 1.1, yy)
    a = np.clip(1 - np.abs(r - 0.17) / 0.17, 0, 1) * (0.55 + 0.45 * np.clip(-xx * 3 + 0.4, 0, 1)) * (0.6 + 0.6 * noise(S, S, 6, rnd))
    im = Image.fromarray(np.dstack([np.ones((S, S, 3)) * np.array([95, 78, 55]), np.clip(a * 0.45, 0, 1) * 255]).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im)
    for _ in range(6):
        x, y = rnd.uniform(40, 160), rnd.uniform(120, 260); d.line((x, y, x + rnd.uniform(25, 60), y + rnd.uniform(-10, 10)), fill=(80, 64, 45, 70), width=14)
    save(im.filter(ImageFilter.GaussianBlur(3)), "grease")


def dents():
    """Chair-back dents and scuffs on a dado rail (0.30 x 0.04 m strip): crescent dents (alpha = depth), crushed lighter paint, dark rubs."""
    W, H = 1200, 160; rnd = random.Random(29)
    im = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(im)
    for k in range(4):   # shallow, irregular dents where the chair's crest rail hits: soft ovals, not crescents
        x = 180 + k * 260 + rnd.uniform(-90, 90); y = rnd.uniform(60, 100); w, h = rnd.uniform(22, 45), rnd.uniform(8, 16)
        d.ellipse((x - w, y - h, x + w, y + h), fill=(85, 60, 42, rnd.randint(90, 150)))
        d.line((x - w * 0.6, y + h * 0.7, x + w * 0.5, y + h * 0.9), fill=(190, 160, 120, 70), width=2)
    for _ in range(8):   # dark rubs
        x, y = rnd.uniform(0, W), rnd.uniform(30, H - 30); d.line((x, y, x + rnd.uniform(30, 90), y + rnd.uniform(-4, 4)), fill=(40, 30, 22, 60), width=3)
    save(im.filter(ImageFilter.GaussianBlur(1.5)), "dents")


def postcard():
    """Sepia real-photo postcard: hilltop village with tower above vine rows, white deckle border, caption."""
    W, H = 840, 540; rnd = random.Random(3)
    im = Image.new("RGBA", (W, H), (238, 232, 216, 255)); d = ImageDraw.Draw(im)
    ph = Image.new("L", (W - 60, H - 90)); dp = ImageDraw.Draw(ph); pw, phh = ph.size
    for y in range(phh):
        dp.line((0, y, pw, y), fill=int(210 - 60 * y / phh))
    hill = [(0, phh)] + [(x, phh * 0.45 - 70 * math.exp(-((x - pw * 0.55) / 180) ** 2) + 10 * math.sin(x / 50)) for x in range(0, pw + 8, 8)] + [(pw, phh)]
    dp.polygon(hill, fill=110)
    for i in range(14):
        x = pw * 0.45 + i * 14; dp.rectangle((x, phh * 0.33 - (i % 3) * 8, x + 12, phh * 0.42), fill=170 - (i % 4) * 15)
    dp.rectangle((pw * 0.56, phh * 0.12, pw * 0.58, phh * 0.36), fill=150)
    for i in range(18):
        dp.line((pw * i / 17, phh, pw * 0.5 + (pw * i / 17 - pw * 0.5) * 0.3, phh * 0.55), fill=70, width=4)
    n = (noise(pw, phh, 30, rnd, 2) * 30).astype(np.int16)
    ph = Image.fromarray(np.clip(np.asarray(ph, np.int16) + n - 15, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0))
    sep = Image.merge("RGB", [ph.point(lambda v: int(v * 0.95 + 20)), ph.point(lambda v: int(v * 0.82 + 12)), ph.point(lambda v: int(v * 0.62 + 8))])
    im.paste(sep, (30, 30))
    d.text((40, H - 32), "Langhe — Panorama", fill=(70, 55, 40), font=ImageFont.truetype(SERIF, 30), anchor="lm")
    save(im, "postcard")


def matchlabel():
    """Top label of a 1970s safety-match box (generic, no brand), 4096 px across: yellow stock with paper fibre; red stripe, blue
    roundel (star knocked out to paper) and black text printed as separate anti-aliased plates, each a few px out of register, with
    uneven ink coverage."""
    k = 4096 / 530; W, H = 4096, int(round(360 * k)); rnd = random.Random(53); rng = np.random.default_rng(53)
    def plate(draw_fn, blur=1.2):
        m = Image.new("L", (W, H)); draw_fn(ImageDraw.Draw(m)); return np.asarray(m.filter(ImageFilter.GaussianBlur(blur)), float) / 255
    def shift(a_, dx, dy):
        return np.roll(np.roll(a_, dy, 0), dx, 1)
    stripes = plate(lambda d: [(d.rectangle((i * k, 0, (i + 12) * k, 18 * k), fill=255), d.rectangle((i * k, H - 18 * k, (i + 12) * k, H), fill=255)) for i in range(0, 530, 24)])
    cx, cy, R = W / 2, 130 * k, 70 * k
    disc = plate(lambda d: d.ellipse((cx - R, cy - R, cx + R, cy + R), fill=255))
    star_pts = [(cx + 60 * k * math.cos(t) * (1 if j % 2 == 0 else 0.42), cy + 60 * k * math.sin(t) * (1 if j % 2 == 0 else 0.42)) for j, t in enumerate(np.linspace(-math.pi / 2, 1.5 * math.pi, 11)[:-1])]
    star = plate(lambda d: d.polygon(star_pts, fill=255))
    text = plate(lambda d: (d.text((W / 2, 245 * k), "FIAMMIFERI DI SICUREZZA", fill=255, font=ImageFont.truetype(SERIFB, int(34 * k)), anchor="mm"),
                            d.text((W / 2, 295 * k), "Monopolio di Stato", fill=255, font=ImageFont.truetype(SERIF, int(28 * k)), anchor="mm")), blur=1.0)
    # paper: yellow-printed stock, low-frequency mottle + fibres
    fib = Image.new("L", (W, H), 128); df = ImageDraw.Draw(fib)
    for _ in range(9000):
        x, y, L_, t = rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(15, 70), rnd.uniform(0, 6.283)
        pts = [(x + L_ * f * math.cos(t + 0.6 * f * rnd.uniform(-1, 1)), y + L_ * f * math.sin(t + 0.6 * f)) for f in (0, 0.35, 0.7, 1.0)]
        df.line(pts, fill=rnd.choice((100, 165)), width=rnd.choice((1, 2)))
    fib = (np.asarray(fib.filter(ImageFilter.GaussianBlur(0.8)), float) - 128) / 128
    mott = noise(W // 8, H // 8, 6, rnd, 3); mott = np.asarray(Image.fromarray((mott * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), float) / 255
    img = np.ones((H, W, 3)) * np.array([226, 190, 60]) * (0.94 + 0.08 * mott)[..., None] * (1 + 0.06 * fib)[..., None]
    cover = lambda: 0.86 + 0.14 * np.asarray(Image.fromarray((rng.random((H // 6, W // 6)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), float) / 255
    def ink(img, mask, col, dx, dy):
        a_ = shift(mask, dx, dy) * cover()
        return img * (1 - a_[..., None]) + np.array(col) * a_[..., None]
    img = ink(img, stripes, (150, 30, 25), 5, 2)
    blue = np.clip(disc - star, 0, 1)                                  # the star is knocked out of the blue plate: paper shows through
    paper_star = shift(star, -3, 4) * shift(disc, -3, 4)
    img = img * (1 - paper_star[..., None]) + np.array([238, 228, 198]) * (1 + 0.05 * fib)[..., None] * paper_star[..., None]
    img = ink(img, blue, (30, 55, 120), -3, 4)
    img = ink(img, text, (30, 25, 20), 0, 0)
    save(Image.fromarray(np.dstack([np.clip(img, 0, 255), np.full((H, W), 255.0)]).astype(np.uint8), "RGBA"), "matchlabel")


def thermo():
    """Enamel tin wall thermometer face (0.045 x 0.22 m): -20..50 C scale, tick marks, 'C' and a small shop line."""
    W, H = 225, 1100
    im = Image.new("RGBA", (W, H), (240, 238, 228, 255)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((3, 3, W - 4, H - 4), 30, outline=(40, 60, 110), width=10)
    y0, y1 = 930, 170   # -20 .. 50
    for t in range(-20, 51, 2):
        y = y0 + (y1 - y0) * (t + 20) / 70; big = t % 10 == 0
        d.line((W / 2 + 22, y, W / 2 + 22 + (34 if big else 18), y), fill=(30, 30, 30), width=3 if big else 2)
        d.line((W / 2 - 22, y, W / 2 - 22 - (34 if big else 18), y), fill=(30, 30, 30), width=3 if big else 2)
        if big: d.text((W / 2 + 62, y), str(t), fill=(30, 30, 30), font=ImageFont.truetype(SANSB, 26), anchor="lm")
    d.text((W / 2, 95), "°C", fill=(40, 60, 110), font=ImageFont.truetype(SANSB, 48), anchor="mm")
    save(im, "thermo")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    crack(1); crack(2, n=2); ghost(); hole(); floorwear(); ink(); ring(); calendar(); santino(); postcard(); soot(); grease(); dents(); matchlabel(); thermo()
