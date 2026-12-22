# Build, ground, cabin, lake and look: report

State: final photo sun 97.8 / 26.1, haze AIRLIGHT_K 0.3, round 2 of plants and cliffs merged. Photo-season run i1: 1280x853, 48 spp, CPU. July run ij: 960x640, 24 spp.
The plants in every render here are slightly newer than in the version the user liked (9703c90 on `sunlakes`): lawn dry patches and tree crown.
Sheets are in handoff/build/, made by sheets.py (twigs.jpg by a throwaway script). No GPU or cloud render was used.

## The lead's list
1. **Final sun, cabin, haze:** done. The shadow corner of the roof as built is on (485, 669); the cabin floor went down from 0.95 to 0.55 m because the lower sun allows a lower eave.
   Azimuth 97.8 is 95.2 deg left of the view axis, 0.2 deg outside SPEC A13's 65-95. I left SPEC alone.
2. **Dusk:** the violet was the sky model held at -3 deg and only dimmed. sky_tod.py now moves the hue to blue, with a yellow-orange band low on the sunset side
   (hue changes, brightness does not), plus a faint added glow there. K_DARK 0.62 sets how fast it dims. Checked sky-only at 20:15, 20:45, 21:00, 21:15 and 21:40: each darker than the last.
   Full frames: 21:15 is clearly darker than 20:15 and blue. The colours are set by eye; there is no dusk photo to compare with.
3. **Soft lawn at the feet:** both causes are real.
   Finest-detail contrast (L* std, at 960 px, before plants' round 2): photo 7.5, 300 spp scaled down 5.0, 24 spp full frame 3.0. So final frames need more samples or more pixels.
   The rest is geometry: blades longer and coarser than mown turf, and smooth bald patches. Plants' round 2 has finer blades; I did not repeat the measurement.
4. **Blue twigs: not the eye post; it is partial pixel coverage.** Same window as plain linear, AgX and eye post (twigs.jpg). At equal lightness, linear and eye post are equally blue
   (b* within 0.3 at 1280 and 2880), and AgX is no better below L* 45. A twig that covers half a pixel shows half the sky. Twig pixels that are near-black (L* < 30):
   12 % at 1280, 47 % at 2880; the photo has 20 % at 1280. So I left eyepost.py alone; a 2880 px final fixes most of it.
   The photo's half-covered pixels are also greyer (b* -11, render -22), so a faint blue tint stays on the thinnest twigs at any size.
5. **Close-ups** at 256 spp: details.jpg, made by `details.py i1 det 256`.
   Each window is 130-250 photo pixels wide, so the photo side is blurred by enlargement. Best: mesa and reeds. What looks wrong, worst first:
   - bark: the broken branch stub looks like a lump of rock, with deep hard-edged folds, and joins the trunk badly. The trunk's bark itself is good. (plants)
   - lawn: blades are long and stiff, like young wheat, not mown turf. The soil pit is a smooth smear with green on it and no crumbled rim. (plants)
   - willow: round, evenly scattered leaves; the photo has narrow leaves in rows along swept wands. (plants)
   - lake: the smooth dark streaks have edges that are too clean, and the ripples form an even pattern. (mine; left alone, as the look is settled)
   - left wall behind the stub: thin crack lines form a net. (cliffs)
6. **Fresh machine:** build.py downloads all four bark textures; tested from an empty cache.

## What I see
- photo_side.jpg: composition, skyline, cabin shadow, tree shadow band, lake band and reeds line up with the photo.
- What gives the render away first is the lawn: it is yellower than the photo and lumpy, like tufted carpet, where the photo is flat mown turf with small leafy weeds. The soil pit lacks its dark rim.
- Second is the right willow: a dense mass of leaf clumps with a hole in the middle, where the photo has fine wands sweeping up and to the left. The reeds stand like a crop; the photo's are bent and matted.
- crop_cliffs.jpg: shadow lines on the saddle, mesa and bench fall where the photo has them. crop_lake.jpg: streaks and the dark strip under the far bank are there; the water is a little too blue.
- orbit.jpg: no holes, bare placeholder ground or lawn-patch edges, and the check finds no one-angle objects. The big tree is a dark, dense blob from the side and
  from the cabin; at 8 spp the denoiser smears it, so look at plants/tree_orbit.jpg too. From 150 m up the far water shows streaky ripples.

- july.jpg: 10:10 and 13:00 read as a hot, dry day. 20:15 is in shade with a yellow glow low on the right; 21:15 is a dark slate-blue dusk, the lawn and reeds only just readable.

## Measured (photo season)
| | start (b0) | first sun 118 / 40.8 (fin) | final sun, before round 2 (h1) | now (i1) |
|---|---|---|---|---|
| mean dE, 8 headline regions | 8.6 | 4.9 | 5.6 | 3.9 |
| B colour checks | 44/60 | 57/60 | 49/60 | 56/60 |
| clipped pixels (B8, limit 1 %) | 0.70 % | 0.69 % | 0.64 % | 0.00 % |
| A1 skyline RMS / max px | detector broken | 2.0 / 8.4 | 2.0 / 8.4 | 2.0 / 8.4 ok |
| A2 skyline y at 300 / 640 / 900 | 220/265/336 | 220/266/335 | 220/266/335 | 220/266/335 ok |
| A4 far waterline y at 300 / 880 | 388.5/381.5 | 388.8/381.9 | 388.8/381.9 | 388.8/381.7 ok |
| A11 cabin shadow IoU | 0.87 | 0.97 | 0.96 | 0.96 ok |
| A12 dapple / sunlit strip | 0.09 / 0.01 | 0.77 / 0.01 | 0.08 / 0.05 FAIL | 0.82 / 0.10 ok |

b0, fin and h1 are 960x640 at a lower sample count, so small differences from i1 may be resolution. Most of the last step comes from plants' and cliffs' round 2.
b0's A4, A11 and A12 used earlier detectors. Peak memory: 7.2 GB (photo frame), 8.4 GB (orbit), 7.4 GB (July). Gate: 10 GB.

## Checks I changed (approved by the lead)
A1, A2 and A4 use lines ray-cast from the meshes; the A4 target at x 300 is 390 instead of SPEC's 393; A11 and A12 thresholds follow the frame's own sunlit and shaded lawn.
The photo passes all five gates with these detectors.

## Still does not match
1. **Failing colour checks (4):** lawn_sun_far (-12.9 L*), dry_patch_a (-7.2), dry_patch_b (-12.7): plants. cliffL_rimband (-4.3): cliffs.
2. **Cabin shadow** is 9.7 L* lighter and greener than the photo, just inside the +10 limit. Left wall 2-5 L* lighter. Both on purpose (physical shade).
3. **Lake** is 3.5 L* too dark and slightly too blue. The dark speck at (303, 409) is not modelled.
4. **Cabin shadow, second edge:** the photo's edges are not square on the lawn, the cabin is, so the diagonal is up to 18 px off.
5. **resort.py** (other cabins, trees, road) is plausible, not surveyed.
6. **20:15 in July is in shade:** the west rim stands 17 deg above the lawn and the sun is at 4.1 deg. That is the real horizon.
7. **gpu_stills.py** (four 2880x1864 stills): only its file list and its two refusals (no GPU, wrong plants) were tested here; the lead rehearses it on the CPU. Memory at full size is unmeasured.
8. **Not checked:** texture checks (C), a full-resolution final frame, July orbit views, night after 21:40.
