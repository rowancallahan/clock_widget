# Render an already-built .blend. usage: python render_blend.py scene.blend out.png samples width height
import bpy, sys
blend, out, n, w, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
assert n > 0 and w > 0 and h > 0
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = w, h, 100
S.cycles.samples = n
S.render.filepath = out
bpy.ops.render.render(write_still=True)
