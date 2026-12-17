# Render an already-built .blend. usage: python render_blend.py scene.blend out.png samples width height
# Env: HIDE_MOVING=1 -> hands and pendulum hidden. GPU=1 -> OptiX/CUDA; PASSES=1 -> also write out.exr (multilayer, relight passes).
import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
blend, out, n, w, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
assert n > 0 and w > 0 and h > 0
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene
if os.environ.get("GPU") == "1":
    from gpurender import gpu; gpu.enable(S)
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = w, h, 100
S.cycles.samples = n
if os.environ.get("HIDE_MOVING") == "1":   # base for relight crops: no hands or pendulum (like sprites.py's base)
    for nm in ("Clock_Pendulum", "Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand"): bpy.data.objects[nm].hide_render = True
if os.environ.get("PASSES") == "1":
    from gpurender import passes; passes.enable(S)
    S.render.filepath = out[:-4] + ".exr"; bpy.ops.render.render(write_still=True)
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "PNG"; I.color_depth = "8"
    bpy.data.images["Render Result"].save_render(out)   # same render as PNG (view transform applied)
else:
    S.render.filepath = out; bpy.ops.render.render(write_still=True)
