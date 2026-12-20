# Photoreal critique pass

Previews were read with `git show origin/<branch>:scene/previews/<file>` on 17 Dec 2026.
Haze numbers use Koschmieder with V≈18 km (σ≈0.22/km): T(1.6 km)≈0.70, T(5 km)≈0.33, T(10 km)≈0.11. See `docs/photoreal-tricks.md`.

**Branches not found on origin:** `scene-ext-trees2`, `scene-ext-alps`, `scene-ext-clouds` and `scene-hero-furniture`.
Substitutes used:
- trees: `scene-ext-trees`
- clouds: `scene-clouds` (`clouds_2030.png`)
- Alps: the peak and range visible in the settlements and vineyard previews
- furniture: the room view in `scene-hero-props` and `scene-walls`

## settlements (`ext_settlements_window_2030_final`, `village_crop4x`)
1. **Village not hazed.** Roof/wall contrast against the hills is full. At 1.6 km apply T≈0.70: blend ~30% toward the horizon sky colour and cut saturation ~25%.
2. **Lit windows read as LEDs.** Roughly a third of windows glow white-hot at 20:30 in July. Keep ≤5% lit, 2700 K, emission at about 1/10 of the current value, with no bloom.
3. **Road ribbons are bright white vector lines.** Roads ~4 m wide render as continuous white strips. Use albedo ~0.25 (grey-brown), break them with hedges and tree shadows, and make width vary ±30%.
4. **Colour is toy-saturated and uniform.** The campanile and roofs are one orange (S≈0.6). Vary roofs (S 0.25–0.4, value ±20%), make the tower desaturated brick, and make the cypresses dark green-black (albedo ~0.04) instead of orange-gold.
5. **Scattered "sugar cube" houses.** Single identical white-roofed boxes sit on bare green with no trees, hedges or yard. Vary footprint ±40%, add barns and sheds, 1–3 trees per farmhouse, and orient along contours.

## hills (`ext_hills_window_2030`)
1. **The mid-distance is noise "ocean waves".** Beyond ~2 km the gully/normal noise has high contrast and a ridged look. Low-pass it past 2 km. Use 100–400 m land-cover patches with edges on tracks and contours.
2. **A hard flat horizon line at constant contrast.** Hills at 10+ km should reach T≈0.1 and fade to the sky colour. Add 4 ridge layers, each 25–40% closer to the horizon colour.
3. **Foreground is a tiled leaf-speckle carpet.** One decal size is repeated, with no macro variation. Add ±15% value patches at 1–5 m and 10–50 m, plus bare soil and stones.
4. **Tree line along the crest at equal spacing.** The lollipop trees are the same size. Randomise with Poisson-disk (±30% scale) and cluster.
5. **Wrong season colour.** July trees should be green. Gold/orange foliage (≈0.8,0.55,0.2) reads as autumn. Use a green canopy of mixed 0.08–0.18 albedo, with warm only in backlit highlights.

## vineyard (`ext_vineyard_window_2030`)
1. **Canopy is an extruded hedge slab.** Flat vertical end faces, uniform height, and wires that look like props. Add gaps, shoots poking out ±15 cm, a visible bare trunk below 0.8 m, and a trimmed top at ~1.8 m with ragged edge.
2. **Pink/white "ornament" balls at the post base.** Bunches are spheres of pink and white dots. In July grapes are green, 10–15 cm, hanging in the fruit zone at 0.8–1.2 m, and clustered per vine, not per post.
3. **Posts and wires are too regular.** Same spacing, same lean, light-blue glowing guy wires. Space posts ~5–6 m ±5%, lean ±2°, use grey weathered wood, and darken the wire colour (galvanised, not blue).
4. **Ground between the rows is a flat olive plane.** Add grass strips with a tractor track, bare soil patches (≈0.18,0.13,0.08), and shadow under the canopy.
5. **Far rows keep full contrast and show no aerial perspective.** Beyond 500 m apply haze (T≈0.8 at 500 m, 0.7 at 1.6 km) and fade row contrast. Watch for moiré and aliasing at the far end, as real photos show some. The vertical light-shaft streak on the Alps peak is an artefact: remove it.

## meadow (`ext_meadow_window_2030_final`)
1. **Grass blades are straight combs.** Same height, vertical, tips straight. Use heights 0.4–1.2 m, lean ±15° with wind direction, curved tips, a few lodged stems and seed heads.
2. **Gravel and soil are blue-grey.** The speckled ground colour is cold. Real dry soil under July grass: (≈0.18,0.13,0.08) with dead straw, not blue gravel.
3. **Geranium is solid flat orange-red.** Add petal lightness variance, a few spent flowers, leaf darkening at the edges, and yellowed leaves. Reduce saturation ~20%.
4. **The sandstone wall has uniform small blocks with clean edges.** Vary block size ±40%, add chipped corners, mortar gaps, lichen, and a soil line at the base.
5. **The background hill is a flat ochre sheet with lollipop trees.** Add field patches, haze T≈0.5 at ~3 km, and tree clusters rather than singles. The window mullions are flat white with no paint wear or depth shadow.

## sky (`ext_sky_window_2030`)
1. **Sun is a small pale disk.** Use a real 0.53° disk with linear radiance ≥1e4 so it clips white and blooms. Add a warm aureole 10–20° wide.
2. **The HDRI baked clouds are low resolution.** The pink/orange blobs are blurred at 1440 px. Use a 16k HDRI, or procedural sky plus real cloud geometry.
3. **Flat pastel grey-pink gradient.** The zenith should be deeper and bluer, the horizon warmer, and the anti-solar side pinkish. Contrast between zenith and horizon should be ~2–3 stops.
4. **Horizon colour mismatch.** The sky horizon is pink and the terrain haze is grey-green. Haze must use the sampled horizon sky colour.
5. **Sun direction mismatch.** The sun in the sky and the shadows on the ground do not line up. The hill shows no hard low-angle shadows. Drive a sun lamp from the same direction, with direct:sky ≈ 3–5:1 and a warm 2500–3500 K colour.

## trees (`scene-ext-trees`, `ext_trees_window_2030`)
1. **Canopies are dark broccoli blobs.** Uniform dark green (≈0.02–0.04). Real canopies have a lit side, translucency (backlit leaves glow yellow-green ≈0.3) and a darker interior. Add leaf transmission.
2. **Repeated silhouettes.** The hazel and hedgerow clumps are the same shape. Use ≥5 variants, ±30% scale, random yaw.
3. **Single thin stick trunks.** Add taper, branching, trunk 25–40 cm for mature oaks, bark colour grey-brown (≈0.12,0.10,0.08).
4. **The hedgerow is a continuous band of blobs.** Add gaps, different species heights, and fence posts.
5. **Foliage edges are crisp with no distance falloff.** Past 200 m, replace geometry with a soft canopy texture and apply haze.

## Alps (visible in settlements, vineyard, meadow previews; no `scene-ext-alps` branch)
1. **Blue-purple silhouette with a vertical light-shaft streak on the peak.** Remove the streak. Real snow gets sun-lit pink/orange at this hour.
2. **Too much contrast and too dark.** At 50+ km T≈0. Contrast should be 5–15% and colour blue-grey close to the horizon colour. Add 2–3 ridge layers and snow patches.
3. **The silhouette has a flat edge with no ridge detail.** Add secondary ridges, cirque shapes, cloud-banks hanging on peaks.
4. **Peak lit uniformly.** The alpenglow should be on the west face only, with the east face blue-shadowed.
5. **Mismatch between the Alps in different previews.** Make height and position agree (Monviso ~3841 m at ~60 km).

## clouds (`scene-clouds`, `clouds_2030`)
1. **Cotton balls.** Each cloud is a union of ~20–40 identical spheres with visible round outlines. Use noise-eroded density: 3 octaves at ratio 1:3:9, so billows have sub-billows.
2. **Pure white, no tonal depth.** At sunset: lit sides orange/pink (1.0), bases cool grey-violet at 0.25–0.35 of the lit side, with a dark core.
3. **Soft/crisp edges are the same everywhere.** Real clouds are crisp on top and wispy on the sides and underside. Add edge erosion and fractus wisps.
4. **Isolated, same-size, evenly spaced.** Three or four clouds floating alone. Use layered cover (30–60%), cloud base flat at constant altitude, perspective shrink and flatten toward the horizon, haze, and cirrus above.
5. **No cast shadows or interaction.** Add cloud shadows on the terrain (10–25% darker patches), light shafts (crepuscular rays), and a sun-rim glow (silver lining).

## books and props (`scene-hero-props`: books, rug)
1. **Spines are clean, saturated and straight.** Add fade on the sun side (S −20%), rubbing at head, tail and hinges, dust on top edges, and height variation ±8%, lean ±3°.
2. **Gold tooling is matte pale lines.** Use metallic gold (≈1.0,0.77,0.34), roughness 0.3–0.4, broken by wear.
3. **Rug is saturated red with perfect flat contact.** Reduce saturation to ~0.45, add traffic wear on the path (~20% fade), 4–8 mm pile height, wrinkles, a lifted corner, and uneven fringe.
4. **Same texel pattern at every scale on weave.** The pixel-grid weave is mechanical. Add dye variation (abrash) per band, and ±5% yarn width noise.
5. **No contact shadow or dust on shelf floors.** Add AO and a dust layer under the books, and a few books leaning, with uneven spacing.

## furniture (no `scene-hero-furniture` branch; judged from room views)
1. **Desk and bookcase are plain boxes.** Add 2 mm bevels and visible grain, oil darkening at the edges, and water rings or scratches.
2. **Same wood grain pattern on every item.** Use different wood textures and UV offsets/rotations per object.
3. **Chair legs are perfectly square and straight.** Add taper, slightly rounded sections, a lean of ±1°, and joinery (pegs, gaps).
4. **No contact AO or floor dirt.** Add a dust line at the wall/floor junction and under furniture, plus floor wear.
5. **Window frame is a plain white box.** Add paint thickness, caulk lines, hardware (hinges, latch), and chipped paint at the sill.

## walls (`scene-walls`, `walls_after`)
1. **Checkerboard ceiling pattern** (top right) reads as a debug texture. Replace it with real coffer geometry and plain wood, with random grain.
2. **Plaster mottling is uniform at a single scale.** Add trowel sweeps at 30–60 cm, hairline cracks, stains under the window, and variation ±10% value.
3. **Wainscot grain is cartoon contour rings, the same on each panel.** Use real veneer, different offsets per panel, with grain 1/10 the current scale.
4. **Everything is one ochre hue** (≈0.55,0.38,0.18). Introduce colour variance: a cooler plaster tint, desaturated wood, and a visible neutral in the shadows.
5. **No skirting, switch, nails or paint line.** Add a wear line at the wainscot top, nail holes, a dust line, and soft shadow depth in the window reveal.

## lens / global (judged from the room views)
1. **Window view is exposed like the interior.** Pick one: exterior 4–6 stops above interior, so the window is a bright bloomed rectangle, or expose for the window and let the interior go dark.
2. **No veiling glare, vignette or CA.** Add 0.3–0.7 stop vignette, ≤1 px CA at corners, and glare from sun radiance.
3. **Grain is missing.** Add luminance noise σ≈1–2% (ISO 400–800), after tone mapping.
4. **Edges too crisp.** Use filter width 1.5 px.
5. **Do not defocus the exterior.** Focus at infinity for the window view (≈4 px blur at f/8 and 3 m focus, 35 mm). Blurring the village makes it a tilt-shift toy.
