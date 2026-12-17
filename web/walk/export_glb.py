"""Blend -> web/walk/study.glb + pose.json for the three.js walk-through. Usage: python export_glb.py <in.blend>
Drops exterior (terrain, alps, trees, vines, clouds, sun disc), glass, lights; textures <= 1024 px."""
import bpy, sys, os, json, math
from mathutils import Vector

src = sys.argv[-1]
OUT = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=src)
sc = bpy.context.scene

# --- pose + sun + room, read before anything is deleted (Blender Z-up world)
cam = sc.camera
M = cam.matrix_world
fwd = M.to_3x3() @ Vector((0, 0, -1))
eul = M.to_euler("XYZ")                              # blender camera: rot_x = 90 + pitch, rot_z = yaw (0 = looking +Y)
pitch, yaw = math.degrees(eul.x) - 90, math.degrees(eul.z)
assert abs(eul.y) < 1e-4, "camera has roll"
assert cam.data.sensor_fit == "AUTO" and sc.render.resolution_x >= sc.render.resolution_y
aspect = sc.render.resolution_x / sc.render.resolution_y
hfov = math.degrees(cam.data.angle_x)
vfov = math.degrees(2 * math.atan(math.tan(math.radians(hfov) / 2) / aspect))
sun = bpy.data.objects["Sun"]
lamp = list(bpy.data.objects["DeskLampLight"].matrix_world.translation)
sdir = sun.matrix_world.to_3x3() @ Vector((0, 0, 1))  # towards the sun
room = bpy.data.objects["Room"]
assert room.rotation_euler.x == 0 and room.rotation_euler.y == 0
RX, RY, H = 3.6, 4.2, 2.7
pose = dict(lamp=lamp, exposure=1.5, pos=list(M.translation), yaw=yaw, pitch=pitch, hfov=hfov, vfov=vfov, aspect=aspect,
            sun=dict(dir=list(sdir), color=list(sun.data.color), energy=sun.data.energy),
            room=dict(rot=math.degrees(room.rotation_euler.z), hx=RX / 2, hy=RY / 2, h=H, center=list(room.matrix_world.translation)))
assert abs(fwd.x - (-math.sin(math.radians(yaw)) * math.cos(math.radians(pitch)))) < 1e-4, "yaw convention"

# --- drop
DROP = ("Terrain", "Alps", "Trees", "VineRows", "GroundNE", "Cloud", "Cedar", "SunDisc", "Mote", "Atmos", "Haze")
for o in list(bpy.data.objects):
    gl = [i for i, s in enumerate(o.material_slots) if s.material and "glass" in s.material.name.lower()]
    glass = "Glass" in o.name or (gl and len(gl) == len(o.material_slots))
    if gl and not glass:                              # mixed object (clock body): keep it, delete only the glass faces
        import bmesh
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in gl], context="FACES")
        bm.to_mesh(o.data); bm.free()
    if o.type in ("LIGHT", "CAMERA") or o.name.startswith(DROP) or glass or o.type == "VOLUME":
        bpy.data.objects.remove(o)
for o in list(bpy.data.objects):                     # cloud blobs etc.: anything farther than 60 m from the room
    if o.type == "MESH" and (o.matrix_world @ Vector([sum(c) / 8 for c in zip(*[Vector(v) for v in o.bound_box])])).length > 60:
        bpy.data.objects.remove(o)
assert not [o.name for o in bpy.data.objects if o.name.startswith("blob") and o.type == "MESH"], "cloud blobs left"
for o in bpy.data.objects:
    assert not (o.type == "MESH" and o.particle_systems), o.name
# --- materials: the scene uses object-space (UV-less) coordinates, which glTF cannot express. Give every mesh box-projected UVs
# and rebuild each image-textured material as image(UV) x tint; bake the two procedural ones (Rug, Cork) to a texture.
import numpy as np, zlib
lin = lambda c: np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
srgb = lambda c: np.where(c <= 0.0031308, c * 12.92, 1.055 * np.clip(c, 1e-9, None) ** (1 / 2.4) - 0.055)

def upstream(sock, kind):
    """first node of bl_idname `kind` reachable upstream of a socket"""
    for l in sock.links:
        n = l.from_node
        if n.bl_idname == kind:
            return n
        for i in n.inputs:
            r = upstream(i, kind)
            if r:
                return r

def trace(m):
    """-> dict(image, scale, rot, loc, tint, gain, vary, rough) for pbr()-made materials, None for the rest"""
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    if not b or not b.inputs["Base Color"].links:
        return None
    t = upstream(b.inputs["Base Color"], "ShaderNodeTexImage")
    mp = t and upstream(t.inputs["Vector"], "ShaderNodeMapping")
    if not (t and mp and upstream(mp.inputs["Vector"], "ShaderNodeTexCoord")):
        return None
    tint = (1, 1, 1)
    for n in nt.nodes:                                           # the tint mix is the one whose B input is a constant colour and A is linked to the image
        if n.bl_idname == "ShaderNodeMix" and n.data_type == "RGBA" and n.inputs[6].links and not n.inputs[7].links:
            tint = tuple(n.inputs[7].default_value)[:3]
    gain = next((n.inputs[1].default_value for n in nt.nodes if n.bl_idname == "ShaderNodeMath" and n.operation == "MULTIPLY" and n.inputs[0].links and n.inputs[0].links[0].from_node.bl_idname == "ShaderNodeRGBToBW"), None)
    return dict(image=t.image, scale=tuple(mp.inputs["Scale"].default_value), rot=tuple(mp.inputs["Rotation"].default_value), loc=tuple(mp.inputs["Location"].default_value),
                tint=tint, gain=gain, vary=any(n.bl_idname == "ShaderNodeObjectInfo" for n in nt.nodes), rough=0.6)

def small(im, px=1024):
    if max(im.size) > px:
        k = px / max(im.size); im.scale(max(1, int(im.size[0] * k)), max(1, int(im.size[1] * k)))

def tinted(info, name):
    im = info["image"]; w, h = im.size
    p = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(p); p = p.reshape(-1, 4)[:, :3]
    p = np.asarray(lin(p) if not im.is_float else p, np.float64)
    if info["gain"] is not None:
        p = (p @ np.array([0.2126, 0.7152, 0.0722]))[:, None] * np.ones(3)
        p = p * info["gain"]
    p = p * np.array(info["tint"]) * (0.9 if info["vary"] else 1.0)
    out = bpy.data.images.new(name, w, h)
    out.pixels.foreach_set(np.concatenate([np.clip(srgb(np.clip(p, 0, 1)), 0, 1), np.ones((w * h, 1))], 1).astype(np.float32).ravel())
    return out

def box_uv(o, info, rnd):
    me = o.data
    uv = me.uv_layers.new(name="UVMap")
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    from mathutils import Euler
    R_ = np.array(Euler(info["rot"]).to_matrix())
    mapped = (co * np.array(info["scale"])) @ R_.T + np.array(info["loc"])
    if info["vary"]:
        mapped = mapped + rnd * np.array((5.0, 7.3, 3.1))
    vi = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", vi)
    pn = np.empty(len(me.polygons) * 3); me.polygons.foreach_get("normal", pn); pn = np.abs(pn.reshape(-1, 3))
    ax = np.empty(len(me.loops), np.int32)
    lp = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", lp)
    for p in me.polygons:
        ax[p.loop_start:p.loop_start + p.loop_total] = pn[p.index].argmax()
    m_ = mapped[vi]
    u = np.where(ax == 0, m_[:, 1], m_[:, 0]); v = np.where(ax == 2, m_[:, 1], m_[:, 2])
    uv.data.foreach_set("uv", np.stack([u, v], 1).ravel())

cache, flat = {}, {}
has_uv = {s_.material.name for o in bpy.data.objects if o.type == "MESH" and o.data.uv_layers for s_ in o.material_slots if s_.material}
for m in list(bpy.data.materials):
    if m.users and m.node_tree and m.name not in has_uv and (info := trace(m)):
        flat[m.name] = info
for o in bpy.data.objects:
    if o.type != "MESH" or o.data.uv_layers:
        continue
    rnd = (zlib.crc32(o.name.encode()) % 1000) / 1000
    for i, slot in enumerate(o.material_slots):
        if slot.material and slot.material.name in flat:
            info = flat[slot.material.name]
            box_uv(o, info, rnd)
            break
for name, info in flat.items():
    m = bpy.data.materials[name]
    key = (info["image"].name, info["tint"], info["gain"], info["vary"])
    if key not in cache:
        small(info["image"]); cache[key] = tinted(info, f"{name}_col")
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    for l in list(b.inputs["Base Color"].links):
        nt.links.remove(l)
    for l in list(b.inputs["Roughness"].links):
        nt.links.remove(l)
    for l in list(b.inputs["Normal"].links):
        nt.links.remove(l)
    ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = cache[key]
    nt.links.new(ti.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.6

# bake the procedural Rug and Cork (flat objects: planar UV over the bounding box)
sc.render.engine = "CYCLES"; sc.cycles.samples = 8; sc.cycles.device = "CPU"
for mname in ("Rug", "Cork"):
    m = bpy.data.materials[mname]
    o = next(o for o in bpy.data.objects if o.type == "MESH" and any(s.material == m for s in o.material_slots))
    assert not o.data.uv_layers
    me = o.data; uv = me.uv_layers.new(name="UVMap")
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    ext = co.max(0) - co.min(0); drop = int(ext.argmin()); keep = [i for i in range(3) if i != drop]
    vi = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", vi)
    q = (co[vi][:, keep] - co.min(0)[keep]) / ext[keep]
    uv.data.foreach_set("uv", q.ravel())
    img = bpy.data.images.new(f"{mname}_bake", 1024, 1024)
    nt = m.node_tree; ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = img; nt.nodes.active = ti
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=4)
    b = nt.nodes["Principled BSDF"]
    for l in list(b.inputs["Base Color"].links) + list(b.inputs["Normal"].links):
        nt.links.remove(l)
    nt.links.new(ti.outputs["Color"], b.inputs["Base Color"])
sc.camera = None

# --- textures: <= 1024 px, re-encoded to JPEG (PNG only for the leaf diffuse, which needs alpha); also removes EXR sources
import tempfile
tmp = tempfile.mkdtemp()
for im in bpy.data.images:
    if im.size[0] == 0:
        continue
    if max(im.size) > 1024:
        k = 1024 / max(im.size)
        im.scale(max(1, int(im.size[0] * k)), max(1, int(im.size[1] * k)))
    png = "leaves_diff" in im.name
    fp = os.path.join(tmp, f"{abs(hash(im.name))}.{'png' if png else 'jpg'}")
    im.file_format = "PNG" if png else "JPEG"
    im.save(filepath=fp, quality=80)
    im.filepath, im.source = fp, "FILE"
    im.reload()

glb = os.path.join(OUT, "study.glb")
bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", export_apply=True, export_yup=True, export_cameras=False,
                          export_lights=False, export_image_format="AUTO", export_texcoords=True, export_normals=True,
                          export_materials="EXPORT", use_visible=True)
json.dump(pose, open(os.path.join(OUT, "pose.json"), "w"), indent=1)
mb = os.path.getsize(glb) / 2**20
print(f"glb {mb:.1f} MB; pose {pose}")
assert mb < 25, "GLB over 25 MB: decimate"
