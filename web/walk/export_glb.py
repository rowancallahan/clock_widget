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
sdir = sun.matrix_world.to_3x3() @ Vector((0, 0, 1))  # towards the sun
room = bpy.data.objects["Room"]
assert room.rotation_euler.x == 0 and room.rotation_euler.y == 0
RX, RY, H = 3.6, 4.2, 2.7
pose = dict(pos=list(M.translation), yaw=yaw, pitch=pitch, hfov=hfov, vfov=vfov, aspect=aspect,
            sun=dict(dir=list(sdir), color=list(sun.data.color), energy=sun.data.energy),
            room=dict(rot=math.degrees(room.rotation_euler.z), hx=RX / 2, hy=RY / 2, h=H, center=list(room.matrix_world.translation)))
assert abs(fwd.x - (-math.sin(math.radians(yaw)) * math.cos(math.radians(pitch)))) < 1e-4, "yaw convention"

# --- drop
DROP = ("Terrain", "Alps", "Trees", "VineRows", "GroundNE", "Cloud", "Cedar", "SunDisc", "Mote", "Atmos", "Haze")
for o in list(bpy.data.objects):
    glass = "Glass" in o.name or any("glass" in (s.material.name.lower() if s.material else "") for s in o.material_slots)
    if o.type in ("LIGHT", "CAMERA") or o.name.startswith(DROP) or glass or o.type == "VOLUME":
        bpy.data.objects.remove(o)
for o in list(bpy.data.objects):                     # cloud blobs etc.: anything farther than 60 m from the room
    if o.type == "MESH" and (o.matrix_world @ Vector([sum(c) / 8 for c in zip(*[Vector(v) for v in o.bound_box])])).length > 60:
        bpy.data.objects.remove(o)
assert not [o.name for o in bpy.data.objects if o.name.startswith("blob") and o.type == "MESH"], "cloud blobs left"
for o in bpy.data.objects:
    assert not (o.type == "MESH" and o.particle_systems), o.name
# procedural-only materials export as white: bake a flat colour into the BSDF
for name, col in (("Rug", (0.4, 0.07, 0.06, 1)), ("Cork", (0.41, 0.26, 0.13, 1))):
    nt = bpy.data.materials[name].node_tree
    bsdf = nt.nodes["Principled BSDF"]
    for l in list(bsdf.inputs["Base Color"].links):
        nt.links.remove(l)
    bsdf.inputs["Base Color"].default_value = col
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
