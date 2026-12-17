"""Dev harness: python exterior/treetest.py out.png [species lod dist ...] -- renders species on flat ground under the 20:30 sun (no room)."""
import math, os, sys
import numpy as np
import bpy
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, ".."))
import build as B, trees as T, treegen as TG, leaftex as LT

out = sys.argv[1]; spec = sys.argv[2:] or ["oak:0:30", "hornbeam:0:30"]
el, az = B.sun_at("20:30")
bpy.ops.wm.read_factory_settings(use_empty=True)
B.A.update(quality="draft", sun_dir=B.sun_vec(el, az), time="20:30")
sc = bpy.context.scene
room = B.new_obj("Room", None, None, (0, 0, 0), (0, 0, math.radians(-float(os.environ.get("VAZ", 310)))))
B.build_sky(el, az)
g = bpy.data.meshes.new("g"); g.from_pydata([(-500, -500, 0), (500, -500, 0), (500, 500, 0), (-500, 500, 0)], [], [(0, 1, 2, 3)])
go = bpy.data.objects.new("g", g); sc.collection.objects.link(go)
gm = bpy.data.materials.new("g"); gm.use_nodes = True; gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.08, 0.02, 1); gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1.0; gm.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.0; go.data.materials.append(gm)
qual = dict(bark_amp=T.Q["bark_amp"], ring0=T.Q["ring0"], ring1=T.Q["ring1"], leaf_mult=T.Q["leaf_mult"])
x = 0.0
for s_ in spec:
    k, lod, d = s_.split(":"); lod = int(lod); d = float(d)
    if k == "cedar":
        acc = TG.build_cedar(np.random.default_rng(11), 25.0, qual | dict(cedar_card=T.Q["cedar_card"], cedar_dens=T.Q["cedar_dens"]), T.bark_height(B, T.BARK["cedar"][0]), T.BARK["cedar"][1])
        me = T.to_mesh("c", acc)
        me.materials.append(T.bark_material(B, "b", T.BARK["cedar"][0], tuple(float(os.environ.get("TINTK", 1)) * c for c in T.BARK["cedar"][2]), 50000.0))
        me.materials.append(T.leaf_material(B, "l", LT.atlas("cedar", T.Q["cedar_tile"]), (0.62, 0.70, 0.74), 50000.0, trans=0.32))
        me.materials.append(T.leaf_material(B, "c", LT.atlas("cedar", T.Q["cedar_tile"]), (0.30, 0.35, 0.35), 50000.0, "blob", trans=0.2))
    else:
        sp = TG.SP[k]
        acc = TG.build_tree(sp, np.random.default_rng(1000 + int(os.environ.get("SEED", 0))), (lod,), qual, T.bark_height(B, T.BARK[sp["bark"]][0]), T.BARK[sp["bark"]][1])[lod]
        me = T.to_mesh("t", acc)
        at = LT.atlas(k, T.Q["leaf_tile"])
        me.materials.append(T.bark_material(B, "b" + k, T.BARK[sp["bark"]][0], T.BARK[sp["bark"]][2], 50000.0))
        me.materials.append(T.leaf_material(B, "l" + k, at, (0.80, 0.85, 0.80), 50000.0))
        ac = LT.atlas(k + "_clump", T.Q["leaf_tile"])
        me.materials.append(T.leaf_material(B, "c" + k, ac, (0.55, 0.60, 0.55), 50000.0, "blob"))
        me.materials.append(T.leaf_material(B, "m" + k, ac, (0.80, 0.85, 0.80), 50000.0))
    o = bpy.data.objects.new(k, me); sc.collection.objects.link(o); o.parent = room
    o.location = (x, d, 0); x += float(os.environ.get("DX", 22)); o.rotation_euler = (0, 0, 0.5)
cam = bpy.data.cameras.new("c"); cam.lens = float(os.environ.get("LENS", 35)); cam.clip_end = 1e5
co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co; co.parent = room
co.location = (float(os.environ.get("CX", 22)), -float(os.environ.get("CD", 60)), float(os.environ.get("CZ", 8))); co.rotation_euler = (math.radians(float(os.environ.get("PITCH", 90))), 0, 0)
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = int(os.environ.get("SPP", 32)); sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = int(os.environ.get("W", 1200)), int(os.environ.get("H", 700))
sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = float(os.environ.get("EV", 0.8))
sc.render.filepath = out; bpy.ops.render.render(write_still=True)
