# Dial relight layers for the live meeting sectors. For each key time, three small renders of the dial crop (hands and pendulum hidden):
#   none  : the clean dial (== the base frame there)
#   black : a full sector annulus (build.add_dial_events geometry, glaze alpha) with albedo 0 -> glass gloss, dirt, the glaze's own sheen
#   white : the same annulus with albedo 1                      -> + dial irradiance x albedo, seen through the glass and dirt
# Diffuse light is linear in albedo, so a sector of linear albedo c renders as black + c x (white - black) (live/dial_post.py, the app).
# Plus, at the sprite time, "test": the 3 sample sectors with their real colours (the reference the app composite is checked against).
# usage: python dial.py sprites.blend spritedir spp HH:MM ...      -> spritedir/dial/<HHMM>_{none,black,white}.exr, test.exr, dial.json
# The scene was built at 15:00; other keys move sun, sky, lamp and exposure (gpurender/timeofday.py, interior_only; no rebuild). The scene's
# seed, no adaptive sampling: none/black/white/test share one sampling pattern (correlated noise). The app draws the whole dial box from
# these layers (feathered into the base at the box edge), so they can have more samples than the base (run.sh: DIAL_N = N, base N/4).
import bpy, sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import build as B
from gpurender import timeofday as TOD, sun
blend, d, N, keys = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
assert keys and all(len(k) == 5 and k[2] == ":" for k in keys), keys
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; O = bpy.data.objects
if os.environ.get("GPU") == "1":
    from gpurender import gpu; gpu.enable(S)
G = json.load(open(f"{d}/live_geo.json")); x0, y0, x1, y1 = G["dial"]["box"]; W, H = S.render.resolution_x, S.render.resolution_y
assert (W, H) == (G["W"], G["H"]), ((W, H), G["W"])
assert "Events" not in O, "sprites.blend has baked sample sectors: build it with DIAL_EVENTS=0"
T0 = os.environ.get("SPRITE_TIME", "15:00")   # the time sprites.blend was built for (base frame, test render)
S.cycles.samples = N; S.cycles.use_adaptive_sampling = False; assert not S.cycles.use_animated_seed   # one sampling pattern for none/black/white/test
S.cycles.use_denoising = False   # the denoiser is not linear in albedo (it broke black + c (white - black)); converge with samples instead
S.render.use_persistent_data = True; S.render.film_transparent = False
I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_depth = "32"; I.color_mode = "RGBA"; I.exr_codec = "ZIP"
S.render.use_border = True; S.render.use_crop_to_border = True
S.render.border_min_x, S.render.border_max_x, S.render.border_min_y, S.render.border_max_y = x0 / W, x1 / W, 1 - y1 / H, 1 - y0 / H
for nm in ("Clock_Pendulum", "Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand"): O[nm].hide_render = True
K = O["Clock"]
ann = B.add_dial_events(K, EV=[(0.0, 6.0, (1, 1, 1)), (6.0, 11.999999, (1, 1, 1))])     # full annulus, 2 x 180 deg
test = B.add_dial_events(K, EV=B.DIAL_EV); test.name = "EventsTest"
bpy.context.view_layer.update()
def albedo(c):
    for m in ann.data.materials: m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (c, c, c, 1)
os.makedirs(f"{d}/dial", exist_ok=True)
def shoot(f):
    if os.path.exists(f): return
    S.render.filepath = f[:-4] + ".part.exr"; bpy.ops.render.render(write_still=True); os.replace(S.render.filepath, f)
meta = {"box": [x0, y0, x1, y1], "spp": N, "sprite_time": T0, "keys": []}
for k in [T0] + sorted(set(keys) - {T0}):   # T0 first: the scene as built (== the base frame); later keys move the sun (timeofday.apply)
    if k != T0: TOD.apply(S, sun.at(k), interior_only=True)   # sun, sky, lamp, exposure; the aerial haze outside stays at T0
    n = k.replace(":", "")
    ann.hide_render = True; test.hide_render = True; shoot(f"{d}/dial/{n}_none.exr")
    ann.hide_render = False
    for c, tag in ((0.0, "black"), (1.0, "white")): albedo(c); shoot(f"{d}/dial/{n}_{tag}.exr")
    ann.hide_render = True
    if k == T0: test.hide_render = False; shoot(f"{d}/dial/test.exr"); test.hide_render = True
    meta["keys"].append({"t": k, "exposure": float(S.view_settings.exposure)}); print("dial key", k, "ev", S.view_settings.exposure, flush=True)
v = S.view_settings; meta["look"] = None if v.look in ("None", "") else v.look
meta["test_events"] = [list(e[:2]) + [list(e[2])] for e in B.DIAL_EV]
json.dump(meta, open(f"{d}/dial/dial.json", "w"), indent=1)
