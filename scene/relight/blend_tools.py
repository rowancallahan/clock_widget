"""bpy helpers for the relight test.  usage:
   python blend_tools.py blank in.blend out.blend                       baseline: no Events glaze, notes = blank paper
   python blend_tools.py apply in.blend out.blend today.json geo.json hour workdir [seed]
                                                                        ground truth: bake the same glaze/handwriting into the textures"""
import bpy, sys, os, json
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import relight as R, today as T
mode, src, dst = sys.argv[1:4]
bpy.ops.wm.open_mainfile(filepath=src); O = bpy.data.objects
if mode == "blank":
    if "Events" in O: bpy.data.objects.remove(O["Events"], do_unlink=True)
    for n in [o.name for o in O if o.name.startswith("Note_")]:
        nt = O[n].material_slots[0].material.node_tree; tex = [x for x in nt.nodes if x.type == "TEX_IMAGE"]; assert len(tex) == 1, n
        nt.nodes.remove(tex[0])    # Base Color falls back to the paper colour
elif mode == "apply":
    tj, gj, hour, wd = sys.argv[4], sys.argv[5], float(sys.argv[6]), sys.argv[7]; os.makedirs(wd, exist_ok=True)
    d = T.load(tj); geo = json.load(open(gj)); dial = geo["dial"]
    if len(sys.argv) > 8: bpy.context.scene.cycles.seed = int(sys.argv[8])
    # --- dial: multiply the glaze into the colour atlas (the metallic dial takes its F0 from it, so gloss follows)
    img = np.asarray(Image.open(dial["image"]).convert("RGB"), np.float32) / 255.0; h, w = img.shape[:2]
    assert [w, h] == dial["image_size"]
    A = np.full((h, w), np.nan, np.float32); Bm = np.full((h, w), np.nan, np.float32)    # plane coords of every dial texel, via the triangles
    for t in dial["tris"]:
        t = np.array(t); px_ = np.stack([t[:, 0] * w, (1 - t[:, 1]) * h], 1)
        x0, x1 = int(px_[:, 0].min()), int(px_[:, 0].max()) + 2; y0, y1 = int(px_[:, 1].min()), int(px_[:, 1].max()) + 2
        X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        den = (px_[1, 1] - px_[2, 1]) * (px_[0, 0] - px_[2, 0]) + (px_[2, 0] - px_[1, 0]) * (px_[0, 1] - px_[2, 1])
        if abs(den) < 1e-9: continue
        l0 = ((px_[1, 1] - px_[2, 1]) * (X - px_[2, 0]) + (px_[2, 0] - px_[1, 0]) * (Y - px_[2, 1])) / den
        l1 = ((px_[2, 1] - px_[0, 1]) * (X - px_[2, 0]) + (px_[0, 0] - px_[2, 0]) * (Y - px_[2, 1])) / den
        l = np.stack([l0, l1, 1 - l0 - l1], -1); ins = (l >= -1e-4).all(-1) & (X < w) & (Y < h)
        A[y0:y1, x0:x1][ins] = (l @ t[:, 2])[ins]; Bm[y0:y1, x0:x1][ins] = (l @ t[:, 3])[ins]
    ok = np.isfinite(A); print("dial texels painted:", int(ok.sum()))
    f = np.ones((h, w, 3), np.float32); f[ok] = R.glaze_factor(A[ok], Bm[ok], T.sectors(d, hour))
    out = R.srgb_enc(R.srgb_dec(img) * f); p = os.path.join(wd, "dial_diff.png")
    Image.fromarray((out * 255 + .5).astype(np.uint8)).save(p)
    mat = O["Clock_Body"].data.materials[0]; nodes = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and "_diff" in n.image.name]
    assert len(nodes) == 1, [n.image.name for n in nodes]
    new = bpy.data.images.load(p); new.colorspace_settings.name = nodes[0].image.colorspace_settings.name; nodes[0].image = new
    # --- notes: paper + ink texture on the existing UV "UV" (v up)
    for n, lines in T.note_split(d).items():
        mat = O[n].material_slots[0].material; nt = mat.node_tree; b = nt.nodes["Principled BSDF"]
        ink = R.note_ink(lines); paper = np.array(geo["notes"][n]["paper"], np.float32)
        tex = R.srgb_enc(R.note_texture(paper, ink)); p = os.path.join(wd, f"{n}.png")
        Image.fromarray((tex * 255 + .5).astype(np.uint8)).save(p)
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(p); t.image.colorspace_settings.name = "sRGB"
        uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "UV"; nt.links.new(uvn.outputs["UV"], t.inputs["Vector"])
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
else: raise SystemExit("mode?")
bpy.ops.wm.save_as_mainfile(filepath=dst)
