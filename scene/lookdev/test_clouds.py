"""python scene/lookdev/test_clouds.py HH:MM kind out.png  — exterior camera looking west (az 285), slightly up."""
import sys, os, math, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "..")]
import bpy
import build as B
from clouds import add_clouds
hhmm, kind, out = sys.argv[1:4]
B.A.update(time=hhmm, quality="draft")
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
el, az = B.sun_at(hhmm)
B.build_sky(el, az)
sc.render.engine = "CYCLES"; cy = sc.cycles; cy.device = "CPU"; cy.samples = 32; cy.use_denoising = True
cy.max_bounces = 4; cy.volume_bounces = 4
add_clouds(sc, kind, seed=0, sun_az=az, sun_el=el)
cd = bpy.data.cameras.new("c"); cd.lens = 24; cd.clip_end = 300000
co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co
co.location = (0, 0, 2)
d = B._dir if False else B.sun_vec(12, 285)
co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
bpy.ops.mesh.primitive_plane_add(size=400000, location=(0, 0, 0)); g = bpy.context.active_object
gm = bpy.data.materials.new("g"); gm.use_nodes = True; gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.1, .14, .05, 1); g.data.materials.append(gm)
sc.render.resolution_x, sc.render.resolution_y, sc.render.filepath = 960, 540, out
t = time.time(); bpy.ops.render.render(write_still=True); print(f"RENDER {hhmm} {kind}: {time.time()-t:.1f}s sun el={el:.1f} az={az:.1f}")
