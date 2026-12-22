"""Assemble the Sun Lakes scene (Park Lake) into a .blend from whatever modules exist; optionally render it.

    python build.py [--season photo|july (default photo)] [--minute N] --res WxH --spp N --out out/build/v1_photo.png [--lod 1024] [--cliff-dx 5]
    --out *.blend  -> save the scene only;  --out *.png -> save <same>.blend and render the PNG (Cycles CPU, OIDN).
    --minute: minutes after local midnight; default: sky_tod.PHOTO_MINUTE for photo, 19:00 for july.

Module rule: a module whose file is absent gets a loud, named stand-in (`STANDIN: <module>`, boxes/planes); a module whose file exists
is imported and called, and any error in it stops the build. build.status lists REAL / STANDIN per module for the last build
(also stored in the .blend as scene["status"]).

Layout (world frame of terrain.py: x east, y north, z above the lake surface, metres):
  camera   data/camera.json (camera.py): position, blender_rotation_euler_xyz_deg, focal_mm on a 36 mm sensor.
  terrain  terrain.load() / terrain.sample() -> one radial LOD mesh "Terrain" centred on the camera: rings r_i = r0*q^i with n angular
           steps (--lod), so cells are ~square and grow with distance: 6 cm at 10 m, 6 m at 1 km for n=1024; r 0.3 m .. 20 km.
           DEM water (z <= WATER_EPS) is pushed to LAKE_BED so the Lake plane never z-fights it. Faces are cut out (all corners
           inside) where another module owns the ground: the cliffs rectangle and veg's lawn box (veg_common: CGF x -22..24, y -4..34).
  cliffs   cliffs.build(h, dx, origin, lod="far", season) on a DEM grid resampled at --cliff-dx over the view wedge
           (heading +- (hfov/2 + 12) deg, CLIFF_RANGE metres from the camera): benchified basalt mesh + boulders / sage.
  lake     plane "Lake" at z = 0, 40 km; water.apply(S, lake, season) gives it its material.
  veg      veg.build(season) then veg.place_root(root, camera foot, heading CCW from east).
  sky/sun  sky_tod.apply(S, minute, season).
  ground   ground.apply(S, terrain, cam, zf, season): shrub-steppe material + near 3D scatter, lawn blend, shore bank.
  resort   resort.apply(...): lawn beyond veg's patch, more cabins, trees, reeds, road; all outside the photo frame.
  cabin    cabin.build(S, cam_obj, cam, *photo_sun()): visible resort cabin off-frame left, its eave corner placed so that the shadow
           corner lands on photo pixel (485, 669) under the photo sun (SPEC 3.4, A11). Stand-in: "CabinShadowCaster", an invisible slab.
"""
import argparse, json, math, os, resource, sys, importlib
import numpy as np
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
sys.path.insert(0, HERE)
status = {}
camera_pose = None   # Cam of the last build (preview.py --orbit)
RSS_MAX_GB = {"full": 10.0, "module": 3.0}   # full-scene preview under the flock (one at a time) / module-level tests


def mem(stage):
    """Print current / peak RSS (GB) after a build stage."""
    d = dict(l.split(":", 1) for l in open("/proc/self/status") if l.startswith(("VmRSS", "VmHWM")))
    print(f"MEM {stage}: rss {int(d['VmRSS'].split()[0]) / 1024 ** 2:.2f} GB, peak {int(d['VmHWM'].split()[0]) / 1024 ** 2:.2f} GB", flush=True)


def check_rss(where, mode="module"):
    """Assert this process's own peak RSS (VmHWM of its address space: it restarts at exec, unlike getrusage's ru_maxrss, which a
    subprocess inherits from the process that forked it) and that of its finished children is under RSS_MAX_GB[mode]: 10 GB for a
    full-scene preview / render (one at a time, under the render lock), 3 GB for module-level jobs (build without render, eye post, compare)."""
    lim = RSS_MAX_GB[mode]
    hwm = int(next(l for l in open("/proc/self/status") if l.startswith("VmHWM")).split()[1]) / 1024 ** 2
    ch = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024 ** 2
    gb = max(hwm, ch)
    print(f"peak RSS {gb:.2f} GB (self {hwm:.2f}, children {ch:.2f}) ({where}, limit {lim} GB)", flush=True)
    assert gb < lim, f"peak RSS {gb:.2f} GB >= {lim} GB ({mode}) at {where}"
    return gb


LAKE_BED = -0.4          # DEM water points are pushed down to this (Lake plane at 0)
CLIFF_RANGE = (250.0, 3500.0)
VEG_BOX = (-22.0, -4.0, 24.0, 34.0)   # veg_common: VegLawnGround extent in the camera ground frame


def have(mod):
    return os.path.isfile(os.path.join(HERE, mod + ".py"))


def standin(mod, why=""):
    print(f"STANDIN: {mod} {why}".rstrip(), flush=True)
    status[mod] = "STANDIN"


def real(mod):
    print(f"REAL: {mod}", flush=True)
    status[mod] = "REAL"
    return importlib.import_module(mod)


def mat(name, rgb, rough=0.8):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough
    return m


def box(name, lo, hi, m):
    lo, hi = np.array(lo, float), np.array(hi, float)
    bpy.ops.mesh.primitive_cube_add(location=tuple((lo + hi) / 2))
    o = bpy.context.object; o.name = name; o.scale = tuple((hi - lo) / 2); o.data.materials.append(m)
    return o


# ---------------------------------------------------------------- camera
class Cam:
    """Pose used by every adapter: xy, eye z, heading (deg clockwise from north), hfov (deg), foot z (ground under the eye)."""
    def __init__(self, x, y, z, heading, hfov, eye_h):
        self.x, self.y, self.z, self.heading, self.hfov, self.foot = x, y, z, heading, hfov, z - eye_h

    def world_to_cgf(self, x, y):   # world xy -> camera ground frame (u right, v forward)
        h = math.radians(self.heading); dx, dy = x - self.x, y - self.y
        return dx * math.cos(h) - dy * math.sin(h), dx * math.sin(h) + dy * math.cos(h)


def camera(S):
    cd = bpy.data.cameras.new("Camera"); c = bpy.data.objects.new("Camera", cd); S.collection.objects.link(c); S.camera = c
    cd.clip_start, cd.clip_end = 0.05, 60000; cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36.0
    if not have("camera"):
        standin("camera", "(origin, eye 1.6 m above z=0, heading 0 (north), hfov 60, pitch -2.4)")
        c.location = (0, 0, 1.6); c.rotation_euler = (math.radians(90 - 2.4), 0, 0); cd.lens = 18 / math.tan(math.radians(30))
        return c, Cam(0.0, 0.0, 1.6, 0.0, 60.0, 1.6), None
    real("camera")
    p = os.path.join(DATA, "camera.json")
    assert os.path.isfile(p), "camera.py exists but data/camera.json does not: run camera.py solve"
    j = json.load(open(p))
    assert j["sensor_mm"][0] == 36.0, j["sensor_mm"]
    c.location = j["position"]; c.rotation_euler = [math.radians(v) for v in j["blender_rotation_euler_xyz_deg"]]
    cd.lens = j["focal_mm"]
    print(f"camera: {j['position']} heading {j['heading_deg']} pitch {j['pitch_deg']} hfov {j['hfov_deg']} residual {j['residual']}", flush=True)
    return c, Cam(*j["position"], j["heading_deg"], j["hfov_deg"], j["eye_height_above_ground_m"]), j


# ---------------------------------------------------------------- terrain
def lod_mesh(name, zfun, cx, cy, n_ang=1024, r0=0.3, rmax=20000.0, cut=None):
    """Radial LOD grid around (cx, cy): rings r_i = r0*q^i, q = 1 + 2pi/n_ang (square cells), plus a centre fan. zfun(x, y) -> z.
    cut(x, y) -> bool array: faces whose corners are all cut are left out."""
    q = 1 + 2 * math.pi / n_ang
    nr = int(math.ceil(math.log(rmax / r0) / math.log(q))) + 1
    r = r0 * q ** np.arange(nr); r[-1] = rmax
    th = np.arange(n_ang) * 2 * math.pi / n_ang
    X = np.concatenate([[cx], (cx + r[:, None] * np.cos(th)[None]).ravel()]); Y = np.concatenate([[cy], (cy + r[:, None] * np.sin(th)[None]).ravel()])
    V = np.stack([X, Y, zfun(X, Y)], 1).astype(np.float32)
    idx = lambda a, b: 1 + a * n_ang + (b % n_ang)
    a, b = np.meshgrid(np.arange(nr - 1), np.arange(n_ang), indexing="ij"); a, b = a.ravel(), b.ravel()
    quads = np.stack([idx(a, b), idx(a, b + 1), idx(a + 1, b + 1), idx(a + 1, b)], 1)
    fan = np.stack([np.zeros(n_ang, int), 1 + np.arange(n_ang), 1 + (np.arange(n_ang) + 1) % n_ang], 1)
    ncut = 0
    if cut is not None:
        c = cut(X, Y)
        k = ~c[quads].all(1); ncut = int((~k).sum()); quads = quads[k]
        fan = fan[~c[fan].all(1)]
    me = bpy.data.meshes.new(name)
    nq, nt = len(quads), len(fan)
    loops = np.concatenate([quads.ravel(), fan.ravel()]).astype(np.int32)
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel())
    me.loops.add(len(loops)); me.loops.foreach_set("vertex_index", loops)
    me.polygons.add(nq + nt)
    me.polygons.foreach_set("loop_start", np.concatenate([np.arange(nq) * 4, nq * 4 + np.arange(nt) * 3]).astype(np.int32))
    me.update(calc_edges=True); assert not me.validate()
    me.polygons.foreach_set("use_smooth", np.ones(nq + nt, bool))
    print(f"terrain LOD: {len(V)} verts, {nr} rings, r {r0}..{rmax:.0f} m, cells {10 * 2 * math.pi / n_ang * 100:.1f} cm at 10 m, "
          f"{1000 * 2 * math.pi / n_ang:.1f} m at 1 km; {ncut} faces cut out for cliffs / veg", flush=True)
    return me


def cliff_rect(cam):
    """World-axis rectangle (x0, y0, x1, y1) around the view wedge heading +- (hfov/2 + 12), CLIFF_RANGE metres from the camera."""
    hs = np.radians(cam.heading + np.linspace(-1, 1, 9)[:, None] * (cam.hfov / 2 + 12)); r = np.array(CLIFF_RANGE)[None]
    X, Y = cam.x + r * np.sin(hs), cam.y + r * np.cos(hs)
    return float(X.min()), float(Y.min()), float(X.max()), float(Y.max())


def frame_check(T, levels, meta, cam):
    """Frame safety: camera.json carries the DEM origin (origin_latlon; copied from terrain.ORIGIN if absent), it must equal the DEM's,
    and the eye must be 1.0-2.5 m above terrain.sample at its xy."""
    if status["camera"] != "REAL":
        return
    p = os.path.join(DATA, "camera.json"); j = json.load(open(p))
    if "origin_latlon" not in j:
        j["origin_latlon"] = list(T.ORIGIN); json.dump(j, open(p, "w"), indent=1)
        print(f"camera.json: added origin_latlon {list(T.ORIGIN)} (terrain.ORIGIN)", flush=True)
    assert np.allclose(j["origin_latlon"], meta["origin_latlon"]) and np.allclose(j["origin_latlon"], T.ORIGIN), \
        ("camera.json and dem.npz are in different frames", j["origin_latlon"], meta["origin_latlon"], T.ORIGIN)
    dz = cam.z - float(T.sample(levels, np.array([cam.x]), np.array([cam.y]))[0])
    print(f"frame check: origin {j['origin_latlon']} ok; eye {dz:.2f} m above the DEM", flush=True)
    assert 1.0 <= dz <= 2.5, f"camera eye {dz:.2f} m above terrain.sample at its xy (want 1.0-2.5)"


def terrain(S, cam, lod, rect, vegcut):
    """Returns (terrain object, zf(x, y) or None)."""
    if not have("terrain"):
        standin("terrain", "(flat ground box z=0 from 500 m behind the camera to the shore 28 m ahead)")
        t = box("SI_terrain", (-3000, -500, -5), (3000, 28, 0), mat("SI_ground", (0.12, 0.25, 0.05)))
        return t, None
    T = real("terrain")
    assert os.path.isfile(os.path.join(DATA, "dem.npz")), "terrain.py exists but data/dem.npz does not: run terrain.py"
    levels, meta = T.load()
    frame_check(T, levels, meta, cam)
    def zf(x, y):
        z = T.sample(levels, x, y)
        return np.where(z <= T.WATER_EPS, LAKE_BED, z)
    def cut(x, y):
        c = np.zeros(x.shape, bool)
        if rect:
            c |= (x > rect[0]) & (x < rect[2]) & (y > rect[1]) & (y < rect[3])
        if vegcut:
            u, v = cam.world_to_cgf(x, y)
            c |= (u > VEG_BOX[0] + 0.5) & (u < VEG_BOX[2] - 0.5) & (v > VEG_BOX[1] + 0.5) & (v < VEG_BOX[3] - 0.5)
        return c
    t = bpy.data.objects.new("Terrain", lod_mesh("Terrain", zf, cam.x, cam.y, lod, cut=cut)); S.collection.objects.link(t)
    t.data.materials.append(mat("Ground", (0.15, 0.14, 0.11)))
    return t, zf


# ---------------------------------------------------------------- modules
def cliffs(S, season, zf, rect, dx):
    if not have("cliffs"):
        standin("cliffs", "(3 dark boxes: left wall, mesa, right benches)")
        m = mat("SI_basalt", (0.06, 0.055, 0.05))
        box("SI_cliff_left", (-800, 850, 0), (150, 1000, 140), m)
        box("SI_mesa", (150, 1250, 0), (620, 1450, 120), m)
        box("SI_benches_right", (620, 1500, 0), (1300, 1700, 25), m)
        return
    C = real("cliffs")
    assert zf is not None, "cliffs needs the real terrain (terrain.py)"
    nx, ny = int((rect[2] - rect[0]) // dx) + 1, int((rect[3] - rect[1]) // dx) + 1
    X, Y = np.meshgrid(rect[0] + np.arange(nx) * dx, rect[1] + np.arange(ny) * dx)   # row 0 = south
    h = zf(X.ravel(), Y.ravel()).reshape(ny, nx).astype(np.float32)
    print(f"cliffs: grid {nx}x{ny} at {dx} m over {[round(v) for v in rect]}, z {h.min():.1f}..{h.max():.1f}", flush=True)
    C.build(h, float(dx), (rect[0], rect[1]), lod="far", season=season)


def lake(S, standin_terrain):
    """Plane "Lake" at z = 0 (terrain.py's lake surface), 40 km square."""
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0)); o = bpy.context.object; o.name = "Lake"
    if standin_terrain:   # stand-in ground ends 28 m ahead: lake behind it, a bit below the lawn (camera-frame layout)
        o.name = "SI_lake"; o.location = (0, 3028, -0.3); o.scale = (6000, 6000, 1)
    else:
        o.scale = (40000, 40000, 1)
    return o


def water(S, lk, season):
    if not have("water"):
        standin("water", "(flat blue-grey glossy plane)")
        lk.data.materials.append(mat("SI_water", (0.10, 0.16, 0.22), 0.05))
        return
    real("water").apply(S, lk, season)


VEG_TEX = {"bark_brown_02": (("Diffuse", "2k"), ("Rough", "2k"), ("nor_gl", "2k"), ("Displacement", "1k"))}   # read by veg_common.bark_mat / bark_height


def veg_textures():
    """Poly Haven (CC0) bark scans that veg_common reads from data/cache/veg: downloaded once on a fresh machine, md5 checked."""
    import hashlib, urllib.request
    d = os.path.join(DATA, "cache", "veg"); os.makedirs(d, exist_ok=True)
    get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "scene-build/1"}), timeout=120).read()
    for a, maps in VEG_TEX.items():
        todo = [(m, r, os.path.join(d, f"{a}_{m}_{r}.jpg")) for m, r in maps]
        todo = [t for t in todo if not os.path.isfile(t[2])]
        j = json.loads(get("https://api.polyhaven.com/files/" + a)) if todo else None
        for m, r, p in todo:
            b = get(j[m][r]["jpg"]["url"]); assert hashlib.md5(b).hexdigest() == j[m][r]["jpg"]["md5"], p
            open(p, "wb").write(b); print("fetched", os.path.basename(p), flush=True)


def veg(S, cam, season):
    if not have("veg"):
        standin("veg", f"(season {season}: lawn box, reed box, trunk cylinder, willow spheres)")
        box("SI_lawn", (-60, -5, 0.0), (60, 15, 0.03), mat("SI_lawn", (0.15, 0.32, 0.04)))
        box("SI_reeds", (-60, 15, 0), (60, 28, 1.4), mat("SI_reeds", (0.45, 0.30, 0.15) if season == "photo" else (0.20, 0.30, 0.08)))
        bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=6, location=(-7, 13, 3)); o = bpy.context.object; o.name = "SI_trunk"
        o.data.materials.append(mat("SI_bark", (0.10, 0.08, 0.06)))
        lm = mat("SI_willow", (0.25, 0.40, 0.08))
        for n, loc, r in (("SI_willow_right", (13, 25, 4.5), 5.5), ("SI_willow_left", (-5, 17, 1.6), 1.5), ("SI_willow_centre", (1, 26, 1.8), 1.6)):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc); o = bpy.context.object; o.name = n; o.data.materials.append(lm)
        return
    veg_textures()
    V = real("veg")
    v = V.build(season)
    V.place_root(v["root"], (cam.x, cam.y, cam.foot), 90.0 - cam.heading)


def sky(S, minute, season):
    if not have("sky_tod"):
        az, el = photo_sun()
        standin("sky_tod", f"(Blender sky texture + sun lamp at the photo sun az {az:.1f} el {el:.1f}; --minute ignored)")
        w = bpy.data.worlds.new("World"); S.world = w; nt = w.node_tree
        sk = nt.nodes.new("ShaderNodeTexSky"); sk.sky_type = "MULTIPLE_SCATTERING"; sk.sun_disc = False
        sk.sun_elevation, sk.sun_rotation = math.radians(el), math.radians(az)
        nt.links.new(sk.outputs[0], nt.nodes["Background"].inputs[0]); nt.nodes["Background"].inputs[1].default_value = 0.3
        ld = bpy.data.lights.new("Sun", "SUN"); ld.energy = 4.0; ld.angle = math.radians(0.53); L = bpy.data.objects.new("Sun", ld); S.collection.objects.link(L)
        a, e = math.radians(az), math.radians(el)
        L.rotation_euler = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))).to_track_quat("Z", "Y").to_euler()
        S.view_settings.exposure = -1.0
        return None
    return real("sky_tod").apply(S, minute, season)


def ground(S, ter, cam, zf, season):
    """ground.py: dry shrub-steppe material + near 3D scatter on the Terrain, lawn blend, shore bank."""
    if not have("ground"):
        standin("ground", "(flat Ground material on the terrain)")
        return
    assert zf is not None, "ground needs the real terrain (terrain.py)"
    real("ground").apply(S, ter, cam, zf, season)


def cabin(S, c, cam):
    """cabin.py: the resort cabin off-frame left whose shadow is the photo's hard shadow; stand-in: the invisible roof slab."""
    if not have("cabin"):
        standin("cabin", "(invisible shadow-only roof slab)")
        shadow_caster(S, c, cam, *photo_sun())
        return
    return real("cabin").build(S, c, cam, *photo_sun())


def standin_root(S, cam):
    """Stand-ins (SI_*) are laid out in the camera ground frame (origin under the camera, +y = heading): parent them to an empty there."""
    root = bpy.data.objects.new("SI_root", None); S.collection.objects.link(root)
    root.location = (cam.x, cam.y, cam.foot); root.rotation_euler = (0, 0, -math.radians(cam.heading))
    for o in S.objects:
        if o.name.startswith("SI_") and o is not root and o.parent is None:
            o.parent = root


def photo_sun():
    """(az, el) world degrees of the photo's sun: sky_tod.photo_sun() (camera.json sun_az_deg / sun_el_deg, else heading - 75, el 31.5,
    SPEC 3.5); the same rule inline while sky_tod.py is absent."""
    if have("sky_tod") and hasattr(importlib.import_module("sky_tod"), "photo_sun"):
        return importlib.import_module("sky_tod").photo_sun()
    p = os.path.join(DATA, "camera.json")
    j = json.load(open(p)) if have("camera") else {"heading_deg": 0.0}
    return (float(j["sun_az_deg"]) % 360, float(j["sun_el_deg"])) if "sun_az_deg" in j else ((float(j["heading_deg"]) - 75.0) % 360, 31.5)


SHADOW_PX = {"corner": (485, 669), "top": (0, 658), "diag": (255, 853)}   # SPEC 3.4 / A11: the hard building shadow, photo pixels
CABIN_ROOF_H = 4.0   # m above the lawn


def shadow_caster(S, c, cam, sun_az, sun_el):
    """Off-camera cabin roof (SPEC 3.4): a slab "CabinShadowCaster", invisible to camera / glossy / transmission rays, placed so that
    under the photo sun its shadow's corner and two edges land on SHADOW_PX on the lawn (ground plane z = camera foot). Built from the
    photo sun in both seasons, so it is one fixed building."""
    bpy.context.view_layer.update()
    R = c.matrix_world.to_3x3(); o = c.matrix_world.translation
    f = c.data.lens / c.data.sensor_width * 1280.0
    a, e = math.radians(sun_az), math.radians(sun_el)
    sv = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    def roof(px, py):
        d = R @ Vector(((px - 640.0) / f, -(py - 426.5) / f, -1.0))
        assert d.z < 0, (px, py)
        g = o + d * ((cam.foot - o.z) / d.z)
        return g + sv * (CABIN_ROOF_H / sv.z)
    P, A, B = roof(*SHADOW_PX["corner"]), roof(*SHADOW_PX["top"]), roof(*SHADOW_PX["diag"])
    A, B = P + (A - P) * 4, P + (B - P) * 4
    C = A + B - P
    top = [P, A, C, B]; bot = [v - Vector((0, 0, 0.3)) for v in top]
    me = bpy.data.meshes.new("CabinShadowCaster")
    me.from_pydata([tuple(v) for v in top + bot], [], [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])
    me.update(); me.materials.append(mat("CabinRoof", (0.08, 0.07, 0.06)))
    ob = bpy.data.objects.new("CabinShadowCaster", me); S.collection.objects.link(ob)
    ob.visible_camera = False; ob.visible_glossy = False; ob.visible_transmission = False
    u, v = cam.world_to_cgf(P.x, P.y)
    print(f"shadow caster: photo sun az {sun_az:.1f} el {sun_el:.1f}; roof corner at CGF ({u:.1f}, {v:.1f}) m, {CABIN_ROOF_H} m up", flush=True)
    return ob


# ---------------------------------------------------------------- main
def default_minute(season):
    """photo: sky_tod.photo_minute() (the 19 July minute closest to the photo sun), else sky_tod.PHOTO_MINUTE; july: 19:00."""
    if season == "photo" and have("sky_tod"):
        T = importlib.import_module("sky_tod")
        return T.photo_minute()[0] if hasattr(T, "photo_minute") else T.PHOTO_MINUTE
    return 19 * 60


def build(season="photo", minute=None, res=(960, 640), spp=16, lod=1024, cliff_dx=5.0):
    status.clear()
    minute = default_minute(season) if minute is None else minute
    assert season in ("photo", "july") and 0 <= minute < 1440, (season, minute)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = bpy.context.scene
    S.render.engine = "CYCLES"; S.cycles.device = "CPU"; S.cycles.samples = spp; S.cycles.use_denoising = True
    S.cycles.denoiser = "OPENIMAGEDENOISE"; S.cycles.use_adaptive_sampling = True
    S.render.resolution_x, S.render.resolution_y = res; S.render.resolution_percentage = 100
    S.view_settings.view_transform = "AgX"
    S["season"], S["minute"] = season, minute
    print(f"BUILD season={season} minute={minute} ({minute // 60:02d}:{minute % 60:02d}) res={res} spp={spp}", flush=True)
    global camera_pose
    c, cam, cj = camera(S); camera_pose = cam; S["cam_pose"] = [cam.x, cam.y, cam.z, cam.heading, cam.hfov, cam.z - cam.foot]
    S.cycles.debug_use_compact_bvh = True; S.cycles.dicing_rate = 1.0; S.cycles.offscreen_dicing_scale = 16.0; S.cycles.dicing_camera = c   # cliffs' adaptive subdivision: fine only where the photo camera looks (memory)
    rect = cliff_rect(cam) if have("cliffs") else None
    ter, zf = terrain(S, cam, lod, rect, have("veg"))
    mem("terrain")
    if status["camera"] == "STANDIN" and zf is not None:
        cam.foot = float(zf(np.array([cam.x]), np.array([cam.y]))[0]); c.location.z = cam.z = cam.foot + 1.6
    cliffs(S, season, zf, rect, cliff_dx)
    mem("cliffs")
    lk = lake(S, zf is None)
    water(S, lk, season)
    mem("water")
    veg(S, cam, season)
    ground(S, ter, cam, zf, season)
    mem("ground")
    mem("veg")
    cab = cabin(S, c, cam)   # before the sky: sky_tod adds the aerial perspective to every material present
    if have("resort"):
        real("resort").apply(S, c, cam, zf, season, cab, photo_sun())
    mem("resort")
    st = sky(S, minute, season)
    mem("sky")
    if st:
        print("sky_tod:", st, flush=True)
    standin_root(S, cam)
    S["status"] = json.dumps(status)
    print("BUILD STATUS:", " ".join(f"{k}={v}" for k, v in status.items()), flush=True)
    return S


def args(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", choices=("photo", "july"), default="photo")   # photo while matching the reference
    ap.add_argument("--minute", type=int, default=None)
    ap.add_argument("--res", default="960x640"); ap.add_argument("--spp", type=int, default=16)
    ap.add_argument("--lod", type=int, default=1024, help="angular steps of the terrain LOD mesh")
    ap.add_argument("--cliff-dx", type=float, default=5.0, help="grid spacing (m) handed to cliffs.build")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    a.res = tuple(int(t) for t in a.res.split("x"))
    assert a.out.endswith((".blend", ".png")), a.out
    return a


def save_and_render(S, out):
    out = os.path.abspath(out); os.makedirs(os.path.dirname(out), exist_ok=True)
    blend = out[:-4] + ".blend" if out.endswith(".png") else out
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True, check_existing=False)
    if os.path.isfile(blend + "1"):
        os.remove(blend + "1")
    if out.endswith(".png"):
        S.render.filepath = out; S.render.image_settings.file_format = "PNG"
        bpy.ops.render.render(write_still=True)
        assert os.path.isfile(out), out
    print("wrote", blend, out if out.endswith(".png") else "", flush=True)


if __name__ == "__main__":
    a = args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    S = build(a.season, a.minute, a.res, a.spp, a.lod, a.cliff_dx)
    save_and_render(S, a.out)
    check_rss("build.py", "full" if a.out.endswith(".png") else "module")
