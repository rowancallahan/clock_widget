# Exterior Fable: findings outside scene/exterior/polish_ext.py (not applied)

0. **TOP: `--grime` dusts the landscape** (scene/lookdev/grime.py, line 12). `EXTERIOR` still lists the old `"Terrain"`; the objects are now
   `Hills` / `HillsNear`, so the interior pass mixes up to 40 % `GRIME_COL` + 40 % `DUST_COL` into the Hills base colour, links dust sheen
   (tint `DUST_COL`, up to 0.5) and pushes roughness. Measured on the 20:30 window crop (2880 px, 96 spp): with grime on, the hills are a pale
   blue-grey wash (mean 124, high-pass std 0.82) and the polish_ext detail, which sits upstream of the grime mix, is erased (0.84). With the
   grime nodes bypassed on Hills the drape colours and ridge layers return (mean 93, std 1.15; 1.24 with polish_ext). This is the main cause
   of "the far hills fade too flatly". See previews/fable_ext/04_contact_sheet.png rows A-D. Patch:
   ```python
   EXTERIOR = ("Terrain", "Hills", "VineRows", ...)      # object-name prefixes; Hills covers HillsNear
   ```
   Only Hills was verified. grime reported 153 materials, so check the other exterior objects too (meadow, vineyard, settlements, alps
   object names against `EXTERIOR`); a geometric test (object reaches > 1 m outside the window wall, as aerial.py classifies) is safer than names.
0b. **15:00 hills are whited out** (aerial.py / exposure): row E of the same sheet shows no hill structure at all at 15:00.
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

6. **Pale blob in the top-left pane = room reflection in Win_Glass** (interior: glass / shutter / south wall, not exterior). Evidence on
   scene-layout 061ee23: hidden glass -> no blob; Alps hidden -> blob stays; glass reduced to its clear Principled layer (wipe film off)
   -> blob stays. Mirror rays from the camera off the pane land on `Shell_S` / `PlasterUp_S3` (bright plaster by window 2) inside the
   blob and on `Scuro_01` (dark shutter leaf) outside it; the wavy edge is the cylinder-glass distortion of the shutter's silhouette.
   The reflection is about as bright as the sky, which is too much for ~8 % glass reflectance against a sunset sky, so the plaster by
   window 2 is probably over-lit at 20:30. Options: check that wall's radiance (sun patch / lamp), swing `Scuro_01` so the pane
   reflects the shutter evenly, or cap the glass reflection of interior rays.
