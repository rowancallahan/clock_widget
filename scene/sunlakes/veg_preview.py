"""CPU Cycles previews of the vegetation alone (placeholder sky / sun / lake / far-cliff silhouette, provisional photo camera).

    flock out/.render.lock timeout 1500 <python> veg_preview.py --season photo --views main,tree,willows,reeds,lawn
views: main (photo camera, everything), tree, willows, reeds, lawn (each element alone), reedclose, sway (4-frame strip),
       feet (lawn at the camera's feet), bakecheck (no render: baked-wind path vs the npz), sbs (side-by-sides from main_<season>.png).
Output: out/veg/<view>_<season>.png.  --res W (default 960), --spp (default 48), --quick (tiny densities, smoke test)."""
import argparse, math, os, sys, time
import numpy as np
import bpy
from mathutils import Vector, Euler
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.append(os.path.dirname(HERE))     # scene/: gpurender
import veg_common as C   # noqa: E402
import veg, veg_reeds, veg_tree    # noqa: E402
import resource    # noqa: E402

# photo cliff-top row by column (rough silhouette of the far shore for the placeholder backdrop)
CLIFF = [(0, 205), (50, 205), (300, 222), (440, 262), (520, 282), (580, 268), (700, 268), (790, 282), (850, 315), (870, 335), (1000, 340), (1280, 345)]


def scene_setup(res, spp):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = spp; sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"; sc.cycles.max_bounces = 4; sc.cycles.transparent_max_bounces = 24
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.03
    sc.render.threads_mode = "FIXED"; sc.render.threads = 4
    sc.render.resolution_x = res; sc.render.resolution_y = int(round(res / 1.5)); sc.render.resolution_percentage = 100
    sc.render.fps = 24
    sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = 1.1
    w = bpy.data.worlds.new("PreviewWorld"); sc.world = w
    nt = w.node_tree; bg = nt.nodes.get("Background") or nt.nodes.new("ShaderNodeBackground")
    # sky: brighter / paler towards the horizon
    tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    rp = nt.nodes.new("ShaderNodeValToRGB"); nt.links.new(sep.outputs["Z"], rp.inputs[0])
    rp.color_ramp.elements[0].position = 0.0; rp.color_ramp.elements[0].color = (0.42, 0.58, 0.85, 1)   # Generated Z of the world = view dir z
    rp.color_ramp.elements[1].position = 0.6; rp.color_ramp.elements[1].color = (0.12, 0.28, 0.75, 1)
    nt.links.new(rp.outputs[0], bg.inputs["Color"]); bg.inputs["Strength"].default_value = 1.0
    out = nt.nodes.get("World Output") or nt.nodes.new("ShaderNodeOutputWorld"); nt.links.new(bg.outputs[0], out.inputs[0])
    sun = bpy.data.lights.new("PreviewSun", "SUN"); sun.energy = 7.0; sun.angle = math.radians(0.53)
    so = bpy.data.objects.new("PreviewSun", sun); sc.collection.objects.link(so)
    to_sun = Vector((-0.731, 0.196, 0.653)).normalized()         # handoff README: photo sun az 118.0 (75 deg left of the heading 193), el 40.8
    so.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()
    cam = bpy.data.cameras.new("PreviewCam"); cam.sensor_fit = "HORIZONTAL"; cam.sensor_width = 36.0; cam.clip_end = 5000.0; cam.clip_start = 0.02
    co = bpy.data.objects.new("PreviewCam", cam); sc.collection.objects.link(co); sc.camera = co
    # placeholder lake + far cliff silhouette (preview only; water.py / cliffs.py own the real ones)
    lm = bpy.data.materials.new("PreviewLake"); b = lm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.03, 0.05, 0.07, 1); b.inputs["Roughness"].default_value = 0.08
    wz = float(C.water_z())
    me = bpy.data.meshes.new("PreviewLake"); me.from_pydata([(-800, 10, wz), (800, 10, wz), (800, 1300, wz), (-800, 1300, wz)], [], [(0, 1, 2, 3)])
    me.materials.append(lm); lo = bpy.data.objects.new("PreviewLake", me); sc.collection.objects.link(lo)
    D = 1200.0; V, F = [], []
    for i, (u, r) in enumerate(CLIFF):
        x = (u - 640) / C.CAM["f_px"] * D * 1.3
        V += [(x, D, wz), (x, D, C.CAM["h"] + (C.CAM["row_horizon"] - r) * D / C.CAM["f_px"])]
        if i:
            F.append((2 * i - 2, 2 * i, 2 * i + 1, 2 * i - 1))
    cm = bpy.data.materials.new("PreviewCliff"); cb = cm.node_tree.nodes["Principled BSDF"]
    cb.inputs["Base Color"].default_value = (0.05, 0.045, 0.04, 1); cb.inputs["Roughness"].default_value = 0.9
    me = bpy.data.meshes.new("PreviewCliff"); me.from_pydata(V, [], F); me.materials.append(cm)
    o = bpy.data.objects.new("PreviewCliff", me); sc.collection.objects.link(o)
    # lidar marsh beyond the lawn mesh (terrain / build.py own the real ground)
    xs, ys = np.linspace(-45, 70, 116), np.linspace(30, 140, 111)
    X, Y = np.meshgrid(xs, ys); Z = C.ground_dem(X, Y)
    nx = len(xs); V = np.stack([X.ravel(), Y.ravel(), Z.ravel()], -1)
    F = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(len(ys) - 1) for i in range(nx - 1)]
    mm = bpy.data.materials.new("PreviewMarsh"); mb = mm.node_tree.nodes["Principled BSDF"]
    mb.inputs["Base Color"].default_value = (0.10, 0.075, 0.045, 1); mb.inputs["Roughness"].default_value = 0.95
    me = bpy.data.meshes.new("PreviewMarsh"); me.from_pydata(V.tolist(), [], F); me.materials.append(mm)
    o = bpy.data.objects.new("PreviewMarsh", me); sc.collection.objects.link(o)
    return co


def real_sky(season, minute):
    """The scene's own sky, sun and exposure (sky_tod.apply), turned from world axes into the camera ground frame."""
    import sky_tod
    sc = bpy.context.scene; st = sky_tod.apply(sc, minute, season); h = C.CAM["heading"]
    bpy.data.objects["PreviewSun"].hide_render = True; bpy.data.objects["Sun"].name = "PreviewSunReal"
    az, el = float(sc["sl_sun_az"]) - h, float(sc["sl_sun_el"])
    bpy.data.objects["PreviewSunReal"].rotation_euler = Vector(sky_tod.sun_vec(el, az)).to_track_quat("Z", "Y").to_euler()
    for nt in [sc.world.node_tree, sky_tod.aerial_group()]:
        for n in nt.nodes:
            if n.bl_idname == "ShaderNodeTexSky":
                sky_tod.aim(n, el, az)
    print("sky:", st, flush=True)


def rss(stage):
    """Current and peak resident memory (MB)."""
    d = dict(l.split(":", 1) for l in open("/proc/self/status") if l.startswith(("VmRSS", "VmHWM")))
    print(f"MEM {stage}: rss {int(d['VmRSS'].split()[0]) / 1024:.0f} MB, peak {int(d['VmHWM'].split()[0]) / 1024:.0f} MB", flush=True)


def lin_render(path):
    """Render to a linear EXR -> exposed scene-linear array (h, w, 3)."""
    from gpurender import splitlib
    sc = bpy.context.scene; f = sc.render.image_settings; f.file_format = "OPEN_EXR"; f.color_depth = "32"
    render(path); rss("after render, before the eye post"); f.file_format = "PNG"; f.color_depth = "8"
    a = splitlib.read_exr(path)[..., :3] * 2.0 ** sc.view_settings.exposure; os.remove(path)
    return a


def eye_png(a, png):
    """The scene's eye post (eyepost.eye) on an exposed linear frame -> sRGB PNG."""
    import eyepost
    eyepost.write(eyepost.eye(a, float(bpy.context.scene["sl_sun_el"])), png[:-4] + "_p3.png", png); os.remove(png[:-4] + "_p3.png")


def cam_photo(co):
    co.data.lens = C.CAM["f_px"] / C.CAM["W"] * 36.0
    co.location = (0, 0, C.CAM["h"]); co.rotation_euler = C.cam_euler()


def cam_look(co, pos, target, lens):
    co.data.lens = lens; co.location = pos
    co.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()


def show(v, keep):
    """keep: set of object names that render (plus the preview helpers); instanced protos stay excluded."""
    for o in bpy.data.objects:
        if o.name.startswith("Preview"):
            o.hide_render = o.name == "PreviewSun"
            continue
        if o.users_collection and any(c.name.endswith("Protos") for c in o.users_collection):
            continue
        o.hide_render = o.name not in keep


def render(path):
    t = time.time()
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"rendered {os.path.basename(path)} in {time.time() - t:.0f} s", flush=True)


def render_crop(name, tag, season):
    """Only the photo box of veg_sbs.CROPS[name] at 1280 px, pasted into the last full linear frame (main_<season>.npy) so the eye post adapts
    to the whole picture; writes its side-by-side."""
    import veg_sbs
    from PIL import Image
    r = bpy.context.scene.render; W, H = C.CAM["W"], C.CAM["H"]; x0, y0, x1, y1 = veg_sbs.CROPS[name][0]
    r.resolution_x, r.resolution_y = W, H; r.use_border = True; r.use_crop_to_border = True
    r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = x0 / W, x1 / W, 1 - y1 / H, 1 - y0 / H
    a = lin_render(os.path.join(C.OUT, "_c.exr")); r.use_border = False; r.use_crop_to_border = False
    p = os.path.join(C.OUT, f"main_{season}.npy"); full = np.load(p)
    full[y0:y0 + a.shape[0], x0:x0 + a.shape[1]] = a; np.save(p, full); q = os.path.join(C.OUT, "_c.png"); eye_png(full, q)
    veg_sbs.one(name, Image.open(q).crop((x0, y0, x1, y1)), os.path.join(C.OUT, "crops" + tag), season)


def check_bake(v):
    """Baked-wind interface test: synthetic npz -> EXR -> modifier; compare evaluated tip positions with the npz values."""
    o = v["reeds"]
    os.makedirs(C.CACHE, exist_ok=True)
    npz = veg_reeds.synthetic_bake(o, os.path.join(C.CACHE, "reed_bake_test.npz"))
    exr = veg_reeds.bake_to_exr(npz, os.path.join(C.CACHE, "reed_bake_test.exr"))
    veg_reeds.export_stems(o, os.path.join(C.OUT, "reed_stems.npz"))   # wind/bake.py --stems out/veg/reed_stems.npz
    tip = np.load(npz)["tip"]; dzb = np.load(npz)["dz"]
    veg_reeds.set_baked(o, exr, tip.shape[0])
    veg_reeds.set_input(o, "Keep Attributes", 1)
    sc = bpy.context.scene
    errs = []
    for f in (3, 17, 40):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg); me = ev.data
        n = len(me.vertices)
        def get(name, k):
            a = me.attributes[name]; arr = np.empty(n * k, np.float32 if a.data_type != "INT" else np.int32)
            a.data.foreach_get("vector" if k == 3 else "value", arr); return arr.reshape(n, k) if k == 3 else arr
        co = np.empty(n * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(n, 3)
        sid, sw, piv = get("stem_id", 1), get("sway", 1), get("pivot", 3)
        sel = sw > 0.999                       # stem tips; the rest pose comes from a zero-wind evaluation below
        errs.append((f, sid[sel], co[sel], sw[sel]))
    for nm, val in (("Source", 0), ("Mean Bend", 0.0), ("Gust", 0.0), ("Flutter", 0.0)):
        veg_reeds.set_input(o, nm, val)
    sc.frame_set(1)
    dg = bpy.context.evaluated_depsgraph_get(); me = o.evaluated_get(dg).data
    rest = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", rest); rest = rest.reshape(-1, 3)
    out = []
    # the selection order is identical between evaluations (same topology), so recompute the mask on the rest mesh
    a = me.attributes["sway"]; sw_all = np.empty(len(me.vertices), np.float32); a.data.foreach_get("value", sw_all)
    sel = sw_all > 0.999
    for f, sid, co, sw in errs:
        d = co - rest[sel]
        want = tip[f % tip.shape[0], sid]; wz = dzb[f % tip.shape[0], sid] * sw ** 3
        out.append((f, float(np.abs(d[:, :2] - want).max()), float(np.abs(d[:, 2] - wz).max()), float(np.abs(want).max())))
    veg_reeds.set_input(o, "Source", 0); veg_reeds.set_input(o, "Keep Attributes", 0)
    print("BAKECHECK frame, max |xy offset - tip| (m), max |z offset - dz sway^3| (m), max |tip| (m):", out, flush=True)
    return out


def sbs(season):
    from PIL import Image, ImageDraw
    ref = Image.open(C.REF).convert("RGB")
    ren = Image.open(os.path.join(C.OUT, f"main_{season}.png")).convert("RGB").resize(ref.size, Image.LANCZOS)
    def lab(im, t):
        d = ImageDraw.Draw(im); d.rectangle([0, 0, 8 * len(t) + 8, 16], fill=(0, 0, 0)); d.text((4, 2), t, fill=(255, 255, 255)); return im
    full = Image.new("RGB", (1280, 427 * 2 + 4)); full.paste(lab(ref.resize((640, 427)), "photo"), (0, 0)); full.paste(lab(ren.resize((640, 427)), "veg " + season), (640, 0))
    blend = Image.blend(ref, ren, 0.5).resize((640, 427)); full.paste(lab(blend, "50/50 overlay"), (320, 431))
    full.save(os.path.join(C.OUT, f"sbs_full_{season}.png"))
    for name, box, scale, horiz in (("trunk", (0, 250, 120, 520), 2, True), ("reeds", (100, 410, 1080, 500), 1, False), ("willow", (1030, 120, 1280, 460), 1, True)):
        a, b = ref.crop(box), ren.crop(box)
        a = a.resize((a.width * scale, a.height * scale), Image.LANCZOS); b = b.resize(a.size, Image.LANCZOS)
        im = Image.new("RGB", (a.width * 2 + 6, a.height) if horiz else (a.width, a.height * 2 + 6), (0, 0, 0))
        im.paste(lab(a, "photo"), (0, 0)); im.paste(lab(b, "veg " + season), (a.width + 6, 0) if horiz else (0, a.height + 6))
        im.save(os.path.join(C.OUT, f"sbs_{name}_{season}.png"))


def tree_names(v):
    return {n for n in v["trees"] if n.startswith("VegOldCottonwood")}


def tree_overlay(v, co, season):
    """Silhouette of the cottonwood from the photo camera over the photo; RMS (px) between the trace and the rendered centrelines."""
    from PIL import Image, ImageDraw
    import json, veg_trace
    from scipy import ndimage as nd
    sc = bpy.context.scene
    show(v, tree_names(v))
    for o in bpy.data.objects:
        if o.name.startswith("Preview"):
            o.hide_render = True
    cam_photo(co)
    sc.render.film_transparent = True; sc.render.resolution_x, sc.render.resolution_y = 1280, 853
    spp = sc.cycles.samples; sc.cycles.samples = 4; sc.cycles.use_denoising = False
    p = os.path.join(C.OUT, f"_sil_{season}.png"); render(p)
    sc.render.film_transparent = False; sc.cycles.samples = spp; sc.cycles.use_denoising = True
    A = np.asarray(Image.open(p).convert("RGBA"), float)[..., 3] / 255.0
    os.remove(p)
    M = A > 0.5
    T = json.load(open(veg_trace.OUT))["branches"]
    X1, Y1 = veg_trace.X1, veg_trace.Y1
    # trunk: rendered right edge per row vs traced right edge (its left edge is outside the frame)
    t0 = np.array(T[0]["pts"]); w0 = np.array(T[0]["w"])
    er = []
    for (u, vv), w in zip(t0, w0):
        r = int(round(vv))
        if not 0 <= r < 495 or 190 < r < 240 or 275 < r < 330:     # skip the root flare and the rows where the hero limb / stub join
            continue
        row = M[r, :140]; xs = np.nonzero(row[:int(u + w)])[0]
        run = xs[xs > u - 5] if len(xs) else xs
        if len(run):
            e = run[0]
            while e + 1 < 140 and row[e + 1]:
                e += 1
            er.append(e + 0.5 - (u + w / 2))
    er = np.array(er)
    print("trunk right-edge error by row (px):", [round(float(e_), 1) for e_ in er[::6]], flush=True)
    # main limbs: traced points to the rendered medial axis of the thick (>= 3 px) silhouette parts
    sk = veg_trace.thin(M[:Y1, :X1]); dt = nd.distance_transform_edt(M[:Y1, :X1])
    thick = sk & (dt >= 1.0)
    dist = nd.distance_transform_edt(~thick)
    res = {"trunk (right edge)": float(np.sqrt(np.mean(er ** 2)))}
    allm = []
    for b in T:
        if b["kind"] != "main":
            continue
        P = np.round(np.array(b["pts"])).astype(int); ok = (P[:, 0] < X1) & (P[:, 1] < Y1)
        d = dist[P[ok, 1], P[ok, 0]]; allm.append(d)
        res[b["name"]] = float(np.sqrt(np.mean(d ** 2)))
    res["main limbs (all)"] = float(np.sqrt(np.mean(np.concatenate(allm) ** 2)))
    tw = [np.array(b["pts"]) for b in T if b["kind"] == "twig"]
    Pt = np.round(np.concatenate(tw)).astype(int); okt = (Pt[:, 0] < X1) & (Pt[:, 1] < Y1)
    dall = nd.distance_transform_edt(~sk)
    res["twigs (to any rendered centreline)"] = float(np.sqrt(np.mean(dall[Pt[okt, 1], Pt[okt, 0]] ** 2)))
    res["rendered silhouette px inside the traced mask band (+-3 px)"] = None
    ref = Image.open(C.REF).convert("RGB")
    im = np.asarray(ref, float).copy()
    im[M] = im[M] * 0.25 + np.array([255, 40, 200]) * 0.75
    out = Image.fromarray(im.astype(np.uint8))
    d = ImageDraw.Draw(out)
    for b in T:
        if b["kind"] in ("trunk", "main"):
            d.line([tuple(q) for q in b["pts"]], fill=(0, 255, 0), width=1)
    crop = out.crop((0, 0, 640, 540)).resize((1280, 1080), Image.LANCZOS)
    dd = ImageDraw.Draw(crop)
    lines = ["cottonwood silhouette (magenta) from the photo camera; trace of trunk / main limbs (green)", "RMS px:"] + \
            [f"  {k}: {v_:.2f}" for k, v_ in res.items() if v_ is not None]
    dd.rectangle([0, 1080 - 16 * len(lines) - 8, 760, 1080], fill=(0, 0, 0))
    for i, t in enumerate(lines):
        dd.text((6, 1080 - 16 * len(lines) - 4 + 16 * i), t, fill=(255, 255, 255))
    crop.save(os.path.join(C.OUT, "tree_overlay.png"))
    out.save(os.path.join(C.OUT, "tree_overlay_full.png"))
    print("TREE OVERLAY RMS px:", json.dumps({k: round(v_, 2) for k, v_ in res.items() if v_ is not None}), flush=True)


def tree_orbit(v, co, season, res, spp):
    """The cottonwood from the photo camera, from 90 deg to its side, from behind and from above: one 2x2 sheet."""
    from PIL import Image, ImageDraw
    sc = bpy.context.scene
    show(v, tree_names(v) | {"VegLawnGround"})
    for o in bpy.data.objects:
        if o.name in ("PreviewMarsh", "PreviewCliff"):
            o.hide_render = True
    ob = bpy.data.objects["VegOldCottonwood"]
    V = np.empty(len(ob.data.vertices) * 3, np.float32); ob.data.vertices.foreach_get("co", V); V = V.reshape(-1, 3)[::50]
    V = (np.array(ob.matrix_world) @ np.c_[V, np.ones(len(V))].T).T[:, :3]
    c = np.r_[V[:, 0].mean(), V[:, 1].mean(), V[:, 2].min() + 7.0]
    R_ = 32.0
    views = [("photo camera", None), ("side (90 deg, from the right)", (c[0] + R_, c[1], c[2])), ("behind", (c[0] + 3, c[1] + R_, c[2] + 2)),
             ("above", (c[0], c[1] - 0.01, c[2] + R_ + 10))]
    sc.render.resolution_x = res // 2; sc.render.resolution_y = int(res / 3); sc.cycles.samples = min(spp, 24)
    ims = []
    for k, (lab, pos) in enumerate(views):
        if pos is None:
            cam_photo(co)
        else:
            cam_look(co, pos, tuple(c), 24)
        p = os.path.join(C.OUT, f"_orb{k}.png"); render(p)
        im = Image.open(p).convert("RGB"); os.remove(p)
        ImageDraw.Draw(im).rectangle([0, 0, 8 * len(lab) + 8, 16], fill=(0, 0, 0)); ImageDraw.Draw(im).text((4, 2), lab, fill=(255, 255, 255))
        ims.append(im)
    W, H = ims[0].size
    sheet = Image.new("RGB", (2 * W + 4, 2 * H + 4))
    for k, im in enumerate(ims):
        sheet.paste(im, ((k % 2) * (W + 4), (k // 2) * (H + 4)))
    sheet.save(os.path.join(C.OUT, f"tree_orbit{'' if season == 'photo' else '_' + season}.png"))


def gp(x, y, dz):
    """CGF point dz above the ground."""
    return (x, y, float(C.ground_z(x, y)) + dz)


def sway_strip(v, co, season, res, spp):
    from PIL import Image
    sc = bpy.context.scene
    o = v["reeds"]
    for nm, val in (("Gust", 0.45), ("Mean Bend", 0.12), ("Flutter", 0.06)):
        veg_reeds.set_input(o, nm, val)
    show(v, {"VegReeds", "VegLawnGround", "PreviewMarsh"})
    cam_look(co, gp(-1.0, 13.0, 1.1), gp(-1.6, 18.0, 0.8), 30)
    sc.render.resolution_x = res // 2; sc.render.resolution_y = int(res / 3); sc.cycles.samples = spp
    ims = []
    for k, f in enumerate((1, 13, 25, 37)):
        sc.frame_set(f)
        p = os.path.join(C.OUT, f"_sway{k}.png"); render(p); ims.append(Image.open(p).convert("RGB"))
    W, H = ims[0].size
    strip = Image.new("RGB", (W * 2 + 4, H * 2 + 4))
    for k, im in enumerate(ims):
        strip.paste(im, ((k % 2) * (W + 4), (k // 2) * (H + 4)))
    strip.save(os.path.join(C.OUT, f"sway_{season}.png"))
    ims[0].save(os.path.join(C.OUT, f"sway_{season}.gif"), save_all=True, append_images=ims[1:] + ims[-2:0:-1], duration=250, loop=0)
    for k in range(4):
        os.remove(os.path.join(C.OUT, f"_sway{k}.png"))
    for nm, val in (("Gust", 0.10), ("Mean Bend", 0.05), ("Flutter", 0.025)):
        veg_reeds.set_input(o, nm, val)
    sc.frame_set(1)


def bake_gif(v, co, season, npz, every=12):
    """The baked band (wind/bake_band.py) played through the geometry-nodes rig: every 12th frame of the 16 s loop -> out/veg/wind_<season>.gif."""
    from PIL import Image
    sc = bpy.context.scene; o = v["reeds"]; F, N = np.load(npz)["tip"].shape[:2]
    assert N == len(o.data.vertices), ("bake and band differ", N, len(o.data.vertices))
    os.makedirs(C.CACHE, exist_ok=True); veg_reeds.set_baked(o, veg_reeds.bake_to_exr(npz, os.path.join(C.CACHE, f"band_{season}.exr")), F)
    show(v, set(v["trees"]) - tree_names(v) | {"VegReeds", "VegLawnGround", "VegLawnFringe", "PreviewMarsh"}); cam_look(co, gp(1.0, 11.0, 1.5), gp(-1.5, 24.0, 0.9), 32)
    sc.render.resolution_x, sc.render.resolution_y = 400, 240; sc.cycles.samples = 10; sc.view_settings.exposure += 0.6; ims = []
    for f in range(0, F, every):
        sc.frame_set(f); p = os.path.join(C.OUT, "_g.png"); render(p); ims.append(Image.open(p).convert("RGB"))
    pal = ims[0].quantize(96); ims = [i.quantize(palette=pal, dither=Image.Dither.NONE) for i in ims]
    ims[0].save(os.path.join(C.OUT, f"wind_{season}.gif"), save_all=True, append_images=ims[1:], duration=int(1000 * every / 30), loop=0, optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="photo"); ap.add_argument("--views", default="main")
    ap.add_argument("--res", type=int, default=960); ap.add_argument("--spp", type=int, default=48); ap.add_argument("--quick", action="store_true")
    ap.add_argument("--parts", default="trees,reeds,lawn")
    ap.add_argument("--tag", default=""); ap.add_argument("--minute", type=int, default=19 * 60)          # july; photo uses the photo sun
    a = ap.parse_args()
    assert a.res <= 1280 and a.spp <= 64
    views = a.views.split(",")
    os.makedirs(C.OUT, exist_ok=True)
    if views == ["sbs"]:
        return sbs(a.season)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    t = time.time()
    v = veg.build(a.season, parts=tuple(a.parts.split(",")), reed_density=8.0 if a.quick else 60.0, lawn_dens=(30.0, 10.0) if a.quick else (220.0, 42.0))
    print(f"built veg {a.season} in {time.time() - t:.0f} s", flush=True)
    rss("built")
    co = scene_setup(a.res, a.spp)
    sc = bpy.context.scene
    sc.frame_set(1)
    real_sky(a.season, a.minute)
    allv = {o.name for o in bpy.data.objects}
    trees = set(v.get("trees", {})); lawn = {"VegLawnGround", "VegLawnBlades0", "VegLawnBlades1", "VegLawnFlora", "VegLawnFringe"}
    for view in views:
        sc.render.resolution_x = a.res; sc.render.resolution_y = int(round(a.res / 1.5)); sc.cycles.samples = a.spp
        p = os.path.join(C.OUT, f"{view}_{a.season}{"" if a.spp >= 16 and a.res >= 960 else "_test"}.png")                 # quick tests never overwrite a judged frame
        if view.startswith("crop:"):
            show(v, allv); cam_photo(co); render_crop(view[5:], a.tag, a.season)
        elif view == "main":
            show(v, allv); cam_photo(co); sc.render.resolution_y = int(round(a.res * 853 / 1280)); f_ = lin_render(p[:-4] + ".exr")
            eye_png(f_, p)
            if a.res == 1280 and a.spp >= 16:
                np.save(p[:-4] + ".npy", f_)
        elif view == "tree":
            tx, ty = veg_tree.OLD_TREE
            show(v, {"VegOldCottonwood", "VegLawnGround"}); cam_look(co, (tx + 9.0, ty - 17.0, 4.0), (tx + 1.5, ty, 5.2), 22); render(p)
        elif view == "willows":
            show(v, trees - {"VegOldCottonwood"} | {"VegLawnGround", "PreviewMarsh"}); cam_look(co, (1.0, 4.0, 2.2), (2.5, 30.0, 1.0), 26); render(p)
        elif view == "reeds":
            show(v, {"VegReeds", "VegLawnGround", "PreviewMarsh"}); cam_photo(co); render(p)
        elif view == "lawn":
            show(v, lawn); cam_photo(co); render(p)
        elif view == "reedclose":
            show(v, {"VegReeds", "VegLawnGround", "VegLawnBlades1", "PreviewMarsh"}); cam_look(co, gp(-2.0, 14.0, 1.1), gp(-1.4, 17.5, 0.7), 35); render(p)
        elif view == "feet":
            show(v, lawn); cam_look(co, (0.0, 0.0, 1.6), (0.0, 1.6, 0.0), 30); render(p)
        elif view == "sway":
            sway_strip(v, co, a.season, a.res, min(a.spp, 24))
        elif view == "treeoverlay":
            tree_overlay(v, co, a.season)
        elif view == "orbit":
            tree_orbit(v, co, a.season, a.res, a.spp)
        elif view == "bakegif":
            bake_gif(v, co, a.season, os.path.join(C.HERE, "out", "wind", f"reed_band_{a.season}.npz"))
        elif view == "bakecheck":
            check_bake(v)
        else:
            raise AssertionError(view)
        print(f"view {view} done at {time.time() - t:.0f} s, peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB", flush=True)


if __name__ == "__main__":
    main()
