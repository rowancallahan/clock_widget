# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## meadow.py
`--ext meadow`; `EXT_QUALITY=preview|final` (default preview, ~1.5-2 min CPU at 1440 px; final ~2 min at 1000 px with 2.5x density, scans and displacement, see the module docstring).

Assets (all CC0):
- Poly Haven `gravel_ground_01` (yard gravel), `dry_ground_rocks` (track, meadow ground), `rock_wall_08` (sill, plinth, wall stones): 4k diffuse / roughness / normal / displacement, **final only**, fetched by `scene/fetch.py`.
- Everything else is procedural and the preview uses no scans: grass / seed-head / flower alpha cards (PIL, cached in `scene/cache/meadow`), geranium pot and plant, fence, barrow, stone shapes.
- Not done: scanned plants (grass, chicory, poppy) and 8k textures (`fetch.py` caps at 4k).
