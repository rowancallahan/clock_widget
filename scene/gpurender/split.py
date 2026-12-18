# Render one part of the split. usage: python split.py plate|interior|matte|full scene.blend out.exr samples W H [SS]
#   plate    EXR RGBA (straight colour, alpha = glass aperture) at W*SS x H*SS, only the window bbox is rendered
#   interior out = multilayer EXR with the relight passes; out[:-4]+"_beauty.exr" = plain linear RGBA (the exterior is black)
#   matte    EXR RGBA, rgb = transmittance T of dirt + room volume towards the exterior
#   full     the unsplit scene, linear RGBA (reference for the split check)
# Env: TOD=HH:MM (time of day, via timeofday.apply), GPU=1, DENOISE=1, ADAPTIVE=1, SEED=0 (the split check sets DENOISE=0 ADAPTIVE=0). The compositor is off: composite.py applies it once.
import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import splitlib as L
part, blend, out, n, w, h = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])
ss = int(sys.argv[7]) if len(sys.argv) > 7 else 1
assert part in ("plate", "interior", "matte", "full") and n > 0 and w > 0 and h > 0 and ss in (1, 2, 3, 4)
assert part == "plate" or ss == 1, "supersampling is for the plate"
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene
_miss = [i.filepath for i in bpy.data.images if i.source == "FILE" and i.packed_file is None and not os.path.exists(bpy.path.abspath(i.filepath))]
assert not _miss, f"{len(_miss)} missing textures (blend moved? paths are relative): {_miss[:3]}"
import memcut; memcut.check(S); L.tx_setup(S); L.no_stamp(S)
if os.environ.get("CYCLES_STATS") == "1": import _cycles; _cycles.enable_print_stats()   # preflight: image memory full vs tiled   # textures stream from the .tx cache (txcache.py): whole 8K maps do not fit 16 GB
if os.environ.get("TOD"):   # move the scene (built once) to another time of day: the same code path as the movie render
    from gpurender import timeofday; timeofday.apply(S, os.environ["TOD"])
if os.environ.get("GPU") == "1":
    from gpurender import gpu; gpu.enable(S)
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = w * ss, h * ss, 100
if os.environ.get("LITE") == "1":   # test-only (small RAM boxes): same final scene and code paths, Blender Simplify at render time
    assert os.environ.get("GPU") != "1", "LITE is for CPU tests, never the GPU render"
    S.render.use_simplify = True; S.render.simplify_subdivision_render = 0; S.render.simplify_child_particles_render = 0.1
    S.cycles.texture_limit_render = "512"; S.cycles.dicing_rate = 8.0; S.cycles.offscreen_dicing_scale = 16.0
    print("LITE: simplify on (subdiv 0, children 0.1, textures 512, dicing 8)", flush=True)
S.cycles.samples = n; S.cycles.seed = int(os.environ.get("SEED", 0)); S.cycles.use_animated_seed = False
S.cycles.use_denoising = os.environ.get("DENOISE", "1") == "1" and part != "matte"
S.cycles.use_adaptive_sampling = os.environ.get("ADAPTIVE", "1") == "1" and part != "matte"
S.render.use_compositing = False; S.render.use_sequencer = False
ext, glass, inter = L.groups(S)
if part == "matte":
    L.make_matte(S); S.cycles.max_bounces = 2; S.cycles.volume_bounces = 1   # emission only: a straight ray through the glass and the room volume
elif part == "interior":
    L.make_interior(S)
elif part == "plate":
    box, cov = L.aperture(S, glass, w, h, ss)
    L.make_plate(S)
    R = S.render; R.use_border = True; R.use_crop_to_border = False
    R.border_min_x, R.border_max_x = box[0] / (w * ss), box[2] / (w * ss)
    R.border_min_y, R.border_max_y = 1 - box[3] / (h * ss), 1 - box[1] / (h * ss)
    print("plate border px", box, "of", (w * ss, h * ss), f"= {(box[2] - box[0]) * (box[3] - box[1]) / (w * h * ss * ss):.1%} of the frame", flush=True)
I = S.render.image_settings
if part == "interior" and os.environ.get("PASSES", "1") == "1":
    from gpurender import passes; passes.enable(S); S.render.filepath = out
    bpy.ops.render.render(write_still=True)
else:
    I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_mode = "RGBA"; I.color_depth = "32"; I.exr_codec = "ZIP"
    S.render.filepath = out; bpy.ops.render.render(write_still=True)
if part == "interior":
    img = bpy.data.images["Render Result"]; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_mode = "RGBA"; I.color_depth = "32"; I.exr_codec = "ZIP"
    img.save_render(out[:-4] + "_beauty.exr", scene=S)
if part == "plate":
    a = L.read_exr(out); x0, y0, x1, y1 = box
    a[..., 3] = 0; a[y0:y1, x0:x1, 3] = cov; assert a[..., :3].max() > 0, "empty plate"
    L.write_exr(S, a, out, depth="16")
import resource
open(out.replace(".part.exr", ".exr")[:-4] + ".rss", "w").write(str(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576))   # peak RAM of this process in GB (preflight memory budget)
