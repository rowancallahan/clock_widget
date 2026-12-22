# Cliffs report (branch sunlakes-cliffs)

Crops are in `handoff/cliffs/`: photo above, render below. The photo-camera renders show cliffs, terrain, lake and sky only (no tree, reeds or willows),
with the real sky module and the eye post. The close-ups use an evening sun (az 290, el 22), because the photo sun leaves this wall in shade.

## Update: the lead's sun, 107 / 31
camera.json on this branch is now the same file as on sunlakes-build. Where this report says "current" or "camera.json's sun", it means the old 118 / 40.8.
- My shadow fit scores 107 / 31 at 87 % of pixels right, against 78 % for 118 / 40.8 and 90 % for 98 / 26. It is a clear improvement: the left wall has no sunlit patches.
- What is left: the left wall's shadow reaches the foot of the slope about 35 photo px too far left (`band_lead_sun_1920.jpg`; `mesa_fitted_sun_2880.jpg` shows 98 / 26).
  98 / 26 is at the edge of the SPEC A13 range (65-95 deg left, el 26-38).
- Shade with 107 / 31 and the haze unchanged (render / photo, L*): upper wall 29.4 / 18.9 (just over the +10 limit), columnar band 28.2 / 20.4, talus 29.6 / 20.7, mesa face 32.1 / 26.6 (all three pass).
  The haze finding (point 2 below) still stands. Rock colours are unchanged: with thinner haze they already match.

## Two findings outside cliffs.py that need the lead's decision
1. **The photo sun in camera.json looks wrong: 118 / 40.8 should be about 98 / 26.** I cast shadows on the 1 m lidar and compared lit and shaded pixels
   with the photo over the mesa and the slope beside it (7504 pixels, az 84-120, el 16-42 in 2 deg steps). Best fit: az 96-98, el 26, with 90 % of the pixels
   right; camera.json's sun gets 78 %. The real sun was at az 97.8, el 26.1 at 08:29 PDT on 2017-04-27, 0.2 deg from the fit.
   With 98 / 26 the shadow edges on the mesa and its bench fall where the photo has them, and the left wall has no sunlit patches (the photo has none).
   Compare `band_json_sun_1280.jpg` with `band_fitted_sun_1280.jpg`. The A11 cabin shadow was placed for the old sun, so it would have to be redone.
2. **The haze alone is as bright as the photo's shaded rock.** With perfectly black cliffs, sky_tod's haze gives L* 22-26 on the shaded walls (the photo's total is 19-27).
   No rock colour can reach the photo's shade, and contrast is washed out. `AIRLIGHT_K` 0.5 -> 0.3 is enough. A lower aerosol value
   (`SIG_A0` 2.2e-5 -> about 1e-5, i.e. very clear air) should have a similar effect; I did not test that one.

I changed neither file. `cliffs_test.py --sun 98,26 --haze 0.6` overrides both, for tests only.

## What changed
- `data/cliffs_1m.npz` (0.6 MB, made by `cliffs_lidar.py`): the raw 1 m lidar over the walls and the mesa. The 2 m level had averaged away the slots, buttresses,
  gullies and boulders. The heights are never edited.
- `cliffs.py` is rewritten (1139 -> 655 lines). The lidar's own slopes decide what is dark cliff, pale ledge or talus, so the layers are the real ones.
  The gullies on the talus are the lidar's too. Beds about 6 m thick, columns, stones, shrubs and lichen are procedural.
- build.py still calls `C.build(h, dx, origin, lod="far", season=...)`. The synthetic mesa and the separate near version are gone: one mesh serves both distances.
- The painted "road" strip at photo y 368 and its guard rail are removed. That line in the photo is the utility wire. The lidar has the real road at z 2-4 m.
- Stones on the bench go up to about 5 m, over the 2.5 m cap in review_notes: the photo and the lidar both show blocks that size there.

## What I see
- **1280 and 2880 px**: dark cliff bands, thinner beds, pale ledges, the columnar band, streaked talus and scattered shrubs all read, at the photo's positions.
- **Columns**: read as real jointed basalt from 20 m. They lean back a little, because a 1 m height grid cannot hold a vertical face.
- **Talus**: angular blocks, gravel, grass tufts and leafy sagebrush. Holds up at eye level.
- **Lichen**: ragged pale, yellow and a few orange crusts on worn blocks.
- **Orbit**: solid from every side tried, with no cards and no holes seen.

## Measured (render / photo, L*; hf = fine texture)
"Fitted" = sun 98 / 26 and haze x 0.6. "Current" = camera.json sun and sky_tod as they are.

| region | current, 1280 px | fitted, 2880 px (sRGB) | photo |
|---|---|---|---|
| left wall, upper | 29.7 | 26.0 (49,63,78) | 18.9 (40,47,57), 21.8 without the tree's twigs |
| left wall, talus | 31.7 | 26.5 (49,64,81) | 20.7 (42,50,64) |
| mesa, shaded face | 32.3 | 28.4 (53,68,86) | 26.6 (51,64,83) |
| mesa, sunlit cap | 51.7 | 48.3 (119,115,110) | 48.2 (118,115,113) |
| mesa, sunlit left slope | 47.9 | 47.1 (116,112,105) | 44.4 (112,105,101) |
| mesa, sunlit bench | 52.0 | 41.2 (93,98,102) | 41.7 (98,100,102) |
| far benches | 53.9 | 47.3 (110,113,116) | 56.1 (137,135,134) |

SPEC B3 allows shade up to 10 L* lighter. Fitted: every shaded region passes. Current: the left wall fails by up to 1 L*.

| check | result |
|---|---|
| fine texture, tree twigs masked out (fitted, 2560 px) | upper wall 2.0 / 2.3, columnar band 1.9 / 2.6, talus 2.1 / 2.0, mesa face 2.1 / 2.9 |
| skyline against the photo (x 470-1040, no tree) | median error 0.67 px, 95th percentile 7.3 px (v6: 0.67 and 8.0). The heights are the lidar's, so the big misses are not from this change; I did not trace them |
| skyline against v6 | 83-90 % of columns within 1 px |
| rocks in the lake | assert passes. Separate check on the finished meshes: 129,046 stones and shrubs, none over water at any bounding-box corner |
| memory, cliffs build | 1.1-1.2 GB peak |
| memory, full scene (build.py, 960x640, lod 512) | 8.55 GB peak, limit 10 GB; v6 was 6.94 GB. The 1 m ground mesh is the cost, not the displaced rock (0.2 GB) |

## What still doesn't match
- With the sun and haze as they are now, the shade is too light and too blue, and the left wall gets sunlit patches. See the two findings at the top.
- **Bench under the mesa**: the photo's rubble is denser and more contrasty (texture 6.1 against 11.2).
- **Far benches**: too dark by 9 L* in the fitted version, and their pale and dark bands are too weak. They still use the 5 m grid.
- **Upper left wall**: 2 dark bands counted by check C4; the photo has 6 and the pass range is 3-7. **C4 fails.**
- **Columnar band**: its columns are no longer clearly stronger than those on the other cliffs, so C5 ("nowhere else on the wall") is doubtful.
- **Within about 10 m of the cliff** the columns look soft and slightly folded. From about 60 m, bare ground still shows a faint cracked pattern. Gravel exists only around a `close=` point.
- **July**: renders, but the ledges are too yellow and too bright against the rock. Not tuned.
- 5 of the 6 shore shrubs are placed; one spot fails the dry-ground rule.
- Rock outside the photo's view has the true lidar shape but only painted relief, unless `cull=False`.
- The final change (no lake bed more than 6 m offshore, to save memory) came after most crops. I re-rendered the full scene, one orbit view and July with it.

## For the other branches
- plants: a fresh machine cannot build the scene, because nothing downloads `data/cache/veg/bark_brown_02_*` (Diffuse, Rough, nor_gl at 2k, Displacement at 1k). I fetched them by hand from Poly Haven.
- build: from above, the lake shows dark blotches (`orbit_lake.jpg`); that is water.py.

## Commands (from scene/sunlakes)
    PYTHONPATH=.. ../../.venv/bin/python cliffs_test.py TAG band --w 1280 --spp 48                                  # as the scene is now
    PYTHONPATH=.. ../../.venv/bin/python cliffs_test.py TAG left mesa far --w 2880 --spp 40 --sun 98,26 --haze 0.6  # fitted sun, thinner haze
    PYTHONPATH=.. ../../.venv/bin/python cliffs_test.py TAG columns face talus lichen --sun 290,22                  # close-ups
    PYTHONPATH=.. ../../.venv/bin/python cliffs_test.py TAG orbit_lake orbit_top orbit_wall --sun 98,26 --haze 0.6
