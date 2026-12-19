"""Cork-board note legibility: LAYOUT=headon2 WAINSCOT=b python scene/check_notes.py scene.blend out_prefix HH:MM [W] [spp] [--assert]
Cycles render of the board region around the two Note_* sheets (border, scene view transform), the key's light via timeofday (interior_only)
unless HH:MM is the build time. Display luminance: paper = median of each sheet's middle 60 % (the handwriting is a small share), ink = its
3rd percentile, cork = median outside both sheets (x1.15 margin).
Default 2880: at 1440 the handwriting strokes are 1-2 px and anti-aliasing keeps the ink from its true value.
Asserts (vs the scene before farm.bounce_fills got the note fills, same method, 2880/32 spp, NOTE_TEXT=1; --base prints those): paper >= 1.5x BASE and <= 0.85,
cork <= 1.10x BASE, paper - ink >= 0.40 on each sheet,
corner patches (inset 10 %, paper pixels only) >= 0.85x the centre patch on each sheet (no spotlight pool). Writes out_prefix_HHMM.png (2x) and prints the numbers."""
import os, sys, bpy, numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view as w2c
from PIL import Image
BASE = {"20:30": ((0.341, 0.325), 0.112), "12:00": ((0.366, 0.350), 0.114)}   # paper (Note_0, Note_1), cork: the --quality final scene with the two NoteFill lights removed (pale yellow in, --base at 2880; text contrast 0.29 / 0.28 at 20:30). Preview-quality pre-fill scene was (0.333, 0.301) 0.110 / (0.342, 0.308) 0.104
a = sys.argv[1:]; ASSERT = "--assert" in a; BASEMODE = "--base" in a; a = [x for x in a if x not in ("--assert", "--base")]   # --base: the scene before the fills (prints only)
blend, pre, key = a[0], a[1], a[2]; W = int(a[3]) if len(a) > 3 else 2880; N = int(a[4]) if len(a) > 4 else 32
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from gpurender import timeofday as TOD, sun
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; R = S.render
R.resolution_y = round(W * R.resolution_y / R.resolution_x); R.resolution_x = W; R.resolution_percentage = 100
TOD.apply(S, sun.at(key), interior_only=True)
notes = sorted((o for o in S.objects if o.type == "MESH" and o.name.startswith("Note_")), key=lambda o: o.name); assert len(notes) == 2, notes
assert sum(1 for o in S.objects if o.name.startswith("NoteFill_")) == (0 if BASEMODE else 2), "note fills (farm.bounce_fills): none with --base, two otherwise"
boxes = []
for o in notes:
    c = [w2c(S, S.camera, o.matrix_world @ Vector(v)) for v in o.bound_box]; boxes.append((min(p.x for p in c), max(p.x for p in c), min(p.y for p in c), max(p.y for p in c)))
R.use_border = R.use_crop_to_border = True
R.border_min_x, R.border_max_x = min(b[0] for b in boxes) - 0.03, max(b[1] for b in boxes) + 0.03
R.border_min_y, R.border_max_y = min(b[2] for b in boxes) - 0.04, max(b[3] for b in boxes) + 0.04
R.use_compositing = False; I = R.image_settings; I.file_format = "PNG"; I.color_mode = "RGB"
S.cycles.samples = N; S.cycles.use_denoising = True; S.cycles.device = "CPU"
R.filepath = f"{pre}_{key.replace(':', '')}_raw.png"; bpy.ops.render.render(write_still=True)
im = np.asarray(Image.open(R.filepath).convert("RGB")) / 255.; Y = im @ [0.2126, 0.7152, 0.0722]; h, w = Y.shape
bx0, by0, sx, sy = R.border_min_x, R.border_min_y, R.border_max_x - R.border_min_x, R.border_max_y - R.border_min_y
def px(x0, x1, y0, y1): return int((x0 - bx0) / sx * w), int((x1 - bx0) / sx * w), int(h - (y1 - by0) / sy * h), int(h - (y0 - by0) / sy * h)
paper, ink, uni, out = [], [], [], np.ones_like(Y, bool)
for x0, x1, y0, y1 in boxes:
    cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    X0, X1, Y0, Y1 = px(cx - 0.6 * hw, cx + 0.6 * hw, cy - 0.6 * hh, cy + 0.6 * hh); z = Y[Y0:Y1, X0:X1]; assert z.size > 200, z.shape
    paper.append(float(np.median(z))); ink.append(float(np.percentile(z, 3)))
    def pm(fx0, fx1, fy0, fy1):   # paper-only median of a patch (fractions of the sheet box): pixels below 0.8x the patch's 90th percentile are ink
        X0, X1, Y0, Y1 = px(x0 + fx0 * 2 * hw, x0 + fx1 * 2 * hw, y0 + fy0 * 2 * hh, y0 + fy1 * 2 * hh); q = Y[Y0:Y1, X0:X1]; assert q.size > 30, q.shape
        return float(np.median(q[q >= 0.8 * np.percentile(q, 90)]))
    cen = pm(0.4, 0.6, 0.4, 0.6); cor = float(np.median([pm(a, a + 0.15, b, b + 0.15) for a in (0.10, 0.75) for b in (0.10, 0.75)]))
    uni.append(cor / cen)
    X0, X1, Y0, Y1 = px(cx - 1.15 * hw, cx + 1.15 * hw, cy - 1.15 * hh, cy + 1.15 * hh); out[max(Y0, 0):Y1, max(X0, 0):X1] = False
assert out.sum() > 2000, out.sum()
cork = float(np.median(Y[out])); (bp, bc) = ((paper[0], paper[1]), cork) if BASEMODE else BASE[key]
rp = [p / b for p, b in zip(paper, bp)]; rc = cork / bc; con = [p - i for p, i in zip(paper, ink)]
print(f"notes {key}: paper {paper[0]:.3f} {paper[1]:.3f} (x{rp[0]:.2f} x{rp[1]:.2f}, >= 1.5, <= 0.85), cork {cork:.3f} (x{rc:.2f}, <= 1.10), "
      f"text contrast {con[0]:.3f} {con[1]:.3f} (>= 0.40), corners/centre {uni[0]:.2f} {uni[1]:.2f} (>= 0.85)")
Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).resize((w * 2, h * 2), Image.LANCZOS).save(f"{pre}_{key.replace(':', '')}.png")
if ASSERT: assert min(rp) >= 1.5 and max(paper) <= 0.85 and rc <= 1.10 and min(con) >= 0.40 and min(uni) >= 0.85, (rp, paper, rc, con, uni)   # cork 1.10: a lit sheet, not a lit board; uni: no spot pool
