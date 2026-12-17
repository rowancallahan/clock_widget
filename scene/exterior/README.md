# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## settlements.py (`--ext settlements`, `EXT_QUALITY=preview|final`)
Village, cascine, roads, pilone, poles. Walls, roofs and brick are photo textures multiplied into the vertex colours; geometry is
displaced by smooth position noise (out-of-plumb walls, wavy eaves), roof ridges sag, coppi rows are separate bumped strips.
Roads, windows, glass and the ridge-mound ground colours are procedural (no good CC0 asset fits at 2 km).
`EXT_QUALITY=final`: 0.4 m coppi rows, 18-segment ridges, full detail on every cascina, 4k textures + displacement maps,
true displacement on the ridge mound with a 2x finer grid, 40 ciabot, 3x cypresses.

| Asset | Source | Licence | Used for |
|---|---|---|---|
| plastered_wall_02 | Poly Haven | CC0 | house, church, castle walls |
| roof_tiles | Poly Haven | CC0 | coppi roofs |
| red_brick | Poly Haven | CC0 | bell tower, barn walls and pillars |
