"""Compare a render against the reference photo: side-by-side, 50/50 blend, edge overlay, and per-region colour / luminance tables.

    python compare.py render.png out_compare.png [--ref ref/Park_Lake_5145.jpg]
Writes out_compare.png (2x2 panels + tables, incl. the SPEC 7 geometry gates A1, A2, A4, A11, A12: see geometry()) and out_compare.json; prints the tables.
The render is resized to the photo size (1280x853, Lanczos; both 3:2). Regions are the reviewer's polygons, imported from
out/review/measure.py (SPEC.md section 1), not copied. Two tables:
  headline: 8 regions (unions of SPEC polygons, HEAD): mean sRGB render / photo, L* each, dL* (render - photo), dE76 of the mean Lab,
            Y ratio (mean linear Rec.709 luminance, render / photo);
  spec:     every SPEC region: L* r/p, dL*, chroma distance d(a*b*), Y ratio, and the SPEC section 7 checks B1 (chroma), B2 (|dL*| <= 7
            on sunlit regions), B3 (-2 <= dL* <= +10 on shaded regions), plus B8 (clipping) on the whole frame.
"""
import argparse, json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "ref", "Park_Lake_5145.jpg")
sys.path.insert(0, os.path.join(HERE, "out", "review"))
import measure   # noqa: E402  (REGIONS, mask, lab, lin; reviewer-owned)

HEAD = {   # headline region -> SPEC regions
    "sky": ["sky_zenith", "sky_mid", "sky_horizon"],
    "cliffs-left": ["cliffL_rimband", "cliffL_upper", "cliffL_colonnade", "cliffL_talus", "cliffL_roadband"],
    "mesa": ["mesa_cap_lit", "mesa_leftslope_lit", "mesa_face_shade", "mesa_bench_lit"],
    "lake": ["lake"],
    "reeds": ["reeds"],
    "lawn-sun": ["lawn_sun_near", "lawn_sun_mid", "lawn_sun_far"],
    "lawn-shadow": ["lawn_cabin_shadow"],
    "tree": ["tree_trunk", "tree_branch"],
}
COLS = {"sky": "#4af", "cliffs-left": "#f80", "mesa": "#f0f", "lake": "#0ff", "reeds": "#ff0", "lawn-sun": "#0f0", "lawn-shadow": "#080", "tree": "#f00"}
SUNLIT = ["sky_zenith", "sky_mid", "sky_horizon", "lake", "reeds", "lawn_sun_near", "lawn_sun_mid", "lawn_sun_far", "mesa_cap_lit",
          "mesa_leftslope_lit", "mesa_bench_lit", "far_benches", "willow_left", "willow_centre", "willow_right", "dry_patch_a", "dry_patch_b", "dirt_patch_1"]
FREE = ["lake_dark_streak"]   # printed, not judged: the calm areas are frayed and drift, they no longer have to match the photo's streak
SHADED = ["cliffL_rimband", "cliffL_upper", "cliffL_colonnade", "cliffL_talus", "cliffL_roadband", "mesa_face_shade", "tree_trunk",
          "tree_branch", "lawn_cabin_shadow", "dirt_patch_2"]
FS = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
SKYLINE = np.load(os.path.join(HERE, "out", "review", "skyline.npy"))
SHADOW_POLY = [(0, 658), (485, 669), (255, 853), (0, 853)]


def skyline_px(A, L):
    """Land skyline of an image, searched upwards from the shore: the row under the lowest run of 3 sky pixels, median over 9 columns. The bare twigs of the old tree in
    front of the sky (x 200-590) stay above it; searched from the top they were taken for land (the photo itself failed A1 with 37 px).
    sky = L* > 0.9 x median of the box x 620-1000, y 0-60, and B >= R - 5."""
    from scipy.ndimage import median_filter
    sky = (L > 0.9 * np.median(L[0:60, 620:1000])) & (A[..., 2] >= A[..., 0] - 5); run = sky[2:372] & sky[1:371] & sky[:370]
    y = np.where(run.any(0), 372 - np.argmax(run[::-1], 0), np.nan); assert np.isfinite(y[200:1031]).all(), "no sky above the land"
    return median_filter(y, 9)


WATER_Y = {300: 390.0, 880: 381.5}   # foot of the far bank in the photo (this detector on the photo). SPEC 3.1's 393 at x 300 is the lower edge of the bank's dark REFLECTION


def waterline_px(A, L, x, y0):
    """Foot of the far bank at column x: going down from the bank, the first row whose L* (17-column mean) is 20 % of the way from the bank to the open water."""
    s = L[y0 - 6:y0 + 16, x - 8:x + 9].mean(1); bank, water = np.median(s[2:6]), np.percentile(s, 85); assert water > bank + 8, (x, bank, water)
    k = 5 + int(np.argmax(s[5:] > bank + 0.2 * (water - bank))); return float(y0 - 6 + k)


def geometry(A, geo=None):
    """SPEC 7 A1, A2, A4, A11, A12 on an sRGB (853, 1280, 3) array.
    A1, A2, A4: from the ray-cast lines of the scene (geo: preview.geo_lines) when given, since trees, haze and exposure cannot disturb them; the image detectors run too and are
    printed beside them (and on the photo, as their floor). A1 leaves out the thick branch (x 336-347, 400-435) and, for the image, the willow leaves (x > 1030).
    A11, A12: threshold halfway between sunlit and shaded lawn, not L* < 30 / 50: the shade is lighter than in the photo on purpose (README)."""
    from scipy.ndimage import binary_opening, label
    L = measure.lab(A)[..., 0]; H, W = L.shape; y = skyline_px(A, L); xs = np.r_[200:336, 348:400, 436:1031]; e = y[xs] - SKYLINE[xs]
    g = {"A1_img": [float(np.sqrt(np.mean(e ** 2))), float(np.abs(e).max())], "A2_img": [float(y[k]) for k in (300, 640, 900)], "A4_img": [waterline_px(A, L, k, int(v)) for k, v in WATER_Y.items()]}
    if geo is None:
        g["A1"], g["A2"], g["A4"] = g["A1_img"], g["A2_img"], g["A4_img"]
    else:
        d = np.load(geo); k = ((d["x"] < 336) | (d["x"] > 347)) & ((d["x"] < 400) | (d["x"] > 435)) & (d["x"] <= 1030); e = d["skyline"][k] - SKYLINE[d["x"][k]]; at = lambda n, x: float(np.interp(x, d["x"], d[n]))
        g["A1"], g["A2"], g["A4"] = [float(np.sqrt(np.mean(e ** 2))), float(np.abs(e).max())], [at("skyline", x) for x in (300, 640, 900)], [at("water", 300), at("water", 880)]
        g["A1_worst_x"] = int(d["x"][k][np.abs(e).argmax()])
    poly = measure.mask([SHADOW_POLY]); med = lambda m: float(np.median(L[m])); sun = med(measure.mask(measure.REGIONS["lawn_sun_near"])); thr = 0.5 * (sun + med(poly))
    m = np.zeros((H, W), bool); m[640:, :561] = L[640:, :561] < thr; m = binary_opening(m, np.ones((5, 5), bool)); lab_, n = label(m); assert n, "no shadow in the lower left"
    m = lab_ == 1 + int(np.bincount(lab_.ravel())[1:].argmax()); iou = float((m & poly).sum() / (m | poly).sum())
    ys, xx = np.nonzero(m[640:701]); cx, cy = int(xx.max()), int(np.median(ys[xx == xx.max()])) + 640
    edge = lambda r: int(np.nonzero(m[r])[0].max()) if m[r].any() else -999
    frac = lambda k: float((L[measure.mask(measure.REGIONS[k])] < thr + 0.5 * (sun - thr)).mean())
    g.update(A11_iou=iou, A11_corner=[cx, cy], A11_corner_dist=float(np.hypot(cx - 485, cy - 669)), A11_thr=thr, A11_diag_x=[edge(r) for r in (700, 750, 800, 850)],
             A11_top_y=[int(np.nonzero(m[:, c])[0].min()) for c in (50, 200, 350)], A12_dapple_frac=frac("lawn_dapple"), A12_sunmid_frac=frac("lawn_sun_mid"))
    g["pass"] = {"A1": g["A1"][0] <= 5 and g["A1"][1] <= 14, "A2": all(abs(a - b) <= 5 for a, b in zip(g["A2"], (219, 264, 336))),
                 "A4": all(abs(a - b) <= 4 for a, b in zip(g["A4"], WATER_Y.values())), "A11": iou >= 0.8 and g["A11_corner_dist"] <= 25, "A12": 0.60 <= g["A12_dapple_frac"] <= 0.85 and g["A12_sunmid_frac"] <= 0.15}
    return g


def fmt_geo(gr, gp):
    j = lambda v, n=0: "/".join(f"{a:.{n}f}" for a in v)
    k = [("A1 skyline rms/max px", lambda g: j(g["A1"], 1), "A1"), ("   same, from pixels", lambda g: j(g["A1_img"], 1), None), ("A2 sky y@300/640/900", lambda g: j(g["A2"]), "A2"), ("   same, from pixels", lambda g: j(g["A2_img"]), None),
         ("A4 water y@300/880", lambda g: j(g["A4"], 1), "A4"), ("   same, from pixels", lambda g: j(g["A4_img"], 1), None), ("A11 IoU, corner", lambda g: f"{g['A11_iou']:.2f} {tuple(g['A11_corner'])}", "A11"),
         ("   diag x@700..850", lambda g: j(g["A11_diag_x"]), None), ("   top y@50/200/350", lambda g: j(g["A11_top_y"]), None), ("A12 dapple/sunmid", lambda g: f"{g['A12_dapple_frac']:.2f}/{g['A12_sunmid_frac']:.2f}", "A12")]
    return "\n".join([f"{'GEOMETRY':22s} {'render':>18s} {'photo(floor)':>18s}  gate"] + [f"{n:22s} {f(gr):>18s} {f(gp):>18s}  {'--' if a is None else 'ok' if gr['pass'][a] else 'XX'}" for n, f, a in k])


def edges(img):
    g = np.asarray(img.convert("L").filter(ImageFilter.GaussianBlur(1.2)), np.float32)
    gx = np.zeros_like(g); gy = np.zeros_like(g)
    gx[:, 1:-1] = g[:, 2:] - g[:, :-2]; gy[1:-1] = g[2:] - g[:-2]
    m = np.hypot(gx, gy)
    return m > np.percentile(m, 88)


def region_stats(R, P, m):
    r, p = R[m], P[m]
    lr, lp = measure.lab(r).mean(0), measure.lab(p).mean(0)
    Y = lambda a: float((measure.lin(a) @ [0.2126, 0.7152, 0.0722]).mean())
    return {"n": int(m.sum()), "render_rgb": [round(v) for v in r.mean(0)], "photo_rgb": [round(v) for v in p.mean(0)],
            "render_lab": [round(float(v), 1) for v in lr], "photo_lab": [round(float(v), 1) for v in lp],
            "dL": round(float(lr[0] - lp[0]), 1), "dE": round(float(np.linalg.norm(lr - lp)), 1),
            "dab": round(float(np.linalg.norm(lr[1:] - lp[1:])), 1), "Y_ratio": round(Y(r) / max(Y(p), 1e-6), 2)}


def tables(R, P):
    head = {k: region_stats(R, P, np.any([measure.mask(measure.REGIONS[s]) for s in v], 0)) for k, v in HEAD.items()}
    spec = {}
    for k, polys in measure.REGIONS.items():
        s = region_stats(R, P, measure.mask(polys))
        if k not in FREE: s["B1"] = s["dab"] <= (8 if s["n"] > 5000 else 12)
        if k in SUNLIT: s["B2"] = abs(s["dL"]) <= 7
        if k in SHADED: s["B3"] = -2 <= s["dL"] <= 10
        spec[k] = s
    clip = {"hi": float((R.max(-1) >= 254).mean()), "lo": float((R.max(-1) <= 4).mean())}
    clip["B8"] = clip["hi"] <= 0.01 and clip["lo"] <= 0.005
    return head, spec, clip


def fmt(head, spec, clip):
    L = [f"{'region':12s} {'render rgb':>15s} {'photo rgb':>15s} {'L*r':>5s} {'L*p':>5s} {'dL*':>6s} {'dE':>5s} {'Yr/p':>5s}"]
    L += [f"{k:12s} {str(tuple(r['render_rgb'])):>15s} {str(tuple(r['photo_rgb'])):>15s} {r['render_lab'][0]:5.1f} {r['photo_lab'][0]:5.1f} "
          f"{r['dL']:+6.1f} {r['dE']:5.1f} {r['Y_ratio']:5.2f}" for k, r in head.items()]
    L += [f"{'MEAN':12s} {'':>15s} {'':>15s} {'':>5s} {'':>5s} {np.mean([abs(r['dL']) for r in head.values()]):6.1f} "
          f"{np.mean([r['dE'] for r in head.values()]):5.1f}   (mean |dL*|, mean dE)"]
    S = [f"{'SPEC region':18s} {'L*r':>5s} {'L*p':>5s} {'dL*':>6s} {'dab':>5s} {'Yr/p':>5s}  B1 B2/3"]
    for k, r in spec.items():
        b = "--" if "B1" not in r else "ok" if r["B1"] else "XX"; b23 = r.get("B2", r.get("B3"))
        S.append(f"{k:18s} {r['render_lab'][0]:5.1f} {r['photo_lab'][0]:5.1f} {r['dL']:+6.1f} {r['dab']:5.1f} {r['Y_ratio']:5.2f}  {b} {'  ' if b23 is None else 'ok' if b23 else 'XX'}")
    nb = [r[c] for r in spec.values() for c in ("B1", "B2", "B3") if c in r]
    S.append(f"B pass {sum(nb)}/{len(nb)}; B8 clip hi {clip['hi'] * 100:.2f}% lo {clip['lo'] * 100:.2f}% {'ok' if clip['B8'] else 'XX'}")
    return "\n".join(L), "\n".join(S)


def main(render, out, ref=REF, geo=None):
    P_img = Image.open(ref).convert("RGB"); W, H = P_img.size
    assert (W, H) == (measure.W, measure.H), (W, H)
    R_img = Image.open(render).convert("RGB")
    assert abs(R_img.size[0] / R_img.size[1] - W / H) < 0.01, (R_img.size, (W, H))
    R_img = R_img.resize((W, H), Image.LANCZOS)
    R, P = np.asarray(R_img, np.float64), np.asarray(P_img, np.float64)
    head, spec, clip = tables(R, P); th, ts = fmt(head, spec, clip)
    gr, gp = geometry(R, geo), geometry(P); tg = fmt_geo(gr, gp); th = th + "\n\n" + tg
    print(th); print(ts)

    def boxed(img):
        im = img.copy(); d = ImageDraw.Draw(im)
        for k, subs in HEAD.items():
            for s in subs:
                for p in measure.REGIONS[s]:
                    d.polygon(p, outline=COLS[k], width=2)
            d.text(measure.REGIONS[subs[0]][0][0], k, fill=COLS[k])
        return im
    blend = Image.blend(R_img, P_img, 0.5)
    er, ep = edges(R_img), edges(P_img)
    base = (np.asarray(P_img.convert("L"), np.float32)[..., None] * 0.35).repeat(3, -1)
    base[ep] = [255, 60, 40]; base[er] = [40, 220, 255]; base[ep & er] = [255, 255, 255]
    font = ImageFont.load_default(size=26); fs = ImageFont.truetype(FS, 18)
    panels = [("render", boxed(R_img)), ("photo", boxed(P_img)), ("50/50 blend", blend),
              ("edges: photo red, render cyan, both white", Image.fromarray(base.astype(np.uint8)))]
    tab_h = 24 * (len(spec) + 3) + 20
    canvas = Image.new("RGB", (2 * W, 2 * H + tab_h), (20, 20, 20)); d = ImageDraw.Draw(canvas)
    for i, (t, im) in enumerate(panels):
        x, y = (i % 2) * W, (i // 2) * H
        canvas.paste(im, (x, y)); d.rectangle((x, y, x + 13 * len(t) + 16, y + 34), fill=(0, 0, 0)); d.text((x + 8, y + 4), t, fill="white", font=font)
    d.text((10, 2 * H + 10), os.path.basename(render) + "\n" + th, fill="white", font=fs, spacing=6)
    d.text((W + 10, 2 * H + 10), ts, fill="white", font=fs, spacing=6)
    canvas.save(out)
    json.dump({"render": os.path.abspath(render), "ref": os.path.abspath(ref), "headline": head, "spec": spec, "clip": clip, "geometry": gr, "geometry_photo": gp,
               "mean_dE": float(np.mean([r["dE"] for r in head.values()])), "mean_abs_dL": float(np.mean([abs(r["dL"]) for r in head.values()]))},
              open(out[:-4] + ".json", "w"), indent=1)
    print("wrote", out)
    return head, spec


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("render"); ap.add_argument("out"); ap.add_argument("--ref", default=REF)
    a = ap.parse_args(); main(a.render, a.out, a.ref)
