# Render-memory gate: a final-quality split plate at 288x186 on CPU must peak under MAX_GB (default 12) of RSS, so the
# 2880x1864 render fits a 16 GB box (memory is geometry + BVH + texture tiles, not pixels). usage: python memtest.py scene.blend [part]
# The blend must be a final build (EXT_QUALITY=final: memcut applied) with its .tx cache (txcache.py).
import os, subprocess, sys, tempfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
blend = sys.argv[1]; part = sys.argv[2] if len(sys.argv) > 2 else "plate"; MAX = float(os.environ.get("MAX_GB", 12))
d = tempfile.mkdtemp(); out = os.path.join(d, f"{part}.exr")
subprocess.run([sys.executable, f"{R}/gpurender/split.py", part, blend, out, "1", "288", "186"], check=True,
               env={**os.environ, "GPU": "0", "DENOISE": "0", "ADAPTIVE": "0"}, stdout=subprocess.DEVNULL)
gb = float(open(out[:-4] + ".rss").read())
print(f"memtest {part}: peak RSS {gb:.2f} GB (limit {MAX:.0f})")
assert gb < MAX, f"{part} peaks at {gb:.2f} GB RSS: over {MAX} GB (scene/memcut.py, txcache.py)"
