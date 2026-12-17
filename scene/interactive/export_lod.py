"""Built study .blend -> raw glTF parts + HDR panoramas for the interactive viewer, then node pack.mjs -> shipped tiers.

    LAYOUT=headon2 WAINSCOT=b python scene/interactive/export_lod.py --blend study.blend [--raw DIR] [--inspect] [--fast]

Parts (all lighting baked in Cycles at the build's --time; the viewer runs no lights):
  hero   LOD0: clock (dial, hands, pendulum, body as separate nodes), desk, chair, lamp, cork board; albedo + lightmap atlases
  lod1   every other interior object: decimated, one joined mesh, albedo + lightmap + normal map baked from the hi-poly copy
  shell  walls / floor / ceiling / panelling / windows: one joined mesh, 4k albedo + 2k lightmap
  near   near meadow + vineyard as one cylinder strip of alpha cards, textured from a clipped (<= 30 m) equirect render
  pano_HHMM.hdr  equirect exterior from the camera position, interior hidden, one per --times entry
The wallpaper render path is untouched: this script only reads the .blend (never saves it).
"""
import argparse, json, math, os, subprocess, sys, time
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
assert os.environ.get("LAYOUT") == "headon2", "export_lod targets LAYOUT=headon2 (room constants come from build.py)"
import build as B  # noqa: E402  (module constants only; main() is not run)

ap = argparse.ArgumentParser()
ap.add_argument("--blend", required=True)
ap.add_argument("--raw", default=os.path.join(HERE, "..", "out", "interactive_raw"))
ap.add_argument("--assets", default=os.path.join(HERE, "viewer", "assets"))
ap.add_argument("--times", default="20:30,17:00,12:00", help="panorama times; the first must be the build time (lightmaps are baked for it)")
ap.add_argument("--samples", type=int, default=24, help="lightmap bake samples (a masked Gaussian cleans the rest)")
ap.add_argument("--reuse", action="store_true", help="keep panoramas and the near strip already in --raw (they do not depend on the bakes)")
ap.add_argument("--resume", action="store_true", help="skip parts already exported to --raw (state.json); implies --reuse")
ap.add_argument("--inspect", action="store_true", help="print the classification and tri counts, export nothing")
ap.add_argument("--fast", action="store_true", help="quarter-size bakes, 8 samples: pipeline smoke test only")
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
os.makedirs(a.raw, exist_ok=True)
a.reuse = a.reuse or a.resume
T0 = time.time()
log = lambda *s: print(f"[{time.time() - T0:6.0f}s]", *s, flush=True)

bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))
sc = bpy.context.scene
room = bpy.data.objects["Room"]
cam = sc.camera
RI = room.matrix_world.inverted()
EYE = cam.matrix_world.translation.copy()
BUILD_TIME = a.times.split(",")[0]
S = 4 if a.fast else 1                                 # texture size divisor for --fast
SAMPLES = 8 if a.fast else a.samples
HERO = {   # group -> name prefixes of the top-level objects (their whole hierarchy joins the group); checked in this order
    "lamp": ("DeskLamp",), "clock": ("Clock",), "desk": ("Desk_",), "chair": ("ChairRoot", "Chair"), "cork": ("CorkBoard", "BoardFrame"),
}
CLOCK_NODES = ("Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand", "Clock_Pendulum", "Clock_Dial")   # kept as separate glTF nodes
SHELL = ("CottoFloor", "Shell_", "Wall", "Floor", "Ceiling", "Beam", "Panel", "Wainscot", "Dado", "Skirting", "Rail", "Win", "Reveal", "Sill", "Lintel", "Cornice", "Plaster", "Shutter", "Frame", "Jamb")
HERO_TRIS, SHELL_TRIS, LOD1_TRIS = 95000, 60000, 150000   # default tier; pack.mjs simplifies further for "low"
GL = lambda v: [v[0], v[2], -v[1]]                     # Blender Z-up -> glTF Y-up


def tri_count(o):
    me = o.data
    return sum(len(p.vertices) - 2 for p in me.polygons)


def top_ancestor(o):
    while o.parent and o.parent != room:
        o = o.parent
    return o


def world_center(o):
    return o.matrix_world @ (sum((Vector(c) for c in o.bound_box), Vector()) / 8)


def interior(o):
    """bbox centre inside the room box (walls included); everything else is exterior. Objects outside the view layer (instancing prototypes) never count."""
    if o.name not in bpy.context.view_layer.objects:
        return False
    c = RI @ world_center(o)
    return abs(c.x) <= B.RX / 2 + B.WALL_T + 0.05 and abs(c.y) <= B.RY / 2 + B.WALL_T + 0.05 and -0.3 <= c.z <= B.H + 0.6


def is_glass(o):
    ms = [s.material for s in o.material_slots if s.material]
    return "Glass" in o.name or (ms and all("glass" in m.name.lower() for m in ms))


def group_of(o):
    if o.name.startswith(CLOCK_NODES) or top_ancestor(o).name.startswith("Clock"):
        return "clock"
    top = top_ancestor(o).name
    for g, pre in HERO.items():
        if top.startswith(pre) or o.name.startswith(pre):
            return g
    if o.name.startswith(SHELL) or top.startswith(SHELL):
        return "shell"
    return "lod1"


# ----------------------------------------------------------------------------- 1. realise everything interior as plain meshes
def realise():
    """convert interior curves/text/instances/modifiers to meshes; drop glass, volumes, non-rendered objects"""
    for o in list(bpy.data.objects):
        if o.instance_type == "COLLECTION" and o.instance_collection and interior(o):
            bpy.ops.object.select_all(action="DESELECT"); bpy.context.view_layer.objects.active = o; o.select_set(True)
            bpy.ops.object.duplicates_make_real(use_base_parent=True, use_hierarchy=True)
    conv = [o for o in bpy.data.objects if o.type in ("MESH", "CURVE", "FONT", "SURFACE", "META") and not o.hide_render and interior(o)]
    bpy.ops.object.select_all(action="DESELECT")
    for o in conv:
        o.hide_set(False); o.hide_viewport = False; o.select_set(True)
    bpy.context.view_layer.objects.active = conv[0]
    bpy.ops.object.convert(target="MESH")              # applies modifiers, realises geometry-node instances
    out, cut = [], []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or not interior(o):
            continue
        if is_glass(o) or o.name.startswith(("SunDisc", "Motes", "Atmos")) or not o.data.polygons:
            continue
        gl = [i for i, s_ in enumerate(o.material_slots) if s_.material and "glass" in s_.material.name.lower()]
        if gl:                                         # mixed object (clock body door): keep it, delete only the glass faces
            if o.data.users > 1:
                o.data = o.data.copy()
            bm = bmesh.new(); bm.from_mesh(o.data)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in gl], context="FACES")
            bm.to_mesh(o.data); bm.free()
        if any(cutout(s_.material) == "transparent" for s_ in o.material_slots if s_.material):
            cut.append(o.name)                         # Transparent-BSDF decals (cracks, wear, rings) would bake as opaque black quads
            continue
        assert not o.particle_systems, f"{o.name}: particles survive convert"
        out.append(o)
    log("dropped Transparent-BSDF objects:", cut)
    return out


def cutout(m):
    """"transparent": coverage from a Transparent BSDF (dropped); "alpha": a linked Principled Alpha (alpha mask baked); None"""
    if not m.node_tree:
        return None
    nodes = list(m.node_tree.nodes) + [n for g in m.node_tree.nodes if g.bl_idname == "ShaderNodeGroup" and g.node_tree for n in g.node_tree.nodes]
    if any(n.bl_idname == "ShaderNodeBsdfTransparent" for n in nodes):
        return "transparent"
    if any(n.bl_idname == "ShaderNodeBsdfPrincipled" and n.inputs["Alpha"].links for n in nodes):
        return "alpha"
    return None


INT = realise()
G = {}
for o in INT:
    G.setdefault(group_of(o), []).append(o)
counts = {g: sum(tri_count(o) for o in os_) for g, os_ in G.items()}
log("groups", {g: (len(v), counts[g]) for g, v in G.items()})
if a.inspect:
    for g, os_ in sorted(G.items()):
        top = sorted(os_, key=tri_count, reverse=True)[:12]
        print(f"== {g}: {len(os_)} objects, {counts[g]} tris; biggest:", [(o.name, tri_count(o)) for o in top])
    print("clock nodes:", [o.name for o in G.get("clock", []) if o.name.startswith(CLOCK_NODES)])
    print("alpha objects:", [o.name for o in INT if any(cutout(s_.material) == "alpha" for s_ in o.material_slots if s_.material)])
    print("desk names:", sorted({o.name for o in G.get("desk", [])}))
    print("shell names:", sorted({o.name for o in G.get("shell", [])})[:80])
    print("lod1 names:", sorted({o.name for o in G.get("lod1", [])})[:200])
    sys.exit(0)
for g in ("clock", "desk", "chair", "lamp", "cork", "shell", "lod1"):
    assert G.get(g), f"group {g} is empty: classification broke"
for n in CLOCK_NODES[:3]:
    assert bpy.data.objects.get(n) in G["clock"], f"{n} missing from the clock group"

def export(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(a.raw, f"{name}.glb"), export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_cameras=False, export_lights=False, export_texcoords=True, export_normals=True,
                              export_tangents=False, export_materials="EXPORT", export_image_format="AUTO", export_extras=True,
                              export_animations=False)



# ----------------------------------------------------------------------------- 2. panoramas (exterior only, before anything is joined)
def set_time(hhmm):
    """sun lamp, sky texture and sun disc for another time of day. Time-dependent haze tints of the exterior modules stay at the build time."""
    el, az = B.sun_at(hhmm)
    sv = B.sun_vec(max(el, -3), az)
    for n in sc.world.node_tree.nodes:
        if n.bl_idname == "ShaderNodeTexSky":
            n.sun_direction = sv
    sun = bpy.data.objects["Sun"]
    sun.rotation_euler = sv.to_track_quat("Z", "Y").to_euler()
    sun.data.energy = 6.0 * max(0.0, math.sin(math.radians(el))) ** 0.6 if el > 0 else 0.0
    k = min(1, max(0, el / 25.0)); k = k * k * (3 - 2 * k)
    sun.data.color = (1.0, 0.55 + 0.42 * k, 0.30 + 0.58 * k)
    disc = bpy.data.objects.get("SunDisc")
    if disc:
        disc.location = sv * 5000
        disc.hide_render = el <= -1
    return el, 1.0 if el > 20 else (0.8 if el > 3 else 1.8)   # build.py's exposure rule


def pano_camera():
    cd = bpy.data.cameras.new("PanoCam"); cd.type = "PANO"; cd.panorama_type = "EQUIRECTANGULAR"
    po = bpy.data.objects.new("PanoCam", cd); sc.collection.objects.link(po)
    po.location = EYE
    po.rotation_euler = (math.pi / 2, 0, -math.pi / 2)   # measured: Blender +X -> u 0.5, +Y -> u 0.25, +Z up == three.js equirect UVs of the glTF axes
    return po


def render_panos():
    hidden = [o for o in INT if not o.hide_render]
    for o in bpy.data.objects:                         # the interior (and its lights' fixtures) are geometry in the viewer
        if o.type == "MESH" and interior(o) and not o.hide_render:
            o.hide_render = True; hidden.append(o)
    old_cam, old_res = sc.camera, (sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage)
    sc.camera = pano_camera()
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 2048 // S, 1024 // S, 100
    sc.cycles.samples = 4 if a.fast else 48; sc.cycles.use_denoising = True; sc.cycles.use_adaptive_sampling = True
    sc.render.image_settings.file_format = "HDR"
    panos = []
    for i, t in enumerate(a.times.split(",")):
        el, ev = set_time(t)
        sc.render.film_transparent = False; sc.camera.data.clip_end = 1e5
        f = f"pano_{t.replace(':', '')}.hdr"
        sc.render.filepath = os.path.join(a.raw, f)
        if not (a.reuse and os.path.exists(sc.render.filepath)):
            bpy.ops.render.render(write_still=True)
        panos.append(dict(time=t, file=f, w=2048 // S, h=1024 // S, sun_el=round(el, 1), exposure=ev))
        log("pano", t, f"el {el:.1f}")
    nj = os.path.join(a.raw, "near.json")
    if a.reuse and os.path.exists(nj):
        near = json.load(open(nj))
    else:
        near = near_layer()
        json.dump(near, open(nj, "w"))
    set_time(BUILD_TIME)
    for o in hidden:
        o.hide_render = False
    bpy.data.objects.remove(sc.camera)
    sc.camera = old_cam
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = old_res
    sc.render.film_transparent = False
    return panos, near


NEAR_R, NEAR_CLIP = 14.0, 30.0


def near_layer():
    """equirect of the exterior clipped at 30 m (meadow, vineyard, wall, track) with alpha -> one cylinder strip around the eye"""
    sc.render.film_transparent = True
    sc.camera.data.clip_end = NEAR_CLIP
    sc.render.image_settings.file_format = "OPEN_EXR"; sc.render.image_settings.color_mode = "RGBA"
    fp = os.path.join(a.raw, "near.exr")
    sc.render.filepath = fp
    bpy.ops.render.render(write_still=True)
    sc.render.image_settings.file_format = "HDR"
    im = bpy.data.images.load(fp)
    w, h = im.size
    p = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(p); p = p.reshape(h, w, 4)   # row 0 = bottom
    al = p[..., 3]
    rows = np.where(al.max(1) > 0.02)[0]
    assert len(rows), "near layer is empty: nothing exterior within 30 m"
    r0, r1 = max(0, rows.min() - 2, int(h * (0.5 - 50 / 180))), min(h, rows.max() + 3)   # below -50 deg is never visible through a window
    band = p[r0:r1]
    rgb = band[..., :3] / np.maximum(band[..., 3:], 1e-4)            # un-premultiply
    smax = float(np.percentile(rgb[band[..., 3] > 0.5], 99.5))
    th = 1 << int(math.ceil(math.log2(max(16, (r1 - r0) * 2))))       # POT height, at least the source rows (x2 for 2048 source)
    tw = 4096 // S
    lin = np.clip(rgb / smax, 0, 1)
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
    out = np.concatenate([srgb, np.clip(band[..., 3:], 0, 1)], -1)
    from PIL import Image
    img = Image.fromarray((out[::-1] * 255 + 0.5).astype(np.uint8), "RGBA").resize((tw, th), Image.LANCZOS)
    png = os.path.join(a.raw, "near.png"); img.save(png)
    el0, el1 = [(r / h - 0.5) * math.pi for r in (r0, r1)]               # equirect row -> elevation (rad)
    build_strip(png, el0, el1, smax)
    return dict(radius=NEAR_R, clip=NEAR_CLIP, el0=math.degrees(el0), el1=math.degrees(el1), scale=smax, tex=[tw, th])


def build_strip(png, el0, el1, smax):
    """cylinder of radius NEAR_R around the eye; uv = the equirect mapping, so the strip lines up with the panorama from the eye"""
    NA, NE = 96, 12
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    grid = [[bm.verts.new(EYE + Vector((NEAR_R * math.cos(t), NEAR_R * math.sin(t), NEAR_R * math.tan(e))))
             for t in [2 * math.pi * i / NA for i in range(NA + 1)]] for e in [el0 + (el1 - el0) * j / NE for j in range(NE + 1)]]
    for j in range(NE):
        for i in range(NA):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                th = 2 * math.pi * ii / NA                                   # Blender azimuth atan2(y, x); u = 0.5 - th / 2pi (measured mapping)
                lp[uvl].uv = (0.5 - th / (2 * math.pi) + (1.0 if th > math.pi else 0.0), jj / NE)
    bm.normal_update()
    me = bpy.data.meshes.new("NearStrip"); bm.to_mesh(me); bm.free()
    for f in me.polygons:   # face inward (toward the eye)
        f.flip()
    o = bpy.data.objects.new("NearStrip", me); sc.collection.objects.link(o)
    m = unlit_material("NearStrip", png, blend=True)
    me.materials.append(m)
    o["near_scale"] = smax
    export([o], "near")


def unlit_material(name, png, blend=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(png)
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if blend:
        nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
        m.surface_render_method = "BLENDED"
    return m


# ----------------------------------------------------------------------------- 3. bake groups
def make_group_unique(objs, g):
    """own mesh data and own material copies per group, so one group's bake nodes never touch another's"""
    cache = {}
    for o in objs:
        if o.data.users > 1:
            o.data = o.data.copy()
        for s in o.material_slots:
            if s.material:
                if s.material.name not in cache:
                    cache[s.material.name] = s.material.copy(); cache[s.material.name].name = f"{g}__{s.material.name}"
                s.material = cache[s.material.name]
    return list(cache.values())


def prep_join(objs, mats):
    """make objects joinable without changing their shading: object-space coordinates and the per-object random value become
    mesh attributes (_objco, _objrnd) and the materials read those instead; implicit UVs get an explicit UV Map node.
    Needed because Cycles re-syncs the whole scene for every object of a bake (~20 s each): one joined mesh = one sync."""
    import zlib
    uvname = {}
    for o in objs:
        me = o.data
        co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
        me.attributes.new("_objco", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", co)
        me.attributes.new("_objrnd", "FLOAT", "POINT").data.foreach_set("value", np.full(len(me.vertices), (zlib.crc32(o.name.encode()) % 100003) / 100003, np.float32))
        ar = next((u.name for u in me.uv_layers if u.active_render), None)
        for sl in o.material_slots:
            if sl.material and ar:
                uvname.setdefault(sl.material.name, ar)
    seen = set()

    def rewire(nt, uv):
        for n in list(nt.nodes):
            if n.bl_idname == "ShaderNodeTexCoord" and not n.object:
                for out, attr, sock in (("Object", "_objco", "Vector"), ("UV", None, None)):
                    for l in list(n.outputs[out].links):
                        if attr:
                            at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = attr; at.attribute_type = "GEOMETRY"
                            nt.links.new(at.outputs[sock], l.to_socket)
                        elif uv:
                            um = nt.nodes.new("ShaderNodeUVMap"); um.uv_map = uv
                            nt.links.new(um.outputs["UV"], l.to_socket)
            elif n.bl_idname == "ShaderNodeObjectInfo":
                for l in list(n.outputs["Random"].links):
                    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "_objrnd"; at.attribute_type = "GEOMETRY"
                    nt.links.new(at.outputs["Fac"], l.to_socket)
                assert not n.outputs["Location"].links and not n.outputs["Color"].links, f"{nt.name}: ObjectInfo output not preserved by joining"
            elif n.bl_idname == "ShaderNodeTexImage" and not n.inputs["Vector"].links and uv:
                um = nt.nodes.new("ShaderNodeUVMap"); um.uv_map = uv
                nt.links.new(um.outputs["UV"], n.inputs["Vector"])
            elif n.bl_idname == "ShaderNodeGroup" and n.node_tree and n.node_tree.name not in seen:
                seen.add(n.node_tree.name)   # groups are shared: rewired once, in place (exterior users are gone by now)
                rewire(n.node_tree, None)
    for m in mats:
        rewire(m.node_tree, uvname.get(m.name))


def unwrap(objs, margin):
    for o in objs:
        uv = o.data.uv_layers.new(name="bake")
        o.data.uv_layers.active = uv                     # bake target; textures keep sampling the render-active map
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=margin, area_weight=0.0, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(rotate=True, margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")


def bake(objs, mats, img, kind, pass_filter=None, selected_to_active=False, hi=None):
    for m in mats:
        nt = m.node_tree
        n = nt.nodes.get("__bake") or nt.nodes.new("ShaderNodeTexImage")
        n.name = "__bake"; n.image = img; n.select = True; nt.nodes.active = n
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs + (hi or []):
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    kw = dict(type=kind, margin=6, use_clear=True, target="IMAGE_TEXTURES")
    if pass_filter:
        kw["pass_filter"] = pass_filter
    if selected_to_active:
        kw.update(use_selected_to_active=True, cage_extrusion=0.01, max_ray_distance=0.04, normal_space="TANGENT")
    bpy.ops.object.bake(**kw)


def pixels(img):
    p = np.empty(img.size[0] * img.size[1] * 4, np.float32); img.pixels.foreach_get(p)
    return p.reshape(img.size[1], img.size[0], 4)


def save_png(arr, name, srgb_encode, alpha=False):
    """float RGBA (row 0 = bottom) -> 8-bit PNG in raw/"""
    from PIL import Image
    rgb = np.clip(arr[..., :3], 0, 1)
    if srgb_encode:
        rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(rgb, 1 / 2.4) - 0.055)
    if alpha:
        rgb = np.concatenate([rgb, np.clip(arr[..., 3:4], 0, 1)], -1)
    fp = os.path.join(a.raw, f"{name}.png")
    Image.fromarray((rgb[::-1] * 255 + 0.5).astype(np.uint8), "RGBA" if alpha else "RGB").save(fp)
    return fp


def denoise(p, sigma=1.2):
    """masked Gaussian on a baked lightmap (no OIDN for bakes; the compositor needs a GPU context here): G(L*a) / G(a) on covered texels"""
    from scipy.ndimage import gaussian_filter
    a_ = (p[..., 3] > 0).astype(np.float32)
    assert 0.05 < a_.mean() < 0.99, f"lightmap coverage {a_.mean():.3f}: bake missed the atlas or the alpha mask is not working"
    blur = lambda x, sg: gaussian_filter(x * a_, sg) / np.maximum(gaussian_filter(a_, sg), 1e-6)
    out = p.copy()
    for c in range(3):
        ch = np.minimum(p[..., c], 3.0 * blur(p[..., c], 3.0) + 1e-3)   # fireflies: clamp to 3x the local mean
        out[..., c] = np.where(a_ > 0, blur(ch, sigma), 0)
    return out


def bake_alpha(objs, mats, size):
    """alpha mask of the group (1 for materials without alpha): every material temporarily emits its Principled Alpha; EMIT bake"""
    if not any(cutout(m) == "alpha" for m in mats):
        return None
    saved = []
    for m in mats:
        nt = m.node_tree
        out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial" and n.is_active_output)
        prev = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].links else None
        em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (1, 1, 1, 1)
        pr = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled" and n.inputs["Alpha"].links), None)
        if pr:
            nt.links.new(pr.inputs["Alpha"].links[0].from_socket, em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        saved.append((nt, out, prev, em))
    img = bpy.data.images.new("alpha_tmp", size // S, size // S, float_buffer=True)
    sc.cycles.samples = 1
    bake(objs, mats, img, "EMIT")
    for nt, out, prev, em in saved:
        nt.nodes.remove(em)
        if prev:
            nt.links.new(prev, out.inputs["Surface"])
    al = pixels(img)[..., 0].copy()
    bpy.data.images.remove(img)
    return np.clip(al, 0, 1)


def emission_of(objs):
    """strongest constant emission among the group's materials (the lamp bulb): kept as an emissive factor"""
    best = (0.0, (0, 0, 0))
    for o in objs:
        for s in o.material_slots:
            b = s.material and s.material.node_tree and s.material.node_tree.nodes.get("Principled BSDF")
            if b and not b.inputs["Emission Strength"].links and not b.inputs["Emission Color"].links:
                st = b.inputs["Emission Strength"].default_value * max(b.inputs["Emission Color"].default_value[:3])
                if st > best[0]:
                    best = (st, tuple(b.inputs["Emission Color"].default_value[:3]))
    return best


def gltf_output_group():
    ng = bpy.data.node_groups.get("glTF Material Output")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    ng.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return ng


def baked_material(name, albedo, light, normal=None):
    """albedo -> baseColor, lightmap -> occlusionTexture (the viewer moves it to MeshStandardMaterial.lightMap), normal -> normalTexture"""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.7
    ta = nt.nodes.new("ShaderNodeTexImage"); ta.image = bpy.data.images.load(albedo)
    nt.links.new(ta.outputs["Color"], b.inputs["Base Color"])
    tl = nt.nodes.new("ShaderNodeTexImage"); tl.image = bpy.data.images.load(light); tl.image.colorspace_settings.name = "Non-Color"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    go = nt.nodes.new("ShaderNodeGroup"); go.node_tree = gltf_output_group()
    nt.links.new(tl.outputs["Color"], sep.inputs[0]); nt.links.new(sep.outputs[0], go.inputs["Occlusion"])
    if normal:
        tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = bpy.data.images.load(normal); tn.image.colorspace_settings.name = "Non-Color"
        nm = nt.nodes.new("ShaderNodeNormalMap"); nm.uv_map = "bake"
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m


def fit(objs, target, keep_hi):
    """collapse-decimate with one shared ratio so the objects sum to ~target tris (objects under 300 tris are left alone).
    keep_hi: return untouched copies of every object (render-hidden) as the normal-bake source; else none."""
    n = [tri_count(o) for o in objs]
    hi = []
    if keep_hi:
        for o in objs:
            c = o.copy(); c.data = o.data.copy(); c.name = o.name + "__hi"; sc.collection.objects.link(c); hi.append(c)
            c.hide_render = True                       # duplicate surfaces would shadow the lightmap bake
    if sum(n) <= target:
        return hi
    lo_, hi_ = 0.0, 1.0
    for _ in range(40):
        r = (lo_ + hi_) / 2
        lo_, hi_ = (r, hi_) if sum(min(x, max(300, x * r)) for x in n) < target else (lo_, r)
    for o, x in zip(objs, n):
        if x * r >= x or x <= 300:
            continue
        if o.data.users > 1:                           # instanced books share meshes
            o.data = o.data.copy()
        md = o.modifiers.new("dec", "DECIMATE"); md.ratio = max(300, x * r) / x; md.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="dec")
    got = sum(tri_count(o) for o in objs)
    log(f"fit {sum(n)} -> {got} tris (target {target}, ratio {r:.3f})")
    assert got <= target * 1.15, f"decimation missed the target: {got} > {target}"
    return hi


def strip_uvs(o):
    for uv in [u for u in o.data.uv_layers if u.name != "bake"]:
        o.data.uv_layers.remove(uv)
    o.data.uv_layers["bake"].active = o.data.uv_layers["bake"].active_render = True


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name; o.data.name = name
    return o


def detach(objs):
    """unparent keeping world transforms (the bake hierarchy is not the export hierarchy)"""
    for o in objs:
        mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw


LMAX, CUTOUT = {}, []


def bake_group(g, objs, mats, size, lsize):
    log("bake", g, len(objs), "objects", sum(tri_count(o) for o in objs), "tris")
    unwrap(objs, 0.004 if size >= 4096 else 0.006)
    ia = bpy.data.images.new(f"{g}_albedo", size // S, size // S, float_buffer=True)
    il = bpy.data.images.new(f"{g}_light", lsize // S, lsize // S, alpha=True, float_buffer=True)
    il.generated_color = (0, 0, 0, 0)                  # unbaked texels keep alpha 0: the coverage mask for the filter below
    sc.cycles.samples = 1
    bake(objs, mats, ia, "DIFFUSE", {"COLOR"})
    sc.cycles.samples = SAMPLES
    bake(objs, mats, il, "DIFFUSE", {"DIRECT", "INDIRECT"})
    em = emission_of(objs)
    pa, pl = pixels(ia), denoise(pixels(il))
    al = bake_alpha(objs, mats, size)
    if al is not None:                                   # cutout group: un-premultiply the colour pass, alpha into the albedo PNG
        pa[..., :3] /= np.maximum(al, 0.05)[..., None]
        pa[..., 3] = al
        CUTOUT.append(g)
    lum = pl[..., :3].max(-1)
    LMAX[g] = float(np.percentile(lum[lum > 0], 98.0))   # hot spots (bulb, sun patch) clip; keeps 8-bit precision in the rest
    fa = save_png(pa, f"{g}_albedo", True, alpha=al is not None)
    fl = save_png(pl / LMAX[g], f"{g}_light", True)
    for o in objs:
        strip_uvs(o)
    log("baked", g, f"lmax {LMAX[g]:.3f}")
    return fa, fl, em


def joined(objs, g, name):
    """group-unique materials, join-safe shaders, one mesh"""
    mats = make_group_unique(objs, g)
    prep_join(objs, mats)
    detach(objs)
    return join(objs, name), mats


def bake_joined(g, objs, target, size, lsize, nsize):
    """decimate to target, bake albedo + lightmap on the joined low mesh, then a tangent normal map from the joined hi copies"""
    hi = fit(objs, target, keep_hi=True)
    lo, mats = joined(objs, g, g.capitalize())
    fa, fl, em = bake_group(g, [lo], mats, size, lsize)
    hij, _ = joined(hi, g + "_hi", g + "_hi")
    hij.hide_render = False
    inorm = bpy.data.images.new(f"{g}_normal", nsize // S, nsize // S)
    inorm.colorspace_settings.name = "Non-Color"
    sc.cycles.samples = 1
    bake([lo], mats, inorm, "NORMAL", selected_to_active=True, hi=[hij])
    bpy.data.objects.remove(hij)
    fn = save_png(pixels(inorm), f"{g}_normal", False)
    finish([lo], g, fa, fl, em, fn)
    log(g, "tris", tri_count(lo), "from", counts[g])
    return lo


def finish(objs, g, fa, fl, em, fn=None):
    m = baked_material(f"{g}_baked", fa, fl, fn)
    if em[0] > 0.5:
        b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Emission Color"].default_value = (*em[1], 1); b.inputs["Emission Strength"].default_value = 1.0
    for o in objs:
        o.data.materials.clear(); o.data.materials.append(m)
    return m


sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.use_denoising = False
sc.render.bake.use_pass_direct = sc.render.bake.use_pass_indirect = True
panos, near = render_panos()
log("panoramas done")


def prune_far(r=40.0):
    """the bakes only need what lights or shadows the room: delete exterior meshes farther than r from the eye
    (each bake re-syncs the scene; the 1.5 M-poly trees cost ~20 s a sync). A far occluder of the sun is checked first."""
    sun = bpy.data.objects["Sun"]
    to_sun = sun.matrix_world.to_3x3() @ Vector((0, 0, 1))
    dg = bpy.context.evaluated_depsgraph_get()
    hit, loc, _, _, ob, _ = sc.ray_cast(dg, EYE + to_sun * (B.RX + 1.0), to_sun)
    far = []
    for o in bpy.data.objects:
        if o.type in ("MESH", "CURVE", "FONT") and not interior(o) and o.name not in ("SunDisc",):
            rad = max((Vector(c) * o.matrix_world.to_scale().length).length for c in o.bound_box) if o.bound_box else 0
            if (world_center(o) - EYE).length - rad > r:
                far.append(o)
    if hit and (loc - EYE).length > r and ob in far:
        log(f"sun blocked by {ob.name} at {(loc - EYE).length:.0f} m: baking without direct sun")
        sun.data.energy = 0.0
    for o in far:
        bpy.data.objects.remove(o)
    log(f"pruned {len(far)} exterior objects beyond {r:.0f} m")


prune_far()

# each part is exported as soon as it is baked; state.json lets --resume skip finished parts (a restart costs one part, not the run).
# Skipped parts stay in the scene unbaked, which lights the remaining bakes the same way.
STATE = os.path.join(a.raw, "state.json")
state = json.load(open(STATE)) if a.resume and os.path.exists(STATE) else dict(done=[], lightmap={}, cutout=[], clock={})


def done(part):
    state["done"].append(part); state["lightmap"] = {**state["lightmap"], **LMAX}; state["cutout"] = sorted(set(state["cutout"] + CUTOUT))
    json.dump(state, open(STATE, "w"), indent=1)
    log("part done", part)


if "hero" not in state["done"]:
    # hero: one albedo + lightmap atlas per object group, no normal maps (barely decimated); clock animation nodes stay separate
    hero_all = [o for g in ("clock", "desk", "chair", "lamp", "cork") for o in G[g]]
    anim = [o for o in hero_all if o.name.startswith(CLOCK_NODES)]
    fit([o for o in hero_all if o not in anim], HERO_TRIS - sum(tri_count(o) for o in anim), keep_hi=False)
    hero_objs = []
    for g, size in (("clock", 2048), ("desk", 2048), ("chair", 2048), ("lamp", 1024), ("cork", 2048)):
        objs = G[g]
        ang0 = {o.name: o.rotation_euler.y for o in objs}   # build pose of the hands, read before detach rewrites the transforms
        keep = [o for o in objs if o.name.startswith(CLOCK_NODES)]
        if keep:   # clock: hands, pendulum and dial stay separate nodes (5 extra bake syncs), the rest is one body
            body, mats = joined([o for o in objs if o not in keep], g, "Clock_Body")
            mats += make_group_unique(keep, g + "_anim"); prep_join(keep, mats); detach(keep)
            objs = keep + [body]
            for o in keep:   # hands and pendulum turn about their Blender local +Y (build.py) = glTF node-local -Z, around their origins
                state["clock"][o.name] = dict(axis=GL((0, 1, 0)), angle_build=ang0[o.name])
        else:
            one, mats = joined(objs, g, g.capitalize())
            objs = [one]
        fa, fl, em = bake_group(g, objs, mats, size, size // 2)
        finish(objs, g, fa, fl, em)
        hero_objs += objs
    hero_tris = sum(tri_count(o) for o in hero_objs)
    log("hero tris", hero_tris)
    assert hero_tris <= HERO_TRIS * 1.15, f"hero {hero_tris} tris"
    export(hero_objs, "hero")
    done("hero")
if "shell" not in state["done"]:
    export([bake_joined("shell", G["shell"], SHELL_TRIS, 4096, 2048, 2048)], "shell")
    done("shell")
if "lod1" not in state["done"]:
    export([bake_joined("lod1", G["lod1"], LOD1_TRIS, 4096, 1024, 2048)], "lod1")   # props: 1k lightmap (small, low-frequency light), 4k albedo
    done("lod1")
clock_meta, LMAX, CUTOUT = state["clock"], state["lightmap"], state["cutout"]

M = cam.matrix_world
fwd = M.to_3x3() @ Vector((0, 0, -1))
aspect = sc.render.resolution_x / sc.render.resolution_y
manifest = dict(
    build_time=BUILD_TIME, exposure=sc.view_settings.exposure, view_transform=sc.view_settings.view_transform,
    camera=dict(pos=GL(EYE), target=GL(EYE + fwd * 2.0), hfov=math.degrees(cam.data.angle_x),
                vfov=math.degrees(2 * math.atan(math.tan(cam.data.angle_x / 2) / aspect)),
                room=dict(center=GL(room.matrix_world.translation), rot_deg=math.degrees(room.rotation_euler.z), rx=B.RX, ry=B.RY, h=B.H)),
    lightmap={g: v for g, v in LMAX.items()}, cutout=CUTOUT,
    clock=clock_meta, near=near, panos=panos,
    parts=[dict(name="hero"), dict(name="lod1"), dict(name="shell"), dict(name="near")],
    source_tris=counts, textures=[],
)
json.dump(manifest, open(os.path.join(a.raw, "manifest.json"), "w"), indent=1)
log("raw export done", a.raw)
for tier in ("default", "low"):
    subprocess.run(["node", os.path.join(HERE, "pack.mjs"), a.raw, os.path.join(a.assets, tier), tier], check=True, cwd=HERE)
log("packed")
