# Quality gate hook. usage: python gate.py scene.blend
# Runs right after build.py + check_dims.py and before any timing/rendering. `gpurender/quality_gate.py` (branch scene-object-audit) provides run(scene);
# when the module is absent this is a no-op, so merging that branch needs no other change. The gate asserts; it must not rely on saving the scene.
import bpy, sys, os, importlib, importlib.util
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
bpy.ops.wm.open_mainfile(filepath=sys.argv[1])
if importlib.util.find_spec("gpurender.quality_gate") is None:
    print("quality_gate: module absent, no-op")
else:
    importlib.import_module("gpurender.quality_gate").run(bpy.context.scene); print("quality_gate: passed")
