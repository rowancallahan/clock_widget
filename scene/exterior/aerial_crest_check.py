"""Monviso crest / sky luminance in a built + rendered window view (alps.py range, aerial in-scatter):
    python scene/exterior/aerial_crest_check.py scene.blend render.png [lo hi]
Column = Monviso's bearing (272.75 deg) projected through the camera, +-3 px; skyline = strongest drop between
5-row windows in the upper half; crest = mean of 2-6 px below it, sky = 2-6 px above (display values). Asserts lo <= crest/sky <= hi (default 0.82..0.92)."""
import math, sys

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from PIL import Image

blend, png = sys.argv[1], sys.argv[2]
lo, hi = (float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (0.82, 0.92)
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene; cam = sc.camera
az = math.radians(272.75)
p = world_to_camera_view(sc, cam, cam.matrix_world.translation + 1e5 * Vector((math.sin(az), math.cos(az), 0.045)))
img = np.asarray(Image.open(png).convert("RGB"), np.float32).mean(-1) / 255
H, W = img.shape
c = int(p.x * W); assert 3 <= c < W - 3 and 0 < p.y < 1, (p.x, p.y)
col = img[:, c - 3:c + 4].mean(1)
ks = np.arange(8, H // 2)                              # skyline = strongest drop between 5-row windows (dust specks on the glass are 1-2 px)
drop = np.array([col[k - 6:k - 1].mean() - col[k + 2:k + 7].mean() for k in ks])
k = int(ks[np.argmax(drop)]); assert drop.max() > 0.04, "no skyline step in the Monviso column"
sky, crest = col[k - 6:k - 1].mean(), col[k + 2:k + 7].mean()
print(f"Monviso column {c}, skyline row {k}: crest {crest:.3f} / sky {sky:.3f} = {crest / sky:.3f} (target {lo}..{hi})")
assert lo <= crest / sky <= hi, crest / sky
