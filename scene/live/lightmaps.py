# Light maps for the app's quiet movement (alive.js), from the 3D scene: the camera and the room never move, so light adds up linearly and
# "how much of this pixel comes from the left window / the front window / the lamp" can be rendered once instead of guessed.
# usage: python lightmaps.py sprites.blend OUTDIR [samples]   -> OUTDIR/{left,front,lamp,dusk}.exr + ids.npy;  python lightmaps.py pack OUTDIR WEB/sprites/light.js
import sys, os, json, base64, io, numpy as np
WW, HH = 720, 466
LEAF, SHINE = ("DeskPlant_1",), ("Vase", "GlassTumbler", "GlassCarafe", "CarafeWater", "DeskLamp_Base", "DeskLamp_Collar", "DeskLamp_Gallery", "DeskLamp_Finial", "DeskLamp_Shade"); MASKED = LEAF + SHINE
if sys.argv[1] != "pack":
    import bpy; from mathutils import Vector
    bpy.ops.wm.open_mainfile(filepath=sys.argv[1]); S = bpy.context.scene; od = sys.argv[2]; os.makedirs(od, exist_ok=True); O = bpy.data.objects
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); from gpurender import splitlib, timeofday as TOD, sun; splitlib.no_stamp(S)
    for im in bpy.data.images:   # surfaces cancel out in a share of light, so plain ones do: no textures needed
        if im.source in ("FILE", "TILED") and not im.packed_file and not os.path.exists(bpy.path.abspath(im.filepath)):
            nrm = any(k in im.name.lower() for k in ("nor", "nrm")); im.source = "GENERATED"; im.generated_width = im.generated_height = 8; im.generated_color = (.5, .5, 1, 1) if nrm else (.4, .4, .4, 1)
    for n in ("Clock_Pendulum", "Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand"): O[n].hide_render = True
    out = []   # the landscape only costs memory here: keep what touches the room (and the sky)
    for x in S.objects:
        if x.type in ("LIGHT", "CAMERA"): continue
        c = [x.matrix_world @ Vector(v) for v in x.bound_box]; lo = [min(v[i] for v in c) for i in range(3)]; hi = [max(v[i] for v in c) for i in range(3)]
        if x.type != "EMPTY" and (hi[0] < -3.2 or lo[0] > 4.5 or hi[1] < -3.4 or lo[1] > 3.5 or max(hi[i] - lo[i] for i in range(3)) > 15): out.append(x)
    print("OUTSIDE", len(out), "of", len(S.objects)); [setattr(x, "hide_render", True) for x in out]; bpy.context.view_layer.update()
    dep = bpy.context.evaluated_depsgraph_get(); cam = S.camera; R = S.render; fr = [cam.matrix_world @ v for v in cam.data.view_frame(scene=S)]; tr, br, bl, tl = fr; o = cam.matrix_world.translation
    from mathutils.bvhtree import BVHTree   # only the masked objects (nothing stands in front of them); scene.ray_cast takes minutes on this scene
    names, ids, near = [""], np.zeros((HH, WW), np.int32), np.full((HH, WW), 1e9); from bpy_extras.object_utils import world_to_camera_view as w2c
    for ob in [x for x in S.objects if x.type == "MESH" and not x.hide_render and x.name.startswith(MASKED)]:
        me = ob.evaluated_get(dep).to_mesh(); co = [ob.matrix_world @ v.co for v in me.vertices]; T = BVHTree.FromPolygons(co, [p.vertices[:] for p in me.polygons]); k = len(names); names.append(ob.name)
        q = [w2c(S, cam, c) for c in co]; X = [c.x * WW for c in q]; Y = [(1 - c.y) * HH for c in q]
        for y in range(max(0, int(min(Y))), min(HH, int(max(Y)) + 2)):
            for x in range(max(0, int(min(X))), min(WW, int(max(X)) + 2)):
                u, v = (x + .5) / WW, (y + .5) / HH; p = tl.lerp(tr, u).lerp(bl.lerp(br, u), v); h = T.ray_cast(o, (p - o).normalized())
                if h[0] is not None and h[3] < near[y, x]: near[y, x] = h[3]; ids[y, x] = k
    np.save(f"{od}/ids.npy", ids); json.dump(names, open(f"{od}/names.json", "w")); print("IDS", len(names), flush=True)
    R.resolution_x, R.resolution_y, R.resolution_percentage = WW, HH, 100; S.cycles.samples = int(sys.argv[3]) if len(sys.argv) > 3 else 64; S.cycles.use_denoising = True; R.use_persistent_data = True
    I = R.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_depth = "32"; I.color_mode = "RGB"
    block = {}
    for k, pn in (("front", "WindowPortal"), ("left", "WindowPortal2")):
        bpy.ops.mesh.primitive_plane_add(size=2.6); q = bpy.context.object; q.matrix_world = O[pn].matrix_world.normalized() @ __import__("mathutils").Matrix.Translation((0, 0, .06)); m = bpy.data.materials.new("Block"); m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1); m.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0; q.data.materials.append(m); block[k] = q
    portals = ("WindowPortal", "WindowPortal2")
    def shot(name, key, lights, blocked, world):
        TOD.apply(S, sun.at(key), interior_only=True); keep = {}; [setattr(x, "hide_render", True) for x in out]
        for l in S.objects:
            if l.type == "LIGHT" and l.name not in portals and l.name not in lights: keep[l] = l.data.energy; l.data.energy = 0
        for k, q in block.items(): q.hide_render = k not in blocked
        if not world: block["front"].hide_render = block["left"].hide_render = False
        R.filepath = f"{od}/{name}.exr"; bpy.ops.render.render(write_still=True); print("SHOT", name, flush=True)
        for l, e in keep.items(): l.data.energy = e
    shot("left", "10:00", (), ("front",), True); shot("front", "10:00", (), ("left",), True); shot("lamp", "20:45", ("DeskLampLight",), ("front", "left"), False); shot("dusk", "20:45", (), (), True)
else:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); from gpurender import splitlib; from PIL import Image, ImageFilter
    def rgb(f): a = splitlib.read_exr(f); return np.asarray(a[0] if isinstance(a, tuple) else a)[..., :3]
    od = sys.argv[2]; L = {k: rgb(f"{od}/{k}.exr") @ np.array([.2126, .7152, .0722], np.float32) for k in ("left", "front", "lamp", "dusk")}
    ids, names = np.load(f"{od}/ids.npy"), json.load(open(f"{od}/names.json")); g = lambda m, r: np.asarray(Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)))
    pick = lambda *k: np.isin(ids, [i for i, n in enumerate(names) if any(n.startswith(x) for x in k)]).astype(np.float32)
    leaf, shine = pick(*LEAF), pick(*SHINE); assert leaf.sum() > 500 and shine.sum() > 500, (leaf.sum(), shine.sum())
    a = g(L["left"] / (L["left"] + L["front"] + 1e-4), 2.5); b = g(L["lamp"] / (L["lamp"] + L["dusk"] + 1e-4), 2.5); z = np.zeros_like(a)
    im = Image.fromarray(np.concatenate([np.dstack([a, b, z]), np.dstack([g(leaf, .8), g(shine, .8), z])], 1)); im.save(f"{od}/light.png"); s = io.BytesIO(); im.save(s, "PNG", optimize=True)
    open(sys.argv[3], "w").write(f"window.LIGHT='data:image/png;base64,{base64.b64encode(s.getvalue()).decode()}';\n"); print("light maps", len(s.getvalue()) // 1024, "KB; left share", a.mean() / 255, "lamp share", b.mean() / 255)
