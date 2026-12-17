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
a finer village knoll grid with a 2x finer grid, 40 ciabot, 3x cypresses.

| Asset | Source | Licence | Used for |
|---|---|---|---|
| plastered_wall_02 | Poly Haven | CC0 | house, church, castle walls |
| roof_tiles | Poly Haven | CC0 | coppi roofs |
| red_brick | Poly Haven | CC0 | bell tower, barn walls and pillars |
## hills.py (`--ext hills`)
Landform, far layers, Alps. See its docstring for what it replaces. `EXT_QUALITY=final` (default `preview`): 2.5x denser mesh (0.04 deg columns, half radial step), 4k scans, 3x micro-relief amplitude, true Cycles displacement (material displacement BOTH). Preview stays under 3 min on CPU.
Assets: DEM from AWS Terrain Tiles (public dataset, mixed open sources incl. SRTM/EU-DEM; attribution per https://github.com/tilezen/joerd/blob/master/docs/attribution.md). Ground photo scans from Poly Haven, CC0: `aerial_grass_rock` (meadow/fields), `forest_floor` (woods). No satellite colour is draped yet: Sentinel-2 reachability on *.amazonaws.com was not tested.
## sky.py (`--ext sky`)
- `SKY_MODE=proc` (default: Nishita + procedural gradient/clouds) or `hdri` (optional photo sky for the evening, grey-pink in practice). `EXT_QUALITY=preview|final`: final downloads the largest HDRI (16-24k), uses 7 haze layers, volume step rate 0.5, 1024 steps.
- HDRIs (Poly Haven, **CC0**, downloaded on first use into `scene/cache/hdri/`, not committed): `kloppenheim_06` (sunset altocumulus; 8k preview, 16k final) for the evening (`cloud_layers` was tried for 15:00 but looked grey; 15:00 uses the Nishita sky). Rotated/tilted so the HDRI's sun lands on the Sun lamp; its own sun is clamped and replaced by our orange limb-darkened disc; room lighting still uses the approved Nishita sky.
- Interface for other modules: `sky.SKY` dict (`sun_dir`, `sun_color`, `horizon_rgb`, `mode`, `world`), filled by build_sky. Clouds in the world shader are off in hdri mode; the clouds agent can add geometry/volumes in front of it.
- Lighting: the approved interior Sun is kept for the room only (light linking, collection `IntLit`). A second, ~2.5x stronger deep-orange `SunExt` (transmittance at airmass ~9) lights the exterior (`ExtLit`: objects by name prefix or lying beyond the window wall; override strength with `SUN_EXT`). Long raking shadows come from this. Haze begins 2.5 km out (`NEAR_CLEAR`), so the near field is clear.
- Not done: real sunset photo comparison (`ext_sky_vs_ref.png`): Openverse image hosts (flickr) are blocked by the proxy and Wikimedia Commons rate-limits (429).
- Update: procedural sky clouds are off by default (`SKY_CLOUDS=1` re-enables; the cloud agents own clouds). Sun disc is a real 0.53 deg disc (radiance 60) that clips white with an orange aureole. `SunExt` ~2500 K, `SkyFillExt` (blue, exterior-only) fills shade, haze has its own unshadowed sun copy (`SunFog`). A faint vertical band near x=210 in the 20:30 close-up is not yet explained.

## Merged stack (scene-layout)
Order matters: `--ext sky,hills,vineyard,settlements,meadow` (sky first; vineyard AFTER hills: it reads hills.terrain_height and sets B.VINE_U0 for the meadow; hills also points B.terrain_h at its ground; `HILLS_NEAR_SLOPE`, default 0.09, is the belvedere near profile). Needs pyproj + rasterio for the hills Sentinel drape.
