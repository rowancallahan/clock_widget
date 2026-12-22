"""Quick, poorly rendered preview: build the scene (build.py), Cycles CPU at 960x640 / few spp + OIDN, eye post, compare, detail crops.

    python preview.py --season photo [--minute N] --tag v2 [--spp 16] [--lod 512] [--crops [--crop-spp 8]] [--orbit] [--minutes 780,1215] [--sun az,el] [--views cabin,site]
Run under the render lock:  flock out/.render.lock timeout 1500 <python> preview.py ...
Writes in out/build/:
  <tag>_<season>.blend, <tag>_<season>.exr (scene-linear), <tag>_<season>.png (Blender AgX view),
  <tag>_<season>_eye_srgb_8.png / _eye_p3_16.png (eyepost.eye, when eyepost.py exists: the SPEC's "final eye-post applied" image),
  <tag>_compare.png / .json (photo season only: compare.py on the eye image if present, else on the AgX PNG),
  eye post and compare run in a fresh process (memory); peak RSS asserted < 10 GB (full scene) and < 3 GB (post).
  <tag>_<season>_orbit.png + _orbit/<view>.png (--orbit only): side 40 m right, above 150 m, reverse from the reeds, 480x320, and a
  printed list of suspect one-angle objects (thin planar cards / backdrops, camera-invisible objects).
  <tag>_<season>_crops/<name>.png (--crops only): each crop re-renders the same camera with a narrowed FOV (lens x k, sensor shift to the crop centre:
  exactly the magnified sub-frame, not an upscale), AgX view, beside the matching crop of the reference photo.
"""
import argparse, json, os, subprocess, sys, time
import numpy as np
import bpy
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.append(os.path.dirname(HERE))   # scene/ last: scene/build.py is the Langhe one
import build, compare

OUT = os.path.join(HERE, "out", "build")
PW, PH = 1280, 853   # reference photo size; crop centres / widths are in its pixels
CROPS = {   # name: (cx, cy, width) in photo px
    "mesa": (700, 318, 360),
    "reeds": (470, 462, 320),
    "trunk": (60, 400, 240),
    "lawn_feet": (640, 770, 420),
    "benches_right": (960, 350, 220),
}


def render_main(S, base):
    """One Cycles render -> linear EXR + AgX PNG."""
    S.render.image_settings.file_format = "OPEN_EXR"; S.render.image_settings.color_depth = "32"
    S.render.filepath = base + ".exr"
    bpy.ops.render.render(write_still=True)
    S.render.image_settings.file_format = "PNG"; S.render.image_settings.color_depth = "8"
    bpy.data.images["Render Result"].save_render(base + ".png", scene=S)
    assert os.path.isfile(base + ".exr") and os.path.isfile(base + ".png")


def geo_lines(S, base):
    """Ray-cast geometry lines of the photo camera (photo pixels, every 4th column): the land's skyline and the far waterline, straight from the
    terrain, cliff and lake meshes (no trees, no pixels). -> <base>_geo.npz, read by compare.geometry for gates A1, A2, A4."""
    from mathutils import Vector
    dg = bpy.context.evaluated_depsgraph_get(); c = S.camera; o = c.matrix_world.translation; R = c.matrix_world.to_3x3(); f = c.data.lens / c.data.sensor_width * PW
    land = [ob.evaluated_get(dg) for ob in S.objects if ob.type == "MESH" and (ob.name == "Terrain" or (ob.name.startswith("Cliffs_") and len(ob.data.polygons) > 5000))]; assert len(land) >= 3, land
    inv = [(ob, ob.matrix_world.inverted()) for ob in land]; lake = S.objects["Lake"].matrix_world.translation.z
    def dist(x, y):   # nearest land hit along the pixel's ray (its forward depth), inf if none
        d = R @ Vector(((x - 640.0) / f, -(y - 426.5) / f, -1.0)); L = d.length; best = np.inf
        for ob, m in inv:
            ok, p, *_ = ob.ray_cast(m @ o, m.to_3x3() @ d)
            if ok: best = min(best, ((ob.matrix_world @ p) - o).length / L)
        return best, ((lake - o.z) / d.z if d.z < 0 else np.inf)
    xs = np.arange(200, 1041, 4); sky, wat = [], []
    for x in xs:
        a, b = 150.0, 372.0                                  # sky above a, land at b
        assert not np.isfinite(dist(x, a)[0]) and np.isfinite(dist(x, b)[0]), x
        while b - a > 0.25:
            m = (a + b) / 2; a, b = (a, m) if np.isfinite(dist(x, m)[0]) else (m, b)
        sky.append(b)
        y = b
        while dist(x, y)[0] < dist(x, y)[1] and y < 430: y += 0.5
        wat.append(y)
    np.savez(base + "_geo.npz", x=xs, skyline=np.array(sky), water=np.array(wat))


def render_job(blend, base, minute, what):
    """Fresh process: load the saved scene; what "" = the photo camera's frame (minute >= 0: retimed to that July minute), "crops:SPP", "all" or a comma list of orbit views."""
    bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene
    if minute >= 0:
        import sky_tod
        print("sky_tod:", sky_tod.apply(S, minute, S["season"]), flush=True)
    if what.startswith("crops:"):
        os.makedirs(base + "_crops", exist_ok=True)
        for n, (cx, cy, w) in CROPS.items():
            crop(S, n, cx, cy, w, os.path.join(base + "_crops", n + ".png"), spp=int(what[6:]))
    elif what:
        orbit(S, build.Cam(*S["cam_pose"]), base, None if what == "all" else what.split(","))
    else:
        render_main(S, base); json.dump({"el": float(S["sl_sun_el"]), "ev": float(S.view_settings.exposure)}, open(base + "_view.json", "w"))
    build.check_rss(f"render {os.path.basename(base)} {what}", "full")


def post(base, el, ev, tag, season):
    """Fresh process (no scene in memory): eye post on the EXR, then compare (photo season)."""
    final = base + ".png"
    if not build.have("eyepost"):
        print("STANDIN: eyepost (AgX view PNG only)", flush=True)
    else:
        E = build.real("eyepost")
        from gpurender import splitlib
        lin = splitlib.read_exr(base + ".exr")[..., :3] * 2.0 ** ev
        E.write(E.eye(lin, el), base + "_eye_p3_16.png", base + "_eye_srgb_8.png")
        print(f"eyepost: el {el:.1f} ev {ev:+.2f} {E.eye.info}", flush=True)
        final = base + "_eye_srgb_8.png"
    if season == "photo":
        compare.main(final, os.path.join(OUT, f"{tag}_compare.png"), geo=base + "_geo.npz")
    build.check_rss("preview post")


def crop(S, name, cx, cy, w, out, res=(480, 320), spp=8):
    cam = S.camera.data; lens, sx, sy = cam.lens, cam.shift_x, cam.shift_y
    h = w * PH / PW
    cx = min(max(cx, w / 2), PW - w / 2); cy = min(max(cy, h / 2), PH - h / 2)
    k = PW / w
    cam.lens = lens * k
    cam.shift_x = sx * k + (cx / PW - 0.5) * k
    cam.shift_y = sy * k + (0.5 - cy / PH) * (PH / PW) * k
    rx, ry, sp = S.render.resolution_x, S.render.resolution_y, S.cycles.samples
    S.render.resolution_x, S.render.resolution_y = res; S.cycles.samples = spp
    tmp = out[:-4] + "_r.png"; S.render.filepath = tmp; S.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    cam.lens, cam.shift_x, cam.shift_y = lens, sx, sy
    S.render.resolution_x, S.render.resolution_y, S.cycles.samples = rx, ry, sp
    r = Image.open(tmp).convert("RGB")
    p = Image.open(compare.REF).convert("RGB").crop((round(cx - w / 2), round(cy - h / 2), round(cx + w / 2), round(cy + h / 2))).resize(res, Image.LANCZOS)
    sbs = Image.new("RGB", (2 * res[0] + 8, res[1]), (0, 0, 0)); sbs.paste(r, (0, 0)); sbs.paste(p, (res[0] + 8, 0)); sbs.save(out)
    os.remove(tmp)


ORBIT_RES, ORBIT_SPP, ORBIT_HFOV = (480, 320), 8, 70.0


def orbit_views(cam):
    """Off-axis views in the camera ground frame (u right, v forward, w up from the camera foot): (name, eye, target)."""
    return [("side40", (40.0, 0.0, 1.6), (0.0, 20.0, 1.5)),        # 40 m to the right of the camera, looking at the tree / reeds
            ("above150", (0.0, -60.0, 150.0), (0.0, 400.0, 0.0)),   # 150 m up, looking down the view
            ("reverse", (3.0, 13.0, 1.7), (-2.0, 0.0, 1.9)),        # from the reed edge back toward the camera
            ("cabin", (3.0, 1.0, 1.7), (-10.0, 9.0, 2.0)),          # the shadow-casting cabin
            ("site", (30.0, 55.0, 32.0), (-8.0, -10.0, 0.0))]       # over the lake, looking back at the resort


def suspects(S):
    """Objects that may only work from the photo camera: thin, large planar meshes (cards, billboards, backdrops) and camera-invisible
    objects. The Lake plane is expected. Returns a list of strings."""
    out = []
    for o in S.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        d = sorted(o.dimensions)
        if d[2] > 5 and d[0] < 0.01 * d[2] and 0 < len(o.data.polygons) <= 64 and o.name != "Lake":   # few big flat faces (instancer point clouds excluded)
            out.append(f"{o.name}: planar {d[2]:.0f} x {d[1]:.0f} x {d[0]:.2f} m (card / backdrop?)")
        if not o.visible_camera:
            out.append(f"{o.name}: invisible to camera rays (shadow-only stand-in; absent from every view)")
    return out


def orbit(S, cam, base, only=None):
    """--orbit: render ORBIT views at ORBIT_RES / ORBIT_SPP with the same scene, into <base>_orbit/<name>.png, plus a contact sheet."""
    import math
    from mathutils import Vector
    import eyepost as E
    from gpurender import splitlib
    os.makedirs(base + "_orbit", exist_ok=True)
    cd = bpy.data.cameras.new("OrbitCam"); oc = bpy.data.objects.new("OrbitCam", cd); S.collection.objects.link(oc)
    cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36; cd.lens = 18 / math.tan(math.radians(ORBIT_HFOV / 2)); cd.clip_start, cd.clip_end = 0.1, 60000
    main, rx, ry, sp = S.camera, S.render.resolution_x, S.render.resolution_y, S.cycles.samples
    S.camera = oc; S.render.resolution_x, S.render.resolution_y = ORBIT_RES; S.cycles.samples = ORBIT_SPP
    h = math.radians(cam.heading)
    w = lambda u, v, z: Vector((cam.x + u * math.cos(h) + v * math.sin(h), cam.y - u * math.sin(h) + v * math.cos(h), cam.foot + z))
    tiles = []
    for n, e, t in orbit_views(cam):
        if only and n not in only:
            continue
        oc.location = w(*e); oc.rotation_euler = (w(*t) - w(*e)).to_track_quat("-Z", "Y").to_euler()
        S.render.filepath = os.path.join(base + "_orbit", n + ".exr"); S.render.image_settings.file_format = "OPEN_EXR"
        bpy.ops.render.render(write_still=True); png = S.render.filepath[:-4] + ".png"; tiles.append(png)
        E.write(E.eye(splitlib.read_exr(S.render.filepath)[..., :3] * 2.0 ** S.view_settings.exposure, float(S["sl_sun_el"])), None, png)   # the same eye post as the main frame
    S.camera = main; S.render.resolution_x, S.render.resolution_y, S.cycles.samples = rx, ry, sp
    sheet = Image.new("RGB", (ORBIT_RES[0] * 3, ORBIT_RES[1] * math.ceil(len(tiles) / 3)))
    for i, f in enumerate(tiles):
        sheet.paste(Image.open(f).convert("RGB"), (i % 3 * ORBIT_RES[0], i // 3 * ORBIT_RES[1]))
    sheet.save(base + "_orbit.png")
    sus = suspects(S)
    print("ORBIT views:", ", ".join(n for n, *_ in orbit_views(cam)), "->", base + "_orbit.png", flush=True)
    print("ORBIT suspects (one-angle objects):", "; ".join(sus) if sus else "none", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--post"]:
        base, el, ev, tag, season = sys.argv[2:7]; post(base, float(el), float(ev), tag, season); sys.exit(0)
    if sys.argv[1:2] == ["--render"]:
        blend, base, minute, what = sys.argv[2:6]; render_job(blend, base, int(minute), what); sys.exit(0)
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", choices=("photo", "july"), default="photo"); ap.add_argument("--minute", type=int, default=None)
    ap.add_argument("--tag", default="v4"); ap.add_argument("--spp", type=int, default=16); ap.add_argument("--crop-spp", type=int, default=8)
    ap.add_argument("--lod", type=int, default=512); ap.add_argument("--cliff-dx", type=float, default=5.0)
    ap.add_argument("--crops", action="store_true", help="also re-render the detail crops (opt-in)")
    ap.add_argument("--orbit", action="store_true", help="also render 3 off-axis views (side 40 m, above 150 m, reverse from the reeds) to catch cards / holes / backdrops")
    ap.add_argument("--views", default="", help="comma list: only these orbit views, and no main frame (quick look)")
    ap.add_argument("--res", default="960x640")
    ap.add_argument("--minutes", default="", help="july: comma list of further minutes, rendered from the same build as <tag>_<HHMM>")
    ap.add_argument("--sun", default="", help="diagnostic: az,el (deg) instead of camera.json's photo sun, for every module of this run")
    ap.add_argument("--ev", type=float, default=0.0, help="diagnostic only: offset (stops) added to the exposure sky_tod set (printed loudly)")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    t0 = time.time()
    if a.sun:
        import sky_tod
        sun = tuple(float(v) for v in a.sun.split(",")); sky_tod.photo_sun = lambda *_: sun; print(f"SUN OVERRIDE: az {sun[0]} el {sun[1]} (camera.json not used)", flush=True)
    S = build.build(a.season, a.minute, tuple(int(v) for v in a.res.split('x')), a.spp, a.lod, a.cliff_dx)
    base = os.path.join(OUT, f"{a.tag}_{a.season}")
    if a.ev:
        print(f"EV OFFSET: view exposure {S.view_settings.exposure:+.2f} (sky_tod) {a.ev:+.2f} -> {S.view_settings.exposure + a.ev:+.2f}", flush=True)
        S.view_settings.exposure += a.ev
    if a.views:
        build.save_and_render(S, base + ".blend"); bpy.ops.wm.read_factory_settings(use_empty=True)
        sys.exit(subprocess.run([sys.executable, os.path.abspath(__file__), "--render", base + ".blend", base, "-1", a.views], check=True).returncode)
    build.save_and_render(S, base + ".blend")
    if a.season == "photo":
        geo_lines(S, base)
    mins = [int(v) for v in a.minutes.split(",") if v]; assert a.season == "july" or not mins
    st = " ".join(f"{k}={v}" for k, v in build.status.items()); build.check_rss("build")
    bpy.ops.wm.read_factory_settings(use_empty=True); t1 = time.time()
    run = lambda *v: subprocess.run([sys.executable, os.path.abspath(__file__), *map(str, v)], check=True)   # every render and every post in a fresh process: memory is not returned between renders
    for m in [-1] + mins:
        t = a.tag if m < 0 else f"{a.tag}_{m // 60:02d}{m % 60:02d}"; b = os.path.join(OUT, f"{t}_{a.season}"); run("--render", base + ".blend", b, m, "")
        j = json.load(open(b + "_view.json")); run("--post", b, j["el"], j["ev"], t, a.season)
    if a.orbit:
        run("--render", base + ".blend", base, -1, "all")
    if a.crops:
        run("--render", base + ".blend", base, -1, f"crops:{a.crop_spp}")
    print(f"PREVIEW {a.tag} {a.season}: build {t1 - t0:.0f} s, total {time.time() - t0:.0f} s; {st}", flush=True)
