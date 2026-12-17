# Material pass

`python scene/build.py --quality draft --materials [--grime]` calls `lookdev/materials.py: apply(scene)` (LAYOUT=headon2 approved). It runs before `finish_materials` and `grime.py`; both build on its sockets, so Sheen Weight is never linked.
Texture size: 2k everywhere; 4k for walnut + floor when render width >= 2000 (final). Textures cache in `scene/cache/textures/<id>/` (first run downloads).

| Surface | Asset | Source | Licence |
|---|---|---|---|
| Walnut wainscot/rails/beams (Panel, Rail, RailVX/VY), figure overlay on the clock body | `black_walnut_veneer_02` | Poly Haven | CC0 |
| Floor planks | `oak_veneer_01` (cut into 0.19 m planks procedurally) | Poly Haven | CC0 |
| Cork board | `Cork001` | ambientCG | CC0 |
| Note / desk paper | `Paper001` | ambientCG | CC0 |
| Plaster, brass, glass, rug | procedural | n/a | n/a |

Notes
- Walnut: object-random UV offset, +-4 deg rotation, mirroring, brightness/hue per board; satin coat 0.18, sheen 0.06. Clock atlas keeps its maps; figure overlay only on brown, non-metal texels; coat only there.
- Plaster: world-space low-frequency tone, trowel bump, darker band below 0.6 m, AO node (0.45 m) for corners.
- Brass (Brass, Clock_Brass): tarnish + crevice verdigris, roughness noise, fingerprints (voronoi blobs + wave ridges), strength from object property `fp` (1.0 on joints/base top/weights, 0.3 elsewhere). Fingerprints are only visible in close-ups.
- Glass: roughness <= 0.045 smudge. Only Clock_WaistGlass is in the headon2 scene (no window glass objects).
- Cork: pin-hole dents (about 3 mm) via 2D voronoi bump. Notes already have curled meshes; loose desk sheets (Paper_*) get a 3-7 deg bend modifier.
- Rug: sheen 0.5, grazing-angle fuzz tint, directional pile bump. grime.py overwrites Sheen Tint's default value only; the link stays.
- Floor is barely in frame at the current camera.

Draft times (CPU, 960 px, 16 spp): 15:00 52 s, 20:30 51 s with `--materials --grime` (baseline about 30 s). Compare: `scene/previews/materials_compare.png`.
