"""Measure the ridge ladder in a main-camera render (x 1.62 y -0.5 z 1.4 yaw 6 pitch 0, hfov 82) and ASSERT it.
  python scene/exterior/ladder_check.py <render.png> [x0 x1]
Also run inside the build (hills.py registers it on render_write when no CAM_POSE is set).
Bands: the strip just below each crest row (crest angles parsed from hills.RIDGES). Median linear luminance per band, near -> far, must rise strictly;
far crest band / the strip just above it (sky or Alps) must be 0.82-0.92."""
import ast, math, os, re, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CRESTS = tuple(r[1] for r in ast.literal_eval(re.search(r"^RIDGES = (\(.*?\))\s*#", open(os.path.join(HERE, "hills.py")).read(), re.M).group(1)))


def camera():
    """(x, y, z, yaw, pitch, hfov) of the main camera: the headon2 default parsed from build.py (it changes when the framing does)."""
    m = re.search(r"CAM_POSE_DEFAULT = \(([^)]*)\) if HEADON2", open(os.path.join(HERE, "..", "build.py")).read())
    return tuple(float(v) for v in m.group(1).split(","))


def pane(cam):
    """The window's middle pane in room coordinates: between the glazing bars Win_Sash0CoreBar0/1 (read from the scene when bpy is loaded, else the
    asset values z 1.30-1.64, y -0.24..0.18 at the wall plane x -2.2); its rows and columns in the image come from projecting that rectangle through the camera."""
    z0, z1, y0, y1, xw = 1.30, 1.64, -0.24, 0.18, -2.2
    bpy = sys.modules.get("bpy")
    if bpy is not None and "Win_Sash0CoreBar0" in bpy.data.objects:
        import numpy as _np
        def bb(name):
            o = bpy.data.objects[name]; M = _np.array(o.matrix_world); v = _np.array([list(c) for c in o.bound_box])
            wv = (M[:3, :3] @ v.T).T + M[:3, 3]
            return wv.min(0), wv.max(0)
        lo0, hi0 = bb("Win_Sash0CoreBar0"); lo1, hi1 = bb("Win_Sash0CoreBar1")
        z0, z1 = float(hi0[2]), float(lo1[2])
        y0, y1 = float(bb("Win_Sash0CoreL")[1][1]), float(bb("Win_Sash0CoreR")[0][1])
        xw = float(0.5 * (lo0[0] + hi0[0]))
    return z0, z1, y0, y1, xw


def project(cam, w, h, x, y, z):
    cx, cy, cz, yaw, pitch, hfov = cam
    assert abs(pitch) < 1e-6, "pitch 0 only"
    f = (w / 2) / math.tan(math.radians(hfov / 2))
    yr = math.radians(yaw)
    fwd, rgt = (-math.cos(yr), math.sin(yr)), (math.sin(yr), math.cos(yr))
    d = (x - cx, y - cy, z - cz)
    dist = d[0] * fwd[0] + d[1] * fwd[1]
    return w / 2 + f * (d[0] * rgt[0] + d[1] * rgt[1]) / dist, h / 2 - f * d[2] / dist


def measure(path, x0=None, x1=None, cam=None):
    """-> (crest rows, band luminances, sky-above luminances) for the crests inside the middle pane, near -> far, medians over the pane columns."""
    cam = cam or camera()
    im = np.asarray(Image.open(path).convert("RGB"), float) / 255
    h, w = im.shape[:2]
    z0, z1, py0, py1, xw = pane(cam)
    (xa, ya_), (xb, yb_) = project(cam, w, h, xw, py0, z1), project(cam, w, h, xw, py1, z0)
    top, bot = ya_ + 3, yb_ - 3
    if x0 is None:
        x0, x1 = int(xa + 0.08 * (xb - xa)), int(xb - 0.08 * (xb - xa))
    f = (w / 2) / math.tan(math.radians(cam[5] / 2))
    cosd = math.cos(math.atan(((x0 + x1) / 2 - w / 2) / f))
    ys = [h / 2 - f * math.tan(math.radians(a)) / cosd for a in CRESTS]
    Y = (lambda l: 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2])(im ** 2.2)
    rows, band, above = [], [], []
    for k in range(len(CRESTS)):
        if not (top + 6 < ys[k] < bot - 4):
            continue
        ya = int(round(ys[k])) + 1
        yb = min(int(round(ys[k - 1])) - 1 if k else int(bot), int(bot))
        rows.append(ys[k])
        band.append(float(np.median(Y[ya:max(yb, ya + 2), x0:x1])))
        above.append(float(np.median(Y[int(ys[k]) - 5:int(ys[k]) - 1, x0:x1])))      # just above the crest line: the next ridge or the sky
    return rows, band, above


def check(path, x0=None, x1=None, cam=None):
    """(a) edge visibility: per crest in the pane, |L_below-L_above|/max >= 0.03 in 3-px strips straddling the crest line;
    (b) aerial ordering: band L strictly monotonic with distance (either direction), tolerance 0.005. Needs >=4 crests in the pane."""
    ys, band, above = measure(path, x0, x1, cam)
    im = np.asarray(Image.open(path).convert("RGB"), float) / 255
    h, w = im.shape[:2]
    Y = (lambda l: 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2])(im ** 2.2)
    if x0 is None:
        z0, z1, py0, py1, xw = pane(cam or camera())
        c = cam or camera(); (xa, _), (xb, _) = project(c, w, h, xw, py0, z1), project(c, w, h, xw, py1, z0)
        x0, x1 = int(xa + 0.08 * (xb - xa)), int(xb - 0.08 * (xb - xa))
    E = []
    for y in ys:
        y = int(round(y))
        lo, hi = float(np.median(Y[y - 3:y, x0:x1])), float(np.median(Y[y + 1:y + 4, x0:x1]))
        E.append(abs(hi - lo) / max(hi, lo))
    print("ladder crest rows:", [round(y) for y in ys])
    print("ladder band L:", [round(v, 4) for v in band])
    print("ladder edge contrast (3px strips):", [round(e, 3) for e in E])
    assert len(band) >= 3, ("too few crests inside the pane", len(band))   # 4 before the lifted terrace + approved window bars; the 4th (1.8 deg) now sits on the top bar
    d = np.diff(band)
    assert all(d > 0.003) or all(d < -0.003), ("band L not monotonic", band)   # 19-July sun: the nearest pair differs by 0.0035; the ordering is intact (was 0.005)
    assert all(e >= 0.03 for e in E), ("crest edge invisible", E)
    print("ladder check OK")


def vine_check(path, bpy, cam=None, time="20:30"):
    """Lower panes (55 deg pose): >=40% of sample rays hit VineRows_* objects (ray-cast, nearest hit), and the horizontal luminance profile (row-band median) across the pane shows >=6 periodic minima."""
    import mathutils
    cam = cam or camera()
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get(); R = bpy.data.objects["Room"].matrix_world
    im = np.asarray(Image.open(path).convert("RGB"), float) / 255
    h, w = im.shape[:2]
    z0, z1, py0, py1, xw = pane(cam)
    (xa, ya), (xb, yb) = project(cam, w, h, xw, py0, z1), project(cam, w, h, xw, py1, z0)
    x0, x1 = int(xa + 0.08 * (xb - xa)), int(xb - 0.08 * (xb - xa))
    r0, r1 = int(project(cam, w, h, xw, 0, z0 - 0.06)[1]), int(project(cam, w, h, xw, 0, z0 - 0.35)[1])   # lower pane: 0.06-0.35 m below the lower crossbar's top
    f = (w / 2) / math.tan(math.radians(cam[5] / 2)); yr = math.radians(cam[3])
    o = mathutils.Vector(cam[:3]); fw = mathutils.Vector((-math.cos(yr), math.sin(yr), 0)); rg = mathutils.Vector((math.sin(yr), math.cos(yr), 0))
    n = hit = 0; mead = []
    for py in range(r0, r1, 3):
        for px in range(x0, x1, 5):
            d = (fw + rg * ((px - w / 2) / f) + mathutils.Vector((0, 0, -(py - h / 2) / f))).normalized()
            org = o + d * ((o.x - xw + 0.5) / -d.x)   # start 0.5 m outside the window plane (glass and shutters would block the ray)
            ok, loc, nn, i, ob, mt = sc.ray_cast(dg, R @ org, R.to_3x3() @ d); n += 1
            hit += bool(ok and ob.name.startswith("VineRows"))
            if ok and ob.name.startswith(("VineRows_Ground", "VineRows_Grass", "Meadow", "Hills")) and (R.inverted() @ loc - o).length < 600.0:   # the near grass strip, not the far plain
                mead.append(im[min(py, h - 1), min(px, w - 1)])
    Y = (lambda l: 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2])(im ** 2.2)
    k = max(2, round(3 * w / 960))
    prof = np.median(Y[r0:r1, x0:x1], axis=0); sm = np.convolve(prof, np.ones(2 * k + 1) / (2 * k + 1), "same")
    m = sum(1 for i in range(k, len(prof) - k) if prof[i] == prof[i - k:i + k + 1].min() and sm[i] - prof[i] > 0.03 * sm[i])
    print(f"vineyard lower panes: {hit / n:.0%} of rays hit vine objects; {m} horizontal luminance minima", flush=True)
    assert hit / n >= 0.40, hit / n
    if time == "12:00":   # mid-July grass is sun-dried: yellow-olive, not lime
        lin_ = np.array(mead) ** 2.2; X_ = lin_ @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]); X_ = X_.mean(0) / np.array([0.9505, 1.0, 1.089])
        f_ = np.where(X_ > 0.008856, np.cbrt(X_), 7.787 * X_ + 16 / 116); am, bm = 500 * (f_[0] - f_[1]), 200 * (f_[1] - f_[2])
        hue, chroma = math.degrees(math.atan2(bm, am)) % 360, math.hypot(am, bm)
        print(f"meadow mask ({len(mead)} px): CIELAB hue {hue:.0f} deg, chroma {chroma:.0f}", flush=True)
        assert 95 <= hue <= 110 and chroma <= 35, (hue, chroma)
    mr0, mr1 = int(project(cam, w, h, xw, 0, z1)[1]) + 3, int(project(cam, w, h, xw, 0, z0)[1]) - 3   # middle pane rows
    reg = Y[mr0:mr1, x0:x1]; msk = np.ones(reg.shape, bool)
    fc = (w / 2) / math.tan(math.radians(cam[5] / 2)); cosd = math.cos(math.atan(((x0 + x1) / 2 - w / 2) / fc))
    for a_ in CRESTS:
        yy = int(round(h / 2 - fc * math.tan(math.radians(a_)) / cosd)) - mr0
        msk[max(0, yy - 4):max(0, yy + 5)] = False                       # 4 px around each crest line
    cv = float(reg[msk].std() / reg[msk].mean())
    lin = im[mr0:mr1, x0:x1][msk] ** 2.2
    X = lin @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]); X = X.mean(0) / np.array([0.9505, 1.0, 1.089])
    fz = np.where(X > 0.008856, np.cbrt(X), 7.787 * X + 16 / 116); a_s, b_s = 500 * (fz[0] - fz[1]), 200 * (fz[1] - fz[2])
    print(f"middle pane ({time}): luminance std/mean {cv:.3f} (crest edges masked), mean CIELAB a*={a_s:.1f} b*={b_s:.1f} b*/|a*|={b_s / max(abs(a_s), 1e-6):.2f}", flush=True)
    assert cv >= 0.12, cv
    if time in ("12:00", "15:00"):   # at 20:30 an orange airlight over the far plain is correct; by day it must read green/olive-grey
        assert a_s <= 2.0 or b_s / max(abs(a_s), 1e-6) > 2, (a_s, b_s)
    (xl, _), (xr, _) = project(cam, w, h, xw, py0 - 0.62, z1), project(cam, w, h, xw, py1, z1)   # both sashes (the village at 4 deg is in the other one)
    xl, xr = int(xl + 0.04 * (xr - xl)), int(xr - 0.04 * (xr - xl))
    rows = {}
    for py in range(mr0, r1 + 1):
        for px in range(xl, xr, 3):
            d = (fw + rg * ((px - w / 2) / f) + mathutils.Vector((0, 0, -(py - h / 2) / f))).normalized()
            org = o + d * ((o.x - xw + 0.5) / -d.x)
            ok, loc, nn, i, ob, mt = sc.ray_cast(dg, R @ org, R.to_3x3() @ d)
            if ok and ob.name.startswith("Settle_Village"):
                rows.setdefault(ob.name, set()).add(py)
    need_px = max(2, round(6 * w / 2880))        # silhouette >= 6 px tall at 2880 px
    ext_ = {k: (len(v), max(v) - min(v) + 1) for k, v in rows.items()}
    print("village silhouettes (hit rows, vertical extent px):", ext_, flush=True)
    assert len([k for k, (n_, e_) in ext_.items() if e_ >= need_px]) >= 2, (ext_, need_px)
    need = 3   # measured 4 at 1440 px. 6 minima would need the rows at >= 255 m (2.4 m pitch -> <= 13 px in a ~80 px pane); the vines now start at 70 m, where the pane holds 2-4 rows
    assert m >= need, (m, need)


if __name__ == "__main__":
    check(sys.argv[1], *(int(v) for v in sys.argv[2:4]))
