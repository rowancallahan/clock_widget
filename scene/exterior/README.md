# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## meadow.py
`--ext meadow`; `EXT_QUALITY=preview|final` (default preview, ~1.5-2 min CPU at 1440 px; final ~2 min at 1000 px with 2.5x density, scans and displacement, see the module docstring).

Assets (all CC0, Poly Haven):
- Plants (preview 1k, final 4k blends, via `fetch.fetch_model`): `grass_medium_01` (green and, with Dead Amount = 1, dry clumps), `weed_plant_02`. Near field out to 9 m (preview) / 22 m (final).
- Textures, **final only**, fetched by `fetch_tex` in meadow.py (8k where the asset has it, else 4k): `old_sandstone_02` (sill, 8k), `gravel_ground_01` (yard, 8k), `dry_ground_rocks` (track, ground), `sandstone_blocks_08` (plinth).
- Procedural (no scan used): mid / far grass cards, seed heads (rye, brome, dactylis, avena styles), chicory, poppy capsules, Queen Anne's lace, geranium + terracotta pot, fence, barrow, wall-stone shapes.
- Not done: scanned flowers (Poly Haven has none for chicory / poppy / Queen Anne's lace); the volume haze is left to the sky module.
