# Reference for the app's to-do notes: the board crop rendered with the baked Caveat text (build.add_note_text, as NOTE_TEXT=1) on the
# NOTE_TEXT=0 sprite scene, through the sprite post chain; plus each note's ink colour as a display-space multiplier for the app
# (ink albedo / paper albedo applied to the rendered paper light, through AgX).
# usage: python notes_ref.py sprites.blend spritedir spp [moviedir]   -> spritedir/notes/ref.png, ref.json; spritedir/notes_ink.json (base frame);
#   with a movie (moviedir/png8 + exr, default <spritedir>/../movie): spritedir/notes_ink_movie.json, one multiplier per movie frame
import bpy, sys, os, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import build as B
from gpurender import splitlib as L, viewpost as VP
blend, d, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; O = bpy.data.objects
if os.environ.get("GPU") == "1":
    from gpurender import gpu; gpu.enable(S)
G = json.load(open(f"{d}/live_geo.json")); W, H = G["W"], G["H"]; Q = G["notes"]["quads"]
P = np.array([p for q in Q.values() for p in q["px"]]); x0, y0 = int(max(0, P[:, 0].min() - 6)), int(max(0, P[:, 1].min() - 6))
x1, y1 = int(min(W, P[:, 0].max() + 7)), int(min(H, P[:, 1].max() + 7))
for nm in ("Clock_Pendulum", "Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand"): O[nm].hide_render = True
S.cycles.samples = N; S.render.use_persistent_data = False
I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_depth = "32"; I.color_mode = "RGBA"
S.render.use_border = True; S.render.use_crop_to_border = True
S.render.border_min_x, S.render.border_max_x, S.render.border_min_y, S.render.border_max_y = x0 / W, x1 / W, 1 - y1 / H, 1 - y0 / H
os.makedirs(f"{d}/notes", exist_ok=True)
def shoot(f):
    if not os.path.exists(f): S.render.filepath = f[:-4] + ".part.exr"; bpy.ops.render.render(write_still=True); os.replace(S.render.filepath, f)
shoot(f"{d}/notes/blank.exr")   # NOTE_TEXT=0 with the same crop settings (a crop render is not bit-equal to the full frame: compare crop to crop)

os.environ["NOTE_TEXT"] = "1"; cols = {}
for nm in Q:
    i = int(nm.split("_")[1]); m = O[nm].material_slots[0].material; bs = m.node_tree.nodes["Principled BSDF"]
    lk = bs.inputs["Base Color"].links; assert len(lk) == 1 and lk[0].from_node.bl_idname == "ShaderNodeMix", f"{nm}: expected lookdev's blank-paper fibre mix (NOTE_TEXT=0)"
    mx = lk[0].from_node; assert not mx.inputs[6].links, f"{nm}: fibre mix already has a texture (sprites.blend must be NOTE_TEXT=0)"
    cols[nm] = list(mx.inputs[6].default_value[:3])   # the paper albedo that renders (fibre mix A), read from the scene: the live ink follows any paper change
    assert max(abs(u - v) for u, v in zip(cols[nm], bs.inputs["Base Color"].default_value[:3])) < 1e-6, f"{nm}: paper colour differs between the fibre mix {cols[nm]} and Base Color {list(bs.inputs['Base Color'].default_value[:3])}: set both"
    print(f"{nm}: paper albedo (linear) {[round(v, 4) for v in cols[nm]]}"); B.add_note_text(m, i, cols[nm])   # links the text texture to Base Color
    tx = bs.inputs["Base Color"].links[0].from_socket; m.node_tree.links.new(tx, mx.inputs[6]); m.node_tree.links.new(mx.outputs[2], bs.inputs["Base Color"])   # = a NOTE_TEXT=1 build: fibre tone over the text texture
f = f"{d}/notes/ref.exr"; shoot(f)
ev = S.view_settings.exposure; look = None if S.view_settings.look in ("None", "") else S.view_settings.look
c = L.read_exr(f); base = L.read_exr(f"{d}/base.exr"); h, w = c.shape[:2]; rect = (x0, y0, x0 + w, y0 + h)
delta = VP.glare_delta(base[..., :3] * 2.0 ** ev)
r8 = VP.run_crop(c, rect, (H, W), ev, look, delta, f"{d}/notes/ref.png").astype(float)
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
b8 = VP.run_crop(L.read_exr(f"{d}/notes/blank.exr"), rect, (H, W), ev, look, delta, None).astype(float)
ink8 = ndi.binary_dilation((b8 - r8).mean(2) > 8, iterations=3)   # the text and 3 px around it
for nm, q in Q.items():   # paper away from the ink: NOTE_TEXT=1 vs NOTE_TEXT=0 (the base) must agree
    mk = Image.new("L", (w, h), 0); ImageDraw.Draw(mk).polygon([(x - x0, y - y0) for x, y in q["px"][:4]], fill=1)
    pap = ndi.binary_erosion(np.asarray(mk) > 0, iterations=3) & ~ink8
    lum = lambda a: (a[pap] @ [0.2126, 0.7152, 0.0722]).mean(); dl = lum(r8) - lum(b8)
    print(f"{nm}: paper luminance NOTE_TEXT=1 - NOTE_TEXT=0 = {dl:+.3f}/255 over {pap.sum()} px")
    if pap.sum() < 50: print(f"WARNING {nm}: only {pap.sum()} paper px away from the ink (tiny frame): NOTE_TEXT=1 vs 0 paper not asserted"); continue
    assert abs(dl) < 1.0, f"{nm}: paper differs by {dl:.2f}/255 between NOTE_TEXT=1 and 0 (max 1)"
json.dump({"box": list(rect)}, open(f"{d}/notes/ref.json", "w"))
ink_lin = VP._dec(np.array(G["notes"]["ink"]) / 255.0)
def inkmul(Lp, nm, tone=lambda x: x):   # exposed paper light -> display-space ink multiplier (ink albedo / paper albedo through AgX); tone = the movie's night shift
    x = tone(np.array([[Lp, Lp * ink_lin / np.array(cols[nm])]], np.float32))
    s = VP._enc(np.clip(VP._dec(VP.agx_p3(x, look)) @ VP.P3_TO_709.T, 0, 1))[0]
    return [round(float(v), 4) for v in s[1] / np.maximum(s[0], 1e-6)]
centre = {nm: np.array(q["px"][:4]).mean(0).astype(int) for nm, q in Q.items()}
paper = lambda im, nm: im[centre[nm][1] - 1:centre[nm][1] + 2, centre[nm][0] - 1:centre[nm][0] + 2, :3].mean((0, 1))   # 3x3 at the note centre
ink = {nm: inkmul(paper(base, nm) * 2.0 ** ev, nm) for nm in Q}   # the base frame (static background, no movie)
for nm in Q: print(f"{nm}: ink multiplier {ink[nm]}")
json.dump(ink, open(f"{d}/notes_ink.json", "w"))
MD = sys.argv[4] if len(sys.argv) > 4 else os.path.join(os.path.dirname(os.path.abspath(d)), "movie")   # same default as pack.py
fr = sorted(f[6:10] for f in os.listdir(f"{MD}/png8") if f.startswith("frame_") and f.endswith(".png")) if os.path.isdir(f"{MD}/png8") else []
if fr:   # one multiplier per movie frame, from that frame's linear paper light, exposure and night shift as in movie.py post; the app blends them like the frames
    from gpurender import timeofday as TOD, sun
    inkk = {}
    for n in fr:
        f = f"{MD}/exr/frame_{n}.exr"; assert os.path.exists(f), f"movie frame {n} has no linear EXR ({f}): no paper light for its ink"
        el = sun.at(f"{n[:2]}:{n[2:]}")["el"]; im = L.read_exr(f)
        inkk[n] = {nm: inkmul(paper(im, nm) * 2.0 ** TOD.exposure(el), nm, lambda x: TOD.purkinje(x, el)) for nm in Q}
    assert sorted(inkk) == fr and all(set(v) == set(Q) for v in inkk.values()), "an ink multiplier is missing for a movie frame or note"
    json.dump(inkk, open(f"{d}/notes_ink_movie.json", "w")); print(f"notes ink: {len(inkk)} movie frames from {MD}")
elif os.path.exists(f"{d}/notes_ink_movie.json"): os.remove(f"{d}/notes_ink_movie.json")   # no movie now: no stale per-frame inks
print("notes ref:", rect)
