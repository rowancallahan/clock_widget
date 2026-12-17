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

## meadow.py
`--ext meadow`; `EXT_QUALITY=preview|final` (default preview, ~1.5-2 min CPU at 1440 px; final ~2 min at 1000 px with 2.5x density, scans and displacement, see the module docstring).

Assets (all CC0, Poly Haven):
- Plants (preview 1k, final 4k blends, via `fetch.fetch_model`): `grass_medium_01` (green and, with Dead Amount = 1, dry clumps), `weed_plant_02`. Near field out to 9 m (preview) / 22 m (final).
- Textures, **final only**, fetched by `fetch_tex` in meadow.py (8k where the asset has it, else 4k): `old_sandstone_02` (sill, 8k), `gravel_ground_01` (yard, 8k), `dry_ground_rocks` (track, ground), `sandstone_blocks_08` (plinth).
- Procedural (no scan used): mid / far grass cards, seed heads (rye, brome, dactylis, avena styles), chicory, poppy capsules, Queen Anne's lace, geranium + terracotta pot, fence, barrow, wall-stone shapes.
- Not done: scanned flowers (Poly Haven has none for chicory / poppy / Queen Anne's lace); the volume haze is left to the sky module.

## aerial.py (`--ext ...,aerial`, must be last)
Aerial perspective and exterior exposure for everything outside the window wall (objects and instances, found by room-local bounding box).
- Haze: Beer-Lambert, V = 18 km at camera height, exponential haze density with height (`AERIAL_HS`, default 1000 m), exact optical depth along the ray. Level rays: T = 0.71 / 0.34 / 0.11 at 1.6 / 5 / 10 km. In-scatter = horizon sky colour in the view direction (same Sky Texture as the world) (its aerosol term warms it towards the sun; no extra aureole, which made far ridges brighter than the sky).
- Exposure: exterior, sky (camera rays) and sun disc x`AERIAL_GAIN` (default 2 = +1 stop) for camera rays and rays through the glass only; room lighting is unchanged. AgX tone mapping as before.
- Shader node group, not a compositor Z mix: Z/mist hold the window glass in final renders, so there is no exterior depth to mix on; the group adds ~35 scalar nodes per exterior shader and no rays or passes.
- Replaces every `B.hazify` mix (stripped) and the `--atmos` AtmosHaze volume. Clouds (volumes) get neither haze nor gain.
- Self-test: `python scene/exterior/aerial.py` renders the transmittance group on planes at 1.6 / 5 / 10 km and asserts it matches within 0.01.
- Known conflict (not aerial): `vineyard` cannot run after `hills` (it needs the built-in `VineRows` that hills deletes, and seats vines on the built-in terrain).

### hills.py: orthophoto (update)
- 0.25-6 km of the view cone is textured from the Regione Piemonte colour orthophoto 2010 (CSI Piemonte), WMS `https://geomap.reteunitaria.piemonte.it/mapproxy/service`, layer `rp_ortofoto_2010`, fetched at 1.2 m/px in 1200x800 tiles (<= 2 req/s, retried, cached in `scene/cache/hills/ortho`, not committed). Colour-graded (low-frequency shading removed, highlights compressed, albedo matched to the palette), mixed 70% over the art-directed cover colour. Licence: GetCapabilities says AccessConstraints none / Fees None; the open-data licence (believed CC-BY 4.0, attribution "Regione Piemonte") is UNVERIFIED here, so confirm before publishing the renders.

- Update: procedural sky clouds are off by default (`SKY_CLOUDS=1` re-enables; the cloud agents own clouds). Sun disc is a real 0.53 deg disc (radiance 60) that clips white with an orange aureole. `SunExt` ~2500 K, `SkyFillExt` (blue, exterior-only) fills shade, haze has its own unshadowed sun copy (`SunFog`). A faint vertical band near x=210 in the 20:30 close-up is not yet explained.

## Merged stack (scene-layout)
Order matters: `--ext sky,vineyard,hills,settlements,meadow` (sky first; vineyard before hills). Needs pyproj + rasterio for the hills Sentinel drape.
