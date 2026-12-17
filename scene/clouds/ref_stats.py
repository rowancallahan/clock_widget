"""Measurable cloud targets from scene/refs/clouds/*.jpg, plus score() for renders.

  python3 ref_stats.py                       # writes ref_stats.json, prints the aggregate
  python3 ref_stats.py render.png 0.75       # score: sky = rows above 0.75*H
  python3 ref_stats.py render.png mask.png   # score: sky = white pixels of mask.png

Stats (all on sky pixels, image resized to 640 px wide, luminance = linear Rec.709):
  cover        fraction of pixels whose log2 luminance differs from the row median by > 0.5 stop
  lit_stops    log2(p90/p10) of luminance inside cloud pixels (internal contrast)
  top_stops    p90 cloud luminance vs clear sky of the same rows (stops, + = brighter)
  base_stops   p10 cloud luminance vs clear sky (stops, - = darker)
  slope        radial power-spectrum slope beta (P ~ f^-beta, f in 4..64 cyc/image) of log-luminance;
               higher = softer/smoother edges and less fine detail
  edge_grad    median |grad log2 Y| (stops/px at 640 px) on the cloud-mask boundary
  lit_sat/shadow_sat   (max-min)/max of linear RGB in the top / bottom 10 % of cloud pixels
  lit_rb/shadow_rb     linear R/B in those pixels
Only the golden-hour bucket exists: the reference set has no afternoon cumulus photo.
"""
import sys, json, os, glob
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
REFS = os.path.join(HERE, "..", "refs", "clouds")
# photo: (horizon row fraction, bucket)  -- same hand-set horizons as refs/clouds/measure.py
CFG = {n: (h, "golden") for n, h in {
    "Sunset_over_Roddino": .40, "Monviso_da_Clavesana": .57, "Il_Monviso_si_specchia": .37,
    "Monviso_al_tramonto_dalla_pianura": .84, "Monviso_tramonto_Pinerolo": .57, "RAGGI_DI_SOLE": .66,
    "Sunset_in_Turin_pano": .78, "TRAMONTO_SUL_MONVISO_VISTO_DA_PANCALIERI": .36, "Tramonto_di_Settembre": .60,
    "Tramonto_Carmagnola": .90, "Tramonto_da_Superga": .82, "Mongardino_2525": .38, "Cielo_d_estate_2011": .85,
    "Il_cielo_su_Torino_2_": .90}.items()}
W = 640

def lin(c):
    c = c / 255.
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)

def stats(rgb8, mask):
    """rgb8 HxWx3 uint8, mask HxW bool (sky). Returns dict, or None if no cloud."""
    h, w = mask.shape
    s = W / w
    im = np.asarray(Image.fromarray(rgb8).resize((W, int(h * s)), Image.BILINEAR)).astype(float)
    m = np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).resize((W, int(h * s)), Image.NEAREST)) > 0
    assert m.sum() > 2000, "sky mask too small"
    l = lin(im); Y = .2126 * l[..., 0] + .7152 * l[..., 1] + .0722 * l[..., 2]
    ly = np.log2(np.maximum(Y, 1e-4))
    ref = np.array([np.median(ly[r][m[r]]) if m[r].sum() > 20 else np.nan for r in range(ly.shape[0])])
    ref = np.where(np.isnan(ref), np.nanmedian(ref), ref)[:, None]
    dev = ly - ref
    cloud = (np.abs(dev) > .5) & m
    out = {"cover": float(cloud.sum() / m.sum())}
    if cloud.sum() < .01 * m.sum():
        return out
    clear = (np.abs(dev) < .2) & m
    p10, p90 = np.percentile(dev[cloud], [10, 90])
    out |= {"lit_stops": float(p90 - p10), "top_stops": float(p90), "base_stops": float(p10)}
    # spectrum slope: window, fill outside the mask with the row median (dev=0)
    d = np.where(m, dev, 0.); d = d[: (d.shape[0] // 2) * 2]
    rows = np.where(m.any(1))[0]; d = d[rows.min():rows.max() + 1]
    if d.shape[0] >= 32:
        d = d[:, :] * np.outer(np.hanning(d.shape[0]), np.hanning(d.shape[1]))
        P = np.abs(np.fft.fftshift(np.fft.fft2(d))) ** 2
        fy = np.fft.fftshift(np.fft.fftfreq(d.shape[0])) * d.shape[1]  # cycles per image width
        fx = np.fft.fftshift(np.fft.fftfreq(d.shape[1])) * d.shape[1]
        fr = np.hypot(*np.meshgrid(fx, fy)); bins = np.arange(4, 65)
        rp = np.array([P[(fr >= b) & (fr < b + 1)].mean() for b in bins[:-1]])
        out["slope"] = float(-np.polyfit(np.log(bins[:-1] + .5), np.log(rp), 1)[0])
    gy, gx = np.gradient(ndi.gaussian_filter(ly, 1.0)); g = np.hypot(gx, gy)
    edge = cloud & ~ndi.binary_erosion(cloud, iterations=1)
    out["edge_grad"] = float(np.median(g[edge])) if edge.sum() > 50 else None
    lit = cloud & (dev >= p90); sh = cloud & (dev <= p10)
    for k, mm in (("lit", lit), ("shadow", sh)):
        c = l[mm].mean(0)
        out[k + "_sat"] = float((c.max() - c.min()) / max(c.max(), 1e-6)); out[k + "_rb"] = float(c[0] / max(c[2], 1e-6))
    return out

def sky_mask(spec, shape):
    h, w = shape[:2]
    if os.path.exists(spec):
        return np.asarray(Image.open(spec).convert("L").resize((w, h))) > 127
    m = np.zeros((h, w), bool); m[: int(float(spec) * h)] = True
    return m

def build():
    res = {}
    for n, (hf, b) in CFG.items():
        im = np.asarray(Image.open(f"{REFS}/{n}.jpg").convert("RGB"))
        res[n] = stats(im, sky_mask(str(hf), im.shape)) | {"bucket": b}
    agg = {}
    for b in {v["bucket"] for v in res.values()}:
        vs = [v for v in res.values() if v["bucket"] == b and "lit_stops" in v]
        agg[b] = {k: [float(np.percentile([v[k] for v in vs if v.get(k) is not None], q)) for q in (10, 25, 50, 75, 90)]
                  for k in ("cover", "lit_stops", "top_stops", "base_stops", "slope", "edge_grad", "lit_sat", "shadow_sat", "lit_rb", "shadow_rb")}
        agg[b]["n_photos"] = len(vs)
    json.dump({"per_photo": res, "aggregate": agg}, open(f"{HERE}/ref_stats.json", "w"), indent=1)
    return agg

def score(render_png, mask_spec, bucket="golden"):
    agg = json.load(open(f"{HERE}/ref_stats.json"))["aggregate"][bucket]
    im = np.asarray(Image.open(render_png).convert("RGB"))
    s = stats(im, sky_mask(mask_spec, im.shape))
    print(f"render {os.path.basename(render_png)}: " + ", ".join(f"{k}={v:.2f}" for k, v in s.items() if v is not None))
    gaps = []
    def cmp(k, lo_w, hi_w, unit=""):
        if s.get(k) is None: return
        p10, p25, p50, p75, p90 = agg[k]
        v = s[k]
        if v < p25: gaps.append(f"{lo_w} ({k}={v:.2f}{unit}, refs {p25:.2f}-{p75:.2f}, median {p50:.2f})")
        elif v > p75: gaps.append(f"{hi_w} ({k}={v:.2f}{unit}, refs {p25:.2f}-{p75:.2f}, median {p50:.2f})")
    cmp("cover", "too little cloud", "too much cloud")
    if "lit_stops" not in s:
        gaps.append("no clouds detected against the sky gradient (cloud/sky contrast below 0.5 stop)")
    else:
        cmp("lit_stops", "cloud interiors too flat (no shading)", "cloud interiors too contrasty")
        cmp("top_stops", "tops too dim relative to sky", "tops too bright relative to sky (too white)", " stops")
        cmp("base_stops", "bases too dark (sooty)", "bases too bright, no shadow side", " stops")
        cmp("slope", "edges too sharp / too much fine noise", "edges too soft, not enough fine detail")
        cmp("edge_grad", "edges too soft", "edges too hard")
        cmp("lit_sat", "lit parts too neutral/white, lacking sun tint", "lit parts over-saturated")
        cmp("lit_rb", "lit parts not warm enough (R/B low)", "lit parts too orange")
        cmp("shadow_sat", "shadow parts too neutral/grey", "shadow parts too tinted")
    print("\n".join("- " + g for g in gaps) if gaps else "- all stats inside the reference interquartile range")
    return s, gaps

if __name__ == "__main__":
    if len(sys.argv) == 1:
        a = build(); print(json.dumps(a, indent=1))
    else:
        if not os.path.exists(f"{HERE}/ref_stats.json"): build()
        score(sys.argv[1], sys.argv[2])
