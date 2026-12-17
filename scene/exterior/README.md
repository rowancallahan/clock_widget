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

## aerial.py (`--ext sky,hills,vineyard,settlements,meadow,alps,coherence,aerial`, must be last)
Aerial perspective for everything more than 1 m outside the window wall (objects and instances, by room-local bounding box; the wall zone within 1 m is left alone; a material on both sides of the wall fails the build).
- Haze: a summer valley layer. Extinction sigma(z) = sigma_floor * exp(-(z_asl - 250 m) / H), H = 400 m (`AERIAL_H`), V on the plain 30 km at 15:00 and 25 km at 20:30 (by sun elevation, `set_sun(el)`), under 10 % of that above 1200 m. Optical depth is exact along each ray. Room floor = 500 m asl. Asserted at both times: T(10 km, down to the plain) in [0.2, 0.4], Monviso (66.8 km, 3841 m) >= 0.35, near field below.
- Thinned for the plain band (room-view test): V 40 km at 20:30, 45 km at 15:00, airlight = 0.8 x horizon sky. Asserted down to the plain: T(5 km) >= 0.55 (0.70), T(15 km) >= 0.3 (0.34). `AERIAL_OFF=1` = no haze (A/B). `scene/window_pull.py ... --measure` + `scene/exterior/aerial_band_check.py on.json off.json` asserts band contrast ON/OFF >= 0.35 and band mean <= sky above the Alps (20:30 room view: 0.82, 0.47 vs 0.57).
- Monviso crest / sky (20:30 window crop, `scene/exterior/aerial_crest_check.py blend png`): 0.857, asserted in [0.82, 0.92]. In single scattering the airlight source is the same all along the path, so the crest = T L_surface + (1 - T) 0.8 L_horizon; the 0.8 and V 40 km brought it down from ~0.99.
- `AerialExplicit` (for alps.py's forced-perspective range): `aerial.explicit_group(B, el, az)` returns a shader group with inputs Surface, Distance (real slant range, m), Height (hit height, m asl), Direct (< 0 = camera / through-glass rays, default) and output Shader, built from the same transmittance and in-scatter as the main haze. Needs `aerial` in `--ext` (it bakes the in-scatter image). Python mirror: `aerial.trans(d, dz, zc, b)`, `aerial.table(el)`.
- Near field untouched: the optical depth ramps in from 300 m to 1 km; T >= 0.97 and in-scatter <= 2 % within 300 m (asserted, and checked by the self-test render).
- Breakup: optical depth x (1 +- 0.2) from a ~2.5 km world-space noise, so the valley band is not one flat stripe.
- In-scatter: the world's camera-ray colour just above the horizon at the view azimuth, baked once per build from a 720 x 4 equirectangular render of the final world, then desaturated (saturation 0.6 towards the sun, 0.35 at 90 deg off and beyond): warm only towards the sun. Its brightness follows the breakup noise (+-15 %).
- No exposure change (the earlier +1 stop exterior gain was removed).
- Shader node group, not a compositor Z mix: Z/mist hold the window glass in final renders, so there is no exterior depth to mix on; the group adds ~50 scalar nodes, one noise and one 1-D image lookup per exterior shader, no rays, passes or volume steps. Exterior materials get emission sampling NONE: otherwise the in-scatter emission makes every exterior triangle a mesh light (+6 GB, OOM on 16 GB).
- Replaces every `B.hazify` mix, sky.py's `SkyHaze*` volumes and the `--atmos` AtmosHaze volume. With alps.py loaded (`Alps_Real*`), skips every `Alps_*` / `alps=True` object and deletes sky.py's placeholder `Alps_Range` (asserted); without it the placeholder is hazed and gets snow above 3300 m.
- Self-test: `python scene/exterior/aerial.py` renders the transmittance group (within the +-20 % breakup band of the Python formula, T >= 0.97 at 250 m) and checks the horizon bake orientation.

## Merged stack (scene-layout)
Order matters: `--ext sky,hills,vineyard,settlements,meadow,alps,coherence,aerial --int furniture,details,coherence` (sky first; aerial last). alps needs scipy. Needs pyproj + rasterio for the hills Sentinel drape.

## alps.py (`--ext alps`): the real Cottian Alps
Removes the built-in `alps()` objects (Alps_Hills0-2, Alps_Range). Observer 44.6416 N, 7.9326 E, eye 4.05 m above the DEM (about 508 m).
Run `LAYOUT=headon2 python build.py --ext alps ...`; the first run downloads the data (about 250 MB DEM + a few 100 MB of Sentinel-2 range reads) into `scene/cache/alps/` and caches the mesh data there.

- **Forced perspective**: the real range (az 228-338, 20-150 km) is a 1/40 copy 0.26-3.8 km away, scaled uniformly about the camera. The mesh is the *visible shell*: per azimuth column (0.01 deg in the window sector, 0.04 deg elsewhere), 200 vertices on rays between the foreground skyline (terrain nearer than 20 km, the Langhe agent's) and the true skyline. Earth curvature with refraction k = 0.13 is part of each ray's elevation. Seam rule for the Langhe hills: their skyline must reach the DEM skyline of d < 20 km (the shell's lowest row sits 0.02 deg below it).
- **Checks** (run on every build, `ALPS_VERIFY=0` skips): vertices read back from Blender give azimuth/elevation equal to the shell to 1e-5 deg and range ratio 1.000000; the top row matches an independent skyline from the DEM within 0.006 deg. Monviso: bearing 272.75 deg, 66.8 km, elevation 2.59 deg (summit raised to the published 3841 m; GLO-30 has 3747 m). Needle summits in GLO-30 are 60-100 m low, so Monviso, Rocciamelone and Barre des Ecrins are raised to their published heights (`SPOT_HEIGHTS` in alps_geo.py).
- **Surface**: Sentinel-2 L2A reflectance (B04/B03/B02) as vertex albedo, July 2019-2025 scenes, clearest first (ties: nearest 12 July), cloud (SCL 8, 9) filled from the next scene; 10 m within 18 km of Monviso, 20 m out to 90 km, 40 m beyond. DEM normals are custom normals. Procedural strata, scree and snow (line 3050 m, -300 m on north faces, -250 m in gullies) and rock bump come from height, slope, aspect and curvature vertex attributes; noise is in real-world metres.
- **Atmosphere**: aerial.py's shared haze (node group `AerialExplicit`, `aerial.explicit_group(B, el, az)`), fed the real slant range (`Dist`, km) and height. alps.py has no haze of its own and needs `aerial` in `--ext` (after `alps`); surface radiance is a fixed blue-violet shade (`ALPS_SHADE`, default 3).
- The mesh does not cast or receive bounce light (shadow, diffuse, glossy ray visibility off). The sun is always behind the range from the window, so it is sky-lit.
- `exterior/alps_previews.sh` makes `previews/ext_alps_*.png`.

### Data and licences
- **Copernicus DEM GLO-30** (`s3://copernicus-dem-30m`, https://registry.opendata.aws/copernicus-dem/): "Produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved." Free licence for any use, provided the above notice is kept (Copernicus DEM licence agreement).
- **Sentinel-2 L2A COGs** (`s3://sentinel-cogs`, Element 84 / Earth Search): contains modified Copernicus Sentinel data 2019-2025. Sentinel data are free and open under the Copernicus Sentinel Data Terms and Conditions: worldwide, free of charge, any use including commercial, with the acknowledgement "Contains modified Copernicus Sentinel data [year]".
- Reference photographs: `previews/ext_alps_vs_ref.png` NOT made: Wikimedia (HTTP 429 for the whole session) and SummitPost (blocked by the sandbox proxy) were unreachable. Candidate references, not downloaded: https://summitpost.org/langhe-the-view-on-monte-viso/996080 , https://www.summitpost.org/langhe-country-the-view-on-western-alps/996081 , Commons category "Monviso".

### Telephoto zoom and soft look (ALPS_ZOOM, default 2.5)
`ALPS_ZOOM=z` magnifies the Alps layer only, about Monviso's bearing (272.75 deg): azimuth offsets from the pivot x z, and height above the foreground skyline x z. The base of the shell stays on the hills' skyline at its new bearing and fades into a haze band (vertex attribute `Base`), so the magnified range sits behind true-scale hills; the skyline shape and the relative peak positions are unchanged. `ALPS_ZOOM=1` is the true-angle range. Sun at 20:30 (az 294.9, el 5.7) relative to the ridge at that bearing: zoom 1: 4.3 deg above; 2: 2.1 deg above; 2.5: 1.3 deg above (sun just over the shoulder, the composition used); 3: 0.6 deg behind the ridge; 4: 3.0 deg behind. Monviso's summit appears at 2.6 / 5.9 / 7.5 deg (zoom 1 / 2 / 2.5).
The look is deliberately soft: DEM shading is low-passed (+-150 m), no bump, no noise finer than 150 m, strata only as faint bands; haze `sigma_per_km` 0.026 (Monviso keeps ~18 % of its own light); shadow sides are tinted blue-violet, and a wrap-lit warm term (pink-orange at sunset) is added by hand because the Sun lamp cannot reach the camera-facing slopes.
Previews: `previews/ext_alps_zoom_<zoom>_<time>.png` (window close-ups), `ext_alps_monviso4x_<time>.png`.

### hills.py: state and hand-off notes (for the next exterior agent)
**What exists.** One polar mesh `Hills` (0.5 m .. 60 km, real DEM: Langhe knoll, Roero/Monregalese hills, Cuneo plain; relief x1.15, smoothed beyond 400 m, no fractal detail beyond 500 m) plus `HillsNear`, a camera-projected screen-space grid for 0.25-5 km with analytic normals (built for the camera in `CAM_POSE`, or the default pose). Four wooded ridge crests at 2.6/4.1/5.9/8.2 km lifted to rising elevation angles (`RIDGES`); an assert ray-casts the camera columns and requires each crest to be visible over >= 30% of the window columns. `terrain_height(x, y)` (room-local, `micro=False` for a smooth surface) is used by vineyard, settlements and meadow.
Colour comes from world-XY maps in `scene/cache/hills/` (never committed, rebuilt on a hash of hills.py): cover colour (0-20.5 km, ~7 m/px) and weights (R wood, G vine, B field, A hazelnut), a graded Regione Piemonte 2010 orthophoto for 0.25-6 km (1.2 m tiles via WMS), and a far map (0-60 km, ~28 m/px) with a plain field mosaic, poplar dashes, town specks and the river. The Tanaro is a polyline snapped to the lowest DEM floor between Cherasco and Alba (water + riparian band, widths grow with distance). Shader detail: vine rows 2.4 m + 14.4 m contour banding, Voronoi canopy bump and clump colour, hazelnut crown grid (5.2 m), stubble lines and harvest tracks, value patches. Haze is aerial's (`HILLS_HAZE=0` disables my fallback hazify).
**What is missing / weak.** No footprint-driven LOD (octaves are faded by `View Distance` ramps, not by ray differentials), no OSL, no grass BRDF/Toksvig roughness, no tree/hazel instances or hedgerow clumps (the Voronoi hedge shader is off, amplitude 0), the mid-field 1-3 km is still smooth, river banks/riparian trees are only colour (no geometry), mosaic parcels barely read past ~15 km. `EXT_QUALITY=final` was run once at 2880 px (6.3 M verts, 10 GB RAM, 260 s CPU) but not re-checked since.
**OSL recipe (from the parent, verified on CPU in pip bpy 5.3.1).** `oslquery` is missing, so compile with `_cycles.osl_compile(src_abs, oso_abs)` (assert True), set `node.mode="EXTERNAL"`, `node.filepath=src`, create sockets manually (`node.outputs.new("NodeSocketColor","C",identifier="C")`), `scene.cycles.shading_system=True`. `float w = sqrt(area(P));` is the per-pixel footprint (grows with distance); band-limit each octave with `fade = clamp(1 - 2*w*f, 0, 1)`; no image textures inside OSL (OptiX limits), feed the ortho/cover maps via normal Image nodes outside the Script node. View is backlit (window ~285 deg, sun ~295 deg, 5.7 deg up at 20:30): model translucency 0.2-0.35 warm, sheen at grazing, rim-lit ridges, not a hotspot.
