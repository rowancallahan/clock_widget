"""Render window views of a built scene: python exterior/clouds_preview.py scene.blend out_prefix samples [views...]
views: full | window | crop (4x zoom of the window close-up, aimed at the sky through the glass). Env: W (px, default 1440)."""
import bpy, math, os, sys
from mathutils import Vector, Matrix
blend, prefix, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
views = sys.argv[4:] or ["full", "window", "crop"]
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene
cam, room = S.objects["Camera"], S.objects["Room"]
W = int(os.environ.get("W", 1440))
S.cycles.samples = n
S.render.resolution_percentage = 100
S.render.image_settings.file_format = "PNG"
import importlib.util
spec = importlib.util.spec_from_file_location("b", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build.py"))
RX = float(os.environ.get("RX", 3.6)); WIN = (-0.85, 0.65, 0.85, 2.35)   # build.py non-HEADON2 layout
tgt = room.matrix_world @ Vector((-RX / 2, (WIN[0] + WIN[1]) / 2, (WIN[2] + WIN[3]) / 2))
orig = (cam.matrix_world.copy(), cam.data.lens)
loc = cam.matrix_world.translation.copy()
aim = lambda d: setattr(cam, 'matrix_world', Matrix.Translation(loc) @ d.to_track_quat('-Z', 'Y').to_matrix().to_4x4())
for v in views:
    cam.matrix_world, cam.data.lens = orig[0].copy(), orig[1]
    asp = 1864 / 2880
    S.render.resolution_x, S.render.resolution_y = W, int(W * asp)
    if v != "full":
        d = tgt - loc
        aim(d)
        hf = 36.0 if v == "window" else 9.0
        cam.data.lens = 18.0 / math.tan(math.radians(hf / 2))
        if v == "crop":   # aim at the upper-middle of the glass, where the sky is
            up = cam.matrix_world.to_3x3() @ Vector((0, 1, 0)); aim(d + up * 0.18)
    S.render.filepath = f"{prefix}_{v}.png"
    bpy.ops.render.render(write_still=True)
    print("wrote", S.render.filepath, flush=True)
