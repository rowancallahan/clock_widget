# Loops masks for an already-built .blend (no beauty render): <out>_sun.png (lighting key), <out>_loops.png + .json (layout).
# usage: python loops_bake.py scene.blend out_loops.png      (same as build.py --aov-loops, which needs the beauty first)
import os, sys
import bpy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build, loops_aov  # noqa: E402
blend, out = sys.argv[-2], sys.argv[-1]
assert blend.endswith(".blend") and out.endswith("_loops.png"), sys.argv
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
loops_aov.render(build, os.path.abspath(out))
