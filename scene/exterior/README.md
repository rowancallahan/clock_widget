# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## trees.py (`--ext trees`)
Replaces the built-in cedar (`Cedar*`) and `scatter_trees` (`Tree_*`, `TreeProto_*`). `EXT_QUALITY=preview|final` (default preview, <= 3 min on CPU).
- preview: LOD0 < 90 m, LOD1 < 350 m; Poly Haven LOD1 meshes; 1k bark.
- final: LOD0 < 250 m, LOD1 < 900 m; 2.5x leaf cards, one more blob subdivision, 4 lobes per clump, 2x tube rings with 3x path resampling and bark fissures in the geometry, Poly Haven full-density LOD0 meshes (no decimation), 4k bark, denser woods (6 m vs 9 m spacing).
- Every instance has its own yaw, lean (sigma 2.6 deg, poplars 0.7 deg) and non-uniform scale (+-10 % x/y, +-7 % z); orchard grids carry 0.25 m position noise.
- The cedar stands 96 m out, 14 m along the wall (about 8 deg right of the window axis) so it reads in the window; it may overlap vine rows there.

| Asset | Used for | Source | Licence |
|---|---|---|---|
| `jacaranda_tree` (trunk + crown, 1.5-2.2 M tris) | walnuts | Poly Haven | CC0 |
| `island_tree_01`, `island_tree_02` (0.3-0.8 M tris) | garden hazel/olive-like trees near the window | Poly Haven | CC0 |
| `bark_brown_02` (diffuse, rough, normal; 1k preview / 4k final) | all trunks and the cedar | Poly Haven | CC0 |

Procedural (no suitable free asset found): oak, hornbeam, Lombardy poplar, orchard hazel (far), hedges, cedar of Lebanon. Not used: Objaverse (needs per-model licence review), Smithsonian 3D (host not reachable from this environment), Blender demo files.
