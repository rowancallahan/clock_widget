# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## vineyard.py (`--ext vineyard`, `EXT_QUALITY=final` for the heavy setting)
Procedural Guyot vineyards (parcels follow contours, hedge / leaf / berry / post / wire / rose geometry, LOD by distance).
Assets, fetched at build time into `scene/cache/acg/` (not committed):
| Asset | Use | Licence |
|---|---|---|
| ambientCG `Grass004` (2K preview, 8K final): https://ambientcg.com/a/Grass004 | alley lawn colour and normals | CC0 |
| ambientCG `Ground109` (2K preview, 8K final): https://ambientcg.com/a/Ground109 | clay soil with stones under the vines and in the wheel tracks | CC0 |
Everything else (leaf shape and veins, bunches, berries, posts, wires, roses) is procedural. Poly Haven has no vine, grape or vine-leaf asset; no Objaverse model was used (no per-object licence check done).

### Reference photos (NOT yet matched)
These Wikimedia Commons file pages were found by category listing. Their image hosts (`upload.wikimedia.org`, `thumb.wikimedia.org`) are blocked from the build sandbox, so none was downloaded or viewed: canopy density, leaf colour, post colour and the 100 m / 500 m / 2 km row look have not been checked against them, and `ext_vineyard_vs_ref.png` does not exist. Licences are on each page.
- https://commons.wikimedia.org/wiki/File:Barbaresco_vineyard.jpg
- https://commons.wikimedia.org/wiki/File:Barolo_-_view_from_La_Morra_in_Piemonte,_Italy.jpg
- https://commons.wikimedia.org/wiki/File:Bricco_del_viole_vigna_pinot_vineyard_GD_Vajra_nebbiolo_planted_1931.jpg
- https://commons.wikimedia.org/wiki/File:Carema_Vigneti_01.JPG
- https://commons.wikimedia.org/wiki/File:Carema_Vigneti_02.JPG
- https://commons.wikimedia.org/wiki/File:Elvio_cogno_ravera_michet_block_planted_1961_nebbiolo.jpg
- https://commons.wikimedia.org/wiki/File:Early_morning_fog_in_Nebbiolo_vineyard.jpg
- https://commons.wikimedia.org/wiki/File:Belvedere_di_La_Morra.jpg
- https://commons.wikimedia.org/wiki/File:Langhe_La_Morra_1.jpg
- https://commons.wikimedia.org/wiki/File:Langhe_da_Novello.jpg
