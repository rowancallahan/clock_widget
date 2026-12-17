# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## settlements.py (`--ext settlements`, `EXT_QUALITY=preview|final`)
Village (needs `--ext hills` first; ground is `hills.terrain_height`), cascine, contour-following roads with retaining walls, pilone, poles. Facades: shutters, balconies, chimneys, aerials, laundry. Walls, roofs and brick are photo textures multiplied into the vertex colours; geometry is
displaced by smooth position noise (out-of-plumb walls, wavy eaves), roof ridges sag, coppi rows are separate bumped strips.
Roads, windows, glass and the ridge-mound ground colours are procedural (no good CC0 asset fits at 2 km).
`EXT_QUALITY=final`: 0.4 m coppi rows, 18-segment ridges, full detail on every cascina, 4k textures + displacement maps,
true displacement on the ridge mound with a 2x finer grid, 40 ciabot, 3x cypresses.

| Asset | Source | Licence | Used for |
|---|---|---|---|
| plastered_wall_02 | Poly Haven | CC0 | house, church, castle walls |
| roof_tiles | Poly Haven | CC0 | coppi roofs |
| red_brick | Poly Haven | CC0 | bell tower, barn walls and pillars |
## hills.py (`--ext hills`)
Landform, far layers, Alps. See its docstring for what it replaces. `EXT_QUALITY=final` (default `preview`): 2.5x denser mesh (0.04 deg columns, half radial step), 4k scans, 3x micro-relief amplitude, true Cycles displacement (material displacement BOTH). Preview stays under 3 min on CPU.
Assets: DEM from AWS Terrain Tiles (public dataset, mixed open sources incl. SRTM/EU-DEM; attribution per https://github.com/tilezen/joerd/blob/master/docs/attribution.md). Ground photo scans from Poly Haven, CC0: `aerial_grass_rock` (meadow/fields), `forest_floor` (woods). No satellite colour is draped yet: Sentinel-2 reachability on *.amazonaws.com was not tested.

### hills.py: imagery and textures (update)
- Land cover: Sentinel-2 L2A true colour (TCI, 10 m), 29 Jul 2024, clouds/shadows masked with SCL and filled from 9 Jul 2024, tiles 32TLQ + 32TMQ, from the public `sentinel-cogs` S3 bucket (ESA Copernicus, free and open licence, attribution "Contains modified Copernicus Sentinel data 2024"). Fetched once into `scene/cache/s2/` (needs `pip install rasterio pyproj`). Draped over 80 m to 19 km; woods are taken from the dark pixels, fields from the red-over-green pixels, vineyards from slope/aspect minus those. Procedural vineyard stripes (2.2 m pitch along the contours) and a Voronoi canopy bump/displacement ride on top.
- `scene/fetch.py`: `fetch_texture(..., cap="8k")` (default unchanged); hills.py uses 8k scans in final.
- Not verified: `EXT_QUALITY=final` has not been rendered.
