# Sun Lakes acceptance spec: "matches the photo exactly, but looks more real than the photo"

Reviewer-owned. Reference: `ref/Park_Lake_5145.jpg`, 1280x853 (3:2), no EXIF. All pixel coordinates are in that
image, x right, y down. Every number here was measured with `out/review/measure.py` (numpy/PIL on the photo);
the full per-region table is `out/review/ref_stats.json`, the region overlay is `out/review/regions_overlay.png`,
the skyline profile is `out/review/skyline.npy` (1280 values, y of the first non-sky row, median-filtered).
Colours are 8-bit sRGB; L\*a\*b\* is D65 CIE76; Y is linear Rec.709 luminance (0..1) of the decoded pixel.

**Two findings that contradict the common brief. Read these first.**

1. **The sun is on the LEFT, slightly in front of the camera, not "behind-right"; and the camera is on the
   NORTH shore looking SOUTH-south-west, not on the south shore looking north.** Evidence in section 3.5.
   The reviewer's own DEM check (`out/review/camcheck.py`, coarse 50 m / 2 deg grid, skyline only) puts the
   camera near world (-150, +500) with **heading 192 deg, f about 1100 px, skyline RMS 4 px**; the 11 best
   candidates are all on the north shore with headings 186-198. A sun 80 deg to the left of that is in the
   east-south-east (azimuth about 110): a late April / early May **morning**, about 09:00-09:40 PDT. The dark layered wall is the
   north-west-facing wall on the lake's south-east side, which is in shade every morning. A sun behind-right
   lights every cliff face that is dark in the photo and throws every shadow the wrong way.
2. **The sharp-edged shadow in the lower left is not the tree's.** It has two straight edges that meet at a
   corner (section 3.4): it is the shadow of a building (a cabin roof) off-frame to the left. The tree's own shadow
   is the soft dappled band across the whole lawn at y 480-625. The remake needs an off-camera shadow caster
   (a box of roughly cabin size) or the lower left will be sunlit lawn.

Also: there are **three** bare-soil spots (two obvious ones plus one inside the cabin shadow at the bottom edge)
and two pale dry-grass patches; and the far shore has a **road line with utility poles and a pale riprap strip**.

---

## 1. Region map (pixel polygons at 1280x853)

The authoritative polygons are `REGIONS` in `out/review/measure.py` (compare.py should import them, not copy
them). Summary, with bounding extents and what each one must contain:

| region | polygon / box (x, y) | contents |
|---|---|---|
| sky_zenith | box 620,0 - 1000,110 | clear sky, top |
| sky_mid | box 620,130 - 1000,230 | clear sky, middle |
| sky_horizon | box 880,296 - 1035,326 | pale sky just above the far benches |
| cliffL (whole unit) | (75,206) (300,222) (380,241) (460,283) (530,335) (600,378) (205,384) (205,300) | left coulee wall, all in shade |
| cliffL_rimband | (100,215) (200,219) (200,227) (100,224) | slightly lighter top strip under the branch |
| cliffL_upper | (210,222) (300,232) (380,252) (440,285) (440,296) (210,296) | upper stacked flows, 4-5 ledges |
| cliffL_colonnade | (250,297) (470,297) (480,312) (250,312) | the one clearly columnar band |
| cliffL_talus | (215,316) (490,316) (560,360) (215,360) | talus apron with pale chutes |
| cliffL_roadband | box 215,362 - 480,376 | road bench, wire, 2 poles |
| mesa (whole unit) | (470,290) (540,282) (600,270) (620,264) (690,266) (780,279) (820,292) (852,318) (860,332) (905,380) (600,380) (560,350) (500,310) | flat-topped mesa |
| mesa_cap_lit | (566,285) (600,275) (622,270) (688,272) (688,279) (640,283) (600,290) (566,292) | sunlit dome / cap |
| mesa_leftslope_lit | (476,284) (545,284) (600,300) (600,330) (560,330) (500,300) | sunlit ledges on its left shoulder |
| mesa_face_shade | (640,286) (790,286) (840,312) (860,336) (640,332) | shaded cliff + upper talus |
| mesa_bench_lit | (600,342) (860,342) (900,372) (600,376) | sunlit hummocky boulder bench at its foot |
| far_benches | (866,336) (1035,348) (1035,372) (905,372) | low stepped benches + 2 knolls |
| far_shore_strip | (220,390) (880,376) (880,384) (220,398) | waterline, riprap, shrubs |
| lake | (215,398) (500,392) (500,420) (215,420) and (650,389) (880,385) (880,402) (650,408) | open water |
| lake_dark_streak | (230,404) (430,402) (430,409) (230,411) | dark calm/ripple streak |
| reeds | (215,432) (500,430) (500,492) (215,500) and (650,420) (890,410) (890,478) (650,490) | dry reed band (full band: x 110-1040, top y 426 left / 405 right, base y 508 left / 484 right) |
| willow_left | (75,285) (120,272) (170,300) (200,340) (200,440) (110,455) (75,400) | young willow by the trunk (box 60,270 - 205,480) |
| willow_centre | (540,362) (585,358) (610,395) (635,420) (630,450) (520,450) (510,410) | young willow in the reeds (box 505,358 - 640,455) |
| shrub_right | box 905,378 - 1010,425 | low leafing shrub at the reed/lake edge |
| willow_right | (1090,220) (1160,130) (1200,125) (1280,160) (1280,450) (1060,450) (1040,330) | big multi-stem willow/poplar (box 1020,120 - 1280,480; runs off the right edge) |
| tree_trunk | (4,0) (10,0) (12,100) (28,150) (42,200) (50,300) (58,400) (60,480) (10,480) (6,300) (14,170) (4,100) | big old trunk; flares to x 100 at the base, y 512 |
| tree_branch | centreline (55,214) (130,206) (200,212) (260,240) (300,262) (335,272) (400,272) (430,262) (480,240) (520,225) (565,205), 8-10 px thick at the trunk, 4 px by x 430 | the long bare arching branch |
| tree_crown | box 150,40 - 585,335 | bare twig crown against sky and cliff |
| lawn_sun_near | (520,690) (1280,690) (1280,853) (300,853) | sunlit lawn foreground |
| lawn_sun_mid | (0,626) (1280,636) (1280,652) (0,650) | sunlit strip between the two shadows |
| lawn_sun_far | box 1080,461 - 1280,473 | sunlit strip at the foot of the right willow |
| lawn_dapple | (120,520) (1280,500) (1280,620) (120,600) | tree-crown shadow band (soft, dappled) |
| lawn_cabin_shadow | (0,672) (455,680) (250,840) (0,840) | hard building shadow (true outline: section 3.4) |
| dirt_patch_1 | (556,728) (600,722) (636,734) (636,752) (600,760) (552,756) (544,742) | bare soil hollow in the sun |
| dirt_patch_2 | (170,828) (262,824) (262,853) (160,853) | bare soil inside the cabin shadow, cut by the bottom edge |
| dry_patch_a / b | box 690,733 - 760,746 / box 920,765 - 968,780 | pale straw-coloured thin grass |

## 2. Measured colour, luminance and contrast per region

`rgb` = mean; p05/p95 = per-channel percentiles; `L*` = 5/50/95 percentiles; `Y` = mean linear luminance;
`rms` = std(Y)/mean(Y); `hf` = std of (L\* minus Gaussian-blurred L\*, sigma 2 px), i.e. fine texture.

| region | rgb mean | p05 | p95 | Lab mean | L\* 5/50/95 | Y | rms | hf |
|---|---|---|---|---|---|---|---|---|
| sky_zenith | 198,223,254 | 190,218,253 | 207,228,255 | 88.0,-1.5,-17.9 | 86/88/90 | 0.721 | 0.04 | 0.1 |
| sky_mid | 218,236,255 | 209,231,253 | 225,241,255 | 92.6,-2.5,-10.9 | 91/93/94 | 0.822 | 0.03 | 0.1 |
| sky_horizon | 237,243,253 | 235,242,253 | 240,245,255 | 95.7,-0.1,-5.6 | 95/96/96 | 0.893 | 0.04 | 1.5 |
| cliffL_rimband | 52,60,71 | 27,27,24 | 67,73,85 | 24.9,-0.1,-7.8 | 10/26/31 | 0.046 | 0.31 | 3.2 |
| cliffL_upper | 40,47,57 | 18,18,18 | 57,65,77 | 18.9,0.3,-7.2 | 6/21/27 | 0.030 | 0.59 | 4.1 |
| cliffL_colonnade | 42,50,63 | 29,36,49 | 60,68,80 | 20.4,0.3,-9.3 | 14/20/28 | 0.032 | 0.41 | 3.7 |
| cliffL_talus | 42,50,64 | 33,41,52 | 58,68,79 | 20.7,0.2,-9.4 | 16/20/28 | 0.033 | 0.58 | 3.0 |
| cliffL_roadband | 41,49,63 | 34,42,56 | 49,58,71 | 20.0,0.5,-9.8 | 17/20/24 | 0.030 | 0.25 | 1.9 |
| mesa_cap_lit | 118,115,113 | 50,59,73 | 184,174,159 | 48.2,1.3,1.1 | 25/51/71 | 0.201 | 0.65 | 7.9 |
| mesa_leftslope_lit | 112,105,101 | 48,48,53 | 179,166,152 | 44.4,2.1,3.0 | 20/45/69 | 0.168 | 0.69 | 11.5 |
| mesa_face_shade | 51,64,83 | 40,53,70 | 65,79,98 | 26.6,0.2,-13.2 | 22/26/33 | 0.052 | 0.71 | 2.9 |
| mesa_bench_lit | 98,100,102 | 44,52,57 | 187,177,164 | 41.7,0.3,-1.9 | 22/37/73 | 0.155 | 0.88 | 11.3 |
| far_benches | 137,136,134 | 60,68,74 | 219,206,194 | 56.1,1.0,0.6 | 29/56/83 | 0.285 | 0.68 | 12.2 |
| far_shore_strip | 108,121,129 | 36,46,54 | 187,186,199 | 49.4,-2.7,-5.8 | 18/54/75 | 0.225 | 0.71 | 11.5 |
| lake | 138,160,182 | 61,76,87 | 168,190,215 | 64.7,-3.1,-13.7 | 32/69/76 | 0.360 | 0.34 | 6.3 |
| lake_dark_streak | 113,133,149 | 37,50,54 | 160,180,201 | 53.8,-3.2,-10.9 | 20/61/72 | 0.255 | 0.55 | 12.9 |
| reeds | 176,141,112 | 87,62,44 | 242,205,174 | 60.6,9.4,20.4 | 29/63/85 | 0.329 | 0.56 | 11.1 |
| willow_left | 113,106,68 | 26,23,13 | 196,183,133 | 43.9,-3.0,21.4 | 8/46/74 | 0.182 | 0.82 | 12.7 |
| willow_centre | 170,160,129 | 57,63,54 | 225,215,190 | 65.5,-1.1,17.5 | 26/69/86 | 0.386 | 0.47 | 10.8 |
| shrub_right | 184,168,123 | 131,105,61 | 225,209,182 | 69.0,-0.5,25.4 | 46/71/84 | 0.415 | 0.35 | 9.3 |
| willow_right | 161,158,116 | 62,58,13 | 247,246,246 | 63.7,-5.0,22.4 | 24/65/96 | 0.398 | 0.69 | 16.0 |
| tree_trunk | 35,34,34 | 17,15,13 | 84,77,78 | 12.7,0.9,-0.2 | 4/9/34 | 0.035 | - | 5.5 |
| tree_branch (dark px) | 37,39,43 | 15,15,14 | 61,66,77 | 15.1,0.6,-2.6 | 4/11/28 | 0.037 | - | 6.4 |
| lawn_sun_near | 156,152,69 | 89,86,8 | 216,209,130 | 61.3,-9.4,42.9 | 36/62/83 | 0.325 | 0.50 | 12.7 |
| lawn_sun_mid | 167,164,76 | 115,113,30 | 214,208,124 | 65.7,-10.3,44.9 | 46/67/82 | 0.368 | 0.38 | 9.1 |
| lawn_sun_far | 185,181,97 | 142,144,62 | 215,209,126 | 72.3,-10.6,42.8 | 58/74/82 | 0.451 | 0.23 | 5.7 |
| lawn_dapple | 94,101,49 | 43,53,21 | 168,167,90 | 40.6,-11.1,27.7 | 21/39/67 | 0.140 | 0.79 | 6.5 |
| lawn_cabin_shadow | 35,42,25 | 22,28,14 | 52,60,41 | 15.7,-6.7,9.4 | 9/15/24 | 0.022 | 0.56 | 3.1 |
| dirt_patch_1 | 153,126,89 | 47,37,19 | 219,194,145 | 53.9,5.0,23.7 | 16/59/79 | 0.263 | 0.62 | 11.2 |
| dirt_patch_2 | 37,39,33 | 20,22,15 | 62,62,56 | 15.0,-1.7,3.2 | 7/14/26 | 0.022 | 1.02 | 4.8 |
| dry_patch_a | 190,170,109 | 123,105,40 | 246,222,164 | 69.7,-1.1,34.0 | 45/71/89 | 0.432 | 0.42 | 12.3 |
| dry_patch_b | 206,182,114 | 146,130,54 | 253,226,163 | 74.6,-0.5,37.8 | 55/76/91 | 0.498 | 0.33 | 9.8 |

Whole image: L\* 1/50/99 % = 6.6 / 62.7 / 98.3. **22.7 % of pixels have a channel >= 254** (the sky's blue
channel and willow highlights are clipped), 0.01 % are <= 6.

Things these numbers say that the remake must reproduce:

- **Sky**: a strong vertical gradient, L\* 88 at the top to 96 at the horizon, and chroma falls from b\* -18
  to -6. The horizon is nearly white (237,243,253). No clouds. It is slightly brighter toward the left (toward the sun).
- **Shaded basalt is blue, not black or brown**: 41,49,63 (b\* -7 to -13). It is lit by the sky only. Sunlit
  basalt/steppe is a neutral warm grey-tan, 98-137 mean with highlights 187-219,177-206,164-194.
  Shade : sun luminance on the cliffs is about 1 : 5 (Y 0.03-0.05 against 0.16-0.29).
- **Aerial perspective**: shaded rock goes from Y 0.030 (left cliff, ~0.6-1 km) to 0.052 (mesa, farther) and
  gains blue (b\* -7 -> -13); the far benches are the palest land in the frame (L\* 56).
- **Lake** is blue-grey 138,160,182, darker and less blue than the sky it reflects (L\* 65 against 92), with
  one dark horizontal streak (L\* 54) at y 402-411, x 230-430 and a paler band at the far shore.
- **Reeds** are pinkish straw 176,141,112 (a\* +9, b\* +20), NOT yellow. Highlights 242,205,174.
- **Sunlit lawn** is a warm yellow-green 156,152,69 with R >= G (a\* -9, b\* +43). Shaded lawn turns cool
  green 35,42,25 with G > R. Sun : shade luminance on the lawn is 15 : 1 in the photo (0.33 against 0.022).
- **Trunk and branch** are near-black silhouettes (L\* 9-11 median) with a thin warm rim light on the left
  side of the upright limb at (333, 205-238).

## 3. Geometry cues

### 3.1 Horizon, lake line, lawn line
- Far waterline (cliff base / water): y = 395 at x 220, 393 at 300, 390 at 380, 388 at 460, 385 at 640,
  383 at 720-760, 382 at 800-840, 381 at x 880. Straight to within 1 px: **y = 399.7 - 0.0212 x** (it rises
  1.2 deg to the right).
- The hard shadow's top edge slopes the *other* way (+1.3 deg, section 3.4), so this is **not camera roll**: the far
  shore is nearer on the left (the road causeway) than on the right. A solved camera must have |roll| <= 0.5 deg.
- True horizon (eye level): the waterline converges on it from below, so it is a few pixels above the
  right-hand end: **y_h = 378 +/- 4** (44.3 % of the height from the top). The horizon is 48 px above the
  image centre (y 426.5), so the camera is pitched about 2.4 deg DOWN for f = 1145 px (1.6 deg for f = 1700).
- Near edge of the water (reed tops): y 421-425 for x 220-500, 413-415 for x 640-720, 407-409 for x 760-840,
  405 at x 880. The visible lake band is only 30-36 px tall on the left and 24 px on the right.
- Lawn / reed boundary: y 510 at x 300, 505 at 580, 497 at 700, 493 at 780, 488 at 860, 485 at 940,
  482 at 1010, 479 at x 1070-1250 (in sun there). It climbs to the right, so the lawn edge recedes to the right.
  An un-mown darker green fringe 4-8 px tall sits along it for x 560-1050.

### 3.2 Skyline (first non-sky row; `skyline.npy`)
| x | 60 | 100 | 140 | 180 | 220 | 260 | 300 | 340 | 380 | 440 | 480 | 520 | 560 | 600 | 620 | 660 | 700 | 740 | 780 | 800 | 820 | 840 | 860 | 900 | 940 | 980 | 1020 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| y | 197 | 201 | 198 | 203 | 208 | 216 | 219 | 224 | 239 | 269 | 280 | 282 | 281 | 269 | 264 | 264 | 268 | 274 | 279 | 287 | 292 | 308 | 328 | 336 | 337 | 339 | 343 |

(x 60-200 and x 400-430 are partly the branch; trust the cliff from x 200.)
- **Left cliff top**: nearly straight, dropping 197 -> 219 over x 60 -> 300 (slope +0.092, 5.2 deg down to the
  right), then the end of the wall falls away at 21 deg (219 at x 300 -> 280 at x 470).
- **Saddle** between the two units: y 280-282 for x 470-560.
- **Mesa top**: a low dome, highest at y 264 for x 620-660 (not a ruled flat line). Left shoulder rises 282 -> 264
  over x 560 -> 620 (16 deg). To the right it descends gently, 264 -> 279 over x 660 -> 780 (**+0.125, 7.1 deg**),
  then steps down: 287 at 800, 292 at 820, a notch and a small detached block ("tower") at x 835-858,
  y 305-320, then a 28 px vertical drop to 328 at x 860.
- **Far benches**: almost level, y 334-343 for x 870-1040 (+0.05, 3 deg down to the right), with 3-4 thin
  stacked steps below at y 345-365 and two rounded knolls at (940-1010, 352-372).

### 3.3 Vanishing cues
- Hard shadow, diagonal edge: x = 475 - 1.29 (y - 680), measured at 9 rows from y 680 to 840 (x 475, 455, 427,
  395, 361, 339, 308, 279, 268). Extended to the horizon it meets y 378 at **x = 865 +/- 25**.
- Hard shadow, top edge: y 662 at x 150, 666 at 250, 668 at 350, 669 at 450 (slope +0.023): vanishing point
  far to the left, x about -12000 (between -8000 and -21000).
- If those two edges are the shadow of a rectangular roof on flat ground they are perpendicular, which gives
  (865 - 640) x (640 + 12000) = f^2, so **f = 1700 px, range 1400-2200** (hfov 41 deg, range 33-49;
  about 30 mm on APS-C). Weak, but it is the only focal-length cue in the image apart from the DEM fit.
  camera.json must report f; if the DEM fit gives f < 1100 px (hfov > 60 deg) explain the shadow edges.
- The waterline's line (3.1) and the lawn/reed boundary both climb to the right: the shore runs away from
  the camera to the right. The reed band is 78 px tall at x 300 and 80 px at x 860 although its base is farther
  there, so the reeds are taller or on rising ground at the right.
- Ground scale: with eye height h, a lawn pixel (x, y) is at depth f h / (y - 378) and lateral offset
  (x - 640) h / (y - 378). The trunk base (45, 512) is 4.4 h left; dirt patch 1 (592, 742) is at 0.13 h left.

### 3.4 Shadows
- **Hard building shadow** (lower left): corner at (485, 669); top edge from (0, 658) to the corner; diagonal
  edge from the corner to (255, 853). The 10-90 % edge width is 8 px on the top edge and 14-20 px on the
  diagonal. Inside it L\* is 15, and the lawn texture is still visible (hf 3.1).
- **Tree shadow**: a soft dappled band that starts at the trunk base (y 500-530 at the left) and covers
  y 480-625 across the whole width, darker and wider to the right (x 600-1280: y 482-625). Mean Y 0.14,
  with sun flecks up to L\* 67 and cores down to L\* 21. A continuous dark stripe at y 500-530 from x 80 to
  1280 is the trunk's own shadow. A thin curved line from about (280, 585) through (600, 598) and (870, 622)
  to (1130, 628) is the shadow of one long limb.
- **Lit strip** at y 460-478, x 1050-1280 between the right willow's foot and the shadow band.
- **Dirt patch 1**: the dark crescent is on its left / lower-left side (15 px wide): a shallow hollow whose
  sun-side rim shades its floor.
- **Mesa**: its cliff casts a shadow down its own talus to y 336-346 (x 640-860); the bench below is in sun.
- **Left wall**: entirely self-shaded; only a faintly lighter top strip.

### 3.5 Sun direction: estimate and method
Relative to the camera's optical axis (0 = straight ahead, positive = to the left):

- **Azimuth: 80 deg to the left, +/- 15 deg** (left, level with the camera or slightly in front of it).
- **Elevation: 32 deg, +/- 6 deg.**

How:
1. *Side*: everything is lit from the left. The upright limb at x 333 and the right willow's stems have their bright
   rim on the left; the left willow glows on its upper left; the knolls at x 940-1010 are light on the left and dark
   on the right; the pit's shadow is on its left wall; the tree and the cabin throw their shadows to the right.
2. *In front or behind*: faces that look at the camera are dark (both cliff units, every far bench riser) while
   tops and left-facing slopes are lit, and the mesa's cliff shadow falls down its talus toward the camera. A face
   whose normal points at the camera is lit only when the sun is behind the camera plane, so the sun is in
   front of it: azimuth < 90 deg. The foliage is back-lit (translucent, clipped highlights), the trunk is a silhouette.
3. *How far in front*: the trunk's shadow stripe leaves the base at y 512 and is still at y 490-530 at x 1200.
   On flat ground that is a displacement of 8.7 h to the right and under 1 h in depth: the anti-solar direction
   is within about 15 deg of "straight right", so the sun is within 15 deg of "straight left". Combined with
   point 2: 60-90 deg.
4. *The hard shadow's top edge* (3.3) vanishes about 85 deg to the left of the axis for f = 1145 px. If that edge is
   the shadow of a vertical wall corner it lies exactly along the sun's azimuth: 85 deg left. (If it is an eave's
   shadow it only gives the building's orientation, so this is supporting evidence, not proof.)
5. *Left or right, settled by the hard shadow*: the dark side of the diagonal edge is its LEFT side and the lit
   lawn is to its right. A roof-edge shadow is the far end of a shadow, measured from the caster. So the caster is
   on the left and the light comes from the left. A caster on the right would put the dark on the right of that edge.
6. *A low evening sun on the right (azimuth 285-295, elevation 6-12, as sky_tod.py's docstring assumes) is excluded*
   by four independent measurements: (i) point 5; (ii) penumbra: the hard shadow's top edge is 8 px wide at a
   depth of 6.3 m, where 1 px is 5.5 mm, so the penumbra is about 4.5 cm; the sun's disc is 0.0093 rad wide, so
   the casting edge is about 4.7 m from its shadow along the ray (7 m for the diagonal edge). For an eave about
   3 m up that is an elevation of 25-37 deg. At 8 deg the ray would be 21 m long and the edge 20 cm (36 px) wide;
   (iii) the walls on the lake's south-east side face north-west: a sun at azimuth 290 would light them almost
   square-on and warm, but they are uniformly shade-blue; (iv) the sunlit lawn, reeds and rock are neutral, with
   no orange cast, and the sky has no warm glow toward the horizon.
7. *Elevation*: (a) the mesa's cliff band is about 17 px tall (y 280-297) and its shadow reaches 62 px below
   the rim on a talus of about 33 deg. For a shadow that falls straight down the slope, drop / cliff =
   tan e' / (tan e' - tan 33) = 3.6, so the effective elevation e' is 42 deg; the sun is 45-70 deg off that
   plane, tan e = tan e' cos(offset), so e = 17-32 deg. (b) The tree's shadow is longer than the visible lawn
   (more than 8.7 h, i.e. more than 14 m for a 1.6 m eye), so e < atan(tree height / 14 m), which is under 45 deg
   for a tree of 14 m or less. (c) Ephemeris and DEM check: the skyline fits a north-shore camera with heading
   about 192 deg (finding 1). The sun is then at azimuth 192 - 75 = 117 deg (97-137). At 47.587 N, 119.397 W
   between Apr 20 and May 5 (the tree is bare, the willows are just in leaf) the sun is at azimuth 109-126 deg
   and elevation 33-45 deg from 09:15 to 10:30 PDT (09:00: 29-33 deg at 103-106; 09:30: 34-38 at 110-113;
   10:00: 38-43 at 117-120). So the image estimates (17-32 from the mesa, 25-37 from the penumbra) and the ephemeris overlap at **elevation 31-36 deg,
   azimuth 107-113 deg true, about 09:15-09:40 PDT**. The alternative that satisfies the shadows, an evening sun
   with the camera looking NNW, is ruled out by the DEM fit (best skyline RMS 7.4 px against 4.0).

**Required of the build**: in `photo` season the sun's world azimuth must be `camera heading - 80 deg`
(+/- 15; about 110 deg true) and its elevation 26-38 deg. Use a real spring date for `photo`
(for example 27 April, 09:10 PDT: azimuth 107, elevation 31); on a July date no minute gives both this azimuth and
this elevation (19 July: azimuth 107 comes with elevation 44). After camera.py has a pose, refine both by matching the hard shadow
corner (485, 669), the mesa shadow line and the trunk stripe; write the result into camera.json
(`sun_az_deg`, `sun_el_deg`) so that sky_tod, build and compare all use one number. The `july` default may use
any time of day, but the `photo` match must use this one.

## 4. Detail inventory (every item must be present in `photo` season)

Sky
- [ ] Cloudless; gradient per section 2; no visible sun disc, no banding.

Left cliff unit (x 60-600)
- [ ] Top profile per 3.2: nearly straight, 5 deg down to the right, then a 21 deg end slope into the saddle.
- [ ] Upper cliff y 222-296: **4 to 5 stacked thin flows**, visible as sub-horizontal ledge lines at about
      y 237, 254, 265, 276, 287 (at x 220-300), each a slightly lighter tread over a darker riser, broken and
      discontinuous, dipping with the top line.
- [ ] One **colonnade band** at y 296-312, x 280-425: vertical columns 2-3 px wide, darker joints, a level top
      and a ragged base. Shrub patches (dull green) lap onto it from below at x 215-330.
- [ ] **Talus apron** y 312-362: about 33 deg, smooth, with 5-7 paler diagonal debris chutes running down to
      the right, and dark-green shrub clumps on its upper left part.
- [ ] **Road bench** at y 362-372: a faint level line (wire or guard rail) at y 365 and **two utility poles** at
      x 242 and x 365, about 12-16 px tall, the left one with a small bright insulator.
- [ ] **Riprap / pale shore strip** at y 381-387 from x 205 to about 480: light grey dots (L\* up to 73) on dark.
- [ ] The whole unit is shaded: blue-grey, low contrast (L\* 5-95 % = 6-28), no sunlit patch anywhere.

Mesa (x 470-905)
- [ ] Dome-and-shoulder top per 3.2, the 7 deg descent to the right, the notch and the detached block at
      x 835-858, the 28 px end step at x 860.
- [ ] Sunlit cap and left shoulder: golden-grey grass and ledges with small dark outcrops (2-3 tiers at
      x 480-600, y 284-330).
- [ ] A continuous dark **cliff band** under the rim (15-20 px), with a second lower band at the left
      (x 560-640, y 300-312).
- [ ] Shaded upper talus (blue, smooth), shadow edge at y 336-346.
- [ ] Sunlit **hummocky boulder bench** at y 342-376: dozens of dark basalt blocks and knobs 3-8 px across on
      pale dry grass (rms contrast 0.88, the busiest land texture in the frame).
- [ ] Shore shrubs: 4-6 small yellow-green leafing shrubs at the waterline (x 640, 700-720, 985-1040 and
      others), and a pale riprap line under the mesa at y 380-383.

Far benches (x 866-1040)
- [ ] 3-4 thin stacked benches: pale sunlit treads with dark risers 2-4 px tall, almost level; two rounded
      knolls in front, light on the left, dark on the right; a 2 px pale shore line.

Lake
- [ ] Calm, blue-grey; the dark streak at y 402-411; a paler strip at the far shore; fine horizontal ripple
      texture (hf 6.3); one dark speck (a bird or buoy, L\* 7) at (303, 409). No whitecaps.
- [ ] It reflects the sky and, weakly, the dark left wall (water is darker on the left: L\* 61 against 69).

Reeds
- [ ] One continuous dry band, x 110-1040, about 75-80 px tall, top edge ragged at a 3-10 px scale.
- [ ] Dense near-vertical stems with a strong lean / lodging in places (flattened patches at x 240-330 and
      x 760-900); pinkish straw; darker brown shaded gaps (p05 = 87,62,44); feathery pale tops against the water.
- [ ] No green in the reeds in `photo` season, except the un-mown grass fringe at their foot.

Willows
- [ ] **Left young willow** (60-205, 270-480): several thin dark stems fanning from the ground at x 110-150, a
      rounded crown of fine yellow-green new leaves and catkins, brightest on the upper left, with a sparse
      edge where sky and cliff show through.
- [ ] **Centre young willow** (505-640, 358-455): a single thin trunk at x 570, crown top at (560, 358), paler
      (169,160,128) because it is thin and back-lit; it overlaps the lake, the far shore and the reeds.
- [ ] **Right shrub** (905-1010, 378-425): low, rounded, same pale yellow-green.
- [ ] **Right big willow/poplar** (1020-1280, 120-480): a multi-stem clump leaning left; 5-7 pale stems
      (reddish-white on the sunlit left side) visible through the crown from (1100, 440) up to (1180, 250); upswept
      branches with small pale leaves and catkins, crown open enough that sky shows through about a third of
      it; the top reaches y 120 at x 1190 and it runs off the right edge. Dark interior at the lower right (x > 1200, y 380-460).

Big tree
- [ ] Trunk at the left edge: about 60 px wide at y 300-480, flaring to x 100 at the base (y 512), leaning so that
      it leaves the top of the frame at x 0-12. Deeply furrowed bark, visible even though it is in shade.
- [ ] A short **stub limb** on the right of the trunk at (60-120, 290-320), pointing right and slightly up.
- [ ] The **long branch** per section 1: leaves the trunk at y 214, runs level to x 200, sags to its lowest point at
      (335-400, 272), then rises to twig tips near (565, 205). It crosses the left cliff's skyline.
- [ ] An upright limb from the branch at x 333, rising to the crown, with the rim light on its left.
- [ ] A **bare twig crown**, box 150-585 x 40-335, plus twigs from the trunk across the top left (x 0-290, y 0-110).
      Twigs are 1-2 px, zig-zag, densest at x 300-560, y 60-250.
- [ ] Roots and bare soil at the base, x 100-330, y 505-520.

Lawn
- [ ] Mown turf with visible blade texture in the foreground (hf 12.7 in the nearest region), mower-scale
      mottling, clumpy coarse-grass tufts (darker green, 20-40 px) scattered over the lower right.
- [ ] **Dandelions**: yellow flower heads, 2-5 px, concentrated at x 640-1280, y 690-853 and thinner toward the
      left; a colour threshold count gives between 40 and 270 heads depending on strictness, so require
      **at least 40 and at most 300** visible heads, with a few seed heads / leaf rosettes. None in the cabin shadow.
- [ ] **Dirt patch 1** at (544-636, 722-760): bare brown soil 153,126,89 in a shallow hollow, dark crescent on
      the left, a grass tuft on its upper-left rim.
- [ ] **Dirt patch 2** at (160-262, 824-853), in shadow, cut by the bottom edge.
- [ ] A small bare spot at (1215-1250, 575-590) and scuffs at (20-70, 560-570) and (600-625, 596-602).
- [ ] **Dry patches** a and b (straw-coloured thin turf), and a faint paler worn track at y 545-556, x 380-600.
- [ ] A small pale object (litter or a stone) at the reed foot near (198, 498).
- [ ] The hard cabin shadow and the dappled tree shadow per 3.4.

`july` season keeps all the geometry and swaps: tree in full leaf (the crown then hides part of the left cliff
and its shadow band becomes dense), reeds green with gold tops, willows dark green and denser, lawn greener,
no dandelion peak, sun per the app's time of day.

## 5. What would make it look fake (specific risks)

Sky
- A single flat blue, or a gradient that does not whiten at the horizon. Visible 8-bit banding.
- A physical sky whose sun is in the wrong place: the left third must be the brighter side.

Cliffs
- Strata drawn as ruler-straight, evenly spaced, full-width stripes. Real flows pinch, step and break.
- Columns everywhere. Only one band is clearly columnar; the rest is ledgy and blocky.
- Black or brown shade. Shaded basalt under a blue sky is blue-grey (b\* about -9), and gets lighter and
  bluer with distance.
- Talus as a clean cone with a crisp base. It needs chutes, grain and shrubs, and must blend into the bench.
- A DEM-only skyline: 1 m lidar draped with a texture gives melted, rounded rims. The rim needs a vertical
  cliff with a sharp top edge, the notch and the detached block.
- Vertical exaggeration or a wrong focal length: check the three skyline heights (219, 264, 336).
- Displacement or texture stretched on steep faces; texel size above about 0.5 m at 1 km shows as smear at 1280 px.
- Shrub-steppe as uniform green fuzz. It is sparse grey-green sagebrush dots on tan grass, denser in gullies.
- Missing road line, poles and riprap: without them the far shore reads as a model.

Lake
- A mirror. There is wind texture; the far reflection is broken into streaks.
- Uniform colour: it needs the dark streak, the pale far band and the left-to-right change.
- A hard, perfectly straight waterline with no shore strip; or water visibly intersecting the terrain mesh.
- Wrong Fresnel: at this grazing angle (1-3 deg) water is nearly all reflection, so it must take its colour from
  the sky and the cliffs, not from a "water blue" base colour.

Reeds
- Card planes or a noise-displaced slab: the top edge must be individual stems and plumes against water.
- All stems vertical and one colour. They lodge, cross and vary from pale straw to brown.
- Yellow or orange. The measured hue is pinkish straw.
- A visible instancing grid, or identical clumps repeating along the band.

Willows and the big tree
- Leaf cards facing the camera, or opaque leaves. The foliage is thin and back-lit: it needs translucency and
  it must let the sky through.
- "Lollipop" crowns. The right willow is a leaning multi-stem clump with upswept wands.
- A smooth cylinder trunk, a branch with constant thickness, or twigs that stop at 3 levels. The bare crown is
  the hardest silhouette in the frame and it is against bright sky: twig tips must reach 1 px.
- Branches that fork at regular angles (L-system look); the real branch sags, kinks and re-curves.
- In `july`: a crown that is a solid green blob with no gaps and no branch structure showing.

Lawn
- A flat green plane with a tiling grass texture, or grass particles that end in a visible line before the reeds.
- Uniform colour: it must vary (tufts, dry patches, tracks) at 0.2-3 m scales, and blades must catch
  highlights (p95 = 216,209,130).
- Dandelions as uniform yellow dots on a grid, all the same size, or floating above the turf.
- Dirt patches as brown decals with hard edges; they are hollows with frayed grass rims.
- Shadows with one uniform softness. The cabin edge is sharp (8 px), the crown shadow is soft and dappled.
- No shadow from off-screen objects, which gives a foreground that is evenly lit and looks like a render.

Global
- Everything equally sharp with no haze, or strong depth of field (the photo is sharp from 3 m to infinity).
- Missing contact shadows / ambient occlusion at the reed foot, the trunk base and under the willows.
- Renderer noise or denoiser smear in the dark regions (cabin shadow, shaded cliff, trunk).
- Over-saturation. Max chroma in the photo is the sunlit lawn at C\* about 46.

## 6. "More real than the photo": where the remake must beat the reference

The photo is a 1280 px JPEG thumbnail with a clipped sky and crushed shade. The remake must match its
composition and colours but must not copy these defects:

| defect in the photo | measured | requirement for the remake |
|---|---|---|
| clipped highlights | 22.7 % of pixels >= 254 | <= 1.0 % |
| crushed shade | trunk L\* median 9; cabin shadow L\* 15, hf 3.1 | trunk median L\* 12-22 with bark visible; cabin shadow L\* 16-26, hf >= 4.5 |
| shaded cliff detail lost | cliffL hf 3.0-4.1 | hf >= 4.5 with strata and columns still readable |
| JPEG ringing on twigs and skyline | visible halos | none; the skyline 10-90 % edge <= 2 px at 1280 |
| low resolution | 1280 px | final frames at >= 2560 px must show new detail (blades, bark, leaf shapes), not blur |
| flat sky | hf 0.1 | smooth, no banding: max step between adjacent rows <= 0.25 L\* |

## 7. Pass/fail thresholds for compare.py

Protocol: render `photo` season from camera.json with the section 3.5 sun, final eye-post applied, sRGB PNG.
Resize to 1280x853 (Lanczos). Use the polygons from `out/review/measure.py` and compare against
`out/review/ref_stats.json`. A check that cannot be computed is a FAIL, not a skip. Preview renders
(960x640, 64 spp) are held to the geometry and colour checks only; texture and noise checks apply to finals.

**A. Geometry (hard gates)**
| id | check | pass |
|---|---|---|
| A1 | skyline: render's first non-sky row against `skyline.npy`, x 200-1040, excluding x 400-435 | RMS <= 5 px, max <= 14 px |
| A2 | key skyline heights: y at x 300 / 640 / 900 | 219 / 264 / 336, each +/- 5 px |
| A3 | mesa features: top slope over x 660-780; end step at x 860 | +0.125 +/- 0.04; drop >= 18 px within 30 px of x 860 |
| A4 | far waterline: y at x 300 and x 880 | 393 +/- 4 and 381 +/- 4 |
| A5 | near water edge (reed tops): y at x 300 and x 800 | 424 +/- 8 and 407 +/- 8 |
| A6 | lawn/reed boundary: y at x 300, 700, 1100 | 510, 497, 479, each +/- 8 |
| A7 | camera: reprojection RMS of the DEM skyline; roll; horizon row | <= 4 px; \|roll\| <= 0.5 deg; 378 +/- 6 |
| A8 | trunk: right edge at y 300 and y 440; base flare at y 505 | 52 +/- 12 and 60 +/- 12; reaches x 85-115 |
| A9 | long branch: render centreline against the section 1 polyline, x 70-430 | mean vertical error <= 10 px, max <= 22 px |
| A10 | willows: bounding-box IoU of each foliage mask with its box | left >= 0.55, centre >= 0.5, right >= 0.6 |
| A11 | hard shadow: IoU of (L\* < 30) inside x 0-560, y 640-853 with the polygon (0,658) (485,669) (255,853) (0,853) | >= 0.80; corner within 25 px of (485, 669) |
| A12 | dapple band: fraction of lawn pixels with L\* < 50 in `lawn_dapple`; same in `lawn_sun_mid` | 0.60-0.85 (photo 0.74); <= 0.15 (photo 0.08) |
| A13 | sun: azimuth relative to the view axis; elevation; camera heading | 65-95 deg left; 26-38 deg; heading 180-205 deg true |
| A14 | dirt patch 1 centroid (mask: a\* > 0 inside box 520,700 - 660,780) | within 20 px of (592, 742); area 1500-4000 px |

**B. Colour and tone (per region, after no normalisation at all)**
| id | check | pass |
|---|---|---|
| B1 | chroma: distance in (a\*, b\*) between region means, every region of section 2 | <= 8 for regions over 5000 px; <= 12 for the rest |
| B2 | lightness of sunlit regions (sky x3, lake, reeds, lawn_sun x3, mesa lit x3, far_benches, willows, dry/dirt 1) | \|dL\*\| <= 7 |
| B3 | lightness of shaded regions (cliffL x5, mesa_face_shade, trunk, branch, cabin shadow, dirt 2) | dL\* between -2 and +10 (lifted shade is allowed, darker is not) |
| B4 | hue signs | shaded cliff b\* <= -4; sunlit lawn a\* <= -5 and b\* >= 35; reeds a\* >= +5; lake b\* <= -8; shaded lawn R < G |
| B5 | sky gradient | L\*: horizon - zenith = 7.7 +/- 3; b\*: horizon - zenith = +12 +/- 4 |
| B6 | ordering of mean Y | sky_horizon > sky_mid > sky_zenith > lawn_sun_far > lake > reeds, lawn_sun_near > far_benches > mesa_bench_lit > lawn_dapple > mesa_face_shade > cliffL_talus > lawn_cabin_shadow |
| B7 | ratios of mean Y | lawn sun_near / cabin shadow: 6-16 (photo 14.8); mesa_bench_lit / mesa_face_shade: 2.2-4 (photo 3.0); mesa_face_shade / cliffL_talus: 1.3-2.0 (photo 1.6); lake / sky_mid: 0.36-0.52 (photo 0.44) |
| B8 | clipping | channel >= 254: <= 1.0 % of pixels; channel <= 4: <= 0.5 % |

**C. Texture and realism (finals only)**
| id | check | pass |
|---|---|---|
| C1 | fine texture `hf` per region against the table | >= 0.8 x photo for every region; <= 2.5 x photo (noise guard); sky regions <= 0.6 absolute |
| C2 | macro contrast: std of L\* per region | within 0.65-1.5 x photo for lawn, reeds, cliffs, willows |
| C3 | repetition: peak of the normalised row autocorrelation of L\* at lags 24-200 px, in box 560,700 - 1280,853 (lawn) and boxes 215,435 - 500,490 and 650,425 - 890,478 (reeds) | lawn <= 0.20 (photo 0.05); reeds <= 0.50 (photo 0.35 and 0.10); no isolated peak more than 0.10 above its neighbours |
| C4 | strata: count of local minima (depth >= 0.8 L\*) in the 3-row-smoothed row-mean L\* profile of x 215-300, y 225-296 | 3-7 (photo 6: y 231, 245, 266, 273, 278, 288) |
| C5 | colonnade: at 1280 px the photo's horizontal/vertical gradient-energy ratio there is 0.82, the same as the ledgy upper cliff (0.80), so this is a hand check on the 2560 px final | columns 2-3 px wide (at 1280 scale) visible in y 296-312, x 280-425, and nowhere else on the wall |
| C6 | dandelions: blobs with R > 175, R - G > 12, B < 85 in y > 640 outside the dirt/dry boxes | 40-300, and >= 60 % of them at x > 640 |
| C7 | twigs: fraction of dark pixels (L\* < 45) in box 300,60 - 560,200 | 0.04-0.12 (photo 0.063) |
| C8 | willow_right openness: fraction of pixels with B > R + 8 and L\* > 80 inside the polygon | 0.03-0.20 (photo 0.07; the photo's clipped white leaf highlights hide more) |
| C9 | render noise: std of (L\* minus sigma 4 blur) in sky box 700,30 - 740,70; and std of the difference of two seeds in the cabin shadow box 100,720 - 140,760 | sky <= 0.4 (photo 0.15); seed difference <= 1.0 L\* (the photo's 2.5 there is real grass texture, keep it) |
| C10 | poles and road: a row-mean edge within 3 px of y 365 across x 220-470, and 2 vertical features at x 242 +/- 10 and 365 +/- 10 | present |

**D. Interface and process gates (reviewed by hand)**
- One world frame (terrain.py: x east, y north, z above the lake, curvature pre-subtracted). No module may
  apply its own origin, scale or rotation.
- One SEASON flag with exactly two values, `photo` and `july`, default `july`, passed the same way to every module.
- One camera (data/camera.json) and one sun (same file) used by build, preview and compare.
- Peak RSS under 3 GB per process, every render under the flock, CPU only.

A build is accepted when all of A and B pass on a preview, and all of A, B and C pass on a final frame.
