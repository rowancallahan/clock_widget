# Exterior Fable: findings outside scene/exterior/polish_ext.py (not applied)

1. **Haze slab between the horizon and the Alps base** (aerial.py / alps.py). From the headon2 camera the Alps sit at about +5.5..+7.7 deg;
   0..+5.5 deg is one featureless haze tone (`T_alps_base=0.17`). It is the largest flat area in the window. Options: lower the Alps
   (apparent scale 1.1-1.25x per the brief, not more), or give the slab a vertical gradient (airlight darker and bluer toward the horizon).
2. **Hill ladder is ~50 px tall at 2880 px** (crests at -0.66..-2.17 deg, hfov 82 deg). Far-hill texture is close to invisible at this FOV;
   at the 55 mm option it is 2.3x larger. The OSL detail is footprint-limited, so it adapts to either.
3. **Denoiser** (build.py): OIDN at 16-24 spp removes hill texture below ~5 % contrast. Judge the exterior at >= 48 spp, or pass albedo/normal
   guides for the exterior.
4. **Hills are in full shade at 20:30** (hills.py / sky.py): the slopes facing the window get only the blue `SkyFillExt`, so they are a single
   blue-grey value; only crest lines catch the sun. A weak warm sky-glow fill from the sun azimuth would add form.
5. **OSL**: polish_ext sets `scene.cycles.shading_system = True` (CPU only). If the final render moves to GPU, the Script node needs OptiX OSL
   or a node-graph port (canopy-space coordinates + 6 noise octaves gated by a footprint computed from the camera distance and pixel angle).
