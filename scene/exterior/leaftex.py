"""Leaf / needle spray atlases (RGBA PNG, 2x2 tiles) for exterior/trees.py.

Deciduous species: REAL leaf photographs. ambientCG "Leaf Set" atlases (CC0, https://ambientcg.com) provide colour + opacity of single leaves; the leaves are cut out
(connected components of the opacity map) and re-assembled here into
  * `<species>`        : twig sprays (a curved twig with leaves attached alternately; tile v runs from the twig base (0) to the tip (1)) - near LOD
  * `<species>_clump`  : dense round clumps of ~100 small leaves - mid / far LOD
The cedar needle whorls (Cedrus libani) are drawn procedurally: ambientCG has no Cedrus set (LeafSet019 is a flat scale-leaf conifer).
Sets: oak LeafSet016, hornbeam LeafSet001 + 014, poplar LeafSet004 (deltoid-cordate leaves with long petioles, nearest to Populus nigra), hazel LeafSet024,
hedgerow shrub (blackthorn-type LeafSet003 + hazel LeafSet024), walnut leaflets LeafSet022 (compound leaf assembled on a rachis). Resolution: 2K preview / 4K final sets.
Cached in scene/cache/trees (acg zips + atlas PNGs). Atlas tile index = 2*row + col."""
import math, os, zipfile
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "cache", "trees")
SETS = {"oak": ("LeafSet016",), "hornbeam": ("LeafSet001", "LeafSet014"), "poplar": ("LeafSet004",), "hazel": ("LeafSet024",), "hedge": ("LeafSet003", "LeafSet024"), "walnut": ("LeafSet022",)}
# per species: leaves per spray, leaf length / tile (spray), leaves per clump, leaf length / tile (clump), brightness (July: the spring-green scans are darkened)
PAR = {"oak": (9, 0.30, 70, 0.17, 0.70), "hornbeam": (13, 0.24, 110, 0.12, 0.82), "poplar": (9, 0.26, 90, 0.14, 0.80), "hazel": (9, 0.28, 80, 0.15, 0.82),
       "hedge": (10, 0.25, 90, 0.14, 0.80), "walnut": (0, 0.0, 90, 0.16, 0.80)}


def acg_crops(set_id, res):
    """List of RGBA PIL crops (leaf upright, petiole at the bottom) cut from the ambientCG set at 2K / 4K."""
    import urllib.request
    d = os.path.join(CACHE, "acg"); os.makedirs(d, exist_ok=True)
    zp = os.path.join(d, f"{set_id}_{res}-JPG.zip")
    if not os.path.exists(zp):
        req = urllib.request.Request(f"https://ambientcg.com/get?file={set_id}_{res}-JPG.zip", headers={"User-Agent": "scene-layout/1"})
        with urllib.request.urlopen(req, timeout=300) as r, open(zp + ".part", "wb") as f:
            f.write(r.read())
        os.replace(zp + ".part", zp)
    with zipfile.ZipFile(zp) as z:
        names = {n.rsplit("_", 1)[-1]: n for n in z.namelist() if n.endswith(("_Color.jpg", "_Opacity.jpg"))}
        assert set(names) == {"Color.jpg", "Opacity.jpg"}, (set_id, names)
        col = Image.open(z.open(names["Color.jpg"])).convert("RGB"); op = Image.open(z.open(names["Opacity.jpg"])).convert("L")
    A = np.asarray(op) > 128
    lab, n = ndimage.label(ndimage.binary_closing(A, iterations=2))
    sl = ndimage.find_objects(lab)
    areas = np.array([(lab[s] == i + 1).sum() for i, s in enumerate(sl)])
    out = []
    for i, s in enumerate(sl):
        if areas[i] < 0.3 * np.percentile(areas, 80):                                  # dust specks in the opacity map are not leaves
            continue
        h, w = s[0].stop - s[0].start, s[1].stop - s[1].start
        if h < w * 0.6 and set_id not in ("LeafSet004", "LeafSet024"):
            continue
        box = (s[1].start, s[0].start, s[1].stop, s[0].stop)
        own = ndimage.binary_dilation(lab[s] == i + 1, iterations=2)                     # this leaf only: neighbours inside the bbox are cut away
        ramp = np.clip((np.asarray(op.crop(box)).astype(np.float32) - 110) * 255 / 60, 0, 255) * own
        out.append(Image.merge("RGBA", (*col.crop(box).split(), Image.fromarray(ramp.astype(np.uint8)))))
    assert len(out) >= 3, (set_id, len(out))
    return out


def put(img, crop, base, ang, length, rng, k):
    """Paste crop scaled to `length` px tall, base (bottom-centre) at `base`, rotated by ang (rad, clockwise from up), brightness k, random hue jitter."""
    w = max(2, int(crop.width * length / crop.height)); c = crop.resize((w, max(2, int(length))), Image.BICUBIC)
    a = np.asarray(c).astype(np.float32)
    a[..., :3] = np.clip(a[..., :3] * k * rng.normal(1.0, 0.07) * np.array([rng.normal(1.0, 0.04), 1.0, rng.normal(1.0, 0.05)]), 0, 255)
    c = Image.fromarray(a.astype(np.uint8), "RGBA")
    pad = Image.new("RGBA", (c.width * 2, c.height * 2), (0, 0, 0, 0)); pad.paste(c, (c.width // 2, 0))          # pivot = bottom centre of the crop
    r = pad.rotate(-math.degrees(ang), resample=Image.BICUBIC, center=(c.width, c.height))
    img.alpha_composite(r, (int(base[0] - c.width), int(base[1] - c.height)))


def spray(crops, tile, rng, n, leaf_len, k):
    """RGBA tile: curved twig, bottom centre to top, leaves attached alternately (smaller towards the tip)."""
    img = Image.new("RGBA", (tile, tile), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    t = np.linspace(0, 1, 24); sway = rng.normal(0, 0.08)
    tw = np.stack([tile * (0.5 + sway * np.sin(np.pi * t)), tile * (0.99 - 0.93 * t)], -1)
    d.line([tuple(p) for p in tw], fill=(78, 62, 40, 255), width=max(2, tile // 150))
    for i in range(n):
        tt = 0.06 + 0.86 * (i + rng.uniform(0, 0.6)) / n
        p = tw[min(23, int(tt * 23))]
        side = 1 if i % 2 == 0 else -1
        ang = side * rng.uniform(0.6, 1.2) * (1.1 - 0.5 * tt) + rng.normal(0, 0.15)
        put(img, crops[rng.integers(len(crops))], p, ang, tile * leaf_len * rng.uniform(0.8, 1.1) * (1.0 - 0.35 * tt), rng, k)
    put(img, crops[rng.integers(len(crops))], tw[-1], rng.normal(0, 0.15), tile * leaf_len * 0.7, rng, k)
    return img


def walnut_spray(crops, tile, rng, k):
    """Compound leaf: rachis with 4 leaflet pairs and a terminal leaflet."""
    img = Image.new("RGBA", (tile, tile), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    t = np.linspace(0, 1, 20); sway = rng.normal(0, 0.06)
    rach = np.stack([tile * (0.5 + sway * np.sin(np.pi * t)), tile * (0.98 - 0.82 * t)], -1)
    d.line([tuple(p) for p in rach], fill=(110, 120, 62, 255), width=max(2, tile // 120))
    for i in range(4):
        tt = 0.20 + 0.72 * i / 4
        p = rach[min(19, int(tt * 19))]
        for side in (-1, 1):
            put(img, crops[rng.integers(len(crops))], p, side * rng.uniform(0.9, 1.3), tile * 0.30 * (1 - 0.2 * tt) * rng.uniform(0.85, 1.1), rng, k)
    put(img, crops[rng.integers(len(crops))], rach[-1], rng.normal(0, 0.1), tile * 0.34, rng, k)
    return img


def clump(crops, tile, rng, n, leaf_len, k):
    """Round clump: n leaves radiating from the centre, inner ones darker, ragged outline."""
    img = Image.new("RGBA", (tile, tile), (0, 0, 0, 0))
    r = np.sqrt(rng.random(n)) * 0.42 * tile; th = rng.uniform(0, 2 * np.pi, n)
    for i in np.argsort(r):
        base = (tile / 2 + r[i] * math.cos(th[i]), tile / 2 + r[i] * math.sin(th[i]))
        put(img, crops[rng.integers(len(crops))], base, math.pi / 2 - th[i] + rng.normal(0, 0.9), tile * leaf_len * rng.uniform(0.7, 1.2), rng, k * (0.65 + 0.5 * r[i] / (0.42 * tile)))
    return img


def cedar_spray(tile, rng, col):
    """Cedrus libani branchlet: a bent shoot with short spur shoots, each carrying a whorl of 28-40 stiff needles (2-3 cm), radiating in the plane of the card."""
    S = tile * 2
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(img, "RGBA")
    t = np.linspace(0, 1, 24); sway = rng.normal(0, 0.06)
    tw = np.stack([S * (0.5 + sway * np.sin(np.pi * t)), S * (0.99 - 0.95 * t)], -1)
    d.line([tuple(p) for p in tw], fill=(78, 62, 44, 255), width=max(2, int(S * 0.012)))

    def whorl(c0, a0, k_):
        for j in range(k_):
            aa = a0 + rng.uniform(-1.35, 1.35); L = S * 0.095 * rng.uniform(0.7, 1.15)
            c1 = tuple(int(np.clip(v * rng.uniform(0.82, 1.25) * (1.0 + 0.35 * (j % 5 == 0)), 0, 255)) for v in col)
            d.line([tuple(c0), (c0[0] + L * math.sin(aa), c0[1] - L * math.cos(aa))], fill=c1 + (255,), width=max(1, int(S * 0.0062)))
    for i in range(20):
        tt = 0.03 + 0.95 * i / 20 + rng.uniform(0, 0.02)
        p = tw[min(23, int(tt * 23))]
        for side in (-1, 1):
            if rng.random() < 0.25:
                continue
            a0 = side * rng.uniform(0.7, 1.25); ln = S * 0.13 * (1.0 - 0.5 * tt) * rng.uniform(0.6, 1.2)
            q = (p[0] + ln * math.sin(a0), p[1] - ln * math.cos(a0))
            d.line([tuple(p), q], fill=(78, 62, 44, 255), width=max(1, int(S * 0.006)))
            for e in (0.55, 1.0):
                whorl((p[0] + (q[0] - p[0]) * e, p[1] + (q[1] - p[1]) * e), a0, int(rng.integers(28, 40)))
    whorl(tw[-1], 0.0, 40)
    return img.resize((tile, tile), Image.LANCZOS)


def atlas(name, tile):
    """Path of the 2x2 atlas PNG (cached). name: species, `<species>_clump`, or `cedar`; tile: px per tile."""
    os.makedirs(CACHE, exist_ok=True)
    fn = os.path.join(CACHE, f"leaf2_{name}_{tile}.png")
    if os.path.exists(fn):
        return fn
    rng = np.random.default_rng(sum(map(ord, name)))
    A = Image.new("RGBA", (tile * 2, tile * 2), (0, 0, 0, 0))
    if name == "cedar":
        tiles = [cedar_spray(tile, rng, (44, 84, 70)) for _ in range(4)]
    else:
        base = name[:-6] if name.endswith("_clump") else name
        crops = [c for s in SETS[base] for c in acg_crops(s, "4K" if tile >= 1024 else "2K")]
        n_s, l_s, n_c, l_c, k = PAR[base]
        if name.endswith("_clump"):
            tiles = [clump(crops, tile, rng, n_c, l_c, k) for _ in range(4)]
        elif base == "walnut":
            tiles = [walnut_spray(crops, tile, rng, k) for _ in range(4)]
        else:
            tiles = [spray(crops, tile, rng, n_s + int(rng.integers(-1, 2)), l_s, k) for _ in range(4)]
    for i, im in enumerate(tiles):
        A.paste(im, ((i % 2) * tile, (i // 2) * tile))
    A.save(fn)
    return fn


if __name__ == "__main__":
    import sys
    T = int(sys.argv[1]) if len(sys.argv) > 1 else 512
    names = ["oak", "hornbeam", "poplar", "hazel", "hedge", "walnut", "cedar", "oak_clump", "hornbeam_clump", "hazel_clump", "hedge_clump", "walnut_clump"]
    sheet = Image.new("RGB", (T * 4, T * 3), (200, 190, 170))
    for i, n in enumerate(names):
        a = Image.open(atlas(n, T)).crop((0, 0, T, T))
        bg = Image.new("RGB", a.size, (205, 195, 170)); bg.paste(a, mask=a.split()[3])
        sheet.paste(bg, ((i % 4) * T, (i // 4) * T))
    sheet.save(sys.argv[2] if len(sys.argv) > 2 else "leaf_sheet.png")
