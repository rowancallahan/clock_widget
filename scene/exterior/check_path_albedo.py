"""Debug: evaluated albedo of the meadow cart path. `python scene/exterior/check_path_albedo.py <built.blend>` (build with the full stack, --materials --grime).
Prints the MeadowTrack Principled base-colour chain, emission, and the output chain (grime / Aerial groups), then renders the track
with its base colour as emission (= albedo, no lighting) and asserts the mean albedo of the path pixels is <= 0.32."""
import sys
import bpy
import numpy as np

bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
m = bpy.data.materials["MeadowTrack"]; nt = m.node_tree
b = nt.nodes["Principled BSDF"]
assert b.inputs["Emission Strength"].default_value == 0.0 and not b.inputs["Emission Strength"].links, "path emits"
def chain(sock, d=0):
    for l in sock.links:
        print("  " * d, "<-", l.from_node.bl_idname, l.from_node.name)
        if d < 3:
            for i in l.from_node.inputs:
                if i.links: chain(i, d + 1)
print("base colour chain:"); chain(b.inputs["Base Color"])
print("output chain:"); chain(nt.nodes["Material Output"].inputs["Surface"])
em = nt.nodes.new("ShaderNodeEmission")
nt.links.new(b.inputs["Base Color"].links[0].from_socket, em.inputs["Color"])
nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
sc = bpy.context.scene; sc.view_settings.view_transform = "Standard"; sc.view_settings.exposure = 0.0
sc.cycles.samples = 8; sc.render.resolution_x, sc.render.resolution_y = 960, 621
sc.render.filepath = "/tmp/path_albedo.png"; bpy.ops.render.render(write_still=True)
a = np.asarray(bpy.data.images.load("/tmp/path_albedo.png").pixels[:], float).reshape(621, 960, 4)[::-1, :, :3]
lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
box = lin[530:610, 530:620].reshape(-1, 3)   # the path in the 960 px window pose CAM_POSE="-1.45,-0.33,1.3,0,3,50"
print("path albedo mean RGB", box.mean(0), "luma", box.mean())
assert box.mean() <= 0.32, box.mean()
