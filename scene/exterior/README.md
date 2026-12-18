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

## trees.py (`--ext trees`, run after `--ext hills`; `EXT_QUALITY=preview|final`)
Hero Cedar of Lebanon, oak + hornbeam woods, Lombardy poplars along streams, hazelnut orchards (5 x 5 m grids), two walnuts, hedgerows.
Replaces the built-in cedar and `Tree_*`; needs `hills.terrain_height` (every tree is seated on it) and the Hills mesh `Cover` attribute (woods follow the painted wood weight).
Files: `trees.py` (placement, materials, Geometry Nodes instancing), `treegen.py` (branching skeletons, displaced bark tubes, leaf-spray cards, cedar), `leaftex.py` (leaf / needle atlases).
Dev tools: `treetest.py` (species on flat ground under the 20:30 sun), `view.py` (re-render a built .blend from any room-local camera pose, `--border` for crops), `room.py`.

**Composition decisions (all numbers measured on the hills terrain).** The ground drops ~38 m below the sill beyond ~80 m and the meadow brow hides everything below -10.8 deg, so a 25 m tree on the
valley slope shows only its top. The cedar therefore stands on a gaussian knoll (22 m high, sigma 40 m, `KNOLL`) added to the Hills mesh and to `hills.terrain_height`
(modules that run after trees see it) at u=94 m, v=63 m (~115 m from the window, bearing ~34 deg from the corner camera = left third of the window, within the vineyard module's 30 m cut-out around the old crest).
Everything else is placed only where a skyline test from the corner camera says its top is visible (`Ground.visible`): woods follow the painted wood weight (valleys + north slopes), poplars follow 3 steepest-descent
thalwegs seeded 380-1100 m out at bearings 24-56 deg, orchards are 5 x 5 m grids on slopes < 0.22, wood weight < 0.45, not strongly south-facing (those are the vineyards), hedgerows follow contours.

**Instances.** 6 species x NV skeleton variants (3 preview / 5 final) x 3 LODs (LOD0 < 110 m / 160 m final: bark tubes + spray cards; LOD1 < 450 m / 600 m: dense 1.2 m clump cards;
LOD2: foliage blobs with leaf-clump alpha). One Geometry Nodes "Instance on Points" per (species, LOD). Per instance: random variant, yaw, lean about x and y (sd 2 deg), non-uniform scale
(+-6 %), random mirroring, and a random leaf / bark tint (Object Info Random), so no two neighbours match. Leaves = Principled + Translucent BSDF (42 %) with crown-radial shading normals, so crowns glow yellow-green when the 20:30 sun is behind them.
`final`: 4k bark maps, real displaced bark geometry (ring spacing 5 cm, 7 cm amplitude from the Poly Haven height map), 1024 px leaf tiles, 2x leaf cards, 1.4x density, 210k-quad hero cedar with 0.55 m needle cards.
Texel check: the nearest bark that matters (cedar trunk, 115 m away, 40 px wide) gets ~30 texels per pixel from the 4k maps, so 8k bark was not downloaded; leaf tiles are 1024 px for sprays that cover <= 20 px.

Assets and licences:
- Bark colour / normal / roughness / height: Poly Haven, CC0 (https://polyhaven.com): `bark_brown_02` (oak), `bark_willow_02` (hornbeam), `bark_willow` (poplar), `sakura_bark` (hazel, hedge), `bark_brown_01` (walnut), `pine_bark` (cedar, desaturated). 2k (1k height) preview, 4k (2k height) final.
- Leaf and needle atlases: drawn by `leaftex.py` (own work, no third-party data); cached in `scene/cache/trees` (gitignored). Poly Haven has no oak / hornbeam / poplar / hazel / walnut / cedar models and no leaf alpha sets; ambientCG, Objaverse and the Blender demo files were not used (no CC0 asset of the right species found within the effort spent).
- Ground under the trees comes from the hills module (Poly Haven CC0 scans, see above).
- Leaf photos: ambientCG Leaf Sets, CC0 (https://ambientcg.com/a/LeafSet016 oak, LeafSet001 + LeafSet014 hornbeam, LeafSet004 poplar, LeafSet024 hazel, LeafSet003 hedge, LeafSet022 walnut leaflets), 2K preview / 4K final; cut out and re-assembled by `leaftex.py`. Cedar needles are drawn (no Cedrus set exists).

Not done: `previews/ext_trees_vs_ref.png`. The reference photos (Langhe summer landscapes) had to come from Wikimedia Commons, which answered HTTP 429 to every request from this
environment for the whole session, so no reference URLs can be listed and no side-by-side was faked. Also not done: Objaverse / Blender demo trees (not evaluated). `EXT_QUALITY=final` was built (2 min,
8.7k instances, 210k-quad cedar) and a cropped frame rendered, but no full 2880x1864 final frame was rendered here.
## sky.py (`--ext sky`)
- `SKY_MODE=proc` (default: Nishita + procedural gradient/clouds) or `hdri` (optional photo sky for the evening, grey-pink in practice). `EXT_QUALITY=preview|final`: final downloads the largest HDRI (16-24k), uses 7 haze layers, volume step rate 0.5, 1024 steps.
- HDRIs (Poly Haven, **CC0**, downloaded on first use into `scene/cache/hdri/`, not committed): `kloppenheim_06` (sunset altocumulus; 8k preview, 16k final) for the evening (`cloud_layers` was tried for 15:00 but looked grey; 15:00 uses the Nishita sky). Rotated/tilted so the HDRI's sun lands on the Sun lamp; its own sun is clamped and replaced by our orange limb-darkened disc; room lighting still uses the approved Nishita sky.
- Interface for other modules: `sky.SKY` dict (`sun_dir`, `sun_color`, `horizon_rgb`, `mode`, `world`), filled by build_sky. Clouds in the world shader are off in hdri mode; the clouds agent can add geometry/volumes in front of it.
- Lighting: the approved interior Sun is kept for the room only (light linking, collection `IntLit`). A second, ~2.5x stronger deep-orange `SunExt` (transmittance at airmass ~9) lights the exterior (`ExtLit`: objects by name prefix or lying beyond the window wall; override strength with `SUN_EXT`). Long raking shadows come from this. Haze begins 2.5 km out (`NEAR_CLEAR`), so the near field is clear.
- Not done: real sunset photo comparison (`ext_sky_vs_ref.png`): Openverse image hosts (flickr) are blocked by the proxy and Wikimedia Commons rate-limits (429).
- Update: procedural sky clouds are off by default (`SKY_CLOUDS=1` re-enables; the cloud agents own clouds). Sun disc is a real 0.53 deg disc (radiance 60) that clips white with an orange aureole. `SunExt` ~2500 K, `SkyFillExt` (blue, exterior-only) fills shade, haze has its own unshadowed sun copy (`SunFog`). A faint vertical band near x=210 in the 20:30 close-up is not yet explained.

## Merged stack (scene-layout)
Order matters: `--ext sky,vineyard,hills,settlements,meadow` (sky first; vineyard before hills). Needs pyproj + rasterio for the hills Sentinel drape.

### trees: LOD bands, camera, memory (update)
Placement now derives from the real camera (`CAM_POSE` / `B.CAM_POSE_DEFAULT`, so the approved `LAYOUT=headon2` pose) and the window's bearing range: the hero cedar stands 125 m out at 62 % across the window; its knoll height is computed so the base clears the skyline (3 m on the merged stack's terrain).
LOD bands (distance from the camera): 0-110 m (final 160) full geometry: displaced bark tubes + photo leaf-spray cards; 110-450 m (final 600) 1.2 m photo leaf-clump cards over thin limbs plus a dark core; beyond: foliage blobs textured with the leaf-clump atlas
(box-projected, alpha holes), 5 variants x mirroring x scale/lean jitter. Only skyline-visible trees are built (beyond ~1.2 km almost nothing is, so there is no separate canopy-texture band). The hero cedar is the only full-detail object past 110 m.
Memory: the trees module adds ~1 GB (process peak after the module on the full stack: 2.9 GB before the render; instanced meshes are shared). True octahedral impostors / canopy-texture terrain patches were NOT built: the LOD2 blob already costs ~3k quads per tree instance mesh and there are only ~5.5k instances.
Stack: `LAYOUT=headon2 python build.py --ext sky,vineyard,hills,trees,settlements,meadow`. Close-up: `previews/ext_trees_window_2030_stack.png` (window crop at 2x frame resolution, 64 spp).
`TREE_LOD` (default 0): every tree instance uses the full-geometry mesh and woods are not skyline-pruned (23k instances, ~3 GB peak, build ~2 min); `TREE_LOD=1` turns on the distance LOD bands and pruning described above (small CPU containers). Orchard / stream / hedge sites are always chosen among visible ground. Verified order: `--ext sky,hills,vineyard,trees,settlements,meadow,alps,coherence,aerial` (aerial's classification assert passes).
- Shader-town pass (not done): `settlements.SETTLEMENTS = [(name, u, v, radius_m)]` (hills frame, `hills.terrain_height(x0 - u, v)`, read after `settlements.apply()`); exclude shader-town cells within radius + 100 m of every entry and beyond the 1.5 km cut, and assert no overlap. The village is at u = 1620 m and stays real geometry.

### Vineyard in the lower panes (experiment, not enabled)
At the 55 deg pose the lower panes show ground 1-8 km away: the designed near profile (`HILLS_NEAR_SLOPE` 0.09, 5 deg dip) puts the 30-400 m vineyard below the sill. `HILLS_NEAR_SLOPE=0.04` brings 58 % of lower-pane rays onto `VineRows_*` (hills+vineyard only), but then (a) `trees.py` cedar assert fails by 0.0016 (walk centre 0.1516 > 0.15), (b) `stream_paths` finds no visible stream (valley floor hidden behind the terrace edge), (c) `settlements.py` finds only 2 of >=3 visible cascina crests, (d) `hills.py` near-grid quad count drops to ~41k (< 50k assert). Each needs a placement change in that module. `ladder_check.vine_check` (ray-cast >=40 % vine hits + >=6 horizontal luminance minima) is in git history of this branch's session notes only.
## stars.py (`--ext stars`, listed before `aerial`, which must stay last)
BSC5 stars (fetched from the brettonw/YaleBrightStarCatalog GitHub mirror, sha256-asserted, cached in `scene/cache/stars`), the Moon (Meeus ch. 47 truncated, true phase by Lommel-Seeliger shading of the real Sun direction) and Venus/Mars/Jupiter/Saturn (JPL approximate elements) at their places on 1974-07-15 (CEST = UTC+2, asserted from tzdata). Positions checked against PyEphem at import; Moon fraction 17.77 % (PyEphem 17.78 %, almanac.com 18.7 % at 19:00 UT). Visibility by a contrast-threshold model of sky luminance (`STARS_V0` scales brightness). Details and limits in the module docstring.
Night sky: `sky.py` now dims the camera-ray sky (and the Alps / aerial emitters) below sun -3 deg along the twilight luminance curve of `stars.py` (floor 4e-4 cd/m2, `night_fade`); unchanged at and above -3 deg (world node tree identical to scene-layout at 20:30; sky pixels within render noise). Room-lighting sky fill and `gpurender/timeofday.py` (which has its own `sky_fade`) were NOT changed, and the movie path builds once at 15:00, so it would need a per-frame `stars` update to show stars.
Known limits: the camera sees only a ~4-8 deg altitude patch through the window (the wall hides the rest), which holds 0-1 bright stars at 23:30; the Moon on 1974-07-15 sits at the top-right corner of the opening (az 289-294, alt 11-6 at 16:00-16:30) and is hidden by sash / jamb there, so it never shows through the glass. No Milky Way (no reachable CC all-sky map). Moon map: NASA Clementine albedo (Wikimedia Commons, public domain), sha256-asserted. `interior/glass.py` no longer asserts the Sun is up (shaft energy 0 below the horizon); `LADDER_CHECK=0` is needed for night frames.

### Night model, movie path (round 3)
- `exterior/nightsky.py` is the one night model (numpy only): zenith luminance table, sky luminance, limiting magnitude, `night_fade(el)` (camera-ray sky and Alps/aerial emitters, physical, 4.5e-6 at -18 deg) and `room_fade(el)` (world light: room fill, ground; the old decade-per-3.2-deg fade with 3e-4 floor). `sky.py` (build) and `gpurender/timeofday.py` (movie) both use them; `timeofday.sky_fade` = `room_fade`.
- Build and movie agree because named hooks exist in the build: world nodes `CamTone` / `SunVisK`, `NightFade` Math nodes (or `nf_base` properties) on the Alps_* and Aerial emitters, and `sky.retime()` (one formula for SunExt / SkyFillExt / SunFog / interior Sun x _expo / cedar emission). `timeofday.apply` sets them, and calls `stars.update(S, "HH:MM")` which rebuilds the star sprites (sidereal rotation + per-star visibility), the planets and the Moon.
- `python scene/gpurender/stars_check.py direct_TOD.blend movie_1500.blend 23:30` asserts that a 15:00 blend re-timed by `timeofday.apply` gives the same stars (< 1 px; measured 0.003-0.007 px), sky and ground as a direct build; `--frames` lists scheduled frames with visible stars.
- timeofday fixes needed to run on the approved stack: `SunDisc` is optional (sky.py removes it), `LampBulb*` lookup by prefix, `haze_frac` objects may be absent. NOT re-aimed in the movie path: the sun glow / aureole and the sunset colour structure of the world shader (baked from the 15:00 sun by sky.py), so dusk frames still need the same treatment.

### Middle-pane valley content (tried, reverted)
Rays through the middle panes at the 55 deg pose hit Hills at 8-40 km (the lower panes see 5-8 km); the 1.5-9 km band lies behind the terrace edge (hills `NEAR_SLOPE` 0.04), so villages at 1.75/3.3 km (bearing 3.5/5.7 deg) can only show at the very top of the lower panes. Tried: olive/green parcel mosaic with stripes in `cover_map` (1.2-20 km), far-map Sentinel-2 weight 0.85 -> 0.22 (open plain), `AERIAL_FLAT1` 0.15, two villages with 50 m knolls. The 1440 approved frame did not change visibly: mean CIELAB a*=4.9 b*=14.7 (beige-orange), std/mean 0.21 (crest edges masked), so the colour is airlight: the ladder bands haze the 8-40 km plain as if at 17-28 km with the sunset-sky airlight. A green plain needs a lower band 2-3 optical depth (which the ladder contrast asserts fight) or a hue shift of the airlight, not more ground detail.
