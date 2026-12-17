# Real terrain for the window view (`build.py --terrain`)

## Observer (best spot)
| | |
|---|---|
| Place | knoll at Monfalletto / Annunziata, La Morra ridge, standing in for the cedar |
| Cedar (DEM centre) | 44.64155 N, 7.93264 E, 500 m a.s.l. (DEM summit) |
| Room centre | 44.64086 N, 7.93372 E, ground 495 m (about 100 m ESE of the cedar, so the cedar stands at CRATE_U/V in the scene) |
| View axis | 285 deg (WALL_AZ). Monviso at 272.4 deg, 12.6 deg left of the axis, 69 km, apparent elevation about 2.4 deg |

The cedar coordinate in `reference-langhe.md` (44.64167, 7.96075) is at **275 m** in the valley: the La Morra ridge (450 to 540 m, 2 km west) hides Monviso from there. A line-of-sight test over the DEM (earth curvature, k = 0.13) found Monviso visible only from the ridge, so the knoll was chosen. The real cedar position is **unverified** (no coordinates found; Nominatim and Overpass are not on the network allowlist).

## References (links only; no Street View, Mapillary or photo-sphere pages were found by search)
- Cedar and setting: https://langhe.net/en/sight/cedar-of-lebanon , https://fondoambiente.it/luoghi/azienda-agricola-monfalletto , https://www.gites.fr/gites_agrisuite-il-cedro_la-morra_h1470765_en.htm
- Viewpoints with Monviso: https://www.komoot.com/highlight/6296343 , https://www.idealista.it/news/node/437730 , https://www.stradadelbarolo.it/en/territorio/itinerari/belvedere-langa-barolo/
- Next step: open Mapillary / Google Street View on the La Morra belvedere (44.633, 7.933) and the road along the ridge, looking west.

## What is in the view (from the DEM)
- 0 to 1.6 km: meadow and vineyard on the knoll, then the ground drops about 300 m into the Tanaro valley (not visible from the ridge)
- 1.6 to 30 km: Langhe/Roero hills at 200 to 500 m, below the horizon from a 500 m ridge
- 60 to 95 km: Alps skyline at 1 to 2.4 deg: Monviso 3841 m (3712 m in the 109 m DEM), Cottian Alps, Rocciamelone area at about 310 deg
- Sun at 20:50 (el 2.6, az 298) sits 1.4 deg above the skyline and sets behind the Alps about 21:00

## Data
`scene/terrain/dem.py` fetches AWS Terrain Tiles (Terrarium) into `langhe_dem.npz`: z13 13.6 m/px to 6 km, z11 54 m/px to 35 km, z10 109 m/px to 100 km. Sea floor is clipped to 0.
`scene/lookdev/terrain.py` applies it: near mesh (original) plus a polar mesh (0.9 to 95 km), earth curvature with refraction, land-cover colours, haze.

## build.py bug found
`ROOM_ROT = WALL_AZ - 230` makes the window face `500 - WALL_AZ` (215 deg at 285), not WALL_AZ. `terrain.apply` sets `ROOM_ROT = 270 - WALL_AZ`; the fix should go into build.py.
