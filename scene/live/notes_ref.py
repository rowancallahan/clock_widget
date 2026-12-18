# Reference for the app's to-do notes: the board crop rendered with the baked Caveat text (build.add_note_text, as NOTE_TEXT=1) on the
# NOTE_TEXT=0 sprite scene, through the sprite post chain; plus each note's ink colour as a display-space multiplier for the app
# (ink albedo / paper albedo applied to the rendered paper light, through AgX).
# usage: python notes_ref.py sprites.blend spritedir spp     -> spritedir/notes/ref.png, ref.json; spritedir/notes_ink.json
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
os.environ["NOTE_TEXT"] = "1"; cols = {}
for nm in Q:
    i = int(nm.split("_")[1]); m = O[nm].material_slots[0].material; bs = m.node_tree.nodes["Principled BSDF"]
    lk = bs.inputs["Base Color"].links; assert len(lk) == 1 and lk[0].from_node.bl_idname == "ShaderNodeMix", f"{nm}: expected lookdev's blank-paper fibre mix (NOTE_TEXT=0)"
    m.node_tree.links.remove(lk[0])   # NOTE_TEXT=1 scenes have the text texture here instead (lookdev.materials.paper then adds no fibre tone)
    cols[nm] = list(bs.inputs["Base Color"].default_value[:3]); B.add_note_text(m, i, cols[nm])
for nm in ("Clock_Pendulum", "Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand"): O[nm].hide_render = True
S.cycles.samples = N; S.render.use_persistent_data = False
I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_depth = "32"; I.color_mode = "RGBA"
S.render.use_border = True; S.render.use_crop_to_border = True
S.render.border_min_x, S.render.border_max_x, S.render.border_min_y, S.render.border_max_y = x0 / W, x1 / W, 1 - y1 / H, 1 - y0 / H
os.makedirs(f"{d}/notes", exist_ok=True); f = f"{d}/notes/ref.exr"
if not os.path.exists(f): S.render.filepath = f[:-4] + ".part.exr"; bpy.ops.render.render(write_still=True); os.replace(S.render.filepath, f)
ev = S.view_settings.exposure; look = None if S.view_settings.look in ("None", "") else S.view_settings.look
c = L.read_exr(f); base = L.read_exr(f"{d}/base.exr"); h, w = c.shape[:2]; rect = (x0, y0, x0 + w, y0 + h)
delta = VP.glare_delta(base[..., :3] * 2.0 ** ev)
VP.run_crop(c, rect, (H, W), ev, look, delta, f"{d}/notes/ref.png")
json.dump({"box": list(rect)}, open(f"{d}/notes/ref.json", "w"))
ink_lin = VP._dec(np.array(G["notes"]["ink"]) / 255.0); ink = {}
for nm, q in Q.items():   # paper light at the note centre (the blank base frame), with and without the ink albedo
    cx, cy = np.array(q["px"][:4]).mean(0).astype(int); Lp = base[cy - 1:cy + 2, cx - 1:cx + 2, :3].mean((0, 1)) * 2.0 ** ev
    x = np.array([[Lp, Lp * ink_lin / np.array(cols[nm])]], np.float32)
    s = VP._enc(np.clip(VP._dec(VP.agx_p3(x, look)) @ VP.P3_TO_709.T, 0, 1))[0]
    ink[nm] = [round(float(v), 4) for v in s[1] / np.maximum(s[0], 1e-6)]
    print(f"{nm}: ink multiplier {ink[nm]}")
json.dump(ink, open(f"{d}/notes_ink.json", "w"))
print("notes ref:", rect)
