"""Clock-dial legibility on the approved stack, 55 deg frame: python scene/check_dial.py scene.blend out_prefix [W] [spp] [--assert]
Cycles render of the dial region (border, scene view transform, 16-bit PNG) + the clock's diffuse map rendered as emission (albedo, Standard view).
Chapter ring = bright, unsaturated albedo; numerals = dark albedo enclosed by the ring (closing of the ring mask).
Asserts: ring mean display luminance >= 1.8x the numerals'; centre (matted silver) >= 0.75x the ring; dial peak (3x3 box) display luminance < 0.9 (no hot specular sheet).
Writes out_prefix.png (beauty | albedo classes, 2x) and prints the numbers."""
import os, sys, bpy, numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view as w2c
from PIL import Image
from scipy import ndimage as ndi
a = sys.argv[1:]; ASSERT = "--assert" in a; a = [x for x in a if x != "--assert"]
blend, pre = a[0], a[1]; W = int(a[2]) if len(a) > 2 else 2880; N = int(a[3]) if len(a) > 3 else 64
if not (os.environ.get("REUSE") and os.path.exists(pre + "_albedo.png")):   # REUSE=1: analyse the previous renders
    bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; room = S.objects["Room"]; R = S.render
    H = round(W * R.resolution_y / R.resolution_x)
    body = [o for o in S.objects if o.type == "MESH" and o.name.startswith("Clock_Body") and not o.hide_render]; assert body
    Mi = room.matrix_world.inverted(); lp = [Mi @ (o.matrix_world @ Vector(c)) for o in body for c in o.bound_box]
    c = room.matrix_world @ Vector((max(p.x for p in lp), (min(p.y for p in lp) + max(p.y for p in lp)) / 2, 1.70))   # dial centre (farm.bounce_fills)
    rim = [w2c(S, S.camera, c + room.matrix_world.to_3x3() @ Vector((0, 0.24 * np.cos(t), 0.24 * np.sin(t)))) for t in np.linspace(0, 6.28, 36)]
    R.resolution_x, R.resolution_y, R.resolution_percentage = W, H, 100
    R.use_border = R.use_crop_to_border = True
    R.border_min_x, R.border_max_x = min(p.x for p in rim), max(p.x for p in rim); R.border_min_y, R.border_max_y = min(p.y for p in rim), max(p.y for p in rim)
    R.use_compositing = False; I = R.image_settings; I.media_type = "IMAGE"; I.file_format = "PNG"; I.color_depth = "16"; I.color_mode = "RGB"
    S.cycles.samples = N; S.cycles.use_denoising = True; S.cycles.device = "CPU"
    R.filepath = pre + "_beauty.png"; bpy.ops.render.render(write_still=True)
    vs = S.view_settings; vs.view_transform, vs.look, vs.exposure, vs.gamma = "Standard", "None", 0.0, 1.0
    S.cycles.samples = 16; S.cycles.use_denoising = False   # albedo: the clock's painted texture as emission (metal has no Diffuse Color pass)
    for m in bpy.data.materials:
        if not (m.node_tree and m.name.startswith("vintage_grandfather_clock_01")): continue
        nt = m.node_tree; out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
        bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if m.name.endswith("glass") or bs is None:
            nt.links.new(nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0], out.inputs["Surface"]); continue
        tex = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and "_diff" in n.image.name]; assert len(tex) == 1, (m.name, len(tex)); tex = tex[0].outputs["Color"]
        em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(tex, em.inputs["Color"]); nt.links.new(em.outputs[0], out.inputs["Surface"])
        for k in ("Displacement",):
            for l in list(out.inputs[k].links): nt.links.remove(l)
    R.filepath = pre + "_albedo.png"; bpy.ops.render.render(write_still=True)
def rd(p):
    a = np.asarray(Image.open(p)); return a[..., :3].astype(np.float32) / (255.0 if a.dtype == np.uint8 else 65535.0)   # PIL reads 16-bit RGB as 8-bit
B, A = rd(pre + "_beauty.png"), rd(pre + "_albedo.png"); assert B.shape == A.shape, (B.shape, A.shape)
lum = lambda x: x @ np.array([0.2126, 0.7152, 0.0722])
Yb, Ya = lum(B), lum(A); sat = A.max(-1) - A.min(-1)
ring = (Ya > 0.55) & (sat < 0.12)
lab, n = ndi.label(ring); assert n, "no chapter ring found"
ring = lab == 1 + np.argmax(ndi.sum(ring, lab, range(1, n + 1)))                  # the largest white component = the chapter ring
cl = ndi.binary_closing(ring, iterations=4)                                         # the ring with its numerals / minute track closed
num = cl & ~ring & (Ya < 0.45)                                                      # dark paint inside the ring band (the centre stays a hole of cl)
ring_c = ndi.binary_erosion(ring, iterations=1)                                     # no edge pixels
assert ring_c.sum() > 200 and num.sum() > 50, (ring_c.sum(), num.sum())
dial = ndi.binary_fill_holes(cl)                                                    # ring + centre: the whole dial face
peak = ndi.uniform_filter(Yb, 3)[dial].max()
ratio = Yb[ring_c].mean() / Yb[num].mean()
cen = ndi.binary_erosion(dial & ~cl, iterations=6)                                  # the centre inside the ring, off its edge (hands included: small share)
assert cen.sum() > 200, cen.sum()
cr = Yb[cen].mean() / Yb[ring_c].mean()
print(f"dial: ring {Yb[ring_c].mean():.3f} ({ring_c.sum()} px), numerals {Yb[num].mean():.3f} ({num.sum()} px), ratio {ratio:.2f} (>= 1.8), peak {peak:.3f} (< 0.9), centre {Yb[cen].mean():.3f} ({cen.sum()} px), centre/ring {cr:.2f} (>= 0.75)")
cls = np.zeros_like(B); cls[ring] = (0.9, 0.9, 0.9); cls[num] = (0.9, 0.2, 0.1)
im = (np.clip(np.concatenate([B, np.ones((B.shape[0], 4, 3)), cls], 1), 0, 1) * 255).astype(np.uint8)
Image.fromarray(im).resize((im.shape[1] * 2, im.shape[0] * 2), Image.LANCZOS).save(pre + ".png")
if ASSERT: assert ratio >= 1.8 and peak < 0.9 and cr >= 0.75, (ratio, peak, cr)   # cr: matted silvered centre, not dark brass (hands must read on it)
