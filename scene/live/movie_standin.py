# STAND-IN movie frames for testing the app's movie background, until the movie path (run.sh movie) runs on the current scene
# (timeofday.apply asserts on the B.hazify haze that exterior/aerial.py strips; the re-timeable sky is in progress on scene-layout).
# Full frames at the given times with timeofday.apply(interior_only=True): sun, sky, lamp, exposure move, the exterior's aerial haze stays at
# the build time. Same post as the movie (viewpost.run) -> OUTDIR/png8/frame_HHMM.png + frames.json {"blend": {}} (the app crossfades linearly).
# usage: python movie_standin.py scene.blend OUTDIR spp HH:MM ...
import bpy, sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from gpurender import timeofday as TOD, sun, splitlib as L, viewpost as VP
blend, O, N, times = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
assert times and all(len(t) == 5 and t[2] == ":" for t in times), times
os.makedirs(f"{O}/png8", exist_ok=True); os.makedirs(f"{O}/standin_exr", exist_ok=True); ev = {}
bpy.ops.wm.open_mainfile(filepath=blend); S = bpy.context.scene
if os.environ.get("GPU") == "1":
    from gpurender import gpu; gpu.enable(S)
S.cycles.samples = N; S.render.use_persistent_data = True; S.render.film_transparent = False
I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_depth = "32"; I.color_mode = "RGBA"
for t in times:
    TOD.apply(S, sun.at(t), interior_only=True); ev[t] = S.view_settings.exposure; look = None if S.view_settings.look in ("None", "") else S.view_settings.look
    f = f"{O}/standin_exr/{t.replace(':', '')}.exr"
    if not os.path.exists(f): S.render.filepath = f[:-4] + ".part.exr"; bpy.ops.render.render(write_still=True); os.replace(S.render.filepath, f)
    print("stand-in frame", t, "ev", ev[t], flush=True)
for t in times:   # viewpost resets Blender's scene (agx_p3): after all renders
    VP.run(L.read_exr(f"{O}/standin_exr/{t.replace(':', '')}.exr"), ev[t], look, None, f"{O}/png8/frame_{t.replace(':', '')}.png")
json.dump({"blend": {}, "standin": True, "times": times}, open(f"{O}/frames.json", "w"))
print("stand-in movie:", O, times)
