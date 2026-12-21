# Sharded movie: keep only the notes' neighbourhood of each linear frame (the rest is zero, so the EXR is small): all that live/notes_ref.py reads per frame.
# usage: python notes_crop.py MOVIEDIR OUTDIR
import bpy, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import splitlib as L
BOX = (0.60, 0.35, 0.84, 0.56)   # x0, y0, x1, y1 as fractions of the frame, y from the top: around both notes with a wide margin (merge_shards.py asserts they are inside)
if __name__ == "__main__":
    M, D = sys.argv[1:3]; os.makedirs(D, exist_ok=True); S = bpy.context.scene
    for f in sorted(os.listdir(f"{M}/exr")):
        a = L.read_exr(f"{M}/exr/{f}"); h, w = a.shape[:2]; x0, y0, x1, y1 = (int(BOX[0] * w), int(BOX[1] * h), int(BOX[2] * w), int(BOX[3] * h))
        z = a * 0; z[..., 3] = 1; z[y0:y1, x0:x1] = a[y0:y1, x0:x1]; assert z[..., :3].max() > 0, f
        L.write_exr(S, z, f"{D}/{f}", "16")
    print("notes_crop:", len(os.listdir(D)), "frames", flush=True)
