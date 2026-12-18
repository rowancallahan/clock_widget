# Split render: derive the plate / interior / matte variants of a built scene (build.py tags exterior objects with o["exterior"]).
#   full = interior + T * plate        (all linear, before the compositor post chain)
#   plate    exterior only, from the final camera, glass and interior invisible to the camera but still casting shadows
#   interior everything, but exterior surfaces / sky / haze are black for camera and transmission rays (they still light the room)
#   matte    T: transmittance of glass dirt + room volume towards the exterior (white where the exterior is seen, black elsewhere)
import bpy, os, numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
from PIL import Image, ImageDraw

GLASS = ("Win_Glass", "Win2_Glass")


def groups(S):
    ext = [o for o in S.objects if o.get("exterior")]
    glass = [o for o in S.objects if o.name in GLASS]
    inter = [o for o in S.objects if o not in ext and o not in glass and o.type not in ("LIGHT", "CAMERA")]
    assert ext and glass and inter, (len(ext), len(glass), len(inter))
    assert not [o for o in ext if o.type == "LIGHT"], "lights must not be tagged exterior"
    return ext, glass, inter


def mats_of(objs):
    ms = {s.material for o in objs for s in o.material_slots if s.material}
    for o in objs:   # geometry-nodes Set Material
        for md in getattr(o, "modifiers", []):
            if md.type == "NODES" and md.node_group:
                ms |= {n.inputs["Material"].default_value for n in md.node_group.nodes if n.bl_idname == "GeometryNodeSetMaterial" and n.inputs["Material"].default_value}
    return ms


def cam_or_trans(nt):
    """Socket that is 1 for camera rays and for rays seen through the glass (transmission), the same test build.py's sky uses.
    Known approximation: a ray that scattered in the room volume (density 0.008, ~2 %) and then looks out of the window is
    also blackened here, and counted in the matte; the split check measures the resulting error."""
    lp = nt.nodes.new("ShaderNodeLightPath"); m = nt.nodes.new("ShaderNodeMath"); m.operation = "MAXIMUM"
    nt.links.new(lp.outputs["Is Camera Ray"], m.inputs[0]); nt.links.new(lp.outputs["Is Transmission Ray"], m.inputs[1])
    return m.outputs[0]


def emission(nt, v):
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = (v, v, v, 1); e.inputs["Strength"].default_value = 1.0
    return e.outputs[0]


def wrap_surface(nt, out, inside_value):
    """Surface -> Mix(camera/transmission ? constant emission(inside_value) : original shader)."""
    lk = out.inputs["Surface"].links
    assert lk, "exterior material without surface"
    orig = lk[0].from_socket
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(cam_or_trans(nt), mx.inputs[0]); nt.links.new(orig, mx.inputs[1]); nt.links.new(emission(nt, inside_value), mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])


def kill_volume(nt, out):
    """Principled volume density x (1 - camera/transmission): the exterior haze stays for every other ray, vanishes for the view."""
    lk = out.inputs["Volume"].links
    if not lk:
        return
    v = lk[0].from_node
    assert v.bl_idname == "ShaderNodeVolumePrincipled", v.bl_idname
    inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    nt.links.new(cam_or_trans(nt), inv.inputs[1])
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
    d = v.inputs["Density"]
    if d.links:
        nt.links.new(d.links[0].from_socket, mul.inputs[0])
    else:
        mul.inputs[0].default_value = d.default_value
    nt.links.new(inv.outputs[0], mul.inputs[1]); nt.links.new(mul.outputs[0], d)


def hide_exterior_view(S, ext, inside_value):
    """inside_value 0: interior pass (exterior black to the view), 1: matte (exterior white to the view)."""
    mats = mats_of(ext)
    inter_mats = mats_of([o for o in S.objects if o not in ext])
    assert not (mats & inter_mats), f"materials shared by exterior and interior: {[m.name for m in mats & inter_mats]}"
    for m in mats:
        assert m.use_nodes, m.name
        nt = m.node_tree; out = nt.get_output_node("CYCLES")
        if out.inputs["Surface"].links:
            wrap_surface(nt, out, inside_value)
        kill_volume(nt, out)
    w = S.world; nt = w.node_tree; out = nt.get_output_node("CYCLES")
    lk = out.inputs["Surface"].links; assert lk and lk[0].from_node.bl_idname == "ShaderNodeBackground"
    orig = lk[0].from_socket
    mx = nt.nodes.new("ShaderNodeMixShader")
    bgv = nt.nodes.new("ShaderNodeBackground"); bgv.inputs["Color"].default_value = (inside_value,) * 3 + (1,); bgv.inputs["Strength"].default_value = 1.0
    nt.links.new(cam_or_trans(nt), mx.inputs[0]); nt.links.new(orig, mx.inputs[1]); nt.links.new(bgv.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])


def make_interior(S):
    ext, glass, inter = groups(S)
    hide_exterior_view(S, ext, 0.0)


def make_plate(S):
    ext, glass, inter = groups(S)
    for o in glass + inter:
        o.visible_camera = False   # still cast shadows and bounce light (the room is only hidden from the view)
    for n in ("AtmosRoom", "Motes"):   # room-only volume / dust: they belong to the interior pass
        o = S.objects.get(n)
        if o:
            bpy.data.objects.remove(o)


def make_matte(S):
    ext, glass, inter = groups(S)
    for o in [o for o in S.objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(o)
    black = bpy.data.materials.new("MatteBlack"); black.use_nodes = True
    nt = black.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    nt.links.new(emission(nt, 0.0), nt.nodes["Material Output"].inputs["Surface"])
    vol = lambda o: any(s.material and s.material.node_tree.get_output_node("CYCLES").inputs["Volume"].links for s in o.material_slots)
    for o in inter:
        if vol(o):   # the room volume keeps its material: it attenuates the view of the exterior
            continue
        for s in o.material_slots:
            s.material = black
        for md in getattr(o, "modifiers", []):
            if md.type == "NODES" and md.node_group:
                for n in md.node_group.nodes:
                    if n.bl_idname == "GeometryNodeSetMaterial":
                        n.inputs["Material"].default_value = black
    for g in glass:   # keep the glass transmission, blacken the dirt layer (second shader of the mix)
        mats = {sl.material for sl in g.material_slots if sl.material}
        dirt = [(m.node_tree, n) for m in mats for n in m.node_tree.nodes if n.name.startswith("GlassDirt")]   # lookdev/farm.py cylinder glass: named dirt / paint-slop mixes
        if dirt:
            for nt, n in dirt: nt.links.new(emission(nt, 0.0), n.inputs[2])
            continue
        nt = g.active_material.node_tree; mx = [n for n in nt.nodes if n.bl_idname == "ShaderNodeMixShader" and n.name != "ShadowTransmit"]   # fallback: older glass without named dirt mixes
        assert len(mx) == 1, g.name
        nt.links.new(emission(nt, 0.0), mx[0].inputs[2])
    hide_exterior_view(S, ext, 1.0)   # the white exterior is seen by camera / transmission rays only, so it lights nothing


def aperture(S, glass, W, H, ss=1, pad=3):
    """Glass opening as seen by the camera -> (bbox px (x0,y0,x1,y1) in a W*ss x H*ss image, top-left origin; coverage float array of that bbox)."""
    cam = S.camera; polys = []
    for g in glass:
        pts = []
        for c in g.bound_box:
            p = world_to_camera_view(S, cam, g.matrix_world @ Vector(c)); assert p.z > 0, "glass behind the camera"
            pts.append((p.x * W * ss, (1 - p.y) * H * ss))
        polys.append(_hull(np.array(pts)))
    allp = np.concatenate(polys)
    x0, y0 = np.floor(allp.min(0)).astype(int) - pad; x1, y1 = np.ceil(allp.max(0)).astype(int) + pad
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W * ss), min(y1, H * ss)
    assert x1 > x0 and y1 > y0, "window outside the frame"
    k = 4; im = Image.new("L", ((x1 - x0) * k, (y1 - y0) * k), 0); d = ImageDraw.Draw(im)
    for p in polys:
        d.polygon([((x - x0) * k, (y - y0) * k) for x, y in p], fill=255)
    cov = np.asarray(im, np.float32).reshape(y1 - y0, k, x1 - x0, k).mean((1, 3)) / 255.0
    return (x0, y0, x1, y1), cov


def _hull(p):
    p = sorted(map(tuple, p)); cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0: lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0: up.pop()
        up.append(q)
    return np.array(lo[:-1] + up[:-1])


def read_exr(path):
    """-> float32 array (h, w, 4), top row first, scene-linear."""
    im = bpy.data.images.load(path, check_existing=False); im.colorspace_settings.name = "Linear Rec.709"
    w, h = im.size; a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1].copy()


def no_stamp(S):
    """No date / time / render-time metadata in written files: a resumed render must give byte-identical outputs."""
    R = S.render
    for k in [k for k in dir(R) if k.startswith("use_stamp")]: setattr(R, k, False)


def write_exr(S, arr, path, depth="16"):
    no_stamp(S)
    h, w = arr.shape[:2]; assert arr.shape[2] == 4
    im = bpy.data.images.new("tmp_out", w, h, alpha=True, float_buffer=True); im.colorspace_settings.name = "Linear Rec.709"
    im.pixels.foreach_set(np.ascontiguousarray(arr[::-1], np.float32).ravel()); im.update()
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_mode = "RGBA"; I.color_depth = depth; I.exr_codec = "ZIP"
    im.save_render(path, scene=S); bpy.data.images.remove(im)


TX_DIR = os.environ.get("TXCACHE", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "tx"))


def tx_setup(S, need=True):
    """Cycles texture cache: mip-mapped tiled .tx files (txcache.py), loaded per tile at the resolution a ray footprint needs.
    Without them Cycles loads every texture whole (final build: 29 GB of 8K/4K maps). need=True asserts every file image has one."""
    bpy.context.preferences.filepaths.texture_cache_directory = TX_DIR
    S.render.use_texture_cache = True; S.render.use_auto_generate_texture_cache = False
    if need:
        have = {f.split(".")[0] for f in os.listdir(TX_DIR) if f.endswith(".tx")} if os.path.isdir(TX_DIR) else set()
        miss = sorted({os.path.basename(i.filepath) for i in bpy.data.images if i.source == "FILE" and i.filepath and i.users and not i.packed_file   # packed: small, loaded whole
                       and os.path.basename(i.filepath).split(".")[0] not in have})
        assert not miss, f"{len(miss)} textures without a .tx in {TX_DIR} (run scene/gpurender/txcache.py on the blend): {miss[:4]}"
