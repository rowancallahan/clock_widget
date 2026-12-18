# Build the Cycles texture cache (.tx, mip-mapped tiles) for every image of a blend. usage: python txcache.py scene.blend
# Output in splitlib.TX_DIR (env TXCACHE, default scene/cache/tx); existing up-to-date files are kept. 280 files / 6.6 GB / 4 min for the final build.
import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import splitlib as L
bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
os.makedirs(L.TX_DIR, exist_ok=True); L.tx_setup(bpy.context.scene, need=False)
assert bpy.ops.render.generate_texture_cache() == {"FINISHED"}
L.tx_setup(bpy.context.scene, need=True)
print("txcache ok", len([f for f in os.listdir(L.TX_DIR) if f.endswith(".tx")]), "files in", L.TX_DIR)
