# Measures the screenshots of live/test_app.js and asserts. Hand angles come from the pixels only: the hand's difference to the no-hands
# screenshot, mapped into its own dial plane (inverse homography), principal axis through the pivot. Calibration: the same measurement on
# each Blender-rendered sprite at its known angle gives the bias of the method (the shadow); measured angles are corrected by it.
# usage: python3 test_measure.py WEBDIR SHOTDIR
import json, math, sys, os
import numpy as np
from PIL import Image
web, sd = sys.argv[1:3]; M = json.load(open(f"{web}/sprites/meta.json")); R = json.load(open(f"{sd}/shots.json")); spr = os.path.join(os.path.dirname(os.path.abspath(web)), "sprites")
img = lambda f: np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
ref = img(f"{sd}/ref_nohands.png"); H_, W_ = ref.shape[:2]; assert (W_, H_) == (M["W"], M["H"])
wrap = lambda a: (a + 180) % 360 - 180


def measure(im, k):
    """clock angle (deg) of the hand/pendulum in im: |im - ref| weights, plane coords, principal axis through the pivot (mass side)."""
    L = M["layers"][k]; Hi = np.linalg.inv(np.array(L["H"])); d = np.abs(im - ref).sum(2); w = np.clip((d - 9) / 60, 0, 1)
    ys, xs = np.nonzero(w); assert len(xs) > 10, f"{k}: no hand pixels"
    q = Hi @ np.stack([xs + 0.5, ys + 0.5, np.ones(len(xs))]); u, v = q[0] / q[2], q[1] / q[2]; wt = w[ys, xs]
    sxx, syy, sxy = (wt * u * u).sum(), (wt * v * v).sum(), (wt * u * v).sum(); t = 0.5 * math.atan2(2 * sxy, sxx - syy)
    dx, dy = math.cos(t), math.sin(t)
    if (wt * (u * dx + v * dy)).sum() < 0: dx, dy = -dx, -dy
    return math.degrees(math.atan2(dx, dy)) % 360


cal = {}
for k, L in M["layers"].items():   # the method on the raw sprites (no app involved): sprite i composited over the no-hands frame
    st = np.asarray(Image.open(f"{web}/sprites/{k}.png")).astype(np.float64)
    n = len(L["angles"]); fw = st.shape[1] // n; x0, y0, x1, y1 = L["box"]; b = []
    for i, a in enumerate(L["angles"]):
        f = st[:, i * fw:(i + 1) * fw]; al = f[..., 3:] / 255; im = ref.copy()
        im[y0:y1, x0:x1] = im[y0:y1, x0:x1] * (1 - al) + f[..., :3] * al
        want = (180 + a) % 360 if k == "pendulum" else a % 360; b.append(wrap(measure(im, k) - want))
    cal[k] = (np.array(L["angles"]), np.array(b)); print(f"calibration {k}: method bias on the sprites {np.mean(b):+.3f} deg mean, {np.abs(b).max():.3f} max")


def corrected(k, phi):
    a, b = cal[k]; x = wrap(phi - 180) if k == "pendulum" else phi
    if k == "pendulum": return phi - np.interp(x, a, b)
    xs = np.concatenate([a - 360, a, a + 360]); return phi - np.interp(x, xs, np.tile(b, 3))


fails, rows = [], []
for s in [s for s in R["shots"] if s["kind"] == "hand"]:
    h, m, sec = map(int, s["local"].split(":")); k = s["layer"]
    want = {"hour": (h % 12 + m / 60 + sec / 3600) * 30, "minute": (m + sec / 60) * 6, "second": sec * 6.0}[k]
    phi = measure(img(s["file"]), k); got = corrected(k, phi); e = abs(wrap(got - want))
    rows.append(f"  {k:6s} {s['local']} {s.get('note', ''):32s} true {want:8.3f}  measured {got:8.3f} (raw {phi:8.3f})  err {e:.3f}")
    if e >= 0.5: fails.append(rows[-1])
print("hands (deg, clockwise from 12; tolerance 0.5):"); print("\n".join(rows))
# pendulum: angle series, sine fit (period, amplitude), continuity, phase vs the designed amp*sin(pi*t)
P = [s for s in R["shots"] if s["kind"] == "pend"]; t = np.array([s["t_ms"] for s in P]) / 1000.0
a = np.array([wrap(corrected("pendulum", measure(img(s["file"]), "pendulum")) - 180) for s in P]); tt = t - t[0]
best = min(((np.linalg.lstsq(np.c_[np.sin(2 * np.pi * tt / p), np.cos(2 * np.pi * tt / p)], a, rcond=None)[1].sum(), p) for p in np.arange(1.5, 2.5, 0.0005)))
p = best[1]; cs = np.linalg.lstsq(np.c_[np.sin(2 * np.pi * tt / p), np.cos(2 * np.pi * tt / p)], a, rcond=None)[0]; amp = math.hypot(*cs)
model = M["amp"] * np.sin(np.pi * t); dev = np.abs(a - model).max(); step = np.abs(np.diff(a)).max(); lim = M["amp"] * math.pi * 0.1 + 0.3
print(f"pendulum: period {p:.3f} s (design 2.000, seconds-beating), amplitude {amp:.2f} deg (design {M['amp']}), max |measured - amp*sin(pi t)| {dev:.3f} deg, "
      f"max step per 0.1 s {step:.2f} deg (continuous if <= {lim:.2f}), {len(a)} samples across {P[0]['t_ms']}..{P[-1]['t_ms']} ms (minute boundary inside)")
assert abs(p - 2.0) < 0.02 and abs(amp - M["amp"]) < 0.4 and dev < 0.5 and step <= lim, "pendulum"
# lit sectors: app composite vs the real render of the sample sectors (dial box), mean |diff| in /255
s = next(s for s in R["shots"] if s["kind"] == "sectors"); x0, y0, x1, y1 = s["box"]
app = img(s["file"])[y0:y1, x0:x1]; rr = img(f"{spr}/dial/test_ref.png"); assert rr.shape == app.shape, (rr.shape, app.shape)
sect = np.abs(rr - ref[y0:y1, x0:x1]).max(2) > 6; e_all, e_s = np.abs(app - rr).mean(), np.abs(app - rr)[sect].mean()
print(f"sectors: app vs real sector render {e_all:.3f}/255 mean over the dial box ({x1 - x0}x{y1 - y0}), {e_s:.3f}/255 on the {sect.sum()} sector pixels")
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
assert math.hypot(dx, dy) < 2.0 and sc > 0.5 and 0.5 < ia.sum() / ir.sum() < 2.0, "notes placement"
if "cpu" in R:
    print(f"power: {R['cpu']['seconds_per_minute']:.2f} CPU s per minute (all Chromium processes), {R['cpu']['paints_per_minute']} repaints/min")
    assert R["cpu"]["seconds_per_minute"] < 3.0, "CPU budget 3 s/min"
assert not fails, "hand angles off:\n" + "\n".join(fails)
print("live app test ok")
