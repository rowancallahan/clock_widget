# Location research: cascina on the La Morra ridge, study window at az 285

Method and limits (read first):
- Terrain numbers come from `scene/terrain/langhe_dem.npz` (AWS Terrarium tiles, https://registry.opendata.aws/terrain-tiles/ , format https://github.com/tilezen/joerd/blob/master/docs/formats.md ). Levels: 13.6 m px to 6 km, 54 m to 35 km, 109 m to 100 km. At 109 m the Alpine peaks are 100 to 150 m too low (Monviso 3698 m in the DEM, 3841 m real), so skyline angles are about 0.1° low beyond 60 km.
- Line of sight: eye = ground + 4.5 m (first-floor study), earth curvature with refraction k = 0.13 (same as `scene/lookdev/terrain.py`), rays every 0.25° azimuth over 245 to 325°.
- **Only AWS tiles were reachable.** Wikipedia, Wikidata, Nominatim, Overpass, Open-Meteo and the sites in `docs/reference-langhe.md` return 403 in this session. No page below was fetched. The URLs are pointers to verify against.
- **Coordinates of named places are from memory (about ±500 m), marked ~.** Elevations are read from the DEM at that point, not from a source. Treat them as placement hints.
- Sun numbers: `docs/sun_langhe_2026-07-15.csv` (geometric, CEST). I re-derived them with the NOAA formulas (https://gml.noaa.gov/grad/solcalc/calcdetails.html ) and they agree within 0.2°.

## 1. Observer candidates

All three are DEM ridge crests. The skyline from each is the Alps (Section 2); every Langhe/Roero/Po-plain feature lies below the horizon.

| | Point | Ground | Why | Against |
|---|---|---|---|---|
| **A (recommended)** | 44.64155 N, 7.93264 E (cedar knoll, DEM centre; room centre 44.64086, 7.93372, 495 m) | 499 m | Open ridge crest outside the village, so a believable site for an isolated cascina. West flank falls 33 m in 300 m (clear foreground). Lowest skyline of the three at the sunset bearing (1.12° at az 300), so the sun is visible longest. Monviso at 272.4°, 2.5°, line of sight clear. Already the scene's DEM centre. | 2.2 km west of the real Annunziata hamlet and the real cedar (the cedar at 44.64167, 7.96075 is in the valley at 275 m and cannot see Monviso, see `docs/terrain-view.md`). The knoll is a stand-in; real land use there is unchecked. |
| B | ~44.6306 N, 7.9299 E (La Morra belvedere, highest DEM pixel within 300 m of the village centre) | 532 m | Real, public, documented view of vineyards with Monviso (https://www.idealista.it/news/node/437730 , https://www.stradadelbarolo.it/en/territorio/itinerari/belvedere-langa-barolo/ ). | In the village: a cascina is not there. Skyline at az 300 is 1.26°. |
| C | ~44.6263 N, 7.9265 E (unnamed crest 1.9 km SSW of A) | 542 m | Highest crest within 3 km, largest panorama over the west flank. | Skyline at az 300 is 1.34°. Nothing identifies it as a real site. |

Skyline difference between A, B and C at az 300 is 0.1 to 0.2°, which is within DEM error. The choice rests on A being a ridge crest outside a village, not on that difference. **Keep A.**

## 2. What the window sees from A (az 245 to 325)

Horizon: the Alps. Skyline elevation 0.75° (az 310.6) to 2.50° (Monviso), mean 1.4°. Bearings are from A. Room centre is 115 m away (az 312 from A), which shifts bearings by under 0.1° beyond 1.5 km.

### Field of view per band

| Band | Content | Bearing | Dist | Elev (m) | Notes |
|---|---|---|---|---|---|
| 0 to 300 m | Knoll top, then the west flank. Along az 285 the ground is 499, 493 (100 m), 482 (200 m), 466 (300 m) | all | 0 to 0.3 km | 499 to 466 | Mean slope about 11 % (33 m in 300 m). Vines and meadow only; no named feature. The real cedar (Cedro del Libano) is not on this knoll. |
| 0.3 to 2 km | West flank of the La Morra ridge. Along az 285: 445 (500 m), 421 (1 km), 383 (1.6 km), 350 (2 km) | 245 to 325 | 0.3 to 2 km | 445 to 350 | Terraced Langhe slope. **No famous Barolo cru lies in this arc** (see "crus" below). Santa Maria (La Morra hamlet) exists to the west/north-west but I could not place it. UNVERIFIED. |
| 2 to 10 km | Tanaro/Stura lowland. Along az 285 the ground reaches 191 m at 4 km, then 230 to 295 m terrace | | | 190 to 350 | Not visible down to its floor from a ridge. The far terrace is in view. |
| | Cherasco (old centre, brick civic tower, Visconti castle) ~44.6486 N, 7.8586 E | 276.7 to 278.2° | 6.0 km | ~290 | Line of sight clear, 1.9° below horizontal. A 30 m tower is 0.29° tall (about 10 px at 36 px per degree). |
| | Bra (Torre Civica, Santa Chiara) ~44.6987 N, 7.8531 E | 315.3° | 9.0 km | ~291 | Clear. 1.2° below horizontal. Close to the right edge of the field. |
| 10 to 40 km | Cavallermaggiore ~44.708, 7.675 | 290° | 21.7 km | ~281 | Plain town, clear, 0.6° below horizontal. Tower 0.08° (3 px). |
| | Savigliano ~44.6469, 7.6597 | 271.8° | 21.7 km | ~318 | Clear. |
| | Fossano (castle of the Acaja) ~44.5503, 7.7236 | 238.8° | 19.4 km | ~377 | Outside the field (below 245). Visible from the south window, if any. |
| | Racconigi (castle, royal park) ~44.7686, 7.6797 | 305.3° | 24.5 km | ~263 | Clear. |
| | Carmagnola ~44.8453, 7.7172 | 323.1° | 28.4 km | ~244 | Clear, right edge. |
| | Saluzzo (Castiglia, Manta castle nearby) ~44.6467, 7.4906 | 271.1° | 35.0 km | ~347 | Clear, 0.34° below horizontal, just under Monviso. |
| | Revello ~44.656, 7.389 | 271.2° | 43 km | ~369 | At the foot of the Cottian Alps. Visible, a few px. |
| Alps, 40 to 100 km | Monviso (3841 m, 44.6672 N, 7.0922 E) | **272.4°** | 66.6 km | 3698 DEM / 3841 real | Peak at 2.50° (2.6° with the true height). Clear: ridge crossing at 63 km is 1.45°. 12.6° left of the window axis. |
| | South Cottian ridge (Val Maira/Stura divide) | 248.8° | 67.7 km | 2614 | 1.52°. At the left edge of the field. |
| | Unnamed Val Pellice / Chisone ridge | 290.4° | 69.7 km | 2791 | 1.61°, near the axis. Name UNVERIFIED. |
| | Val Chisone / Susa watershed peak | 298.4° | 81.7 km | 2962 | 1.40°. Just left of the sunset bearing. |
| | Ridge near Val Susa | 306.7° | 75.4 km | 2671 | 1.35°. |
| | Rocciamelone (3538 m, 45.2014 N, 7.0772 E) | 313.0° | 91.5 km | 3404 DEM | 1.46°. Borderline: margin −0.02° in the DEM, but the DEM is 134 m low here, so likely visible on a clear day. |
| | Lanzo-valley peaks (Croce Rossa area, UNVERIFIED) | 317.8° | 92.8 km | 3490 | 1.48°. |
| | Chaberton (3131 m, 44.93, 6.75) | 289 to 291° | 99 km | | **Not visible** in the DEM (−0.6°): hidden by nearer ridges. |

Crus (all ~, from memory, bearing and distance from A): Brunate 161°, 1.7 km. Cerequio 106°, 1.2 km. Rocche dell'Annunziata 97°, 1.9 km. Arborina 128°, 1.1 km. La Serra 44°, 1.1 km. La Morra campanile 170°, 0.9 km. Barolo castle 165°, 3.5 km. Verduno castle 336°, 1.5 km. **Every one is outside 245 to 325°.** A west window on this ridge looks over the Tanaro side, not over the famous crus. They can only appear through the south/east windows or if the knoll moves to the east side of the ridge. List of crus (MGA): https://www.consorziobarolo.it/ (not fetched).

Visibility summary: from A nothing in the Langhe/Roero/Po plain rises above the horizon. All features below 2° are in the lowland, backed by the Alps. Hazy summer evenings may hide the Alps entirely (Section 4).

### Sun and skyline

Skyline at the sunset bearing (az 300) is 1.12° (a notch between the 298.4° and 306.7° peaks).

## 3. Sun, 15 July 2026 (CEST), from A

| Time | Elevation | Azimuth | Relative to window axis 285 | Where |
|---|---|---|---|---|
| 15:00 | 60.8° | 224.4° | outside the field (60° left of the axis) | high in the SW; only the south window gets direct sun |
| 19:00 | 20.8° | 280.1° | 4.9° left of the axis | enters the window; far above the 1.4° skyline |
| 20:30 | 5.7° | 294.9° | 9.9° right | over the Alps, 4.3° above the skyline |
| 21:00 | 1.16° | 300.0° | 15.0° right | on the skyline (1.12°) |

- Sun centre meets the skyline at about **21:00 CEST, az 300.0°**, in the notch between two Alpine peaks. With the DEM about 0.1° low at the peaks, the real contact may be 1 to 2 minutes earlier. The disc is 0.53° wide, so the upper limb touches at about 20:58 and the lower limb sets about 21:02.
- Sun at geometric 0°: 21:08 (az 301.5°). Civil dusk (−6°): about 21:46.
- Table: 20:40 el 4.1°, az 296.5°. 20:50 el 2.6°, az 298.2° (1.2° above skyline). 21:10 el −0.16°, az 301.7°.
- Monviso (272.4°) and the sunset point (300.0°) are 27.6° apart, so a 65 to 84° horizontal field centred on 285 holds both.
- Sunrise is not in the window (az 58 at 06:00).

## 4. July visual notes (general knowledge, UNVERIFIED unless a URL is given)

- **Vines (Nebbiolo, Dolcetto, Barbera):** canopy full and dark green, rows hedged (cimatura) in July, bunches small and green. Veraison starts late July to August, so no purple yet. Bare soil between rows is tan to grey-ochre, grass strips partly dried. Rows follow the contour, not a grid. Reference: https://en.wikipedia.org/wiki/Barolo_DOCG
- **Hazel orchards (Nocciola Piemonte IGP):** dense mid to dark green, round crowns, on the cooler slopes (Roero side and valley bottoms). https://en.wikipedia.org/wiki/Hazelnut
- **Fields:** winter wheat and barley already cut by early July, so pale gold stubble and round bales. Hay meadows cut and regrowing light green. Maize 1.5 to 2 m, saturated green, on the Tanaro/Stura plain. Sunflowers in flower (yellow patches). Plain colours become a flat patchwork at 10 to 30 km.
- **Haze:** the Po Valley in July is hazy (sources: https://en.wikipedia.org/wiki/Po_Valley ). The Alps are often invisible; on a good evening they are a blue-grey, low-contrast band 1 to 2.5° high. Distant hills fade in three layers: 2 to 6 km green-blue, 10 to 20 km pale blue, plain at 20 to 40 km nearly colourless. The ridge you stand on is crisp and warm.
- **Sunset (21:00 to 21:10):** the sun is orange-red and flattened by refraction near 1°, with its disc behind the Alpine notch. A bright orange band 5 to 10° tall at az 295 to 305, fading to peach, then grey-lilac above. Opposite (east) is the pink "Belt of Venus". Shadows stretch east and are warm-blue. Light on interior walls at 20:30 is strongly orange (3000 K or lower).
- **Buildings:** Langhe farmhouses use brick and local marl/sandstone stone, plaster in ochre, cream, pale pink or faded yellow, with terracotta curved roof tiles (coppi) that are weathered orange-brown with grey lichen. Shutters: dark green or grey-brown; stone lintels. Barns are open brick arcades. Towers in villages: brick or plaster with a small cupola (Cherasco, Bra). Weathered brick is a more saturated red than the tile roofs.
- Sky: deep blue at the zenith at 15:00, with a milky horizon (haze) that is white-yellow near the sun at 19:00.

## 5. WALL_AZ and placement

### Recommendation

**Keep WALL_AZ = 285.** Reasons: Monviso is at 272.4° (−12.6°) and the sunset point at 300.0° (+15.0°), so they are symmetric about 286.2°. A 1.2° move would gain nothing in the frame. At hfov 65 to 84° the half-width is 32 to 42°, so both stay in view (limits 245 to 325°). `build.py` already has `WALL_AZ = 285` and `ROOM_ROT = 270 − WALL_AZ`. Its module docstring (lines 5 to 6, "+20 deg", "azimuth 250") is stale; the code is correct.

### Mapping from room x/y to the world

- World: +X east, +Y north, +Z up. `ROOM_ROT = 270 − WALL_AZ = −15°`, a CCW rotation about Z.
- At ROOM_ROT = 0 the window wall (local −X) faces west (270°). Rotating CCW by R turns azimuth by −R, so the outward normal of the window wall is at azimuth `270 − R = WALL_AZ`. With R = −15° that is 285°.
- Local axes: **−x** is out of the window (az 285), **+x** into the room (az 105), **+y** along the window wall to the right of the camera's view (az 15, NNE), −y to the left (az 195, SSW).
- World to local: `E = x cos R − y sin R`, `N = x sin R + y cos R`.
- For a feature at azimuth β and horizontal distance d from the room centre, with θ = β − WALL_AZ (positive clockwise, i.e. to the right when looking out):
  - **x = −d cos θ**, **y = d sin θ**.
  - **z = ground (or top) − floor level**. Assumed floor level = ground at the room centre (495 m) + 3.0 m = 498 m (DEM at the room centre; the 3 m storey is an assumption). Eye is at floor + 1.62 m.
  - For d over a few km apply the same earth-curvature drop `(1 − 0.13) d² / (2 × 6371000)` that `terrain.apply` uses (6 km: 2.4 m; 66.6 km: 303 m). Values below are without it. Placing on the terrain mesh by E/N avoids the double count.
- Window opening (default layout): y −0.85 to 0.65, sill 0.85, head 2.35 (`WIN_Y0, WIN_Y1, SILL, WIN_TOP` in `scene/build.py`).

### Real features to place (origin = room centre 44.64086 N, 7.93372 E; metres; z is relative to the study floor, no curvature)

| Feature | az | d (km) | x (m) | y (m) | z (m) | Apparent elev | Notes |
|---|---|---|---|---|---|---|---|
| Cedar stand-in, knoll summit | 311.9° | 0.115 | −102 | 52 | +2 | | on the DEM centre; the scene already puts the cedar here |
| Cherasco (tower top) | 278.2° | 6.00 | −5959 | −706 | −183 | −1.9° | brick civic tower and castle |
| Bra (tower top) | 315.3° | 9.05 | −7815 | 4561 | −176 | −1.2° | right of the window |
| Savigliano | 271.8° | 21.68 | −21101 | −4959 | −140 | −0.5° | low civic tower |
| Cavallermaggiore | 290.1° | 21.77 | −21678 | 1951 | −187 | −0.6° | |
| Racconigi (castle) | 305.3° | 24.56 | −23033 | 8525 | −209 | −0.6° | |
| Carmagnola | 323.1° | 28.41 | −22360 | 17530 | −213 | −0.6° | |
| Saluzzo (Castiglia) | 271.1° | 35.04 | −34010 | −8441 | −120 | −0.3° | just below Monviso |
| **Monviso** | 272.5° | 66.58 | −65003 | −14387 | +3343 | +2.5° | peak 3841 m; the DEM gives 3698 m, so use the real height or accept −0.15° |
| Rocciamelone | 312.9° | 91.54 | −80909 | 42812 | +3040 | +1.4° | borderline visible |
| **Sun-set notch** (skyline at az 300) | 300.0° | 84.3 | −81433 | 21845 | +2134 | +1.1° | for aiming the low sun disc at 21:00 |

Alpine skyline as a polyline for a backdrop: az 248.8° 1.52° | 255° 1.24° | 265° 1.54° | 270° 1.83° | **272.4° 2.50°** | 280° 1.69° | 285° 1.33° | 290.4° 1.61° | 295° 1.37° | 298.4° 1.40° | **300° 1.12°** | 306.7° 1.35° | 310.6° 0.75° | 313° 1.46° | 317.8° 1.48° | 320° 1.16° | 325° 0.99° (from A, 109 m DEM).

Not in the window but real (south/east windows, from A): La Morra campanile (az 170°, 0.9 km), Brunate (161°, 1.7 km), Barolo castle (165°, 3.5 km), Cerequio (106°, 1.2 km), Rocche dell'Annunziata (97°, 1.9 km), Verduno castle (336°, 1.5 km).

## 6. Sources

Used: AWS Terrain Tiles https://registry.opendata.aws/terrain-tiles/ . NOAA solar calculator https://gml.noaa.gov/grad/solcalc/calcdetails.html . `docs/reference-langhe.md`, `docs/terrain-view.md`, `docs/sun_langhe_2026-07-15.csv`, `scene/terrain/dem.py`, `scene/build.py`.
Pointers only (not fetched, 403 here): https://langhe.net/en/sight/cedar-of-lebanon , https://fondoambiente.it/luoghi/azienda-agricola-monfalletto , https://www.idealista.it/news/node/437730 , https://www.stradadelbarolo.it/en/territorio/itinerari/belvedere-langa-barolo/ , https://www.komoot.com/highlight/6296343 , https://en.wikipedia.org/wiki/La_Morra , https://en.wikipedia.org/wiki/Monviso , https://en.wikipedia.org/wiki/Cherasco , https://en.wikipedia.org/wiki/Bra,_Piedmont , https://www.consorziobarolo.it/ .

## 7. Next steps

- Re-run with the sites above on the allowlist to confirm the village and cru coordinates (Wikipedia/Wikidata or Overpass).
- Rebuild the 40 to 100 km ring at z11 (54 m) so the Alpine peaks lose less height (Monviso 3698 m now).
- Check the Santa Maria and Boiolo/Rocchettevino cru positions against the MGA map to see if any are on the west flank.

## 8. Reference photos for grading the window view

Status and limits:
- Found by searching Wikimedia Commons (API, keyless). Each entry is a **URL only**; licences are as listed by Commons metadata on 17 Dec 2026.
- **I could not view any image** (the download of the image files was refused in this session), so the "what to look for" column is what the title, date and place imply plus standard photographic behaviour. It is not an inspection of the pixels. Look at each photo and correct the notes before grading.
- **No image is committed**; `scene/refs/` is empty. CC BY 2.0/3.0 files (rows 1 to 7) are the ones that could be saved with attribution at 2000 px max; CC BY-SA files (rows 8 to 15) are linked only.
- **Gap: no photograph taken from inside a Langhe/Roero/Monferrato farmhouse or barn window was found** (queries: window view, farmhouse window, window overlooking vineyard, stone sill). Rows 1 to 12 give the exterior view; row 14 gives a window reveal. The interior/exterior exposure balance needs photos from elsewhere (search Flickr or Openverse with the licence filter, or take them).

Commons file pages are `https://commons.wikimedia.org/wiki/File:` + the name with underscores.

| # | File | Licence, author, date | Place and what it gives |
|---|---|---|---|
| 1 | Landscape_of_vineyards_in_Piemonte,_Italy.jpg | CC BY 2.0, Megan Mallen, 2011-06-25 | Piedmont vineyard hills in late June, 3360 x 1847. Vine and slope colour in summer sun |
| 2 | Piemonte,_Italy_(5885147365).jpg | CC BY 2.0, Megan Cole, 2011-06-25 | wide 3456 x 1171 panorama of the same trip. Distance layering |
| 3 | Piemonte,_Italy_(5885193979).jpg | CC BY 2.0, Megan Cole, 2011-06-25 | hills, 3456 x 2304 |
| 4 | Piemonte,_Italy_from_the_Barolo_wine_museum.jpg | CC BY 2.0, Megan Mallen, 2011-06-26 | view from the Barolo castle museum, 3456 x 2304. Same area and season as the scene |
| 5 | Vineyards_in_Piemonte,_Italy.jpg | CC BY 2.0, Megan Mallen, 2011-06-25 | vine rows in late June |
| 6 | Langhe.jpg | CC BY 2.0, Phalaenopsis Aphrodite, 2011-06-11 | Langhe hills in June, 1536 x 1024 |
| 7 | View_from_La_Morra_-_panoramio.jpg | CC BY 3.0, Qwesy | portrait view from La Morra, 2304 x 3072 |
| 8 | Veduta_delle_alpi_da_La_Morra.NEF.jpg | CC BY-SA 4.0, 2022-01-29 | the Alps from La Morra, winter (clearer air than July). Best reference for the Alpine skyline shape against the DEM polyline in Section 5 |
| 9 | Cedro_del_Libano_di_La_Morra.jpg | CC BY-SA 4.0, 2022-07-09 | the cedar, in July |
| 10 | Belvedere_di_La_Morra.jpg | CC BY-SA 4.0, 2022-07-09 | panorama (8264 x 2904) from the belvedere, in July |
| 11 | Langhe_dal_castello.jpg | CC BY-SA 4.0, 2016-07-25 | Langhe from a castle, July, 4608 x 3456 |
| 12 | Langhe_da_Novello.jpg | CC BY-SA 4.0, 2018-09-25 | Langhe from Novello, September (veraison, for contrast with July) |
| 13 | Castiglione_Falletto_and_La_Morra,_Piemonte,_Italy.jpg | CC BY-SA 2.0 | the La Morra ridge seen from outside: use for the ridge profile and village scale |
| 14 | Hillside_Farmhouse_at_Sunset.jpg | CC BY-SA 2.0 | farmhouse at sunset, 5933 x 3956; location not checked (returned for a Tuscany query) |
| 15 | Farmhouse_Rainer_Feldthurns_windows_with_iron_grates.jpg | CC BY-SA 3.0, 2014-04-12 | South Tyrol farmhouse windows: reveal depth and grilles only, not Langhe |

### What to check in each (expected, not yet verified by eye)

- **Haze and contrast falloff (1 to 8, 10, 11):** distant ridges in July lose contrast and shift to blue-grey. The farthest visible layer is a few percent darker than the sky at the horizon.
- **Exterior vs interior (15, and the missing interior photos):** through a deep reveal the exterior is 3 to 5 stops brighter than the room. The reveal and sill are lit by bounce and sit 1 to 2 stops under the exterior.
- **Vegetation in sun and in shadow (1, 4, 5, 9, 10, 11):** sunlit leaves are yellow-green and bright; shaded leaves are a darker blue-green. Compare the two in the same photo.
- **Detail density (all):** vine rows are countable out to about 300 m. Between 1 and 5 km you see field patches and tree lines only. Beyond 10 km only silhouettes.
- **Lens behaviour (14, 15 and any camera photo):** slight bloom around bright sky edges, edge chromatic aberration at window frames and high contrast, shallow depth of field if the sill is in focus.

## 9. Grading checklist for our window view (measurable)

Measure on a render frame (linear values converted to display values) against the photos above.

1. **Distance haze:** luminance contrast between a dark vegetation patch and its neighbour drops by at least 50 % from 0.3 km to 2 km and by at least 85 % by 10 km.
2. **Horizon band:** the Alpine skyline sits 1.0 to 2.5° above the horizontal and is at most 15 % darker than the sky just above it (target 5 to 15 %).
3. **Alps position:** Monviso peak is at az 272.4° ±0.5° and 2.5° up, i.e. 12.6° left of the window axis (WALL_AZ 285).
4. **Sunset point:** at 21:00 the sun centre is at az 300° ±0.5° and 1.1° up, touching the skyline notch (sun disc 0.53° wide).
5. **Exposure balance:** the exterior sky is 3 to 5 stops brighter than the interior wall beside the window at 15:00 and at 19:00; reveal sides are 1 to 2 stops darker than the exterior.
6. **Clipping:** the sky at the window clips (above 98 % of display white) in at most 5 % of the window area at 15:00 and shows no clipping in the lower half of the view.
7. **Vegetation colour:** sunlit foliage hue between 70 and 100° (yellow-green) and shaded foliage hue 10 to 25° bluer; shaded luminance 35 to 60 % of sunlit.
8. **Detail density:** at 300 m the vine rows are resolved (at least 6 px between rows at 2880 px width and 80° hfov, i.e. rows about 2.3 m apart give 0.4° and about 14 px); at 2 km no single row is resolved; beyond 10 km no texture, only 2 or 3 flat tonal layers.
9. **Atmospheric tint:** colour moves toward the sky colour with distance; the 10 to 40 km plain is within 10 % of the sky's luminance and blue-shifted by at least 10° hue from the nearby greens.
10. **Foreground slope:** the near ground falls about 11 % (499 m to 466 m over 300 m) and the lowland floor is hidden, so no flat plain appears in the lower third of the view.
11. **Tower scale:** a 30 m tower at Cherasco (6 km) is 0.29° tall, about 10 px at 36 px per degree; at 22 km it is under 3 px. Anything larger is wrong.
12. **Bloom and flare:** the sun disc at 19:00 has a glare halo extending 1 to 3° with brightness falling by about 2 stops per halving of radius; at 21:00 the disc is red-orange (below 3500 K).
13. **Chromatic aberration:** 0.5 to 1.5 px of colour fringe on high-contrast edges at the frame corners only, none at the centre.
14. **Depth of field:** with focus on the view, the window frame and sill (0.3 to 0.5 m from the lens) blur by 2 to 6 px; with focus on the sill the far hills stay sharp enough to show their layers.
15. **Season cues for 15 July:** no purple grapes, stubble gold in at least some fields, maize green, cut hay light green.
