"""Sky-only test: python scene/lookdev/test_clouds_vol.py HH:MM out.png [az el hfov_deg width samples]  (env CLOUDS_VOL_RES / CLOUDS_VOL_ONLY).
Camera 2 m above a green plane at the origin, as the window sees it; clouds from exterior/clouds_vol.py."""
import sys, os, math, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, ".."), os.path.join(HERE, "..", "exterior")]
import bpy
import build as B
import clouds_vol
hhmm, out = sys.argv[1:3]
az_c, el_c, hfov, W, spp = (float(v) for v in (sys.argv[3:8] + [None] * 5)[:5]) if len(sys.argv) > 7 else (285.0, 12.0, 50.0, 960, 32)
B.A.update(time=hhmm, quality="final" if os.environ.get("CLOUDS_VOL_RES") == "final" else "draft")
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
el, az = B.sun_at(hhmm)
B.build_sky(el, az)
sc.render.engine = "CYCLES"; cy = sc.cycles; cy.device = "CPU"; cy.samples = int(spp); cy.use_denoising = not os.environ.get("NODENOISE"); cy.max_bounces = 4
clouds_vol.apply(B, None, el, az)
cd = bpy.data.cameras.new("c"); cd.lens = 18.0 / math.tan(math.radians(hfov / 2)); cd.sensor_width = 36; cd.clip_end = 400000
co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co; co.location = (0, 0, 2)
co.rotation_euler = B.sun_vec(el_c, az_c).to_track_quat("-Z", "Y").to_euler()
bpy.ops.mesh.primitive_plane_add(size=600000, location=(0, 0, -300)); g = bpy.context.active_object
gm = bpy.data.materials.new("g"); gm.use_nodes = True; gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.1, .14, .05, 1); g.data.materials.append(gm)
sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = float(os.environ.get("EV", 0.8 if el > 3 else 1.8))
sc.render.resolution_x = int(W); sc.render.resolution_y = int(W * 1864 / 2880); sc.render.filepath = out
t = time.time(); bpy.ops.render.render(write_still=True); print(f"RENDER {hhmm}: {time.time()-t:.0f}s sun el={el:.1f} az={az:.1f}")
