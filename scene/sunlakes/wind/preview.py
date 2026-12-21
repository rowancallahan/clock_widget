"""CPU previews of a baked loop (PIL rasters + matplotlib plots) -> out/wind/.

    python scene/sunlakes/wind/preview.py [reed_loop_july]

    <name>_camera.gif   the patch from the photo's (provisional) camera, with a plan view of the gust speed underneath
    <name>_side.gif     a 1.2 m thick slab seen side-on, wind blowing left to right
    <name>_tips.png     along-wind tip displacement against time for a few stems, over two loops
    <name>_seam.png     loop seam error
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw
import reedsim as R

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "out", "wind")
CACHE = os.path.join(HERE, "..", "data", "cache", "wind")
CAM = dict(h=1.6, f_px=1108.0, W=1280, H=853, pitch_deg=-2.4)        # veg_common.CAM (provisional photo camera)
STEM = {"july": [(96, 132, 52), (70, 112, 48), (120, 124, 60), (90, 120, 50)], "photo": [(186, 150, 92), (150, 118, 72), (170, 134, 84), (150, 130, 90)]}
HEAD = {"july": [(214, 186, 120), (96, 62, 36), None, None], "photo": [(226, 204, 160), (90, 60, 40), None, None]}
BLUE, ORANGE, AQUA, INK, INK2 = "#257de0", "#f47230", "#00b894", "#191919", "#666666"


def load(name):
    d = np.load(os.path.join(CACHE, name + "_full.npz"))
    meta = json.loads(str(d["meta"]))
    rod = dict(l=d["seg_len"].astype(float), sgn=d["sgn"].astype(float))
    X = R.positions(d["q"].astype(np.float32), rod) + d["pivot"][None, :, None, :]
    X = np.concatenate([np.broadcast_to(d["pivot"][None, :, None, :], X[:, :, :1].shape), X], 2)        # (F, S, N + 1, 3) world (CGF)
    wind = R.Wind(d["pivot"][:, :2].astype(float), T=meta["T"], U=meta["U"], dir_deg=meta["dir_deg"], seed=meta["seed"], gust=meta["gust"])
    return d, meta, X, wind


def project(P):
    p = math.radians(CAM["pitch_deg"])
    d = P - np.array([0, 0, CAM["h"]])
    zc = d[..., 1] * math.cos(p) + d[..., 2] * math.sin(p)
    return np.stack([CAM["W"] / 2 + CAM["f_px"] * d[..., 0] / zc, CAM["H"] / 2 - CAM["f_px"] * (-d[..., 1] * math.sin(p) + d[..., 2] * math.cos(p)) / zc], -1)


def speed_grid(meta, e1, e2, lo, hi, n=(128, 20)):
    """The same wind field (same seed -> same modes) sampled on a regular (along-band, across-band) grid, for the plan view."""
    a, b = np.meshgrid(np.linspace(lo[0], hi[0], n[0]), np.linspace(lo[1], hi[1], n[1]))
    xy = a.ravel()[:, None] * e1 + b.ravel()[:, None] * e2
    w = R.Wind(xy, T=meta["T"], U=meta["U"], dir_deg=meta["dir_deg"], seed=meta["seed"], gust=meta["gust"])
    return lambda t: np.linalg.norm(w(t), axis=-1).reshape(n[1], n[0])


def seq_blue(v):
    """Sequential single hue, light -> dark (v in 0..1)."""
    c0, c1 = np.array([204, 227, 253.0]), np.array([14, 61, 126.0])
    return (c0 + (c1 - c0) * np.clip(v, 0, 1)[..., None]).astype(np.uint8)


def save_gif(frames, path, fps):
    pal = frames[len(frames) // 2].quantize(96, method=Image.Quantize.MAXCOVERAGE, dither=Image.Dither.NONE)
    fr = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    fr[0].save(path, save_all=True, append_images=fr[1:], duration=round(1000 / fps), loop=0, optimize=False)
    return os.path.getsize(path) / 1e6


def camera_gif(name, d, meta, X, wind, every=3, scale=0.75):
    kind, season = d["kind"], meta["season"]
    uv = project(X.astype(np.float64))
    u0, u1 = np.percentile(uv[0, :, 0, 0], [0, 100]); v0 = uv[..., 1].min() - 12; v1 = uv[0, :, 0, 1].max() + 6
    W, Hc = int((u1 - u0 + 40) * scale), int((v1 - v0) * scale)
    order = np.argsort(-d["pivot"][:, 1])
    depth = (d["pivot"][:, 1] - d["pivot"][:, 1].min()) / np.ptp(d["pivot"][:, 1])
    f0, f1 = np.array(R.FRONT[0]), np.array(R.FRONT[1]); e1 = (f1 - f0) / np.linalg.norm(f1 - f0); e2 = np.array([-e1[1], e1[0]])
    pa, pb = d["pivot"][:, :2] @ e1, d["pivot"][:, :2] @ e2
    lo, hi = (pa.min(), pb.min()), (pa.max(), pb.max())
    Wm = int(0.4 * W); Hm = int(Wm * (hi[1] - lo[1]) / (hi[0] - lo[0]))
    grid = speed_grid(meta, e1, e2, lo, hi)
    frames = []
    for f in range(0, len(X), every):
        im = Image.new("RGB", (W, Hc + Hm + 34), (236, 240, 244) if season == "july" else (240, 238, 232))
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, Hc - 10, W, Hc], fill=(120, 150, 80) if season == "july" else (150, 150, 100))
        P = (uv[f] - np.array([u0 - 20, v0])) * scale
        for s in order:
            k = int(kind[s]); c = np.array(STEM[season][k]); c = tuple((c * (1 - 0.35 * depth[s]) + 235 * 0.35 * depth[s]).astype(int))
            dr.line([tuple(p) for p in P[s]], fill=c, width=1)
            if HEAD[season][k]:
                i = -1 if k == 0 else -2
                dr.line([tuple(P[s, i - 1] * 0.4 + P[s, i] * 0.6), tuple(P[s, i])], fill=HEAD[season][k], width=3)
        rgb = seq_blue((grid(f / float(d["fps"])) - 1.5) / 4.5)
        im.paste(Image.fromarray(rgb[::-1]).resize((Wm, Hm), Image.BILINEAR), (20, Hc + 26))
        dr = ImageDraw.Draw(im)
        dr.text((20, Hc + 10), f"plan view (lake at the top): wind speed at reed height, light 1.5 -> dark 6 m/s; mean {meta['U']} m/s, blowing right to left", fill=(25, 25, 25))
        dr.text((W - 170, 6), f"{season}   t = {f / float(d['fps']):5.2f} s / {meta['T']:.0f} s", fill=(25, 25, 25))
        frames.append(im)
    return save_gif(frames, os.path.join(OUT, name + "_camera.gif"), float(d["fps"]) / every)


def side_gif(name, d, meta, X, wind, every=2, ppm=62, slab=0.6):
    kind, season = d["kind"], meta["season"]
    a = math.radians(meta["dir_deg"]); e1 = np.array([math.cos(a), math.sin(a)]); e2 = np.array([-e1[1], e1[0]])
    c = d["pivot"][:, :2].mean(0)
    sel = np.where(np.abs((d["pivot"][:, :2] - c) @ e2) < slab)[0]
    al = (X[:, sel][..., :2] - c) @ e1; z = X[:, sel][..., 2] - d["pivot"][sel, 2].max()
    a0, a1 = al[0, :, 0].min() - 0.6, al[0, :, 0].max() + 1.2
    W, Hh = int((a1 - a0) * ppm), int((z.max() + 0.5 - z.min()) * ppm) + 80
    zb = Hh - 8 + z.min() * ppm
    uw = wind.mean @ e1 / meta["U"]
    frames = []
    for f in range(0, len(X), every):
        im = Image.new("RGB", (W, Hh), (240, 242, 245)); dr = ImageDraw.Draw(im)
        px = (al[f] - a0) * ppm; py = zb - z[f] * ppm
        for j, s in enumerate(sel):
            k = int(kind[s])
            dr.line(list(zip(px[j], py[j])), fill=STEM[season][k], width=1)
            if HEAD[season][k]:
                i = -1 if k == 0 else -2
                dr.line([(px[j, i - 1] * 0.4 + px[j, i] * 0.6, py[j, i - 1] * 0.4 + py[j, i] * 0.6), (px[j, i], py[j, i])], fill=HEAD[season][k], width=3)
        sp = wind(f / float(d["fps"]))[sel] @ e1 * uw
        o = np.argsort(al[0, :, 0]); xs = (al[0, o, 0] - a0) * ppm
        ys = np.convolve(sp[o], np.ones(9) / 9, "same")
        dr.line([(0, 62 - 2 * 10), (W, 62 - 2 * 10)], fill=(210, 210, 210)); dr.line([(0, 62 - 5 * 10), (W, 62 - 5 * 10)], fill=(210, 210, 210))
        dr.line([(x, 62 - y * 10) for x, y in zip(xs[4:-4], ys[4:-4])], fill=(37, 125, 224), width=2)
        dr.text((6, 62 - 5 * 10 - 12), "5 m/s", fill=(102, 102, 102)); dr.text((6, 62 - 2 * 10 - 12), "2 m/s", fill=(102, 102, 102))
        dr.text((60, 4), f"wind speed along this slab (blue), blowing left to right   {season}  t = {f / float(d['fps']):5.2f} / {meta['T']:.0f} s", fill=(25, 25, 25))
        frames.append(im)
    return save_gif(frames, os.path.join(OUT, name + "_side.gif"), float(d["fps"]) / every)


def plots(name, d, meta, X, wind):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#bbbbbb", "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.8, "text.color": INK})
    rep = json.load(open(os.path.join(OUT, name + ".json")))
    fps, T, F = float(d["fps"]), meta["T"], len(X)
    a = math.radians(meta["dir_deg"]); e1 = np.array([math.cos(a), math.sin(a)])
    tip = (X[:, :, -1, :2] - X[:, :, 0, :2]) @ e1
    q0 = d["q_rest"]; rest = (np.cumsum(d["seg_len"][:, None, None] * q0, 1)[:, -1] @ e1)
    disp = tip - rest[None]
    kind = d["kind"]; t2 = np.arange(2 * F) / fps
    names = {0: "phragmites", 1: "cattail", 2: "broken phragmites", 3: "willow twig"}
    kinds = [k for k in np.unique(kind)][:3]
    fig, ax = plt.subplots(len(kinds) + 1, 1, figsize=(10, 2.1 * (len(kinds) + 1)), sharex=True)
    rng = np.random.default_rng(4)
    pick = {k: rng.choice(np.where(kind == k)[0], 3, replace=False) for k in kinds}
    s0 = pick[kinds[0]][0]
    U = np.array([wind(f / fps)[s0] @ e1 for f in range(F)])
    ax[0].plot(t2, np.tile(U, 2), color=INK2, lw=1.5); ax[0].set_ylabel("m/s"); ax[0].set_title(f"Along-wind speed at reed height, at the first {names[kinds[0]]} stem below", loc="left", fontsize=10)
    for i, k in enumerate(kinds):
        for s, c in zip(pick[k], (BLUE, ORANGE, AQUA)):
            ax[i + 1].plot(t2, np.tile(disp[:, s], 2), color=c, lw=2, label=f"stem {s}: {d['hgt'][s]:.2f} m tall")
        ax[i + 1].set_ylabel("m"); ax[i + 1].set_title(f"Along-wind tip displacement from rest: three {names[k]} stems", loc="left", fontsize=10)
        ax[i + 1].legend(loc="lower right", bbox_to_anchor=(1.0, 0.98), ncol=3, frameon=False, fontsize=8)
    for x in ax:
        x.axvline(T, color=INK2, lw=1, ls=(0, (4, 3)))
    ax[0].annotate("loop seam: the bake repeats here", (T, ax[0].get_ylim()[1]), xytext=(6, -10), textcoords="offset points", color=INK2, fontsize=9)
    ax[-1].set_xlabel("time (s), two passes of the baked loop")
    fig.suptitle(f"Reed tips over two loops ({meta['season']}, mean wind {meta['U']} m/s, {T:.0f} s loop at {fps:.0f} fps)", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, name + "_tips.png"), dpi=110); plt.close(fig)

    # seam error
    study = os.path.join(OUT, f"seamstudy_{meta['season']}.json")
    rows = json.load(open(study)) if os.path.exists(study) else None
    fig, ax = plt.subplots(1, 2 if rows else 1, figsize=(10, 3.8), squeeze=False); ax = ax[0]
    sm = rep["seam"]; nx = sm["crossfade_frames"]
    ring = np.concatenate([X[-nx:], X[:2 * nx]])[:, :, -1, :2]
    st = np.sqrt((np.diff(ring, axis=0) ** 2).sum(-1).mean(-1)) * 1e3
    ax[0].plot(np.arange(-nx, 2 * nx - 1) + 0.5, st, color=BLUE, lw=2)
    ax[0].axvline(0, color=INK2, lw=1, ls=(0, (4, 3))); ax[0].axvspan(0, nx, color="#efefef", lw=0)
    ax[0].set_ylim(0, None); ax[0].set_xlabel("frame of the loop (the seam is between the last frame and frame 0)"); ax[0].set_ylabel("RMS tip step per frame (mm)")
    ax[0].set_title(f"Tip motion per frame across the seam (grey: crossfade)\nplain-cut seam error {sm['seam_plain_cut_rms_m'] * 1e3:.3f} mm RMS = {sm['seam_plain_cut_over_frame_step'] * 100:.2f} % of one frame's motion", loc="left", fontsize=10)
    if rows:
        w = [r["warm"] for r in rows]
        ax[1].plot(w, [r["seam_plain_cut_rms_m"] * 1e3 for r in rows], color=BLUE, lw=2, marker="o", ms=8, label="RMS over stems")
        ax[1].plot(w, [r["seam_plain_cut_max_m"] * 1e3 for r in rows], color=ORANGE, lw=2, marker="o", ms=8, label="worst stem")
        ax[1].set_yscale("log"); ax[1].set_xscale("log", base=2); ax[1].set_xticks(w); ax[1].set_xticklabels([f"{x:g}" for x in w])
        ax[1].set_xlabel("warm-up before the recorded loop (s)"); ax[1].set_ylabel("tip mismatch one period apart (mm)")
        ax[1].set_title("Seam error of a plain cut against warm-up length\n(500 stems, 16 s loop)", loc="left", fontsize=10); ax[1].legend(frameon=False, fontsize=9)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, name + "_seam.png"), dpi=110); plt.close(fig)


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "reed_loop_july"
    d, meta, X, wind = load(name)
    plots(name, d, meta, X, wind)
    print("side gif MB", side_gif(name, d, meta, X, wind))
    if "reed" in name:
        print("camera gif MB", camera_gif(name, d, meta, X, wind))
