## Fourth round (sheet3.jpg shows this version)
Straight joint on the near-left wall gone, gullies wander and die out, left rim painted pale and weathered, redder mesa rim, about 1.4 x the boulders.
Full frame rm (1280x853, 32 spp): all five geometry gates pass, B 55/59, B8 0.00 %, peak RSS 7.3 GB. cliffL_rimband -1.3 L* (was -4.3). Left cliffs dE 3.4, mesa 1.4. The sunlit bench is 4.3 L* too dark. Not tested on a GPU.
The "Still off" list below is from the third round.

# Cliffs report, third round (branch sunlakes-build)

Sheet: `cliffs/sheet3.jpg` (photo, before, after; 48 spp, trees left out; July before and after). Shader nodes and displacement only, no OSL or script nodes. Not tested on a GPU.

1. **Net of cells: gone.** It came from drawn crack lines and from vertical column cells cut by a leaning face. The rock now depends only on the position along the cliff and the height.
2. **Bands:** tiers with their own tone, pale ledges, undercut feet, gullies. The left wall is darker than its grass.
3. **Columns:** 2-4 m wide, uneven, broken off at different heights, with gaps; restarted in every tier except the colonnade.
4. **Rim:** flat block, sharp corner and notch, taken from the photo's outline. This edits the lidar there: up to 6.9 m lower and 2.8 m higher, in `_photo_rim`.
5. **Talus:** broad fans, one smooth scree tone, scattered dark bushes. Drier in July.

Full frame (rk, 960x640, 24 spp): A1 1.9 / 8.4 px, A2, A4, A11, A12 pass. Left cliffs dE 3.4 (4.1 in i1), mesa 1.5 (0.7 in i1). B 54/59, B8 clipping 1.02 % (limit 1 %, FAIL): 87 % of those pixels are in the sky behind the tree, 7 % in the band of cliffs, lake and reeds, so the rock is not the cause. Peak RSS 7.2 GB.

Still off: cliffL_rimband is 4.4 L* too dark. In the near-left window gullies and ledges still cross a little too regularly, and one straight joint is left where two wall directions meet.
The photo's boulder field is still denser. The mesa's rust-red rim patches are weaker than in the photo.

The rest of this file is the second round.

# Cliffs report (branch sunlakes-cliffs), second round

Everything here uses the agreed sun (97.8 / 26.1) and haze (`AIRLIGHT_K` 0.3), merged from sunlakes-build. Crops are in `handoff/cliffs/`: photo above, render below. The mesa, far, columns and face crops predate the last small change, which only touches the seams on the left wall.
The photo-camera crops show cliffs, terrain, lake and sky only. The close-ups use an evening sun (az 290, el 22), because the photo sun leaves this wall in shade.

## The lead's five items
1. **Bench rubble**: 1,950 dark angular blocks of 1.7-6 m, in clusters, with long shadows. Matches the photo by eye. It is still less busy than the photo (texture 6.1 / 11.2).
2. **Upper bands**: one dark, continuous band under the mesa rim, with red-brown lit rock at its left end, both placed from the photo.
   Strata count C4 is 5 bands (photo 6, pass 3-7). Six dark seams on the left wall sit at the photo's own rows, ray-cast onto the lidar.
3. **Far benches**: new 3 m lidar patch (`data/cliffs_far_3m.npz`, 0.35 MB) and paler treads. The bands are crisp now. L* 52.1 / 56.1 (was 47.3), texture 9.1 / 12.1.
4. **Close columns**: straight, continuous, sharp-topped prisms, also from 9 m. The columnar band now stands out from the other cliffs in the photo view (C5).
   Lichen is fewer, clustered and uneven in size.
5. **July**: grass is a muted straw instead of yellow. Judged by eye only; there is no July photo.

## Measured (render / photo, L*)
| region | 1280 px | sRGB |
|---|---|---|
| left wall, upper | 24.4 / 18.9 (photo 21.8 without the tree's twigs) | 46,59,74 / 40,47,57 |
| left wall, columnar band | 23.5 / 20.4 | 44,57,73 / 42,50,63 |
| left wall, talus | 25.1 / 20.7 | 46,61,77 / 42,50,64 |
| mesa, shaded face | 26.7 / 26.6 | 50,64,82 / 51,64,83 |
| mesa, sunlit cap | 49.4 / 48.2 | 123,118,111 / 118,115,113 |
| mesa, sunlit left slope | 49.0 / 44.4 | 124,116,107 / 112,105,101 |
| mesa, sunlit bench | 38.9 / 41.7 | 88,93,98 / 98,100,102 |
| far benches | 52.1 / 56.1 | 126,125,123 / 137,135,134 |

Every region passes SPEC B2 / B3.

| check | result |
|---|---|
| skyline A1 | RMS 2.0 px, max 11 px: passes (limits 5 and 14). The photo itself scores 1.7 and 11 with the same detector. A2 220 / 266 / 335: passes |
| fine texture, tree twigs masked out (1280 px, before the last seam change) | upper wall 1.9 / 2.3, columnar band 1.8 / 2.6, talus 1.9 / 2.0, mesa face 2.0 / 2.9 |
| rocks in the lake | assert passes. Separate check on the finished meshes: 121,936 stones and shrubs, none over water at any bounding-box corner |
| memory | cliffs build 1.2 GB; full scene (build.py, 960x640, lod 512) 7.33 GB, limit 10 |

## What still doesn't match
- **C1 fine texture** needs 0.8 x the photo. The columnar band, the mesa face and the bench are below that.
- The left wall's shade is still slightly bluer than the photo (b* -10.8 / -7.2), within tolerance.
- The sunlit left slope of the mesa is 5 L* too light.
- The dark rim band, the red rock and the six seams are painted where the photo shows them. The lidar has the shapes, not the colours.
- Close up, some boulder edges are saw-toothed (`close_lichen.jpg`), and at the left end of the columnar band the columns smear into the talus (`orbit_wall.jpg`).
- From about 60 m, bare ground outside a close-up looks plain; gravel exists only around a `close=` point.
- Rock outside the photo's view has the true lidar shape but only painted relief, unless `cull=False`.

## How it works, in short
- `cliffs_lidar.py` makes both lidar patches from the raw 3DEP tiles (two 280 MB downloads, only to rebuild them). The heights are never edited.
- `cliffs.py` reads cliff, ledge and talus from the lidar's slopes. build.py calls it as before.
- `handoff/cliffs/sun_fit.py` is the shadow fit behind the sun: 98 / 26 gets 90 % of pixels right, 107 / 31 87 %, 118 / 40.8 78 %.

## For the other branches
- plants: a fresh machine cannot build the scene, because nothing downloads `data/cache/veg/bark_brown_02_*` (Diffuse, Rough, nor_gl at 2k, Displacement at 1k).

## Commands (from scene/sunlakes, with PYTHONPATH=..)
    ../../.venv/bin/python cliffs_test.py TAG band --w 1280 --spp 48
    ../../.venv/bin/python cliffs_test.py TAG left mesa far --w 2880 --spp 32
    ../../.venv/bin/python cliffs_test.py TAG columns face talus lichen --sun 290,22
    ../../.venv/bin/python cliffs_test.py TAG orbit_lake orbit_top orbit_wall
    ../../.venv/bin/python cliffs_test.py TAG band --w 1280 --season july
