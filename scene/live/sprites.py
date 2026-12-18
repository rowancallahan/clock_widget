# Pre-render live clock layers: base (no hands/pendulum), then pendulum, hour, minute, second sprites
# with their shadows (Cycles shadow catcher). usage: python sprites.py scene.blend outdir samples [quick]
import bpy, sys, math, json, os, time
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view as w2c
blend, od, N = sys.argv[1], sys.argv[2], int(sys.argv[3]); quick = len(sys.argv) > 4
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); from gpurender import splitlib; splitlib.tx_setup(S); splitlib.no_stamp(S)   # textures from the .tx cache (txcache.py)
if os.environ.get("GPU") == "1":
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); from gpurender import gpu; gpu.enable(S)
W, H = S.render.resolution_x, S.render.resolution_y; assert W > 0 and H > 0
KEY = os.environ.get("SPRITE_KEY")   # HH:MM: the same crops lit at another time (sun, sky, lamp, exposure; timeofday interior_only, like live/dial.py)
if KEY:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); from gpurender import timeofday as TOD, sun
    TOD.apply(S, sun.at(KEY), interior_only=True)
S.cycles.samples = N; S.render.use_persistent_data = True
VP = os.environ.get("VIEWPOST", "1") != "0"   # default: linear EXR out; live/viewpost_sprites.py runs the app's viewing post (AgX -> P3 + vignette)
EXT = ".exr" if VP else ".png"
if VP:
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_depth = "32"; I.color_mode = "RGBA"; I.exr_codec = "ZIP"
O = bpy.data.objects
MOV = ["Clock_Pendulum", "Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand"]
REST = {"Clock_HourHand": 226.8, "Clock_MinuteHand": 0.0, "Clock_SecondHand": 0.0, "Clock_Pendulum": 0.0}
AMP = 4.0   # pendulum swing, degrees each side
def setang(nm, deg): O[nm].rotation_euler = (0, math.radians(deg - REST[nm]), 0)
def px(p): v = w2c(S, S.camera, p); return v.x * W, (1 - v.y) * H
def box(nm, angs):   # pixel box covering the object at all angles, padded
    xs, ys = [], []
    for a in angs:
        setang(nm, a); bpy.context.view_layer.update()
        o = O[nm]
        for c in o.bound_box:
            x, y = px(o.matrix_world @ Vector(c)); xs.append(x); ys.append(y)
    p = 10
    return [max(0, int(min(xs)) - p), max(0, int(min(ys)) - p), min(W, int(max(xs)) + p), min(H, int(max(ys)) + p)]
LAYERS = {"pendulum": ("Clock_Pendulum", [-AMP + 2 * AMP * i / 15 for i in range(16)]),
          "hour": ("Clock_HourHand", [i * 7.5 for i in range(48)]),
          "minute": ("Clock_MinuteHand", [i * 6.0 for i in range(60)]),
          "second": ("Clock_SecondHand", [i * 6.0 for i in range(60)])}
if quick: LAYERS = {k: (n, a[::4]) for k, (n, a) in LAYERS.items()}
# SPRITE_ONLY="hour=35,12 minute=50,0 second=0": render only these angle indices (suite.sh --contrast-only); the rest stay empty (meta "only")
ONLY = {k: [int(i) for i in v.split(",") if i] for k, v in (t.split("=") for t in os.environ.get("SPRITE_ONLY", "").split())}
assert all(k in LAYERS for k in ONLY), ONLY
meta = {"W": W, "H": H, "amp": AMP, "layers": {}, "key": KEY, "exposure": S.view_settings.exposure}
if ONLY: meta["only"] = {k: ONLY.get(k, []) for k in LAYERS}
for k, (nm, angs) in LAYERS.items():
    meta["layers"][k] = {"box": box(nm, angs), "angles": angs}
if os.environ.get("BOXES_ONLY"):   # live/check_quality.py: crop boxes only, no render
    os.makedirs(od, exist_ok=True); json.dump(meta, open(f"{od}/boxes.json", "w")); sys.exit()
# 1) base: everything except the moving parts
for nm in MOV: O[nm].hide_render = True
S.render.use_border = False; S.render.film_transparent = False
T0 = time.time(); NEW = 0   # resumable: finished files are skipped; a render goes to .part.png and is renamed when complete
def done(f): return os.path.getsize(f) > 0 if os.path.exists(f) else False
def shoot(f):
    global NEW
    if done(f): return
    S.render.filepath = f[:-4] + ".part" + EXT; bpy.ops.render.render(write_still=True); os.replace(S.render.filepath, f); NEW += 1
TOTAL = 1 + (sum(len(v) for v in meta["only"].values()) if ONLY else sum(len(a) for _, a in LAYERS.values())); DONE = 0
def prog(what):
    el = time.time() - T0; eta = el / NEW * (TOTAL - DONE) if NEW else 0
    print(f"[{DONE}/{TOTAL}] {what} | elapsed {el/60:.1f}m | ETA {eta/60:.1f}m", flush=True)
shoot(f"{od}/base{EXT}"); DONE = 1; prog("base")
# 2) sprites: full scene with only this moving part; alpha comes later from the difference to base (post.py)
S.render.use_border = True; S.render.use_crop_to_border = True
for k, (nm, angs) in LAYERS.items():
    for m in MOV: O[m].hide_render = m != nm
    x0, y0, x1, y1 = meta["layers"][k]["box"]
    S.render.border_min_x, S.render.border_max_x = x0 / W, x1 / W
    S.render.border_min_y, S.render.border_max_y = 1 - y1 / H, 1 - y0 / H
    for i, a in enumerate(angs):
        if ONLY and i not in meta["only"][k]: continue
        setang(nm, a); shoot(f"{od}/{k}_{i:03d}{EXT}"); DONE += 1
        if i % 10 == 9: prog(f"{k} {i+1}/{len(angs)}")
    prog(f"layer {k} done")
json.dump(meta, open(f"{od}/meta.json", "w"), indent=1)
