"""Albedo audit. Renders DiffCol (+ GlossCol for metals) and Material Index of a built .blend and compares each
interior material with the measured ranges in docs/shading.md (section 1). Writes a false-colour PNG and prints a table.

    python scene/lookdev/audit_albedo.py scene/out/before.blend --out scene/out/audit_before [--check]

False colour: grey = outside the audited set; green ramp = inside the range; blue = darker than the range; red = brighter;
magenta = below the absolute floor 0.012 (30 sRGB); yellow = above the absolute ceiling 0.90 (243 sRGB).
--check asserts that every audited material has >= 90 % of its pixels inside its range (CI-style gate). Asserts, no error handling."""
import argparse, os, re, sys
import bpy, numpy as np

ABS_LO, ABS_HI = 0.012, 0.90   # absolute linear albedo limits for any non-emissive dielectric
# (regex on material name, class, lo, hi): pixel-level linear luminance (Rec.709) that is plausible for the class. First match wins.
RANGES = [
    (r"^(PlasterUp)", "lime plaster (upper)", 0.40, 0.85),
    (r"^(Plaster|Ceiling)", "lime plaster / ceiling", 0.30, 0.85),
    (r"^(Panel|Rail)", "walnut", 0.03, 0.25),
    (r"^Desk", "worn wood (desk)", 0.06, 0.30),
    (r"^Floor", "oak floor", 0.08, 0.35),
    (r"^Cork", "cork", 0.12, 0.40),
    (r"^(Paper|NotebookPages|NoteInk)", "paper", 0.45, 0.88),
    (r"(?i)brass|^PenGoldBody", "brass (F0 luminance)", 0.30, 0.85),
    (r"^(Book_L|NotebookCover)", "leather", 0.02, 0.30),
    (r"^(Book_C|Rug)", "fabric", 0.02, 0.40),
    (r"^Frame$", "pale frame / mat", 0.45, 0.85),
    (r"^FrameDark", "dark wood frame", 0.03, 0.20),
    (r"^vintage_grandfather_clock", "clock atlas (wood, enamel, brass)", 0.012, 0.88),
]
METAL = re.compile(r"(?i)brass|PenGoldBody")
SKIP = re.compile(r"(?i)glass|^(Alps|Cedar|Cirrus|Cloud|CuDraft|GroundNE|SunDisc|Terrain|Vine|jacaranda|tree_small|pine_tree|potted_plant|Ev(\.|$)|LampBulb|PinHole)")
LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)


def render_pass(name, w, h):
    """Route one render-layer pass to the compositor group output, write a float EXR, read it back."""
    sc = bpy.context.scene
    ng = sc.compositing_node_group
    rl = next(n for n in ng.nodes if n.bl_idname == "CompositorNodeRLayers")
    go = next(n for n in ng.nodes if n.bl_idname == "NodeGroupOutput")
    for l in list(ng.links): ng.links.remove(l)
    ng.links.new(rl.outputs[name], go.inputs[0])
    fn = os.path.abspath(f"/tmp/audit_{name.replace(' ', '_')}.exr")
    sc.render.image_settings.file_format, sc.render.image_settings.color_depth, sc.render.image_settings.color_mode = "OPEN_EXR", "32", "RGB"
    sc.render.filepath = fn
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(fn); im.colorspace_settings.name = "Non-Color"
    assert tuple(im.size) == (w, h), (tuple(im.size), w, h)
    a = np.empty(w * h * im.channels, np.float32); im.pixels.foreach_get(a)
    return a.reshape(h, w, im.channels)[::-1, :, :3].copy()   # origin top-left


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("blend"); ap.add_argument("--out", required=True); ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))
    sc = bpy.context.scene; r, c = sc.render, sc.cycles
    assert r.engine == "CYCLES"
    w = a.width; h = int(round(w * r.resolution_y / r.resolution_x))
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    c.device, c.samples, c.use_denoising, c.use_adaptive_sampling = "CPU", 4, False, False
    r.filter_size = 0.01          # no pixel-filter mixing: every pixel is one first-hit material
    r.compositor_device, r.use_compositing = "CPU", True
    vl = bpy.context.view_layer
    vl.use_pass_diffuse_color = vl.use_pass_glossy_color = vl.use_pass_material_index = True
    ng = bpy.data.node_groups.new("Audit", "CompositorNodeTree"); sc.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    ng.nodes.new("CompositorNodeRLayers"); ng.nodes.new("NodeGroupOutput")
    mats = sorted({s.material.name for o in sc.objects if o.type == "MESH" and not o.hide_render for s in o.material_slots if s.material})
    for i, n in enumerate(mats): bpy.data.materials[n].pass_index = i + 1
    diff, gloss = render_pass("Diffuse Color", w, h), render_pass("Glossy Color", w, h)
    idx = np.rint(render_pass("Material Index", w, h)[..., 0]).astype(int)
    assert idx.max() <= len(mats)
    fc = np.full((h, w, 3), 0.25, np.float32)
    print(f"{'material':34s}{'class':34s}{'px':>7s}{'mean':>7s}{'p5':>7s}{'p95':>7s}{'in%':>6s}  rgb mean")
    bad = []
    for i, n in enumerate(mats):
        m = idx == i + 1
        if not m.any() or SKIP.search(n): continue
        metal = bool(METAL.search(n))
        rgb = (gloss if metal else diff)[m]
        lum = rgb @ LUM
        cls, lo, hi = next(((k, lo, hi) for pat, k, lo, hi in RANGES if re.match(pat, n)), ("generic dielectric", ABS_LO, ABS_HI))
        ins = (lum >= lo) & (lum <= hi)
        col = np.zeros((m.sum(), 3), np.float32)
        col[:] = np.stack([0.1 * np.ones_like(lum), 0.35 + 0.6 * np.clip((lum - lo) / (hi - lo + 1e-6), 0, 1), 0.1 * np.ones_like(lum)], 1)
        col[lum < lo] = (0.1, 0.3, 1.0); col[lum > hi] = (1.0, 0.1, 0.1)
        col[lum < ABS_LO] = (1.0, 0.0, 1.0); col[lum > ABS_HI] = (1.0, 1.0, 0.0)
        fc[m] = col
        pin = 100 * ins.mean()
        print(f"{n[:33]:34s}{cls[:33]:34s}{m.sum():7d}{lum.mean():7.3f}{np.percentile(lum, 5):7.3f}{np.percentile(lum, 95):7.3f}{pin:6.0f}  {np.round(rgb.mean(0), 3)}")
        if pin < 90: bad.append((n, cls, round(float(lum.mean()), 3), (lo, hi), round(pin)))
    img = bpy.data.images.new("fc", w, h, alpha=False)
    out = np.concatenate([fc[::-1], np.ones((h, w, 1), np.float32)], -1).ravel()
    img.colorspace_settings.name = "Non-Color"; img.pixels.foreach_set(out)
    img.filepath_raw = os.path.abspath(a.out) + "_falsecolour.png"; img.file_format = "PNG"; img.save()
    print(f"\n{len(bad)} materials with < 90 % of pixels in range:")
    for b in bad: print("  ", b)
    if a.check: assert not bad, bad


main()
