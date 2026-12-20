# The movie render: one built scene, one Blender session per stage, only the sun/sky changes between frames (persistent data, fixed seeds).
# usage: python movie.py matte|plates|interiors|compose scene.blend OUTDIR
#   matte      T once (time independent: no lights, emission only)                                   -> OUTDIR/matte.exr
#   plates     exterior plate per frame, in tiles (checkpoint per tile)                                -> OUTDIR/plate/<HHMM>.exr   (final size, RGBA half, zeros outside the window)
#   interiors  room lighting per interior key (coarser grid than the plates)                           -> OUTDIR/interior/<HHMM>.exr
#   post       viewing post (gpurender/viewpost.py; VIEWPOST=0: the old compositor chain) per frame  -> OUTDIR/png16/ (P3 16-bit) + png8/ (sRGB 8-bit, encode input)
#   compose    frame = interior(crossfade a,b,w) + T x plate  (scene-linear, before glare/vignette)    -> OUTDIR/exr/frame_<HHMM>.exr
# Env: GPU=1, W/H (2880x1864), SS=2, NP/NI/MS spp, TILES=3x2 (cols x rows over the window box), MARGIN=48 (SS px, denoiser context around each tile), SCHED=B|A,
#      FRAMES=2030,0000 (subset, for tests), DENOISE=1, ADAPTIVE=0 (adaptive sampling changes the noise pattern from frame to frame: off), SEED_BASE=0.
# Resumable: every tile / frame / key is written as .part then renamed; a finished item is skipped, so a preempted run loses at most one tile.
import bpy, sys, os, json, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import splitlib as L, schedule as SC, sun, timeofday as TOD, composite as C
import memcut

stage, blend, O = sys.argv[1:4]
E = os.environ; W, H, SS = int(E.get("W", 2880)), int(E.get("H", 1864)), int(E.get("SS", 2)); ISS = int(E.get("INT_SS", 2))   # interior supersampling
SEED = {"plate": 1, "interior": 2, "matte": 3}   # one fixed seed per pass for every frame: the noise pattern is frozen, so it cannot shimmer
log = lambda *a: print(time.strftime("%T"), *a, flush=True)
assert stage in ("matte", "plates", "interiors", "compose", "post") and W > 0 and H > 0 and SS in (1, 2, 3, 4)
sel = [m for m in SC.frames(E.get("SCHED", "B")) if not E.get("FRAMES") or SC.name(m) in E["FRAMES"].split(",")]
assert sel, "no frame selected"
keys = SC.interior_keys(SC.frames(E.get("SCHED", "B")))
ikeys = [m for m in keys if not E.get("FRAMES") or m in {k % 1440 for f in sel for k in SC.bracket(keys, f)}]   # interior keys the selected frames blend from


def out(*p):
    d = os.path.join(O, *p[:-1]); os.makedirs(d, exist_ok=True); return os.path.join(d, p[-1])


def save(S, arr, path, depth="16"):
    """atomic EXR write: .part, then rename."""
    L.write_exr(S, arr, path[:-4] + ".part.exr", depth); os.replace(path[:-4] + ".part.exr", path)


def open_scene(part):
    bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene
    miss = [i.filepath for i in bpy.data.images if i.source == "FILE" and i.packed_file is None and not os.path.exists(bpy.path.abspath(i.filepath))]
    assert not miss, f"{len(miss)} missing textures (blend moved? paths are relative): {miss[:3]}"
    L.tx_setup(S); L.no_stamp(S); memcut.check(S)   # textures from the .tx cache; camera = the memcut camera
    if E.get("GPU") == "1":
        from gpurender import gpu; gpu.enable(S)
    R, cy = S.render, S.cycles
    R.compositor_device = "CPU"   # always CPU: a compute-only GPU container (Fluid) has no EGL and the GPU compositor aborts; a blend saved without build_compositor keeps Blender's GPU default: aborts without EGL (BlendBack)
    cy.samples = int(E[{"plate": "NP", "interior": "NI", "matte": "MS"}[part]]); cy.seed = SEED[part] + int(E.get("SEED_BASE", 0)); cy.use_animated_seed = False
    cy.use_denoising = E.get("DENOISE", "1") == "1" and part != "matte"
    cy.use_adaptive_sampling = E.get("ADAPTIVE", "0") == "1" and part != "matte"
    R.use_persistent_data = True; R.use_compositing = False; R.use_sequencer = False
    k = SS if part == "plate" else ISS if part == "interior" else 1
    R.resolution_x, R.resolution_y, R.resolution_percentage = W * k, H * k, 100
    if part == "interior" and cy.use_denoising:   # supersampled interior: OIDN High + Accurate with albedo + normal BEFORE the downsample, then a noise-matched blend-back
        cy.denoiser, cy.denoising_input_passes, cy.denoising_prefilter, cy.denoising_quality = "OPENIMAGEDENOISE", "RGB_ALBEDO_NORMAL", "ACCURATE", "HIGH"
        if E.get("GPU") == "1": cy.denoising_use_gpu = True
        bb = float(E.get("BLEND_BACK", 0.15))
        if bb > 0:
            S.view_layers[0].cycles.denoising_store_passes = True; R.use_compositing = True
            ng = bpy.data.node_groups.new("BlendBack", "CompositorNodeTree"); S.compositing_node_group = ng
            ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            rl, mx, go = ng.nodes.new("CompositorNodeRLayers"), ng.nodes.new("ShaderNodeMix"), ng.nodes.new("NodeGroupOutput")
            mx.data_type, mx.blend_type = "RGBA", "MIX"; mx.inputs[0].default_value = bb
            ng.links.new(rl.outputs["Image"], mx.inputs[6]); ng.links.new(rl.outputs["Noisy Image"], mx.inputs[7]); ng.links.new(mx.outputs[2], go.inputs[0])
    return S


def render(S):
    """one render -> linear RGBA (top row first). Written to a scratch EXR: the Render Result image is empty in background mode."""
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_mode = "RGBA"; I.color_depth = "32"; I.exr_codec = "ZIP"
    S.render.filepath = out("scratch.exr"); bpy.ops.render.render(write_still=True)
    return L.read_exr(S.render.filepath)


def set_time(S, m, cam0):
    st = TOD.apply(S, sun.at(SC.hhmm(m)))
    assert S.camera.matrix_world == cam0, "camera moved"   # identical camera in every frame
    return st


if stage == "matte":
    f = out("matte.exr")
    if not os.path.exists(f):
        S = open_scene("matte"); L.make_matte(S); S.cycles.max_bounces = 2; S.cycles.volume_bounces = 1
        save(S, render(S), f); log("matte done")

elif stage == "interiors":
    S = open_scene("interior"); L.make_interior(S); cam0 = S.camera.matrix_world.copy(); t0 = time.time(); n = 0
    for m in ikeys:
        f = out("interior", SC.name(m) + ".exr")
        if os.path.exists(f):
            continue
        set_time(S, m, cam0); a = render(S); save(S, a.reshape(H, ISS, W, ISS, 4).mean((1, 3)) if ISS > 1 else a, f); n += 1
        log(f"interior {SC.name(m)} {n} done, {(time.time() - t0) / n:.1f} s each")

elif stage == "plates":
    S = open_scene("plate"); ext, glass, inter = L.groups(S); cam0 = S.camera.matrix_world.copy()
    (x0, y0, x1, y1), _ = L.aperture(S, glass, W, H, SS)
    bx0, by0, bx1, by1 = x0 // SS, y0 // SS, -(-x1 // SS), -(-y1 // SS)              # window box in final pixels (outward-aligned to SS)
    (ax0, ay0, ax1, ay1), cov = L.aperture(S, glass, W, H, 1, pad=0)
    alpha = np.zeros((H, W), np.float32); alpha[ay0:ay1, ax0:ax1] = cov
    nc, nr = map(int, E.get("TILES", "3x2").split("x")); M = int(E.get("MARGIN", 48))
    xs, ys = np.linspace(bx0, bx1, nc + 1).round().astype(int), np.linspace(by0, by1, nr + 1).round().astype(int)
    tiles = [(xs[i], ys[j], xs[i + 1], ys[j + 1]) for j in range(nr) for i in range(nc)]
    L.make_plate(S); R = S.render; R.use_border = True; R.use_crop_to_border = True
    log(f"plate box {bx0, by0, bx1, by1} px of {W}x{H} = {(bx1 - bx0) * (by1 - by0) / (W * H):.1%}, {len(tiles)} tiles, margin {M}")
    t0 = time.time(); n = 0
    for m in sel:
        nm = SC.name(m); f = out("plate", nm + ".exr")
        if os.path.exists(f):
            continue
        set_time(S, m, cam0); parts = []
        for ti, (a, b, c, d) in enumerate(tiles):
            tf = out("parts", "plate", nm, f"t{ti}.exr"); parts.append(tf)
            if os.path.exists(tf):
                continue
            rx0, ry0, rx1, ry1 = max(a * SS - M, bx0 * SS), max(b * SS - M, by0 * SS), min(c * SS + M, bx1 * SS), min(d * SS + M, by1 * SS)
            e = 0.25   # sub-pixel nudge: the border is truncated to whole pixels
            R.border_min_x, R.border_max_x = (rx0 + e) / (W * SS), (rx1 + e) / (W * SS)
            R.border_min_y, R.border_max_y = (H * SS - ry1 + e) / (H * SS), (H * SS - ry0 + e) / (H * SS)
            r = render(S)
            assert r.shape[:2] == (ry1 - ry0, rx1 - rx0), (r.shape, (ry1 - ry0, rx1 - rx0))
            core = r[b * SS - ry0:d * SS - ry0, a * SS - rx0:c * SS - rx0, :3]
            t = np.ones((d - b, c - a, 4), np.float32); t[..., :3] = core.reshape(d - b, SS, c - a, SS, 3).mean((1, 3))
            save(S, t, tf)
        P = np.zeros((H, W, 4), np.float32)
        for (a, b, c, d), tf in zip(tiles, parts):
            P[b:d, a:c] = L.read_exr(tf)
        P[..., 3] = alpha; assert np.isfinite(P).all() and P[..., :3].max() > 0, nm
        save(S, P, f); [os.remove(p) for p in parts]; os.rmdir(os.path.dirname(parts[0])); n += 1
        log(f"plate {nm} {n}/{len(sel)} done, {(time.time() - t0) / n:.1f} s each, ETA {(time.time() - t0) / n * (len(sel) - n) / 60:.0f} min")

elif stage == "compose":
    S = bpy.context.scene; T = L.read_exr(out("matte.exr")); cache = {}
    interior = lambda m: cache.setdefault(m % 1440, L.read_exr(out("interior", SC.name(m) + ".exr")))
    bt = SC.blend_table(keys); t0 = time.time(); n = 0
    for m in sel:
        f = out("exr", f"frame_{SC.name(m)}.exr")
        if os.path.exists(f):
            continue
        a, b, w = bt[m]
        I = interior(a) if w == 0 else (1 - w) * interior(a) + w * interior(b)
        lin = C.compose(I, T, L.read_exr(out("plate", SC.name(m) + ".exr")))
        save(S, lin, f); n += 1
        if len(cache) > 3:
            cache.pop(next(iter(cache)))
        log(f"compose {SC.name(m)} {n}/{len(sel)}")

if stage == "post" and E.get("VIEWPOST", "1") != "0":   # MacBook-Air viewing post (gpurender/viewpost.py): glare before AgX, P3 16-bit + sRGB 8-bit fallback
    from gpurender import viewpost as VP
    bpy.ops.wm.open_mainfile(filepath=blend); lk = bpy.context.scene.view_settings.look; lk = None if lk in ("None", "") else lk; t0 = time.time(); n = 0
    for m in sel:
        f = out("png16", f"frame_{SC.name(m)}.png")
        if os.path.exists(f):
            continue
        el = sun.at(SC.hhmm(m))["el"]; lin = L.read_exr(out("exr", f"frame_{SC.name(m)}.exr")); lin[..., :3] = TOD.purkinje(lin[..., :3], el)
        VP.run(lin, TOD.exposure(el), lk, f, out("png8", f"frame_{SC.name(m)}.png")); n += 1
        log(f"viewpost {SC.name(m)} {n}/{len(sel)}")
elif stage == "post":
    P = C.Post(blend, W, H, grain=E.get("GRAIN", "0") == "1"); t0 = time.time(); n = 0
    for m in sel:
        f = out("png16", f"frame_{SC.name(m)}.png")
        if os.path.exists(f):
            continue
        el = sun.at(SC.hhmm(m))["el"]; lin = L.read_exr(out("exr", f"frame_{SC.name(m)}.exr")); lin[..., :3] = TOD.purkinje(lin[..., :3], el)   # night frames only
        P.run(lin, f + ".part.png", ev=TOD.exposure(el), depth=16); os.replace(f + ".part.png", f)
        f8 = out("png8", f"frame_{SC.name(m)}.png"); P.run(lin, f8 + ".part.png", ev=TOD.exposure(el), depth=8)   # encode.py reads png8/ (sRGB tagged)
        from gpurender import viewpost as VP; VP.tag_icc(f8 + ".part.png"); os.replace(f8 + ".part.png", f8); n += 1
        log(f"post {SC.name(m)} {n}/{len(sel)}")
