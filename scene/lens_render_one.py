# usage: python lens_render_one.py scene.blend out.png samples width preset [--fx]   (--fx: also build the lens post chain at this resolution)
import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import camera_fx as C
blend, out, n, w, preset = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = w, round(w * 1864 / 2880), 100
S.cycles.samples = n
C.apply(S, preset)
if "--fx" in sys.argv:
    assert S.compositing_node_group is None
    C.build_compositor(S, preset)
S.render.filepath = out; S.render.image_settings.file_format = "PNG"
bpy.ops.render.render(write_still=True)
