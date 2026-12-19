# The notes board crop (notes_ref box) lit at each light key, blank (NOTE_TEXT=0) and with the baked text (NOTE_TEXT=1, as notes_ref):
# the reference for the per-key ink test (notes_night.py, test_notes_night.py). Linear EXR, before exposure. Resumes.
# usage: python notes_keys.py sprites.blend spritedir spp outdir KEY...   -> outdir/blank_HHMM.exr, ref_HHMM.exr
import bpy, sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import build as B
from gpurender import timeofday as TOD, sun
blend, d, N, od, keys = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5:]
assert keys and all(len(k) == 5 and k[2] == ":" for k in keys), keys
G = json.load(open(f"{d}/live_geo.json")); W, H = G["W"], G["H"]; Q = G["notes"]["quads"]; x0, y0, x1, y1 = json.load(open(f"{d}/notes/ref.json"))["box"]
os.makedirs(od, exist_ok=True)
for k in keys:
    n = k.replace(":", "")
    if all(os.path.exists(f"{od}/{t}_{n}.exr") for t in ("blank", "ref")): continue
    bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; O = bpy.data.objects   # fresh scene per key: the text is linked in below
    if k != "15:00": TOD.apply(S, sun.at(k), interior_only=True)   # as the dial and sprite keys
    for nm in ("Clock_Pendulum", "Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand"): O[nm].hide_render = True
    S.cycles.samples = N; S.render.use_persistent_data = False; I = S.render.image_settings; I.file_format = "OPEN_EXR"; I.color_depth = "32"; I.color_mode = "RGBA"
    S.render.use_border = S.render.use_crop_to_border = True
    S.render.border_min_x, S.render.border_max_x, S.render.border_min_y, S.render.border_max_y = x0 / W, x1 / W, 1 - y1 / H, 1 - y0 / H
    def shoot(f):
        if not os.path.exists(f): S.render.filepath = f[:-4] + ".part.exr"; bpy.ops.render.render(write_still=True); os.replace(S.render.filepath, f)
    shoot(f"{od}/blank_{n}.exr"); os.environ["NOTE_TEXT"] = "1"
    for nm in Q:   # = notes_ref: the text texture under the fibre tone
        i = int(nm.split("_")[1]); m = O[nm].material_slots[0].material; bs = m.node_tree.nodes["Principled BSDF"]; mx = bs.inputs["Base Color"].links[0].from_node
        assert not mx.inputs[6].links, f"{nm}: sprites.blend must be NOTE_TEXT=0"; B.add_note_text(m, i, list(mx.inputs[6].default_value[:3]))
        tx = bs.inputs["Base Color"].links[0].from_socket; m.node_tree.links.new(tx, mx.inputs[6]); m.node_tree.links.new(mx.outputs[2], bs.inputs["Base Color"])
    shoot(f"{od}/ref_{n}.exr"); del os.environ["NOTE_TEXT"]; print("notes key", k, "ev", S.view_settings.exposure, flush=True)
