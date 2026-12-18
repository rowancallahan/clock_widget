# Movie path vs direct build for the stars (and the night sky): the 15:00 movie blend moved to TOD by timeofday.apply must give the same plate as a blend built directly at TOD.
#   python stars_check.py direct_TOD.blend movie_1500.blend HH:MM      (needs bpy; renders two exterior-only crops at 2880 wide, 16 spp)
#   python stars_check.py --frames                                       (no bpy: which scheduled frames have visible stars, whole sky and through the window glass)
# Asserts: every labelled star brighter than mag 3.5 sits within 1 px in both, the mean sky / ground levels agree within 1/255.
import sys, os, json, subprocess, math
HERE = os.path.dirname(os.path.abspath(__file__)); SC = os.path.dirname(HERE)
sys.path[:0] = [SC, os.path.join(SC, "exterior")]
import numpy as np

if sys.argv[1] == "--frames":
    from gpurender import schedule as SCH
    import stars
    cat = stars.load_bsc()
    for m in SCH.frames("B"):
        s = stars.sky_state(cat, stars.utc_of(SCH.hhmm(m))); al, az = np.degrees(s["alt"]), np.degrees(s["az"])
        v = int(((s["r"] >= 1) & (al > 0)).sum()); w = int(((al > 3) & (al < 7.6) & (az > 284) & (az < 293.4) & (s["amp"] > 0.3)).sum())
        if v or w:
            print(f"{SCH.hhmm(m)}  sun {s['sun_el']:6.1f}  visible stars in the sky {v:5d}  through the window glass {w}")
    sys.exit()

if sys.argv[1] == "--render":   # child: render one exterior-only crop (optionally re-timed) and dump the projected star list
    import bpy
    blend, TT, out, retime = sys.argv[2:6]
    bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene
    if retime == "1":
        from gpurender import timeofday; timeofday.apply(S, TT)
    for o in bpy.data.objects:
        if o.type in ("MESH", "CURVE", "EMPTY") and not o.get("exterior"): o.hide_render = True
    W, H, B_ = 2880, 1864, (0.25, 0.75, 0.48, 0.97)
    S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = W, H, 100
    S.render.use_border = S.render.use_crop_to_border = True
    S.render.border_min_x, S.render.border_max_x, S.render.border_min_y, S.render.border_max_y = B_
    S.cycles.samples = 16; S.cycles.use_denoising = False; S.render.filepath = out; bpy.ops.render.render(write_still=True)
    import stars, json as J
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    cat = stars.load_bsc(); s = stars.sky_state(cat, stars.utc_of(TT)); cam = S.camera; lst = []
    for i in np.nonzero(s["V"] <= 3.5)[0]:
        if s["alt"][i] < 0 or s["r"][i] < 1 or s["V"][i] > 3.5: continue
        u, v, z = world_to_camera_view(S, cam, Vector(cam.matrix_world.translation + Vector(stars._dir(s["alt"][i], s["az"][i]) * 1000)))
        x, y = (u - B_[0]) * W, (B_[3] - v) * H   # 8 px margin: cen() needs its 13 px window inside the crop
        if z > 0 and 8 <= x <= (B_[1] - B_[0]) * W - 9 and 8 <= y <= (B_[3] - B_[2]) * H - 9: lst.append((float(s["V"][i]), x, y))
    json.dump(lst, open(out + ".json", "w")); sys.exit()

direct, movie, TT = sys.argv[1:4]; py = sys.executable; tmp = os.path.join(SC, "out")
for b, rt, o in ((direct, "0", "chk_direct.png"), (movie, "1", "chk_movie.png")):
    subprocess.run([py, os.path.abspath(__file__), "--render", b, TT, os.path.join(tmp, o), rt], check=True, stdout=subprocess.DEVNULL)
from PIL import Image
A, B = (np.asarray(Image.open(os.path.join(tmp, f)).convert("RGB")).astype(float) for f in ("chk_direct.png", "chk_movie.png"))
def cen(img, x, y, r=6):
    x, y = int(round(x)), int(round(y)); assert r <= x < img.shape[1] - r and r <= y < img.shape[0] - r, (x, y); w = img[y - r:y + r + 1, x - r:x + r + 1].mean(2); w = np.clip(w - np.median(w), 0, None); yy, xx = np.mgrid[-r:r + 1, -r:r + 1]; s = w.sum()
    assert s > 0, "star missing"; return x + (w * xx).sum() / s, y + (w * yy).sum() / s
lst = json.load(open(os.path.join(tmp, "chk_direct.png.json"))); assert lst, "no labelled star in the crop at this time"
for V, x, y in lst:
    a, b = cen(A, x, y), cen(B, x, y); d = math.hypot(a[0] - b[0], a[1] - b[1]); print(f"star V {V:.2f} at ({x:.0f},{y:.0f}): direct vs movie {d:.3f} px"); assert d < 1.0
for nm, r in (("sky", (slice(0, 300), slice(None))), ("ground", (slice(780, 900), slice(500, 1300)))):
    a, b = A[r].mean(), B[r].mean(); print(f"{nm}: direct {a:.3f} movie {b:.3f}"); assert abs(a - b) <= 1.0, nm
print("movie path == direct build")
