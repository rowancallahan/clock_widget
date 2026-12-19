# Measures the screenshots of live/test_app.js and asserts. Hand angles come from the pixels only: (1) axis method: the hand's difference to
# the no-hands screenshot, mapped into its own dial plane (inverse homography), the ray through the pivot that collects most of it, refined
# by a principal axis; (2) template: the Blender-rendered sprites (known angles) turned in their dial plane until they reproduce the
# screenshot best. (2) is the reading; (1) only picks its candidates and must agree within 5 deg.
# usage: python3 test_measure.py WEBDIR SHOTDIR
import json, math, sys, os
import numpy as np
from PIL import Image
web, sd = sys.argv[1:3]; M = json.load(open(f"{web}/sprites/meta.json")); R = json.load(open(f"{sd}/shots.json")); spr = os.path.join(os.path.dirname(os.path.abspath(web)), "sprites")
img = lambda f: np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
ref = img(f"{sd}/ref_nohands.png") if os.path.exists(f"{sd}/ref_nohands.png") else None; W_, H_ = M["W"], M["H"]   # contrast-only runs: no global ref
wrap = lambda a: (a + 180) % 360 - 180


def measure(im, k):
    """clock angle (deg) of the hand/pendulum in im, from |im - ref| only: in its own dial plane (inverse homography), the ray from the pivot
    that collects most difference (0.25 deg steps; robust to the sprites' scattered crop noise), refined by the principal axis of the
    pixels within 2 px of that ray."""
    L = M["layers"][k]; Hi = np.linalg.inv(np.array(L["H"])); d = np.abs(im - ref).sum(2); w = np.clip((d - 6) / 30, 0, 1)   # only the part differs (same app); thin hands on the silvered ring are faint
    ys, xs = np.nonzero(w); assert len(xs) > 10, f"{k}: no hand pixels"
    q = Hi @ np.stack([xs + 0.5, ys + 0.5, np.ones(len(xs))]); u, v = q[0] / q[2], q[1] / q[2]; wt = w[ys, xs]
    px1 = np.linalg.norm((Hi @ [L["pivot"][0] + 1, L["pivot"][1], 1])[:2] / (Hi @ [L["pivot"][0] + 1, L["pivot"][1], 1])[2])   # plane units per pixel
    th = np.radians(np.arange(0, 360, 0.25))[:, None]; along = u * np.sin(th) + v * np.cos(th); perp = np.abs(u * np.cos(th) - v * np.sin(th))
    sc = (np.exp(-(perp / (1.2 * px1)) ** 2) * wt).sum(1); t0 = th[np.argmax(sc[:720] + sc[720:]), 0]   # the line through the pivot
    near = np.abs(u * np.cos(t0) - v * np.sin(t0)) < 2 * px1; u, v, wt = u[near], v[near], wt[near]
    occ = set(np.round((u * np.sin(t0) + v * np.cos(t0)) / px1).astype(int).tolist())   # 1-px bins along the line holding hand pixels
    def reach(sg):   # contiguous extent from the pivot (gaps <= 4 px, thin rods): the hand, not isolated crop speckle further out
        r, gap = 0, 0
        for i in range(1, 400):
            gap = 0 if sg * i in occ else gap + 1
            if gap > 4: return r
            r = i if not gap else r
        return r
    if (reach(-1) > reach(1)) if k != "pendulum" else (math.cos(t0) > 0): t0 += math.pi   # orient to the tip: the longer side (the pendulum hangs down)
    sxx, syy, sxy = (wt * u * u).sum(), (wt * v * v).sum(), (wt * u * v).sum(); t = 0.5 * math.atan2(2 * sxy, sxx - syy)
    dx, dy = math.cos(t), math.sin(t)
    if dx * math.sin(t0) + dy * math.cos(t0) < 0: dx, dy = -dx, -dy
    return math.degrees(math.atan2(dx, dy)) % 360


FR = {}
for k, L in M["layers"].items():
    st = np.asarray(Image.open(f"{web}/sprites/{k}.png")).astype(np.float64); n = len(L["angles"]); fw = st.shape[1] // n
    FR[k] = [st[:, i * fw:(i + 1) * fw] for i in range(n)]


LAST = {}


def template(im, k, raw, with_mask=False):
    """clock angle shown in im, by matching: Blender sprite i (known angle a_i) turned by d in its own dial plane (exact homography warp,
    bilinear) over the no-hands frame; best (i, d) minimises the mean |difference| over the part's region. raw (axis method) picks candidates."""
    L = M["layers"][k]; Hm = np.array(L["H"]); Hi = np.linalg.inv(Hm); a = np.array(L["angles"], float); x0, y0, x1, y1 = L["box"]
    step = a[1] - a[0] if k == "pendulum" else 360 / len(a); pad = 12
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W_, x1 + pad), min(H_, y1 + pad)
    yy, xx = np.mgrid[Y0:Y1, X0:X1] + 0.5; R = ref[Y0:Y1, X0:X1]; T = im[Y0:Y1, X0:X1]
    def comp(i, d):
        c, s_ = math.cos(math.radians(-d)), math.sin(math.radians(-d)); P = Hm @ np.array([[c, s_, 0], [-s_, c, 0], [0, 0, 1]]) @ Hi   # screen -> sprite
        q = [P[j, 0] * xx + P[j, 1] * yy + P[j, 2] for j in range(3)]; sx, sy = q[0] / q[2] - x0 - 0.5, q[1] / q[2] - y0 - 0.5
        f = FR[k][i]; h, w = f.shape[:2]; ok = (sx >= 0) & (sy >= 0) & (sx < w - 1) & (sy < h - 1)
        ix, iy = np.clip(sx.astype(int), 0, w - 2), np.clip(sy.astype(int), 0, h - 2); fx, fy = (sx - ix)[..., None], (sy - iy)[..., None]
        fp = np.concatenate([f[..., :3] * f[..., 3:] / 255, f[..., 3:]], -1)   # premultiplied, like the canvas' bilinear drawImage
        v = fp[iy, ix] * (1 - fx) * (1 - fy) + fp[iy, ix + 1] * fx * (1 - fy) + fp[iy + 1, ix] * (1 - fx) * fy + fp[iy + 1, ix + 1] * fx * fy
        al = np.where(ok, v[..., 3] / 255, 0)[..., None]; LAST["al"] = al; return np.abs(R * (1 - al) + np.where(ok[..., None], v[..., :3], 0) - T).mean()
    x = wrap(raw - 180) if k == "pendulum" else raw
    cand = [i for i in range(len(a)) if abs(wrap(a[i] - x)) <= 1.5 * step]; assert cand, (k, raw)
    best = min((comp(i, d), i, d) for i in cand for d in np.arange(-step / 2 - 0.3, step / 2 + 0.31, 0.1))
    best = min((comp(best[1], d), best[1], d) for d in np.arange(best[2] - 0.1, best[2] + 0.101, 0.01))
    ang = a[best[1]] + best[2]; ang = (180 + ang) % 360 if k == "pendulum" else ang % 360
    if not with_mask: return ang
    comp(best[1], best[2]); return ang, LAST["al"][..., 0], (X0, Y0, X1, Y1)


def contrast():   # hand vs dial contrast on the composite (real light, sample meetings): display luminance of the hand's solid pixels vs the same pixels without it
    global ref
    lumd = lambda a: (a / 255) @ [0.2126, 0.7152, 0.0722]
    for s in [s for s in R["shots"] if s["kind"] == "contrast"]:
        k = s["layer"]; im, rf = img(s["file"]), img(s["ref"]); ref_ = ref; ref = rf   # this shot's own no-hands frame (same time, light, meetings)
        ang, al, (X0, Y0, X1, Y1) = template(im, k, measure(im, k), True); ref = ref_
        sol = al > 0.9; c = np.abs(lumd(im[Y0:Y1, X0:X1]) - lumd(rf[Y0:Y1, X0:X1]))[sol]
        print(f"contrast {s['local']} {k:6s}: hand vs dial behind it {c.mean():.3f} mean display luminance over {sol.sum()} solid px (10th pct {np.percentile(c, 10):.3f})")
        assert sol.sum() > 10 and c.mean() >= 0.15, f"{k} at {s['local']}: hand contrast {c.mean():.3f} < 0.15"


if os.environ.get("ONLY") == "contrast": contrast(); print("contrast test ok"); sys.exit(0)   # suite.sh --contrast-only
def palette():   # readability: each meeting colour vs the bare dial, in 4 radial zones of the band, colour distance (display RGB / 255) >= 0.12, at every light shot
  PA = {s["name"]: s for s in R["shots"] if s["kind"] == "palette"}
  if not PA or W_ < 1000: return
  x0, y0, x1, y1 = M["dial"]["box"]; Hi = np.linalg.inv(np.array(M["dial"]["H"]))
  yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5; q = [Hi[i, 0] * xx + Hi[i, 1] * yy + Hi[i, 2] for i in range(3)]; u, v = q[0] / q[2], q[1] / q[2]
  r, th = np.hypot(u, v), np.degrees(np.arctan2(u, v)) % 360; r0, r1 = M["dial"]["r0"], M["dial"]["r1"]
  lights = sorted({s["light"] for s in PA.values()}); assert lights, "palette shots without a light"; worst = []
  for lt in lights:
    n = lt.replace(":", ""); son = PA[f"palette_on_{n}"]; dd = np.linalg.norm(img(son["file"]) - img(PA[f"palette_off_{n}"]["file"]), axis=2)[y0:y1, x0:x1] / 255
    for i, c in enumerate(son["pal"]):
      a0 = ((8 + i) % 12) * 30; z = []
      for j in range(4):
        m = (((th - a0 - 3) % 360) < 24) & (r > r0 + (r1 - r0) * (j + 0.15) / 4) & (r < r0 + (r1 - r0) * (j + 0.85) / 4)   # inside the wedge, off its edges
        z.append(dd[m].mean())
      worst.append((min(z), c, lt)); print(f"palette {lt} {c}: colour distance to the bare dial by radial zone (inner..outer) " + " ".join(f"{x:.3f}" for x in z))
  w = min(worst); assert w[0] >= 0.12, f"meeting colour {w[1]} only {w[0]:.3f} from the bare dial at light {w[2]} somewhere in the band (min 0.12)"


if os.environ.get("ONLY") == "palette": palette(); print("palette test ok"); sys.exit(0)   # TEST_ONLY=palette shots
# .ics: the sector lands in the 09:00-10:00 wedge (270-300 deg) and nowhere else
on, off = (img(next(s["file"] for s in R["shots"] if s["name"] == n)) for n in ("ics_on", "ics_off"))
ys, xs = np.nonzero(np.abs(on - off).max(2) > 12); Hi = np.linalg.inv(np.array(M["dial"]["H"])); q = Hi @ np.stack([xs + 0.5, ys + 0.5, np.ones(len(xs))])
th = np.degrees(np.arctan2(q[0] / q[2], q[1] / q[2])) % 360; inw = ((th > 268) & (th < 302)).mean()
print(f"ics: {len(xs)} px changed by the .ics event, {inw:.1%} of them in the 09:00-10:00 wedge")
assert len(xs) > (20 if W_ >= 1000 else 3) and inw > 0.9, "ics event sector misplaced"
PO = {s["name"]: s for s in R["shots"] if s["kind"] == "pomo"}
if PO:   # Pomodoro (minute scale): wedge angles from the drawn coverage mask vs the minute hand and the end minute; meetings untouched elsewhere
    from zoneinfo import ZoneInfo; import datetime as dt
    def mdeg(ms):   # minute scale: the minute hand's angle at ms (6 deg per minute)
        d = dt.datetime.fromtimestamp(ms / 1000, ZoneInfo("Europe/Rome")); return (d.minute + (d.second + d.microsecond / 1e6) / 60) * 6
    Hi = np.linalg.inv(np.array(M["dial"]["H"]))
    def wedge(st):   # drawn coverage mask -> (a0, a1): each edge angle = centre of the angles whose 4x4-subsample rasterisation reproduces the mask there
        x0, y0, x1, y1 = st["pomo"]["box"]; w, h = x1 - x0, y1 - y0; m = np.array(st["mask"]).reshape(h, w); R0, R1 = st["pomo"]["r"], M["dial"]["r1"]
        yy, xx = np.mgrid[0:h, 0:w]; TH, RB = [], []
        for k in range(16):   # the page's subsample positions
            X_, Y_ = x0 + xx + (k % 4 + 0.5) / 4, y0 + yy + (k // 4 + 0.5) / 4; q = [Hi[i, 0] * X_ + Hi[i, 1] * Y_ + Hi[i, 2] for i in range(3)]
            u, v = q[0] / q[2], q[1] / q[2]; TH.append(np.degrees(np.arctan2(u, v)) % 360); RB.append((np.hypot(u, v) >= R0) & (np.hypot(u, v) < R1))
        TH, RB = np.stack(TH, -1), np.stack(RB, -1); a_, s_ = st["pomo"]["a0"], st["pomo"]["span"]   # the page's numbers: only to pick the search windows
        def fit(edge):
            near = (np.abs(wrap(TH - edge)) < 2).any(-1) & RB.any(-1); best = []
            for c in np.arange(edge - 1, edge + 1, 0.002):
                lo, sp = (c, a_ + s_ - c) if edge == a_ else (a_, c - a_)
                mod = (RB & (((TH - lo) % 360) < sp)).mean(-1); e = np.abs(mod - m)[near].max()
                best.append((e, c))
            emin = min(b[0] for b in best); cs = [c for e, c in best if e <= emin + 1e-9]
            assert emin < 1e-6, f"no edge angle reproduces the drawn mask (max diff {emin})"
            return (min(cs) + max(cs)) / 2
        return fit(a_), fit(a_ + s_), m, (x0, y0, x1, y1)
    on = PO["pomo_on"]
    for nm in ("pomo_on", "pomo_on36"):
        st = PO[nm]["state"]; a0, a1, _, _ = wedge(st); w0, w1 = mdeg(st["pomo"]["at"]), mdeg(PO[nm]["end"])
        print(f"pomodoro {nm}: drawn edges {a0 % 360:.3f}..{a1 % 360:.3f} deg (span {a1 - a0:.2f}), minute hand {w0:.3f}, end minute {w1:.3f}: errors {abs(wrap(a0 - w0)):.3f} / {abs(wrap(a1 - w1)):.3f} deg")
        if W_ >= 1000: assert abs(wrap(a0 - w0)) < 0.1 and abs(wrap(a1 - w1)) < 0.1, "Pomodoro wedge angles"   # tiny: the band is ~1 px wide
    _, _, m, (x0, y0, x1, y1) = wedge(on["state"]); w, h = x1 - x0, y1 - y0
    off, onim = img(PO["pomo_off"]["file"]), img(on["file"]); dil = np.pad(m > 0, 2)
    dil = np.any([dil[2 + dy:2 + dy + h, 2 + dx:2 + dx + w] for dy in range(-2, 3) for dx in range(-2, 3)], axis=0)   # mask grown by 2 px
    keep = np.ones(off.shape[:2], bool); keep[y0:y1, x0:x1] = ~dil
    d_out = np.abs(onim - off)[keep].max(); d_in = np.abs(onim - off)[y0:y1, x0:x1][m > 0.5].mean()
    print(f"pomodoro: on vs off outside the wedge max {d_out:.0f}/255 (meetings untouched), inside {d_in:.1f}/255 mean (drawn)")
    assert d_out <= 1 and (d_in > 3 or W_ < 1000), "Pomodoro changed pixels outside its wedge, or drew nothing"   # tiny: band ~1 px, its relight noise
    for a_, b_ in (("pomo_stopped", "pomo_off"), ("pomo_expired", "pomo_expired_ref")):
        dd = np.abs(img(PO[a_]["file"]) - img(PO[b_]["file"])).max(); print(f"pomodoro: {a_} vs {b_} max {dd:.0f}/255"); assert dd == 0, a_
SKS = [s for s in R["shots"] if s["kind"] == "spritekey"]
if SKS:   # each light key: the part in the app (key strip over that key's background) vs the key's own render of it, mean brightness in the part's mask
    lum = lambda a: a[..., :3] @ [0.2126, 0.7152, 0.0722]; KD = os.path.join(os.path.dirname(spr), "sprites_k")
    idx = {"hour": 12, "minute": 0, "second": 1, "pendulum": 0}   # 03:00:01.5: hour 90 deg, minute 0, second 6 deg, pendulum -amp
    for s in SKS:
        k, kn = s["layer"], s["key"]; x0, y0, x1, y1 = M["layers"][k]["box"]; kd = spr if kn == "1500" else f"{KD}/{kn}"
        ref_ = np.asarray(Image.open(f"{kd}/{k}_{idx[k]:03d}.png")).astype(np.float64); o15 = np.asarray(Image.open(f"{spr}/{k}_{idx[k]:03d}.png")).astype(np.float64)
        mk = ref_[..., 3] >= 250; app = img(s["file"])[y0:y0 + ref_.shape[0], x0:x0 + ref_.shape[1]]
        e, e15 = abs(lum(app)[mk].mean() - lum(ref_)[mk].mean()), abs(lum(o15)[mk].mean() - lum(ref_)[mk].mean())
        print(f"sprite key {kn} {k:8s}: app vs key render {e:.2f}/255 mean brightness in the mask ({mk.sum()} px); 15:00 sprite there would be off by {e15:.2f}")
        assert mk.sum() > 3 and e < 3.0, f"key {kn} {k}: sprite brightness off by {e:.2f}/255"
MS = [s for s in R["shots"] if s["kind"] == "movie"]
if MS:   # background = the movie frame at frame times, the linear-light blend between them, outside the dial box and the notes
    md = os.path.join(os.path.dirname(spr), "movie", "png8"); dec = lambda v: np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    enc = lambda v: np.where(v <= 0.0031308, v * 12.92, 1.055 * np.clip(v, 0, 1) ** (1 / 2.4) - 0.055)
    import base64, io
    jp = lambda n: np.asarray(Image.open(io.BytesIO(base64.b64decode(open(f"{web}/sprites/movie/{n}.js").read().split("base64,")[1].split("'")[0]))).convert("RGB")).astype(np.float64)
    fr = {f[6:10]: jp(f[6:10]) for f in os.listdir(md)}; mk = np.ones((H_, W_), bool)   # the packed (JPEG q95) frames: checks the crossfade itself
    for n in fr: print(f"movie frame {n}: packed JPEG vs png8 {np.abs(fr[n] - img(f'{md}/frame_{n}.png')).mean():.3f}/255 mean")
    for x0, y0, x1, y1 in (M["dial"]["box"], json.load(open(f"{spr}/notes/ref.json"))["box"]): mk[y0:y1, x0:x1] = False
    for s in MS:
        n = s["local"].replace(":", ""); ft = sorted(fr); tm = int(n[:2]) * 60 + int(n[2:]); mins = [int(f[:2]) * 60 + int(f[2:]) for f in ft]
        a = max(i for i in range(len(ft)) if mins[i] <= tm); b = (a + 1) % len(ft); w = (tm - mins[a]) / ((mins[b] - mins[a]) % 1440 or 1440)
        want = np.round(enc(dec(fr[ft[a]] / 255) * (1 - w) + dec(fr[ft[b]] / 255) * w) * 255); e = np.abs(img(s["file"]) - want)[mk].mean()
        print(f"movie background {s['local']}: frames {ft[a]}/{ft[b]} w {w:.3f}, app vs linear-light blend {e:.3f}/255 mean (outside dial box and notes)")
        assert e < 0.75, f"movie background at {s['local']} off by {e:.2f}/255"
if W_ < 1000:   # the tiny dry run: sprites and dial layers at ~1 spp are noise, the clock is ~15 px: nothing below is measurable
    print(f"tiny build ({W_} px wide): movie background and .ics checks only; hands, pendulum, sectors and notes not measured (use W >= 1440)")
    sys.exit(0)
fails, rows = [], []
for s in [s for s in R["shots"] if s["kind"] == "hand"]:
    h, m, sec = map(int, s["local"].split(":")); k = s["layer"]
    want = {"hour": (h % 12 + m / 60 + sec / 3600) * 30, "minute": (m + sec / 60) * 6, "second": sec * 6.0}[k]
    im = img(s["file"]); phi = measure(im, k); got = template(im, k, phi); e = abs(wrap(got - want))
    rows.append(f"  {k:6s} {s['local']} {s.get('note', ''):32s} true {want:8.3f}  measured {got:8.3f} (axis method {phi:8.3f})  err {e:.3f}")
    assert abs(wrap(phi - got)) < 5, "axis and template methods disagree: " + rows[-1]
    if e >= 0.25: fails.append(rows[-1])
print("hands (deg, clockwise from 12; tolerance 0.25):"); print("\n".join(rows))
# pendulum: angle series, sine fit (period, amplitude), continuity, phase vs the designed amp*sin(pi*t)
P = [s for s in R["shots"] if s["kind"] == "pend"]; t = np.array([s["t_ms"] for s in P]) / 1000.0
assert all(s["t_ms"] % 125 == 0 for s in P), "pendulum shots off the 125 ms frame grid: " + str([s["t_ms"] % 125 for s in P])
a = np.array([wrap(template(im, "pendulum", measure(im, "pendulum")) - 180) for im in (img(s["file"]) for s in P)]); tt = t - t[0]
best = min(((np.linalg.lstsq(np.c_[np.sin(2 * np.pi * tt / p), np.cos(2 * np.pi * tt / p)], a, rcond=None)[1].sum(), p) for p in np.arange(1.5, 2.5, 0.0005)))
p = best[1]; cs = np.linalg.lstsq(np.c_[np.sin(2 * np.pi * tt / p), np.cos(2 * np.pi * tt / p)], a, rcond=None)[0]; amp = math.hypot(*cs)
model = M["amp"] * np.sin(np.pi * t); dev = np.abs(a - model).max(); step = np.abs(np.diff(a)).max(); dt = np.median(np.diff(t)); lim = M["amp"] * math.pi * dt + 0.3
print(f"pendulum: period {p:.3f} s (design 2.000, seconds-beating), amplitude {amp:.2f} deg (design {M['amp']}), max |measured - amp*sin(pi t)| {dev:.3f} deg, "
      f"max step per {dt * 1000:.0f} ms {step:.2f} deg (continuous if <= {lim:.2f}), {len(a)} samples across {P[0]['t_ms']}..{P[-1]['t_ms']} ms (minute boundary inside)")
assert abs(p - 2.0) < 0.02 and abs(amp - M["amp"]) < 0.4 and dev < 0.5 and step <= lim, "pendulum"
# lit sectors: app composite vs the real render of the sample sectors (dial box), mean |diff| in /255
s = next(s for s in R["shots"] if s["kind"] == "sectors"); x0, y0, x1, y1 = s["box"]
app = img(s["file"])[y0:y1, x0:x1]; rr = img(f"{spr}/dial/test_ref.png"); assert rr.shape == app.shape, (rr.shape, app.shape)
sect = np.abs(rr - ref[y0:y1, x0:x1]).max(2) > 6; disc = np.asarray(Image.open(f"{spr}/dial/test_disc.png")) > 0; E = np.abs(app - rr)
e_all, e_s = E[disc].mean(), E[sect].mean()
print(f"sectors: app vs real sector render {e_all:.3f}/255 mean over the dial disc ({disc.sum()} px of the {x1 - x0}x{y1 - y0} box), {e_s:.3f}/255 on the {sect.sum()} sector pixels, {E.mean():.3f} over the whole box")
Image.fromarray(np.concatenate([rr, app, np.clip(np.abs(app - rr) * 8, 0, 255)], 1).astype(np.uint8)).save(f"{sd}/sectors_compare.png")
assert e_all < 2.0, f"sector composite differs by {e_all:.2f}/255 (max 2)"
# notes: ink of the app text vs ink of the NOTE_TEXT=1 render, subpixel shift by brute-force search
B = json.load(open(f"{spr}/notes/ref.json"))["box"]; x0, y0, x1, y1 = B
blank = img(next(s["file"] for s in R["shots"] if s["name"] == "notes_blank"))[y0:y1, x0:x1]
na = img(next(s["file"] for s in R["shots"] if s["name"] == "notes_app"))[y0:y1, x0:x1]; nr = img(f"{spr}/notes/ref.png")
def ink(x):   # darkening vs the blank notes, minus the median offset (the reference paper has no fibre tone: NOTE_TEXT=1 look)
    dd = (blank - x).mean(2); return np.clip(dd - np.median(dd) - 6, 0, None)
ia, ir = ink(na), ink(nr)
def shift(z, dx, dy):
    yy, xx = np.mgrid[0:z.shape[0], 0:z.shape[1]].astype(float); X, Y = np.clip(xx - dx, 0, z.shape[1] - 1.001), np.clip(yy - dy, 0, z.shape[0] - 1.001)
    i, j = X.astype(int), Y.astype(int); fx, fy = X - i, Y - j
    return z[j, i] * (1 - fx) * (1 - fy) + z[j, i + 1] * fx * (1 - fy) + z[j + 1, i] * (1 - fx) * fy + z[j + 1, i + 1] * fx * fy
ncc = lambda p, q: ((p - p.mean()) * (q - q.mean())).sum() / math.sqrt(((p - p.mean()) ** 2).sum() * ((q - q.mean()) ** 2).sum())
sc, dx, dy = max((ncc(shift(ia, dx, dy), ir), dx, dy) for dx in np.arange(-4, 4.01, 0.25) for dy in np.arange(-4, 4.01, 0.25))
print(f"notes: app ink vs NOTE_TEXT=1 render: best shift ({dx:+.2f}, {dy:+.2f}) px, |shift| {math.hypot(dx, dy):.2f} px, NCC {sc:.3f} (at 0: {ncc(ia, ir):.3f}), "
      f"ink mass app/render {ia.sum() / ir.sum():.2f}")
Image.fromarray(np.concatenate([nr, na, np.clip(255 - np.abs(ia - ir) * 4, 0, 255)[..., None].repeat(3, 2)], 1).astype(np.uint8)).save(f"{sd}/notes_compare.png")
assert math.hypot(dx, dy) < 2.0 and sc > 0.5, "notes placement"   # ink mass is not compared: NOTE_TEXT=1 paper renders darker (build.add_note_text writes the linear paper colour into an sRGB PNG)
if "cpu" in R:
    print(f"power: {R['cpu']['seconds_per_minute']:.2f} CPU s per minute (all Chromium processes), {R['cpu']['paints_per_minute']} repaints/min")
    assert R["cpu"]["seconds_per_minute"] < 3.0, "CPU budget 3 s/min"
assert not fails, "hand angles off:\n" + "\n".join(fails)
print("accuracy checks ok (hands, pendulum, sectors, notes, ics, Pomodoro); readability next")
palette(); contrast()   # design targets (meeting colours, hand contrast) last: a failing one does not hide the accuracy results
print("live app test ok")
