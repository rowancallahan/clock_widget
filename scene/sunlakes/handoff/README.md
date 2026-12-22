# Sun Lakes: rules for every session (read first)

Goal: a full 3D Blender/Cycles scene whose view from the solved photo camera matches `ref/Park_Lake_5145.jpg`, and which is real from every other angle too (no cards, no backdrops). It should look more real than the photo: what your eye would see there, not what the camera recorded. Seasons: `photo` (spring, to check the match) and `july` (the app's default).

The user's own requests, all binding:
- the view from the photo camera matches the picture exactly; everything is full 3D;
- the big tree follows the photo's exact branches;
- no rocks in the lake;
- the reeds can sway in wind (wind/README.md);
- semi-procedural rock is fine; hyper-real detail matters;
- NO GPU and no cloud render jobs (Fluid or other). Every GPU render needs the user's own yes.

Each session has its own machine and branch, and owns only its own files:
| branch | owns |
|---|---|
| sunlakes-plants | veg*.py, data/tree_trace.json, wind/ |
| sunlakes-cliffs | cliffs.py |
| sunlakes-build | build.py, preview.py, compare.py, cabin.py, ground.py, water.py, sky_tod.py, eyepost.py |
Need a change in a file you don't own? Write it in your report; don't edit it. The lead merges the branches into `sunlakes`.

Setup: `bash scene/sunlakes/setup_env.sh`, then use `.venv/bin/python`. Paths in the older notes (/tmp/claude-0/..., layout_venv, sunwt) are from the old machine: use this checkout and .venv. The render lock is no longer needed (one session per machine), but run one Blender render at a time: 4 CPUs, 15 GB RAM. data/dem.npz is committed, so the 1 GB lidar download is not needed unless a file says so.

Measured targets: SPEC.md. Earlier review: review_notes.md. Latest frame beside the photo: v6_side.jpg.
World: x east, y north, z metres above the lake. Camera: data/camera.json (heading 193, 1.6 m eye height). Photo sun: az 97.8, el 26.1 (final; fitted to the photo's shadows, sun_fit.py); walls facing the camera are in shade.
Shade: keep it physical. It is lighter than in the photo on purpose, because the camera crushed the shadows.
Blender 5.3 Sky nodes ignore sun_direction: set sun_elevation and sun_rotation (sky_tod.aim).
Test traps: a new bpy scene contains a default cube at the origin; remove it.

Style: short code, asserts, no try/except, no silent fallbacks. Private: never put the user's name, email or other details in a request to an outside service. Downloads only from public sources.
Commit often to your own branch and push. No pull requests. No model names in commits or files.
Judge each step by looking at the render next to the photo. Keep test renders to a few minutes.
