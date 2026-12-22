# Plants report (branch sunlakes-plants)

Round 2: refitted to the final photo sun (az 97.8, el 26.1), with sunlakes-build merged in. Crops, photo beside render: `handoff/plants/<crop>_photo.jpg` and `<crop>_july.jpg`; whole scene: `plants/full_scene_photo.jpg`; the tree from the side, behind and above: `plants/tree_orbit.jpg`; wind: `plants/wind_july.gif` (round 1, same stems).
The crops use the preview scene: real sky, sun, exposure and eye post, but a flat hill, a plain lake and no cabin shadow. Judge the plants in them, not the background.

## The lead's six points
1. **Shadow band.** Crown refitted: its low left and front parts now cast the band, which also makes the tree rounder from the side. Parts that would shade the sunlit reeds, the strip along the lawn edge or the lit lawn in front are thinned out. A12 0.82, photo 0.75 by the same detector, wanted 0.60-0.85.
2. **Right willow.** Separate leaning stems in a fan, silvery leaves, sky between them at the edges.
3. **Branch ends and stub.** Twigs have their own near-black material without sky sheen and a 0.75 px minimum width. The thinnest still look blue (see below). The stub is thick, dark, cracked and torn at the end.
4. **Lawn.** Narrower blades (2-4 mm down to 1-2 mm), more of them, darker at the base. July has about a third of the flower clumps, with smaller leaves.
5. **July leaves.** Pinnate leaves with 3-4.5 cm leaflets, as on a black locust. The species is my inference (bare in late April while the willows are in leaf, dark furrowed bark, zigzag twigs), not confirmed. Object names still say Cottonwood so other files keep working.
6. **Colour checks.** willow_left, tree_branch and lawn_dapple pass. dry_patch_b still fails B2 (dL -11.5): bright enough to pass, it looked like white paper, so I kept the darker one.

## Measured
| | before round 2 | now | target |
|---|---|---|---|
| mean dE, full scene (cliffs, haze and sun changed too) | 6.9 | 4.0 | |
| shadow band A12 under the new sun | 0.30 (lead's figure, for 107 / 31) | 0.82 | 0.60-0.85 |
| main limbs / twigs, RMS | 0.80 / 1.13 px | 0.79 / 0.99 px | |
| trunk right edge, RMS | 2.99 px | 3.03 px | < 3 px: missed by a hair |
| peak memory, plants preview 1280x853, photo | 2.35-2.48 GB | 2.46 GB | < 2.5 GB |
| peak memory, same, july | 2.42 GB | 2.50 GB | < 2.5 GB: at the limit |
| peak memory, full scene | 4.95 GB | 6.70 GB (merged scene, denser cliffs) | |

Memory is the peak RSS of the whole Blender process, GB = 1024 MB. In round 1 the same frame without plants peaked at 1.46 GB.
Plant and lawn B1-B3 fails: lawn_sun_far B2 (dL -12) and dry_patch_b B2. All other plant and lawn regions pass.

Region means (RGB), preview against photo: reeds left 158,135,113 / 155,122,97; reeds right 177,150,119 / 197,161,126; lawn near 165,160,76 / 156,151,69; shadow band 102,110,60 / 99,105,50; left willow 107,103,62 / 116,109,69; right willow 145,147,101 / 149,145,98.

## Wind
- `wind/bake_band.py` bakes the full band on the CPU in 4 processes: 24,798 stems, 480 frames, 16 s. July took 14 min while a render was also running.
- July loop: seam step 5.9 mm RMS against 6.0 mm for an ordinary frame; sway 49 mm; largest tip displacement 1.35 m (a few stems, not inspected).
- Photo-season loop: took 7 min; seam step 4.1 mm against 4.2 mm for an ordinary frame; sway 21 mm; 5,351 culms leaning more than 50 deg are held still. Not played through the rig.
- Synthetic bake through the reed rig: 1 micrometre error on the bending stems.
- Only the front 0.7 m (884 stems) bends; the rest tilt rigidly, to save memory. Use `rigid_closeup` for close shots.
- Bakes are not committed. Re-run `veg_reeds.export_stems` and `bake_band.py` after any change to stem placement.
- Fixed in `bake.py`: stems that collapsed to NaN at rest were not caught by the sag check.

## What still does not match
- Thin twigs against the sky keep a blue tint. They cover only part of a pixel, and I think the eye post keeps the sky's hue and sharpens it; not tested. Worth a look in `eyepost.py`.
- Reeds: the photo is a finer, more matted tangle with darker pockets. Mine still reads a little like a wheat field.
- Right willow: more upright than the photo's left-swept wands, and its upper left is emptier.
- Lawn: contrast still low (std 25 against 37), and the blades still look longer than in the photo.
- The strip at the far right lawn edge is still too dark.
- The crown is dense at the top when seen from the side.

## For the other owners
- **SPEC 3.1 / gate A6:** the lawn edge at x > 1000 is row 457-467 in the photo. SPEC's 479-482 is the edge of the shadow on the lawn. `veg_common.FRONT_PX` has the values I measured.
- `veg.build` has a new default `lawn_dens=(220, 42)` with larger clumps. Do not pass the old densities.
- The bark scan is now downloaded on first use (Poly Haven, CC0, checksum checked).

## Commands (from scene/sunlakes, with ../../.venv/bin/python)
```
veg_trace.py                                                                    # data/tree_trace.json
veg_preview.py --season photo --views main,treeoverlay,orbit --res 1280 --spp 32
veg_preview.py --season photo --views crop:reeds_mid --res 1280 --spp 48         # one crop (needs an earlier main at 1280)
veg_sbs.py out/veg/main_photo.png handoff/plants photo                          # side-by-sides and region means
wind/bake_band.py --stems out/veg/reed_stems_july.npz --season july
veg_preview.py --season july --views bakegif --res 960
```
