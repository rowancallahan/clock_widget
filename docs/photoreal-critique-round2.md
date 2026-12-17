# Photoreal critique, round 2 (17 Dec 2026, ~06:30 UTC)

Previews read: scene-aerial (`aerial_win_2030_after`, `live_room_2030_on_1440`), scene-ext-settlements (`village_crop4x_2030`), scene-ext-trees2 (`window_2030_stack`), scene-ext-alps (`ext_alps_stack_2030`), scene-ext-clouds (`hybrid_2030_window`), scene-ext-vineyard (`live_vineyard_2_2030`), scene-hero-props2 (`live_books_5`), scene-hero-furniture2 (`live_desk_6`), scene-walls2 (`live_beams_rake_2`).

**Status of the aerial task.** `scene/exterior/aerial.py` and `origin/scene-aerial` already exist from another session, including before/after at 15:00 and 20:30 and the T(d) asserts. I did not duplicate them and could not render here (no Blender or GPU). Differences from the manager's brief: that branch removed the +1 stop exterior gain on purpose, and it uses V=25 km at 20:30 (T(10 km, down to the plain) in [0.2, 0.4]) rather than V≈18 km.

## Window view, merged stack (scene-aerial)
1. The Po plain reads as a flat milky sea: perfectly flat horizon at y≈365/841, no field pattern. Fade the land-cover patches out with distance but keep 100–400 m field geometry visible to ~15 km, add a low-contrast river/canal glint and 2–3 haze-separated ridge bands.
2. Vertical dark streaks in the Alps haze (x≈380 and 510 of 1300). Same band as the "unexplained vertical band" in the hills notes. Likely coincident volume faces or the breakup noise stretched along the view direction: the noise must be 3D, not a function of azimuth.
3. Dots of equal size and density across glass and sky read as rain or noise. Real window dirt is clustered at the frame edges and lower pane, with a few larger spots. Vary radius 0.3–2 mm, ×3 density near the bottom.
4. Geranium is poster-coral (≈0.95,0.45,0.4), saturation ~0.55, with lotus-disc leaves. Cut saturation to ~0.35, make leaves scalloped with dark zones, add buds and spent blooms.
5. Vineyard canopy is lime-green (≈0.45,0.65,0.2) against dark hills. Shift to ≈0.15,0.28,0.08, with the warm sun only on the lit edge.

## settlements (village crop at 1.6 km)
1. All walls are one pastel pink-beige and all roofs one salmon, with no value drift between houses. Vary wall hue ±8°, value ±20%, roof S 0.25–0.4.
2. No chimneys or antennas visible at 4x, so the skyline is smooth. Add chimneys on ≥50% of roofs (0.5×0.5×1 m caps) and a few dishes.
3. Rooflines form one terrace with similar heights. Add 2–3 stepped heights and a few gaps with trees.
4. The slope behind has a painterly smear with white streaks (the orthophoto grade). Remove the bright strips (value ≤ the surrounding field +10%).
5. Cypresses are gone from the crop. Restore 5–10 dark (albedo 0.04) cypresses along the road and the cemetery.

## trees2
1. The cedar's needle clumps are flat dark planes with a regular horizontal tier pattern. Add droop, sub-branches, gaps and lit tips (warm).
2. Window glass shows the cedar in front of the sky but with no atmospheric tint: fine for near, but the dark mass is too uniform (≈0.02). Add translucency and sky bounce, with value 0.04–0.08.
3. Vineyard canopy under it has arched white objects at left (look like hoop tunnels). Remove or replace with posts and wire.
4. Tree trunk is a straight vertical cylinder. Add lean ±3°, taper, bark texture and flare at the base.
5. Same hedge canopy texture on every bush. Use ≥4 foliage variants.

## alps
1. The range is a single flat mauve cut-out with a hard lower edge against the haze. Fade the base into the horizon band over ≥1° and add 2 ridge layers.
2. Monviso reads as a small sharp pyramid, correct, but snow is grey. At 20:30 the west faces should be pink-orange (≈1.0,0.7,0.55) at 20–40% of the sky luminance.
3. Contrast between ridges is uniform. Separate by 8–12% per layer.
4. The shape repeats at the right edge (same notch pattern). Offset the second tile ≥8° or mirror and noise it.
5. The vertical streaks (see above) sit on the range.

## clouds (hybrid)
1. Billows are now much better, but one lone cloud with a flat sphere-cluster silhouette still floats in empty sky. Add a field: 5–12 clouds, base at constant altitude, size ∝ 1/d.
2. Underside is neutral grey. Make it cool violet-grey with warm rim and sunlit orange top.
3. Wispy stratus in the upper pane is fine but too uniform. Add gaps.
4. The distant hills are a flat orange cut-out (≈1.0,0.7,0.4) with no ridge detail. Use the aerial haze colour, with 2 layers.
5. Vineyard rows are still the old dark slabs, which leaves this branch inconsistent with the vineyard.

## vineyard
1. The first row is now textured, but the posts are perfectly straight, equal height and the same pale grey. Add ±2° lean, height ±5 cm, weathered brown.
2. Canopy is uniform lime and continuous. Add gaps, shoots and a dark understorey.
3. The cordon and bunches are invisible at this distance (correct), but the ground between the rows is bare brown with uniform dots. Add grass strips.
4. Rows converge in perfectly parallel lines. Curve them with the terrain, ±0.5° wobble.
5. A hard bright strip at the horizon of the rows (haze edge). Feather over 100 m.

## books and props
1. Spines are better but all share the same saturation and gloss. Fade ±15% by shelf position (sun side), add cracked hinges and scuffs at the head and tail caps.
2. Page-block tops are flat beige with no dust. Add dust (value +10%) and uneven edge.
3. All books stand perfectly vertical with even spacing. Lean ±3°, gaps 0–15 mm, and at least one stack lying flat.
4. Gold lines are right but identical per book. Break them with wear.
5. The shelf board has no contact dirt or shadow gradient. Add AO and a worn front edge.

## furniture (desk)
1. Wood grain is blurred and smeared, with an anisotropic streak and cloud-like blotches. Use a sharper fine grain (≥3 texels/mm) and a cathedral pattern.
2. Pencils, matches and pens are clean and parallel. Scatter at random angles, add one worn pencil.
3. The paper edge is a clean line with no curl. Add 1–2 mm lift and a shadow gradient.
4. The ring mark is a good idea but too regular. Make it elliptical and partial.
5. No dust or scratches. Add micro-scratches at 10–30 mm, anisotropic along grain.

## walls (beams and ceiling)
1. Beam mottling is the same dark blotch pattern repeated. Use real adze marks and checking (splits) along the grain, with a different texture per beam.
2. Ceiling boards are perfectly parallel, same width and same colour. Vary width ±15%, tone ±10%, gaps 1–4 mm, and add nail heads.
3. The ceiling is near black (≈0.02), losing texture. Raise bounce so shadow-side detail reads at 0.05–0.1.
4. Wire and insulators are clean. Add dust and cobweb at junctions.
5. Wall–beam junction is too clean. Add a plaster crack and a soot or shadow line.

## room overall (live_room_2030_on_1440)
1. Interior is dark at the top and corners. This is good for contrast, but beams and ceiling vanish. Lift the shadow floor by ~0.5 stop.
2. The lamp shade is mint-green plastic and clashes. Use warm opal glass or brass.
3. Rug is nearly black at this exposure and its pattern is lost.
4. Left wall has a plain sill with nothing on it. Add small clutter.
5. Window shutters and frame are the strongest elements. Keep and match the rest to them.
