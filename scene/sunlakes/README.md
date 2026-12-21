# Sun Lakes (Park Lake, WA) scene

Reference: ref/Park_Lake_5145.jpg, "Park Lake 5145" by Chris Light, Wikimedia Commons, CC BY-SA 4.0 (1280x853, no EXIF).
The goal is a 3D remake that matches this photo, lit by the Langhe time-of-day system, on a July day.

Two seasons, one flag (SEASON):
- `photo`: the spring look of the photo. The tree is bare, the willows are leafing out and last year's reeds are dry. Use it to check the match.
- `july`: the default. The tree is in leaf, the reeds are green with gold tops and the lawn is irrigated.

Layout (each module owns its own files):
- terrain.py: DEM (AWS Terrarium plus 3DEP where reachable), as data/dem.npz
- camera.py: camera solved from the photo, as data/camera.json
- cliffs.py: semi-procedural layered and columnar basalt, talus, shrub-steppe
- veg.py: lawn, the big tree, willows, reeds (rigged for wind: one sway-weight attribute per reed)
- water.py, sky_tod.py: lake, sky, July sun and time of day (reuses gpurender/timeofday.py and exterior/sky.py)
- build.py: assembles the scene; preview.py renders on CPU at low resolution
- eyepost.py: the eye-like post (reuses gpurender/viewpost.py)

Rules: CPU only, no GPU jobs. At most one Blender render at a time: `flock scene/sunlakes/out/.render.lock ...`. Fail fast with asserts.
