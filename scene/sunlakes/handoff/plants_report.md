# Plants report (branch sunlakes-plants)

Crops, photo beside render: `handoff/plants/<crop>_photo.jpg` and `<crop>_july.jpg`. Whole scene with the real cliffs, lake and cabin beside the photo: `plants/full_scene_photo.jpg`. Reeds moving with the July bake: `plants/wind_july.gif`.
The crops use the preview scene: real sky, sun, exposure and eye post, but a flat dark hill, a plain lake and no cabin shadow. Judge the plants in them, not the background.
`full_scene_photo.jpg` was rendered just before the last trunk edit (trunk moved 3 px, smaller root flare). The july crops also predate it.

## What the renders show
- **Big tree.** The long limb, both forks, the crossing lower limb and the twig fan under it follow the photo. Limbs are continuous and the twigs open, without beads or mats. From the side and behind it is a spreading crown on several big limbs, though dense at the top.
- **Right willow.** Dense, pale, foliage to the ground. Left edge near x 1015 low down, but only about x 1045 at mid height.
- **Left and centre willows, shrub.** Airy, stems visible, close to the photo outlines.
- **Reeds.** Pinkish straw, leaning and broken. The lake shows across the width and the band tapers into the right willow.
- **Lawn.** Blades 4.0-4.7 cm (x 0.8-1.15 per clump). Three bare spots and the dry patches sit where the photo has them; two hand-sized spots added. Few, small yellow dandelions. The tree's shadow band is there.
- **July (19:00).** Tree in leaf with limbs showing, green reeds with gold tops, darker fuller willows, a few white seed heads.

## Measured
| | start | now | photo / target |
|---|---|---|---|
| main limbs, trace to render, RMS | 0.80 px | 0.80 px (more limbs traced) | |
| twigs, RMS | 1.38 px | 1.13 px | |
| trunk right edge, RMS | 5.2 px | 2.99 px | < 3 px, no margin |
| mean dE, full scene | 8.6 | 6.9 | |
| shadow band share (A12) | 0.08 | 0.75 | 0.74 |
| SPEC B1-B3 fails, plant and lawn regions | 10 | 3 | 0 |
| peak memory, plants preview | 4.70 GB (after my first edits; 2.59 at 960 px before them) | see below | < 2.5 GB |
| peak memory, full scene 960x640 | 7.09 GB | 4.95 GB | |

Memory is the peak RSS of the whole Blender process at 1280x853, in units of 1024 MB. Photo 2.35-2.44 GB when rendered first in the process, 2.48 GB when another view ran before it; july 2.42 GB. The same frame with no plants peaks at 1.46 GB, so the plants add about 1 GB. The margin under 2.5 GB is thin.

Region means (RGB), last photo render against the photo: reeds left 167,140,114 / 155,122,97; reeds right 184,154,119 / 197,161,126; lawn near 161,158,74 / 156,151,69; shadow band 106,114,62 / 99,105,50; right willow 134,136,90 / 149,145,98.

## Wind
- `wind/bake_band.py` bakes the full band on the CPU in 4 processes: 24,798 stems, 480 frames, 16 s. July took 14 min while a render was also running.
- July loop: seam step 5.9 mm RMS against 6.0 mm for an ordinary frame; sway 49 mm; largest tip displacement 1.35 m (a few stems, not inspected).
- Photo-season loop: took 7 min; seam step 4.1 mm against 4.2 mm for an ordinary frame; sway 21 mm; 5,351 culms leaning more than 50 deg are held still. Not played through the rig.
- Synthetic bake through the reed rig: 1 micrometre error on the bending stems.
- Only the front 0.7 m (884 stems) bends; the rest tilt rigidly, to save memory. Use `rigid_closeup` for close shots.
- Bakes are not committed. Re-run `veg_reeds.export_stems` and `bake_band.py` after any change to stem placement.
- Fixed in `bake.py`: stems that collapsed to NaN at rest were not caught by the sag check.

## What still does not match
- Reeds: the photo is a finer, more matted tangle with darker brown pockets and a soft top edge. Mine still reads a little like a wheat field, and the left half is too bright.
- Right willow: rounder than the photo's feathered, left-swept outline; leaves look larger; some bare stem feet show at the lawn.
- Left willow: too grey (b* 13 against 21, fails B1), foliage thinner than the photo.
- Lawn: contrast too low (std 24 against 37), blades look longer than in the photo, dandelion leaves less visible. The right dry patch is too dark (fails B2).
- Soil spot 1 lacks the photo's strong dark crescent; the one at the right edge is faint.
- Tree: thin twigs look bluish against the sky; the densest twigs beside the trunk are thinner than in the photo; the stub is smoother and lighter.
- Cabin shadow on the lawn is lighter than SPEC allows (fails B3); shade is kept light on purpose.

## For the other owners
- **ground.py:** `GP_sage3` at about 35 m shows above the reeds near photo pixel (690, 414) and reads as two boulders at the waterline. The user wants no rocks there. Remove it or move it.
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
