# What can the viewer see? Ray-cast from the default camera (720 px) and ~200 poses of a walkable camera volume, with one mirror bounce off glass / brass / glossy
# surfaces, and record per object and per face: hit directly / hit via reflection / never hit. Objects never hit from any pose are HIDDEN_LOD candidates.
# usage: python visibility.py report scene.blend OUTDIR     -> OUTDIR/visibility.json + visibility.txt (sorted summary)
#        python visibility.py test   scene.blend OUTDIR     -> HIDDEN_LOD=1 check: default pose + 5 held-out poses, 64 spp, with / without, asserts mean < 0.5 %, p99 < 3 %
# Env: MIN_POLYS=2000 (smallest mesh worth decimating), POSES=200 (sampled poses, plus the default), RAYS=96x60 (per sampled pose), DEFAULT_PX=720, SEED=1, LOD_RATIO=0.25, TEST_W=192, TEST_SPP=64
# Walk volume (WALK env, room-local): x -1.2..1.6, y -1.4..1.2, z 1.0..1.8; yaw +-70 deg, pitch +-25 deg, hfov HFOV=40..90 (eye-matched 40-55 and the old 82 both covered).
# CAM_CUTAWAY=1: objects wholly behind the back wall (room-local x > 1.7) are hidden from the rays, as the render's CAM_CUTAWAY does, so a pose outside the room sees into it.
# Not a proof: a finite ray count can miss a very small visible object. Everything not "never hit" stays full detail; the render test is the safety net.
import bpy, sys, os, json, math, time
import numpy as np
from mathutils import Vector, Matrix
mode, blend, O = sys.argv[1:4]; E = os.environ
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene; room = S.objects["Room"]; Ri = room.matrix_world.inverted()
cam = S.camera; ASPECT = S.render.resolution_x / S.render.resolution_y; M0 = Ri @ cam.matrix_world
HFOV0 = 2 * math.atan(cam.data.sensor_width / 2 / cam.data.lens)
rng = np.random.default_rng(int(E.get("SEED", 1)))


def pose_matrix(p):
    """p = (dx, dy, z, yaw, pitch, hfov) -> (world camera matrix, hfov). dx, dy relative to the default camera, room-local; yaw/pitch in rad relative to the default."""
    dx, dy, z, yaw, pitch, hf = p
    R = Matrix.Rotation(yaw, 4, "Z") @ M0.to_3x3().to_4x4() @ Matrix.Rotation(pitch, 4, "X")
    R.translation = Vector((M0.translation.x + dx, M0.translation.y + dy, z)); return room.matrix_world @ R, hf


WALK = [float(v) for v in E.get("WALK", "-1.2,1.6,-1.4,1.2,1.0,1.8").split(",")]   # room-local x0,x1,y0,y1,z0,z1 (headon2: the room is x -1.7..1.7, y -1.9..1.9); x > 1.7 is outside the back wall (use with CAM_CUTAWAY=1)
HF = [math.radians(float(v)) for v in E.get("HFOV", "40,90").split(",")]


def rand_pose(g):
    return (g.uniform(WALK[0], WALK[1]) - M0.translation.x, g.uniform(WALK[2], WALK[3]) - M0.translation.y, g.uniform(WALK[4], WALK[5]), math.radians(g.uniform(-70, 70)), math.radians(g.uniform(-25, 25)), g.uniform(*HF))


def sample_poses(n, g=None):
    return [(0.0, 0.0, M0.translation.z, 0.0, 0.0, HFOV0)] + [rand_pose(g or rng) for _ in range(n)]


# ---- scene bookkeeping
FACE_MAX = int(E.get("FACE_MAX", 20000))   # face-level hidden fractions only for meshes up to this many polys
SKIP = ("AtmosRoom", "AtmosHaze", "Motes", "SunDisc")
if E.get("CAM_CUTAWAY") == "1":
    for o in S.objects:
        if o.type == "MESH" and min((Ri @ (o.matrix_world @ Vector(c))).x for c in o.bound_box) > 1.7: o.hide_viewport = True
for n in SKIP:
    if S.objects.get(n): S.objects[n].hide_viewport = True   # volumes / dust / sun disc: not surfaces (ray_cast ignores hidden objects)
dg = bpy.context.evaluated_depsgraph_get(); dg.update()


def specular(o):
    if "Glass" in o.name: return "glass"
    for sl in o.material_slots:
        m = sl.material
        if not (m and m.node_tree): continue
        if "Glass" in m.name: return "glass"
        for n in m.node_tree.nodes:
            if n.bl_idname == "ShaderNodeBsdfPrincipled" and (n.inputs["Metallic"].default_value >= 0.5 or n.inputs["Roughness"].default_value <= 0.2) and not n.inputs["Metallic"].links:
                return "mirror"
    return None


spec_cache, npoly = {}, {}
def spec_of(o):
    if o.name not in spec_cache: spec_cache[o.name] = specular(o)
    return spec_cache[o.name]


def npolys(o):
    if o.name not in npoly: npoly[o.name] = len(o.evaluated_get(dg).data.polygons) if o.modifiers else len(o.data.polygons)
    return npoly[o.name]


rec = {}   # name -> dict(direct=bool array, refl=bool array, dposes=set, rposes=set)
def mark(o, face, kind, pose):
    r = rec.get(o.name)
    if r is None:
        r = rec[o.name] = {"direct": np.zeros(npolys(o), bool), "refl": np.zeros(npolys(o), bool), "dposes": set(), "rposes": set()}
    if face < len(r["direct"]):
        r["direct" if kind == "d" else "refl"][face] = True
    r["dposes" if kind == "d" else "rposes"].add(pose)


def trace(origin, d, pose, kind="d", depth=0):
    """follow one ray: record the first non-glass hit; glass is also passed through and mirrored (once)."""
    for _ in range(4):
        hit, loc, nrm, face, o, _m = S.ray_cast(dg, origin, d)
        if not hit: return
        mark(o, face, kind, pose)
        s = spec_of(o)
        if s is None: return
        if depth == 0:   # one mirror bounce: what the glass / brass shows is visible
            n = nrm if nrm.dot(d) < 0 else -nrm
            trace(loc + n * 1e-3, d - 2 * d.dot(n) * n, pose, "r", depth + 1)
        if s == "mirror": return
        origin = loc + d * 1e-3   # through the glass


def cast(mat, hfov, nx, ny, pose):
    o = mat.translation; B = mat.to_3x3(); th = math.tan(hfov / 2)
    for j in range(ny):
        for i in range(nx):
            c = Vector(((2 * (i + 0.5) / nx - 1) * th, (1 - 2 * (j + 0.5) / ny) * th / ASPECT, -1.0))
            trace(o, (B @ c).normalized(), pose)


def images(o):
    return {n.image for sl in o.material_slots if sl.material and sl.material.node_tree for n in sl.material.node_tree.nodes if n.bl_idname == "ShaderNodeTexImage" and n.image}


mb = lambda i: i.size[0] * i.size[1] * (16 if i.use_half_precision or i.is_float else 4) * 1.33 / 1e6
tex_mb = lambda o: sum(mb(i) for i in images(o))


def tris(o):
    me = o.evaluated_get(dg).data if o.modifiers else o.data
    a = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get("loop_total", a); return int(np.maximum(a - 2, 1).sum())


if mode == "report":
    t0 = time.time(); poses = sample_poses(int(E.get("POSES", 200))); nx, ny = map(int, E.get("RAYS", "96x60").split("x")); dpx = int(E.get("DEFAULT_PX", 720))
    m0, hf0 = pose_matrix(poses[0]); cast(m0, hf0, dpx, round(dpx / ASPECT), 0)
    print(f"default pose {dpx}px done {time.time() - t0:.0f}s", flush=True)
    for k, p in enumerate(poses[1:], 1):
        m, hf = pose_matrix(p); cast(m, hf, nx, ny, k)
    objs = {}
    for o in S.objects:
        if o.type != "MESH" or o.name in SKIP or o.hide_render: continue
        r = rec.get(o.name); n = npolys(o); T = tris(o)
        seen = (r["direct"] | r["refl"]).sum() if r else 0; hidden_f = 1 - seen / max(n, 1)
        if r and n > FACE_MAX: hidden_f = 0.0   # a few thousand rays cannot cover a million faces: "unhit faces" would be sampling noise, so only small meshes get a face-level number
        objs[o.name] = {"polys": n, "tris": T, "tex_mb": round(tex_mb(o), 2), "exterior": bool(o.get("exterior")), "specular": spec_of(o), "direct_poses": len(r["dposes"]) if r else 0,
                        "reflection_poses": len(r["rposes"]) if r else 0, "faces_hit_direct": int(r["direct"].sum()) if r else 0, "faces_hit_reflection": int(r["refl"].sum()) if r else 0,
                        "hidden_face_frac": round(float(hidden_f), 4), "hidden_tris": int(T * hidden_f), "never_hit": r is None or (r["dposes"] | r["rposes"]) == set()}
    nev = {k: v for k, v in objs.items() if v["never_hit"]}
    # memory that disappears if the never-hit objects were dropped: unique mesh data / images used ONLY by never-hit objects (shared data is counted once)
    users = {}
    for o in S.objects:
        if o.name in objs: users.setdefault(o.data.name, []).append(o.name)
    free_tris = sum(objs[u[0]]["tris"] for u in users.values() if all(objs[x]["never_hit"] for x in u)); all_tris = sum(objs[u[0]]["tris"] for u in users.values())
    imu = {}
    for o in S.objects:
        if o.name in objs:
            for i in images(o): imu.setdefault(i.name, [i, []])[1].append(o.name)
    free_mb = sum(mb(i) for i, u in imu.values() if all(objs[x]["never_hit"] for x in u)); all_mb = sum(mb(i) for i, u in imu.values())
    os.makedirs(O, exist_ok=True)
    json.dump({"poses": len(poses), "rays_per_pose": f"{nx}x{ny}", "default_px": dpx, "seconds": round(time.time() - t0), "objects": objs, "never_hit": sorted(nev), "droppable_unique_tris": free_tris, "unique_tris": all_tris, "droppable_tex_mb": round(free_mb), "unique_tex_mb": round(all_mb)}, open(f"{O}/visibility.json", "w"), indent=0)
    tt = sum(v["tris"] for v in objs.values()); th = sum(v["hidden_tris"] for v in objs.values())
    L = [f"{len(poses)} poses (default at {dpx}px + {len(poses) - 1} at {nx}x{ny}), {time.time() - t0:.0f}s. objects {len(objs)}, never hit {len(nev)}; tris {tt / 1e6:.1f} M, hidden tris (never-hit objects + unhit faces of small meshes; big partly-seen meshes count 0) {th / 1e6:.1f} M ({th / max(tt, 1):.0%}); "
         f"memory if never-hit objects are dropped (shared mesh data / images counted once): unique tris {free_tris / 1e6:.1f} of {all_tris / 1e6:.1f} M, textures {free_mb:.0f} of {all_mb:.0f} MB (the per-object tex column below is not additive)",
         "", "top 10 hidden heavy objects (never hit from any pose, sorted by tris):"]
    for k, v in sorted(nev.items(), key=lambda kv: -kv[1]["tris"])[:10]:
        L.append(f"  {k:36s} {v['tris']:>9,} tris {v['tex_mb']:>7.1f} MB tex  direct poses {v['direct_poses']} reflection poses {v['reflection_poses']}  {'(exterior)' if v['exterior'] else ''}")
    L += ["", f"most hidden faces in partly visible small meshes (<= {FACE_MAX:,} polys):"] + [f"  {k:36s} {v['hidden_tris']:>9,} of {v['tris']:,} tris hidden ({v['hidden_face_frac']:.0%})"
                                                                for k, v in sorted(objs.items(), key=lambda kv: -kv[1]["hidden_tris"]) if not v["never_hit"]][:10]
    open(f"{O}/visibility.txt", "w").write("\n".join(L)); print("\n".join(L))

else:   # test: HIDDEN_LOD must not change the picture
    V = json.load(open(f"{O}/visibility.json")); never = V["never_hit"]; ratio = float(E.get("LOD_RATIO", 0.25)); W = int(E.get("TEST_W", 192)); H = round(W / ASPECT)
    S.render.engine = "CYCLES"; S.cycles.device = "CPU"; S.cycles.samples = int(E.get("TEST_SPP", 64)); S.cycles.seed = 0; S.cycles.use_denoising = False; S.cycles.use_adaptive_sampling = False
    S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage, S.render.use_compositing = W, H, 100, False
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_mode = "RGB"; I.color_depth = "32"
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); from gpurender import splitlib as L_
    held = [pose_matrix(p) for p in sample_poses(5, np.random.default_rng(999))]   # different stream than the report poses: these 5 are held out
    def shoot(tag):
        out = []
        for k, (m, hf) in enumerate(held):
            cam.matrix_world = m; cam.data.sensor_fit = "HORIZONTAL"; cam.data.lens = cam.data.sensor_width / 2 / math.tan(hf / 2)
            S.render.filepath = f"{O}/lod_{tag}_{k}.exr"; bpy.ops.render.render(write_still=True); a = L_.read_exr(S.render.filepath)[..., :3]; out.append(a @ [0.2126, 0.7152, 0.0722])
        return out
    base = shoot("full")
    # decimate per UNIQUE mesh datablock, and only when every object using it was never hit (a modifier on linked duplicates would make each one a unique, bigger mesh)
    users = {}
    for nm in never:
        o = S.objects[nm]
        if o.type == "MESH": users.setdefault(o.data.name, []).append(o)
    allusers = {}
    for o in S.objects:
        if o.type == "MESH": allusers.setdefault(o.data.name, []).append(o.name)
    n_lod = 0; tr0 = 0; tr1 = 0
    for dn, us in users.items():
        me = bpy.data.meshes[dn]
        if len(me.polygons) < int(E.get("MIN_POLYS", 2000)) or set(allusers[dn]) != {u.name for u in us}: continue
        md = us[0].modifiers.new("HiddenLOD", "DECIMATE"); md.ratio = ratio; bpy.context.view_layer.update()
        me2 = bpy.data.meshes.new_from_object(us[0].evaluated_get(bpy.context.evaluated_depsgraph_get())); us[0].modifiers.remove(md)
        for u in us: u.data = me2
        n_lod += 1; tr0 += len(me.polygons); tr1 += len(me2.polygons)
    bpy.context.view_layer.update()
    assert n_lod > 0, "nothing decimated: every never-hit mesh is tiny or shared with a visible object, the comparison below would pass vacuously"
    lod = shoot("lod"); res = []
    for k, (a, b) in enumerate(zip(base, lod)):
        d = np.abs(a - b) / a.mean(); res.append({"pose": "default" if k == 0 else f"held-out {k}", "mean_pct": round(float(d.mean() * 100), 4), "p99_pct": round(float(np.percentile(d, 99) * 100), 3)})
    print(json.dumps({"objects_decimated": n_lod, "polys_before": tr0, "polys_after": tr1, "results": res})); json.dump({"objects_decimated": n_lod, "polys_before": tr0, "polys_after": tr1, "ratio": ratio, "results": res}, open(f"{O}/hidden_lod_test.json", "w"), indent=1)
    assert all(r["mean_pct"] < 0.5 and r["p99_pct"] < 3.0 for r in res), res
