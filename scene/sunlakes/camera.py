"""Camera of the reference photo, solved against the DEM -> data/camera.json (+ data/skyline_ref.json).

    python scene/sunlakes/camera.py trace    # skyline + far shoreline traced from ref/Park_Lake_5145.jpg
    python scene/sunlakes/camera.py solve    # pose + focal length search, writes data/camera.json
    python scene/sunlakes/camera.py refine   # stage 3 only, from camera.json lat/lon (after moving terrain.ORIGIN)
    python scene/sunlakes/camera.py preview  # grey DEM render overlays + top-down map in out/terrain/

Model: pinhole, principal point at the image centre, 3:2 sensor 36 x 24 mm (full frame; the photo has no EXIF, so
only the 35 mm-equivalent focal length is known: focal_mm = f_px / 1280 * 36). The silhouette of the terrain seen
from P is the max-elevation curve el_max(az) (rays marched through terrain.sample, z includes curvature);
the far shoreline is the first land after water along each azimuth, at z = 0.
Each candidate position on the shore lawn (eye 1.6 m above ground) gets its best heading/pitch/roll/f by robust
least squares on the traced skyline and shoreline; the best position is then refined continuously.

camera.json (world frame of terrain.py: x east, y north, z above the lake surface, metres):
    position [x, y, z]; heading_deg (azimuth of the optical axis, clockwise from true north), pitch_deg (+up),
    roll_deg (+ = image rotated clockwise, i.e. camera rolled counter-clockwise about the view axis);
    blender_rotation_euler_xyz_deg (Blender camera object, XYZ Euler) = (90 + pitch, -roll, -heading);
    f_px at 1280 px width, focal_mm / sensor_mm (36 x 24), hfov_deg, vfov_deg; residual_px (RMS at 1280 width).
"""
import json, math, os, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import uniform_filter1d
from scipy.optimize import least_squares, minimize

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import terrain  # noqa: E402

REF = os.path.join(HERE, "ref", "Park_Lake_5145.jpg")
REFJSON = os.path.join(HERE, "data", "skyline_ref.json")
CAMJSON = os.path.join(HERE, "data", "camera.json")
OUTDIR = os.path.join(HERE, "out", "terrain")
W, H = 1280, 853
EYE = 1.6
SKY_X = (50, 1040)        # trunk at left, willow at right
SHORE_X = (620, 900)      # far shore clear of willows and of the dark cliff reflection (left of 600)
W_SHORE = 2.0             # shoreline points weigh more: they pin distance/height


# ---------------------------------------------------------------- trace
def trace():
    im = np.asarray(Image.open(REF).convert("RGB")).astype(float)
    assert im.shape[:2] == (H, W)
    ref = np.median(im[:, 900:1000], axis=1)          # clear-sky colour per row (columns 900-1000 are sky above y 330)
    ref[320:] = ref[320]
    sky = np.linalg.norm(im - ref[:, None, :], axis=2) < 22
    xs = np.arange(SKY_X[0], SKY_X[1] + 1)
    sky_y = [float(np.nonzero(sky[:360, x])[0][-1] + 1) for x in xs]       # lowest sky pixel: thin twigs do not count
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    water = uniform_filter1d(((b > 115) & (b - r > 18) & (b >= g)).astype(float), 5, axis=0, origin=-2) > 0.99
    xw = np.arange(SHORE_X[0], SHORE_X[1] + 1)
    shore_y = [float(np.nonzero(water[360:440, x])[0][0] + 360) for x in xw]
    d = {"image": "ref/Park_Lake_5145.jpg", "size": [W, H], "note": "pixel rows (y down) of the sky/terrain boundary and of the far water edge",
         "skyline": {"x": xs.tolist(), "y": sky_y}, "shoreline": {"x": xw.tolist(), "y": shore_y}}
    json.dump(d, open(REFJSON, "w"))
    print(REFJSON, len(xs), "skyline +", len(xw), "shoreline points")


# ---------------------------------------------------------------- horizon from the DEM
class Dem:
    def __init__(self):
        self.levels, self.meta = terrain.load()
        self.half = [(h.shape[0] - 1) / 2 * s for h, s in self.levels]

    def z(self, x, y):
        """Bilinear z; level chosen by Chebyshev distance from the origin (the rays start near it)."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        r = np.maximum(np.abs(x), np.abs(y))
        out = np.full(x.shape, np.nan)
        lo = 0.0
        for (h, s), half in zip(self.levels, self.half):
            m = (r >= lo) & (r < half - 2 * s)
            n = h.shape[0]
            fj, fi = x[m] / s + (n - 1) / 2, y[m] / s + (n - 1) / 2
            i0, j0 = np.floor(fi).astype(int), np.floor(fj).astype(int)
            ti, tj = fi - i0, fj - j0
            out[m] = h[i0, j0] * (1 - ti) * (1 - tj) + h[i0, j0 + 1] * (1 - ti) * tj + h[i0 + 1, j0] * ti * (1 - tj) + h[i0 + 1, j0 + 1] * ti * tj
            lo = half - 2 * s
        assert not np.isnan(out).any()
        return out


DIST = np.concatenate([np.arange(3.0, 400.0, 1.0), 400.0 * np.exp(np.arange(0, math.log(25000 / 400), 0.0025))])


def horizon(dem, P, az_deg):
    """-> el_max (rad) per azimuth, dist of the silhouette, el of the far shoreline (nan where none / hidden), its dist."""
    az = np.radians(az_deg)[:, None]
    X, Y = P[0] + np.sin(az) * DIST, P[1] + np.cos(az) * DIST
    Z = dem.z(X, Y)
    el = np.arctan2(Z - P[2], DIST)
    k = el.argmax(1)
    elmax, dsil = el.max(1), DIST[k]
    wet = Z <= terrain.WATER_EPS
    first_wet = np.where(wet.any(1), wet.argmax(1), -1)
    after = (~wet) & (np.arange(len(DIST))[None, :] > first_wet[:, None])
    far = np.where((first_wet >= 0) & after.any(1), after.argmax(1), -1)
    el_shore = np.full(len(az), np.nan)
    d_shore = np.full(len(az), np.nan)
    for i in np.nonzero(far > 0)[0]:
        e = math.atan2(0.0 - P[2], DIST[far[i]])
        if e >= el[i, :far[i]].max() - 1e-4:            # not hidden by the near bank
            el_shore[i], d_shore[i] = e, DIST[far[i]]
    return elmax, dsil, el_shore, d_shore


# ---------------------------------------------------------------- projection
def basis(heading, pitch, roll):
    h, p, r = np.radians([heading, pitch, roll])
    f = np.array([math.sin(h) * math.cos(p), math.cos(h) * math.cos(p), math.sin(p)])
    rt = np.array([math.cos(h), -math.sin(h), 0.0])
    up = np.cross(rt, f)
    rt, up = rt * math.cos(r) + up * math.sin(r), up * math.cos(r) - rt * math.sin(r)
    return f, rt, up


def project(az_deg, el, pose):
    heading, pitch, roll, fpx = pose
    f, rt, up = basis(heading, pitch, roll)
    a, e = np.radians(az_deg), np.asarray(el)
    d = np.stack([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)], -1)
    zc = d @ f
    zc = np.where(zc > 0.2, zc, np.nan)                 # behind / beside the camera: dropped
    return W / 2 + fpx * (d @ rt) / zc, H / 2 - fpx * (d @ up) / zc


def curve_at(u, v, xq):
    ok = np.isfinite(v) & np.isfinite(u)
    if ok.sum() < 2:
        return np.full(len(xq), np.nan), np.ones(len(xq), bool)
    u, v = u[ok], v[ok]
    o = np.argsort(u)
    u, v = u[o], v[o]
    out = np.interp(xq, u, v, left=np.nan, right=np.nan)
    gap = np.interp(xq, u[:-1], np.diff(u), left=1e9, right=1e9) > 6   # shoreline gaps (hidden) stay unmatched
    return out, gap


def residuals(pose, hz, ref):
    az, elmax, _, el_sh, _ = hz
    u, v = project(az, elmax, pose)
    ys, _ = curve_at(u, v, ref["sx"])
    us, vs = project(az, el_sh, pose)
    yw, gap = curve_at(us, vs, ref["wx"])
    rs = np.nan_to_num(ys - ref["sy"], nan=60.0)
    rw = np.where(gap | np.isnan(yw), 30.0, yw - ref["wy"])
    return np.concatenate([rs, W_SHORE * rw])


def load_ref():
    d = json.load(open(REFJSON))
    return {"sx": np.array(d["skyline"]["x"], float), "sy": np.array(d["skyline"]["y"], float),
            "wx": np.array(d["shoreline"]["x"], float), "wy": np.array(d["shoreline"]["y"], float)}


AZ360 = np.arange(0.0, 360.0, 0.1)


def az_around(heading):
    return heading + np.arange(-80.0, 80.0, 0.04)


def coarse(hz, ref):
    """All headings (2 deg) x focal lengths on a 0.1 deg horizon, pitch = median offset, roll 0: -> (score, heading, f, pitch)."""
    az, elmax, _, elsh, _ = hz
    sx, sy, wx, wy = ref["sx"][::4], ref["sy"][::4], ref["wx"][::4], ref["wy"][::4]
    best = (1e18,)
    for fpx in (800.0, 950.0, 1100.0, 1300.0, 1500.0, 1800.0, 2200.0):
        for hd in np.arange(0.0, 360.0, 2.0):
            pose = np.array([hd, 0.0, 0.0, fpx])
            u, v = project(az, elmax, pose)
            ys, _ = curve_at(u, v, sx)
            if np.isnan(ys).mean() > 0.2:
                continue
            off = np.nanmedian(ys - sy)
            rs = np.nan_to_num(ys - sy - off, nan=60.0)
            us, vs = project(az, elsh, pose)
            yw, gap = curve_at(us, vs, wx)
            rw = np.where(gap | np.isnan(yw), 30.0, yw - off - wy)
            c = np.sum(np.minimum(np.abs(rs), 40)) + W_SHORE * np.sum(np.minimum(np.abs(rw), 40))
            if c < best[0]:
                best = (c, hd, fpx, -math.degrees(math.atan(off / fpx)))
    return best


def fit_pose(dem, xy, ref, init):
    P = np.array([xy[0], xy[1], float(dem.z(np.array([xy[0]]), np.array([xy[1]]))[0]) + EYE])
    az = az_around(init[0])
    hz = (az, *horizon(dem, P, az))
    s = least_squares(residuals, init, args=(hz, ref), loss="soft_l1", f_scale=3.0, x_scale=[0.5, 0.2, 0.2, 50])
    r = residuals(s.x, hz, ref)
    return s.x, float(np.sqrt(np.mean(r[: len(ref['sx'])] ** 2))), float(np.sqrt(np.mean((r[len(ref['sx']):] / W_SHORE) ** 2))), s.cost, P, hz


def solve():
    """Stage 1: every lawn/shore cell (40 m grid, +-1500 m, 0.3-10 m above the lake, within 100 m of water), every
    heading: coarse skyline + shoreline score. Stage 2: full least squares (heading, pitch, roll, f) at the best 25.
    Stage 3: Nelder-Mead on the position of the best one."""
    dem, ref = Dem(), load_ref()
    g = np.arange(-1500, 1501, 40.0)
    X, Y = np.meshgrid(g, g)
    Z = dem.z(X, Y)
    near = np.zeros_like(Z, bool)
    wet = Z <= terrain.WATER_EPS
    for dx in range(-4, 5):
        for dy in range(-4, 5):
            if dx * dx + dy * dy <= 16:
                near |= np.roll(np.roll(wet, dy, 0), dx, 1)
    m = (Z > 0.3) & (Z < 10) & near
    cand = np.c_[X[m], Y[m]]
    print(len(cand), "candidate positions", flush=True)
    co = []
    for i, xy in enumerate(cand):
        P = np.array([xy[0], xy[1], float(dem.z(xy[:1], xy[1:])[0]) + EYE])
        b = coarse((AZ360, *horizon(dem, P, AZ360)), ref)
        co.append((b[0], xy, np.array([b[1], b[3], 0.0, b[2]])))
        if i % 25 == 0:
            print(f"{i:4d}/{len(cand)} xy {xy} score {b[0]:8.0f} heading {b[1]:.0f} f {b[2]:.0f}", flush=True)
    co.sort(key=lambda t: t[0])
    json.dump([[float(c), xy.tolist(), p.tolist()] for c, xy, p in co], open(os.path.join(OUTDIR, "search_coarse.json"), "w"))
    res = []
    for c, xy, init in co[:25]:
        pose, rms_s, rms_w, cost, P, _ = fit_pose(dem, xy, ref, init)
        res.append((cost, xy, pose, rms_s, rms_w))
        print(f"fit xy {xy} coarse {c:8.0f} cost {cost:9.1f} sky {rms_s:6.2f} shore {rms_w:6.2f} pose {np.round(pose, 2)}", flush=True)
    res.sort(key=lambda t: t[0])
    json.dump([[float(c), xy.tolist(), p.tolist(), s, w, list(terrain.enu_to_ll(*xy))] for c, xy, p, s, w in res], open(os.path.join(OUTDIR, "search.json"), "w"))
    refine(dem, ref, res[0][1], res[0][2], alternative())


def alternative():
    """Best stage-2 fit of the other family (heading > 60 deg away from the winner), from out/terrain/search.json."""
    res = json.load(open(os.path.join(OUTDIR, "search.json")))
    alt = [r for r in res if abs((r[2][0] - res[0][2][0] + 180) % 360 - 180) > 60]
    return {"latlon": [round(v, 6) for v in alt[0][5]],
            "heading_deg": round(alt[0][2][0] % 360, 1), "f_px": round(alt[0][2][3], 1), "skyline_rms_px": round(alt[0][3], 2),
            "shoreline_rms_px": round(alt[0][4], 2)} if alt else None


def refine(dem, ref, xy, pose, alt):
    state = {"pose": pose}

    def cost(xy):
        pose, rs, rw, c, P, _ = fit_pose(dem, xy, ref, state["pose"])
        state["pose"] = pose
        return c
    m = minimize(cost, xy, method="Nelder-Mead", options={"initial_simplex": xy + np.array([[0, 0], [12, 0], [0, 12]]), "xatol": 0.5, "fatol": 0.05})
    pose, rms_s, rms_w, c, P, _ = fit_pose(dem, m.x, ref, state["pose"])
    az = az_around(pose[0])
    r = residuals(pose, (az, *horizon(dem, P, az)), ref)
    r_all = np.concatenate([r[: len(ref["sx"])], r[len(ref["sx"]):] / W_SHORE])
    write(P, pose, {"rms_px": float(np.sqrt(np.mean(r_all ** 2))), "skyline_rms_px": rms_s, "shoreline_rms_px": rms_w,
                    "skyline_median_abs_px": float(np.median(np.abs(r[: len(ref["sx"])]))), "n_skyline": len(ref["sx"]), "n_shoreline": len(ref["wx"]),
                    "best_rejected_alternative": alt})


def refine_cli():
    """Re-run stage 3 from camera.json (e.g. after terrain.ORIGIN moved): lat/lon -> current frame."""
    cam = load()
    xy = np.array(terrain.ll_to_enu(*cam["latlon"]))
    refine(Dem(), load_ref(), xy, np.array([cam["heading_deg"], cam["pitch_deg"], cam["roll_deg"], cam["f_px"]]), alternative())


def sun_position(lat, lon, utc):
    """NOAA approximation -> (azimuth deg clockwise from true north, elevation deg, geometric)."""
    import datetime as dt
    d = (utc - dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)).total_seconds() / 86400.0
    g, q = math.radians((357.529 + 0.98560028 * d) % 360), (280.459 + 0.98564736 * d) % 360
    L = math.radians(q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    e = math.radians(23.439 - 0.00000036 * d)
    ra, dec = math.atan2(math.cos(e) * math.sin(L), math.cos(L)), math.asin(math.sin(e) * math.sin(L))
    gmst = (18.697374558 + 24.06570982441908 * d) % 24
    ha = math.radians((gmst * 15 + lon) % 360) - ra
    la = math.radians(lat)
    el = math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha))
    az = math.atan2(-math.sin(ha), math.tan(dec) * math.cos(la) - math.sin(la) * math.cos(ha))
    return math.degrees(az) % 360, math.degrees(el)


def sun_for(lat, lon, heading):
    """SPEC 3.5: sun 75 deg left of the optical axis; the time on 2017-04-27 (bare tree, willows leafing) when the
    sun has that azimuth. Returns (az, el, PDT time string). Shadow-based refinement belongs to the lighting owner."""
    import datetime as dt
    target = (heading - 75) % 360
    best = None
    for mnt in range(4 * 60, 20 * 60):
        t = dt.datetime(2017, 4, 27, tzinfo=dt.timezone.utc) + dt.timedelta(minutes=mnt + 7 * 60)
        az, el = sun_position(lat, lon, t)
        if el > 0 and (best is None or abs(az - target) < abs(best[0] - target)):
            best = (az, el, f"{mnt // 60:02d}:{mnt % 60:02d} PDT 2017-04-27")
    return best


def write(P, pose, resid):
    heading, pitch, roll, fpx = (float(v) for v in pose)
    lat, lon = terrain.enu_to_ll(P[0], P[1])
    d = {"frame": "terrain.py world frame: x east, y north, z above Park Lake surface (334.78 m NAVD88), metres",
         "position": [round(float(v), 3) for v in P], "latlon": [round(float(lat), 6), round(float(lon), 6)],
         "eye_height_above_ground_m": EYE,
         "heading_deg": round(heading % 360, 3), "pitch_deg": round(pitch, 3), "roll_deg": round(roll, 3),
         "blender_rotation_euler_xyz_deg": [round(90 + pitch, 3), round(-roll, 3), round(-heading, 3)],
         "image_size": [W, H], "f_px": round(fpx, 2), "principal_point": [W / 2, H / 2],
         "sensor_mm": [36.0, 24.0], "focal_mm": round(fpx / W * 36.0, 2),
         "hfov_deg": round(math.degrees(2 * math.atan(W / 2 / fpx)), 3), "vfov_deg": round(math.degrees(2 * math.atan(H / 2 / fpx)), 3),
         "aps_c_equivalent_focal_mm": round(fpx / W * 36.0 / 1.6, 2),
         "residual": resid}
    az, el, when = sun_for(lat, lon, heading)
    d.update({"sun_az_deg": round(az, 1), "sun_el_deg": round(el, 1),
              "sun_note": f"ephemeris at {when}: azimuth = heading - 75 deg (SPEC 3.5 shadow estimate 75 +/- 20 deg left, elev 27 +/- 8); not yet refined on the shadow corner"})
    json.dump(d, open(CAMJSON, "w"), indent=1)
    print(json.dumps(d, indent=1))


def load():
    return json.load(open(CAMJSON))


# ---------------------------------------------------------------- previews
def cam_matrix(cam):
    """Blender camera matrix_world 3x3 (columns: right, up, -forward) from heading/pitch/roll."""
    f, rt, up = basis(cam["heading_deg"], cam["pitch_deg"], cam["roll_deg"])
    return np.stack([rt, up, -f], 1)


def euler_xyz(R):
    """3x3 -> Blender XYZ Euler (R = Rz @ Ry @ Rx), radians."""
    return math.atan2(R[2, 1], R[2, 2]), -math.asin(R[2, 0]), math.atan2(R[1, 0], R[0, 0])


def render_dem(cam, res=(960, 640)):
    """Grey Cycles render (CPU, 32 spp, denoised) of the DEM mesh + a view-distance EXR; -> (grey uint8, dist float32)."""
    import bpy
    dem = Dem()
    P = np.array(cam["position"])
    fwd = -cam_matrix(cam)[:, 2]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    verts, faces = [], []
    inner = 0.0
    for k, stride in [(0, 2), (1, 2), (2, 2), (3, 1)]:
        h, s = dem.levels[k]
        n = h.shape[0]
        idx = np.arange(0, n, stride)
        c = (idx - (n - 1) / 2) * s
        X, Y = np.meshgrid(c, c)
        Z = h[np.ix_(idx, idx)]
        m = len(idx)
        keep = ((X - P[0]) * fwd[0] + (Y - P[1]) * fwd[1] > -300)
        if k == 3:
            keep &= np.maximum(np.abs(X), np.abs(Y)) < 15000
        a = np.arange(m * m).reshape(m, m)
        q = np.stack([a[:-1, :-1], a[:-1, 1:], a[1:, 1:], a[1:, :-1]], -1).reshape(-1, 4)
        cx, cy = X[:-1, :-1].ravel() + stride * s / 2, Y[:-1, :-1].ravel() + stride * s / 2
        cell = stride * s
        qk = keep[:-1, :-1].ravel() & (np.maximum(np.abs(cx), np.abs(cy)) > inner - 2 * cell)   # 1-2 cells overlap with the finer level
        base = sum(len(v) for v in verts)
        verts.append(np.c_[X.ravel(), Y.ravel(), Z.ravel()])
        faces.append(q[qk] + base)
        inner = (n - 1) / 2 * s - 2 * s
    V, F = np.concatenate(verts), np.concatenate(faces)
    used = np.unique(F)
    remap = np.zeros(len(V), int)
    remap[used] = np.arange(len(used))
    V, F = V[used], remap[F]
    print("mesh", len(V), "verts", len(F), "quads")
    me = bpy.data.meshes.new("dem")
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(4 * len(F)); me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, 4 * len(F), 4, dtype=np.int32))
    me.update(); me.validate()
    ob = bpy.data.objects.new("dem", me); sc.collection.objects.link(ob)
    mat = bpy.data.materials.new("grey"); mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1)
    mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1.0
    me.materials.append(mat)
    cd = bpy.data.cameras.new("cam"); cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = cam["sensor_mm"][0]
    cd.lens = cam["focal_mm"] * W / W   # f_px / W * sensor_width
    cd.clip_start, cd.clip_end = 0.5, 200000
    co = bpy.data.objects.new("cam", cd); sc.collection.objects.link(co); sc.camera = co
    co.location = P.tolist(); co.rotation_euler = euler_xyz(cam_matrix(cam))
    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 4.0
    so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
    so.rotation_euler = (math.radians(65), 0, math.radians(-(cam["heading_deg"] + 135)))   # low sun behind-right of the camera
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.7, 0.95, 1); w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 32; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Standard"
    os.makedirs(OUTDIR, exist_ok=True)
    grey_png = os.path.join(OUTDIR, "dem_grey.png")
    sc.render.filepath = grey_png; bpy.ops.render.render(write_still=True)
    # pass 2: emission = view distance (float EXR), no lights needed
    nt = mat.node_tree; nt.nodes.clear()
    cdn, em, out = nt.nodes.new("ShaderNodeCameraData"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(cdn.outputs["View Distance"], em.inputs["Strength"]); nt.links.new(em.outputs[0], out.inputs[0])
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0, 0, 0, 1)
    sc.remove(so) if hasattr(sc, "remove") else bpy.data.objects.remove(so)
    sc.cycles.samples = 1; sc.cycles.use_denoising = False; sc.render.filter_size = 0.01
    sc.render.image_settings.file_format = "OPEN_EXR"; sc.render.image_settings.color_depth = "32"
    sc.view_settings.view_transform = "Raw" if "Raw" in [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Standard"
    exr = os.path.join(OUTDIR, "dem_dist.exr")
    sc.render.filepath = exr; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(exr)
    dist = np.array(im.pixels[:], np.float32).reshape(res[1], res[0], 4)[::-1, :, 0]
    grey = np.asarray(Image.open(grey_png).convert("L"))
    return grey, dist


def preview():
    cam, ref = load(), load_ref()
    grey, dist = render_dem(cam)
    photo = Image.open(REF).convert("RGB")
    g = Image.fromarray(grey).resize((W, H), Image.BILINEAR).convert("RGB")
    Image.blend(photo, g, 0.5).save(os.path.join(OUTDIR, "overlay_blend.png"))
    # occlusion edges: jumps in log view distance (sky = 0 -> huge)
    ld = np.log(np.where(dist > 0, dist, 1e6))
    e = np.zeros(ld.shape, bool)
    e[1:, :] |= np.abs(np.diff(ld, axis=0)) > 0.25
    e[:, 1:] |= np.abs(np.diff(ld, axis=1)) > 0.25
    E = np.asarray(Image.fromarray((e * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)) > 60
    o = np.asarray(photo).copy()
    o[E] = (255, 40, 40)
    o = Image.fromarray(o)
    dr = ImageDraw.Draw(o)
    dr.point(list(zip(ref["sx"], ref["sy"])), fill=(255, 255, 0))
    dr.point(list(zip(ref["wx"], ref["wy"])), fill=(0, 255, 255))
    dem = Dem()
    P = np.array(cam["position"])
    pose = [cam["heading_deg"], cam["pitch_deg"], cam["roll_deg"], cam["f_px"]]
    AZ = az_around(pose[0])
    elmax, dsil, elsh, dsh = horizon(dem, P, AZ)
    for el, col in [(elmax, (255, 0, 255)), (elsh, (0, 120, 255))]:
        u, v = project(AZ, el, pose)
        pts = [(a, b) for a, b in zip(u, v) if np.isfinite(a) and np.isfinite(b) and 0 <= a < W]
        dr.point(pts, fill=col)
    dr.text((8, H - 40), f"red: DEM occlusion edges  magenta/blue: model skyline/shore  yellow/cyan: traced from photo  rms {cam['residual']['rms_px']:.2f} px", fill=(255, 255, 255))
    o.save(os.path.join(OUTDIR, "overlay_edges.png"))
    for name, box in [("crop_mesa", (380, 200, 1060, 420)), ("crop_left", (30, 170, 560, 420))]:
        o.crop(box).resize(((box[2] - box[0]) * 2, (box[3] - box[1]) * 2), Image.NEAREST).save(os.path.join(OUTDIR, f"overlay_edges_{name}.png"))
    side = Image.new("RGB", (W * 2, H)); side.paste(photo, (0, 0)); side.paste(g, (W, 0)); side.save(os.path.join(OUTDIR, "side_by_side.png"))
    topdown(dem, cam, AZ, dsil)


def topdown(dem, cam, AZ, dsil):
    """Hillshade map with lake, camera, view frustum and the skyline distance per azimuth."""
    h, s = dem.levels[2]                 # 6 m level, +-6 km
    n = h.shape[0]
    c0, c1 = n // 2 - 500, n // 2 + 400     # x, y window -3 km..+2.4 km
    sub = h[c0 + 0:c1 + 300, c0 - 100:c1 + 300][::-1]     # north up
    gy, gx = np.gradient(sub, s)
    gy = -gy
    shade = np.clip(0.6 + (-gx * 0.7 + gy * 0.7) / 1.2, 0, 1)
    rgb = np.dstack([shade] * 3) * np.clip(0.75 + sub[..., None] / 600, 0, 1.2)
    rgb[sub <= terrain.WATER_EPS] = (0.35, 0.55, 0.85)
    img = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))
    x0, ytop = (c0 - 100 - (n - 1) / 2) * s, (c1 + 300 - 1 - (n - 1) / 2) * s
    to_px = lambda x, y: ((x - x0) / s, (ytop - y) / s)
    dr = ImageDraw.Draw(img)
    P = cam["position"]
    hf = math.degrees(math.atan(W / 2 / cam["f_px"]))
    for a in (cam["heading_deg"] - hf, cam["heading_deg"] + hf):
        dr.line([to_px(P[0], P[1]), to_px(P[0] + 5000 * math.sin(math.radians(a)), P[1] + 5000 * math.cos(math.radians(a)))], fill=(255, 220, 0), width=2)
    a = np.radians(AZ)
    inview = np.abs((AZ - cam["heading_deg"] + 180) % 360 - 180) < hf
    pts = [to_px(P[0] + d * math.sin(t), P[1] + d * math.cos(t)) for d, t in zip(dsil[inview], a[inview])]
    dr.point(pts, fill=(255, 0, 255))
    px, py = to_px(P[0], P[1]); dr.ellipse([px - 5, py - 5, px + 5, py + 5], outline=(255, 0, 0), width=2)
    for km in range(-3, 4):    # 1 km grid ticks
        X, _ = to_px(km * 1000, 0); _, Y = to_px(0, km * 1000)
        dr.line([(X, 0), (X, 8)], fill=(0, 0, 0)); dr.line([(0, Y), (8, Y)], fill=(0, 0, 0)); dr.text((X + 2, 10), f"{km}km", fill=(0, 0, 0))
    dr.text((10, img.height - 30), f"camera {cam['latlon']}  heading {cam['heading_deg']:.1f}  hfov {cam['hfov_deg']:.1f}  magenta: skyline points", fill=(0, 0, 0))
    img.save(os.path.join(OUTDIR, "topdown_frustum.png"))


if __name__ == "__main__":
    {"trace": trace, "solve": solve, "refine": refine_cli, "preview": preview}[sys.argv[1]]()
