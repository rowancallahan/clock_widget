# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## hills.py (`--ext hills`)
Landform, far layers, Alps. See its docstring for what it replaces. `EXT_QUALITY=final` (default `preview`): 2.5x denser mesh (0.04 deg columns, half radial step), 4k scans, 3x micro-relief amplitude, true Cycles displacement (material displacement BOTH). Preview stays under 3 min on CPU.
Assets: DEM from AWS Terrain Tiles (public dataset, mixed open sources incl. SRTM/EU-DEM; attribution per https://github.com/tilezen/joerd/blob/master/docs/attribution.md). Ground photo scans from Poly Haven, CC0: `aerial_grass_rock` (meadow/fields), `forest_floor` (woods). No satellite colour is draped yet: Sentinel-2 reachability on *.amazonaws.com was not tested.

### hills.py: imagery and textures (update)
- Land cover: Sentinel-2 L2A true colour (TCI, 10 m), 29 Jul 2024, clouds/shadows masked with SCL and filled from 9 Jul 2024, tiles 32TLQ + 32TMQ, from the public `sentinel-cogs` S3 bucket (ESA Copernicus, free and open licence, attribution "Contains modified Copernicus Sentinel data 2024"). Fetched once into `scene/cache/s2/` (needs `pip install rasterio pyproj`). Draped over 80 m to 19 km; woods are taken from the dark pixels, fields from the red-over-green pixels, vineyards from slope/aspect minus those. Procedural vineyard stripes (2.2 m pitch along the contours) and a Voronoi canopy bump/displacement ride on top.
- `scene/fetch.py`: `fetch_texture(..., cap="8k")` (default unchanged); hills.py uses 8k scans in final.
- Not verified: `EXT_QUALITY=final` has not been rendered.

## sky.py (`--ext sky`)
- `SKY_MODE=proc` (default: Nishita + procedural gradient/clouds) or `hdri` (optional photo sky for the evening, grey-pink in practice). `EXT_QUALITY=preview|final`: final downloads the largest HDRI (16-24k), uses 7 haze layers, volume step rate 0.5, 1024 steps.
- HDRIs (Poly Haven, **CC0**, downloaded on first use into `scene/cache/hdri/`, not committed): `kloppenheim_06` (sunset altocumulus; 8k preview, 16k final) for the evening (`cloud_layers` was tried for 15:00 but looked grey; 15:00 uses the Nishita sky). Rotated/tilted so the HDRI's sun lands on the Sun lamp; its own sun is clamped and replaced by our orange limb-darkened disc; room lighting still uses the approved Nishita sky.
- Interface for other modules: `sky.SKY` dict (`sun_dir`, `sun_color`, `horizon_rgb`, `mode`, `world`), filled by build_sky. Clouds in the world shader are off in hdri mode; the clouds agent can add geometry/volumes in front of it.
- Lighting: the approved interior Sun is kept for the room only (light linking, collection `IntLit`). A second, ~2.5x stronger deep-orange `SunExt` (transmittance at airmass ~9) lights the exterior (`ExtLit`: objects by name prefix or lying beyond the window wall; override strength with `SUN_EXT`). Long raking shadows come from this. Haze begins 2.5 km out (`NEAR_CLEAR`), so the near field is clear.
- Not done: real sunset photo comparison (`ext_sky_vs_ref.png`): Openverse image hosts (flickr) are blocked by the proxy and Wikimedia Commons rate-limits (429).
- Update: procedural sky clouds are off by default (`SKY_CLOUDS=1` re-enables; the cloud agents own clouds). Sun disc is a real 0.53 deg disc (radiance 60) that clips white with an orange aureole. `SunExt` ~2500 K, `SkyFillExt` (blue, exterior-only) fills shade, haze has its own unshadowed sun copy (`SunFog`). 
- Vertical band fix (sky.py): the three nested SkyHaze boxes shared coincident side/far faces, and Cycles' overlapping-volume stack then produced azimuth sectors (bisected: fog off -> clean; portals/glass/SunFog off -> still banded; unequal footprints -> clean). Haze is now extinction + emission (colour = sampled horizon sky in the view direction), so it is noise-free. Plug-in API for cloud modules: `sky.SKY` (sun_dir, sun_color, horizon_rgb, world, ext_sun); clouds belong in front of the world shader; keep `SKY_CLOUDS` off.
- Shadows (20:30): SunExt x4.8, world fill 0 outside, blue SkyFillExt, Terrain albedo x0.5 -> measured lit:shadow ~3.2:1 on the foreground (shadow/lit linear 0.31), shadows cooler than lit but still olive. Day (15:00) keeps the room-sun strength and full albedo.
- Module order: put `sky` FIRST in `--ext` (it wraps build_sky/build_clouds/hazify and needs to see later modules' materials; names starting terrain/vine/tree/alps/ground/cedar/meadow/hill/village/settle/grass/house are lit by SunExt, others by bbox beyond the window wall).
