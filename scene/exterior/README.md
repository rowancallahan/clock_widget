# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## alps.py (`--ext alps`): the real Cottian Alps
Removes the built-in `alps()` objects (Alps_Hills0-2, Alps_Range). Observer 44.6416 N, 7.9326 E, eye 4.05 m above the DEM (about 508 m).
Run `LAYOUT=headon2 python build.py --ext alps ...`; the first run downloads the data (about 250 MB DEM + a few 100 MB of Sentinel-2 range reads) into `scene/cache/alps/` and caches the mesh data there.

- **Forced perspective**: the real range (az 228-338, 20-150 km) is a 1/40 copy 0.26-3.8 km away, scaled uniformly about the camera. The mesh is the *visible shell*: per azimuth column (0.01 deg in the window sector, 0.04 deg elsewhere), 200 vertices on rays between the foreground skyline (terrain nearer than 20 km, the Langhe agent's) and the true skyline. Earth curvature with refraction k = 0.13 is part of each ray's elevation. Seam rule for the Langhe hills: their skyline must reach the DEM skyline of d < 20 km (the shell's lowest row sits 0.02 deg below it).
- **Checks** (run on every build, `ALPS_VERIFY=0` skips): vertices read back from Blender give azimuth/elevation equal to the shell to 1e-5 deg and range ratio 1.000000; the top row matches an independent skyline from the DEM within 0.006 deg. Monviso: bearing 272.75 deg, 66.8 km, elevation 2.59 deg (summit raised to the published 3841 m; GLO-30 has 3747 m). Needle summits in GLO-30 are 60-100 m low, so Monviso, Rocciamelone and Barre des Ecrins are raised to their published heights (`SPOT_HEIGHTS` in alps_geo.py).
- **Surface**: Sentinel-2 L2A reflectance (B04/B03/B02) as vertex albedo, July 2019-2025 scenes, clearest first (ties: nearest 12 July), cloud (SCL 8, 9) filled from the next scene; 10 m within 18 km of Monviso, 20 m out to 90 km, 40 m beyond. DEM normals are custom normals. Procedural strata, scree and snow (line 3050 m, -300 m on north faces, -250 m in gullies) and rock bump come from height, slope, aspect and curvature vertex attributes; noise is in real-world metres.
- **Atmosphere**: `AIR` in alps.py: `sigma_per_km` 0.0145, `scale` (effective distance multiplier; env `ALPS_AIR_SCALE`, or the Value node `alps_air_scale` in material `Alps_Real`, or object property `air_scale`), `cap`, `gain`. Transmittance uses the real slant range (vertex attribute `Dist`, km). Airlight is the horizon sky in the view direction blended 50/50 with `build.haze_color(el)`; the sky agent can change either.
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
