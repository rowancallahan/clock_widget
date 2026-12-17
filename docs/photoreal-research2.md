# Photoreal research 2: procedural methods, perception and screen cheats

Scene: Langhe cascina study, 15 July 1974, 20:30 (sun ≈6° up), fixed 82° hfov camera, 2880×1864 macOS wallpaper, ~5 GPU-hours.

This doc does **not** repeat what is already written:
- `photoreal-tricks.md` / `photoreal-critique.md` (scene-photoreal-research): Koschmieder haze numbers, sun disc, DOF and miniature effect, clouds, per-element critiques.
- `shading.md` / `lens.md` (scene-lens): albedo ranges, AgX exposure, light-path settings, post chain (veiling glare, CA, vignette, grain).
- `details.md` (scene-details), `interior-style.md`, `coherence.md`, `realtime-overlays.md`, `loops.md`, `no-rerender-tricks.md`.

What is new here: (A) methods, with links, for things those docs only name. (B) the perception science behind which cues matter. (C) screen-only cheats: display, codec, desktop use. (D) a ranked action table.

Every citation link was checked by search on 17 Dec 2026. Claims marked **[practice]** are studio or archviz convention, not from a paper. Claims marked **[calc]** are my arithmetic.

---

## Findings in the current code (read first)

1. **The visible sky and the lighting sky are two different skies.** In `scene/exterior/sky.py`, camera and transmission rays see a Multiple Scattering sky (air 1.0, aerosol 1.0–1.6). That sky gets a zenith blue multiply, then a sunward multiply of (2.7, 0.95, 0.28), then a Hue/Saturation node with saturation `1.15 + 0.85·low`. At 20:30 that saturation is ≈1.75. All other rays (`_room_sky`) see a different sky (air 3.0, aerosol 0.3) multiplied toward (0.06, 0.28, 1.0). The result: the window shows a peach, over-saturated sky while the room and the hills are lit by a strongly blue one. This explains why the critique found "horizon pink, terrain haze grey-green". The eye checks that the illuminant matches the visible source, and that check is the core of the visual-equivalence result ([Ramanarayanan et al. 2007](https://www.cs.cornell.edu/~kb/projects/VEP)). Also, `_room_sky` uses Single Scattering at non-final quality, so previews are lit differently from finals.
2. **The visible sky is scaled by 0.03–0.10.** This keeps it from clipping, but it puts the sky 10–30× darker than the light it sends into the room. The window then cannot be 4–6 stops above the interior, as `photoreal-tricks.md` asks. Let AgX compress the sky instead, and grade it in post if needed.
3. **Codec budget.** `gpurender/README.md` estimates HEVC 10-bit at ≈17 MB for 334 frames, about 52 KB per 5.4 Mpx frame **[calc]**. At that rate the encoder will remove baked film grain and fine plaster and wood texture, and it will block the sky gradient. Grain and dither should be added after decode, in the player (see C2).
4. **Purkinje shift does not apply at 20:30.** With the sun 6° up, the sky and sunlit surfaces are thousands of cd/m², which is photopic vision. Rod intrusion only starts in the mesopic range (below a few cd/m²). Applying a blue "dusk" shift at 20:30 is physically wrong. It belongs to the 22:00 and 00:00 frames only (see B5).
5. **Perfect primitives.** `furniture.py` builds turned parts with `lathe(...)`, which gives exact circles. `details.py` adds glass rings. Exact circles, exact concentric rings and exact parallels are the strongest "made by computer" cues at a glance (B3).

---

## A. Procedural methods for photorealism

### A1. Anti-repetition texturing
- **Histogram-preserving blending** ([Heitz & Neyret 2018](https://hal.archives-ouvertes.fr/hal-01824773v1)). The method tiles the plane with a triangle or hex grid, takes 3 random offset samples of the example texture and blends them. Linear blending of 3 samples lowers the variance (contrast) by up to √3. The method avoids this by first Gaussianising the example's histogram, blending, then mapping back. The look matches the example at about 3 texture fetches per pixel.
- **Practical hex tiling** ([Mikkelsen 2022, JCGT](https://jcgt.org/published/0011/03/05/paper.pdf), [code](https://github.com/mmikk/hextile-demo)). Same 3-fetch idea, with no precomputed histogram transform. It uses a power curve on the hex weights plus random rotation, and is written with normal maps in mind. **This is the one to use in Blender shader nodes.** Build the hex grid from vector maths. Each tile gets a random offset and a rotation (keep rotation within ±15° on oriented textures such as wood grain, cotto and the rush weave). Blend with weights `w^p / Σ w^p`, with p ≈ 3–7. Normal maps must be rotated together with their UVs.
- **Scale ladder.** Repetition is spotted by periodicity at the scale where contrast sensitivity peaks (B2). Hex tiling removes the period. The 1–10 m macro variation from `photoreal-tricks.md` is still needed on top.

### A2. Weathering, wear and dirt
- **Accessibility** ([Miller 1994](https://research.adobe.com/publication/efficient-algorithms-for-local-and-global-accessibility-shading)). Dirt and tarnish collect where a probe sphere of radius r cannot reach. Cycles' AO node with "Only Local" and a radius of 2–10 mm is a usable stand-in. The physical point is that the probe radius sets the scale of the dirt. Use 2 mm for creases in carvings and 30–80 mm for room corners and the floor–skirting junction. Using one radius everywhere gives a uniform "AO grunge" look.
- **Flow-based streaks** ([Dorsey, Pedersen & Hanrahan 1996](https://graphics.stanford.edu/papers/flow)). Water particles move down the surface, pick up and deposit material, and leave washes and stains below sills, ledges and gaps. Indoors, the equivalents are a damp tide line at the foot of the north wall, streaks under the window sill on the outside face of the reveal, and soot above the lamp. A cheap version: in geometry nodes, take the down-slope direction (−Z projected onto the surface), then smear a sill or edge mask along it with a decaying noise.
- **Wear follows use, not curvature alone [practice].** Curvature masks give edge wear everywhere at the same rate. Real wear concentrates where hands, feet and objects touch. Examples: the desk front edge at forearm height, the chair seat front rail, the drawer pull surround, the clock door near the latch, and the floor path from the door to the desk. Paint one "use" mask per hero object (a few vertex-colour blobs) and multiply it with curvature.

### A3. Ecological scattering and vegetation
- **Competition and clustering.** [EcoBrush (Gain et al. 2017)](https://diglib.eg.org:443/handle/10.1111/cgf13107) and [Synthetic Silviculture (Makowski et al. 2019)](https://research.google/pubs/synthetic-silviculture-multi-scale-modeling-of-plant-ecosystems/) both generate plant distributions from simulated growth with competition for light and space. That produces self-thinning (big trees spaced apart, small ones in the gaps) and clusters along favourable terrain. Weta's Totara grew the forests for *War for the Planet of the Apes* the same way, then instanced component branches ([CGW 2017](https://www.cgw.com/Press-Center/Web-Exclusives/2017/Growing-a-CG-Forest.aspx)). Disney's Zootopia vegetation talk covers art-directable instancing at scale ([Disney 2016](https://www.disneyanimation.com/publications/art-directable-procedural-vegetation-in-disneys-zootopia/)).
- **What to take for a window view:** the rules, not the simulators. Place trees in two passes. First large trees with Poisson-disk spacing proportional to crown size. Then understorey and shrubs only where the large-tree density is below a threshold, and preferentially at canopy edges.
- **Langhe land-cover rule from the DEM [practice, local agronomy].** Vineyards go on the best-exposed S and SW slopes, the *sorì*. Woods (chestnut, oak, robinia) go on steep north-facing slopes and along drainage lines. Hazelnut orchards and meadows fill the gentle and mixed slopes. All three are computable from the real DEM: aspect, slope, and D8 flow accumulation for the drainage lines. This gives the 100–400 m patches the critique asked for, and they sit where a local would expect them.
- **Trees.** Space colonisation ([Runions et al. 2007](https://algorithmicbotany.org/papers/colonization.egwnp2007.html)) gives natural branching for near trees. L-systems ([The Algorithmic Beauty of Plants](https://algorithmicbotany.org/papers/#abop)) suit vines and grass. Beyond about 300 m only the canopy silhouette and the lit/shadow split matter.

### A4. Terrain and mid-distance land cover
- The terrain is a real DEM, so erosion simulation is not needed for landform. Stream-power erosion ([Cordonnier et al. 2016](https://diglib.eg.org/handle/10.1111/cgf12820)) is relevant only to add sub-cell detail consistent with the drainage. A typical public DEM cell is 10–30 m. At 2–5 km that is about 1–4 px, so facets and bilinear "terraces" show on lit slopes at low sun. Add gully-scale normal detail aligned with flow accumulation, not isotropic noise. Isotropic noise is what produced the "ocean waves" in the critique.
- **Low sun makes the terrain normal the main signal.** At 6° elevation, a 5° change in slope changes the irradiance by a large fraction: cos of the incidence angle goes from about sin 6° to sin 11°, which is ×1.8 **[calc]**. Smooth the DEM normals at the scale of the pixel footprint (mip the normal map by distance), otherwise sub-pixel noise aliases into sparkle and moiré.

### A5. Material micro-structure
- **Wood.** Ring structure from distance-to-pith plus a noise-warped radius, with rays (medullary flecks in oak) and pores aligned to the grain. Use the same 3D field for colour, roughness and bump so they agree. Mismatched colour and bump grain is a common tell.
- **Plaster (lime).** Three scales: trowel sweeps (30–60 cm, low-amplitude normal, slight sheen variation), aggregate (0.5–2 mm bump) and a value mottle. `details.md` already has cracks and filler patches.
- **Stone (sill) and cotto.** Cotto tiles vary in firing colour *per tile*, which is the strongest cue, plus edge chips, worn high spots at traffic, and wax build-up near the walls (darker, glossier).
- **Cloth and rush.** The rush seat is twisted cord with per-strand colour variation (green-gold to brown). The twist direction alternates per row. Fuzz: rush has none, wool rug pile does. Use the Sheen lobe for the rug.
- **Paper.** Fibre texture (bump below 0.5 mm), cockling (low-frequency waves of 1–3 mm), curl at free corners on the cork board, and thin-sheet translucency (Principled with Translucency ≈0.1–0.2, or Transmission with rough thin-wall) where the sun backlights the notes.

### A6. Material layering
Build stacks as separate Principled layers mixed by masks, not as one BSDF with a dirt colour multiplied in. A typical stack: base material → patina or oxidation (brass) → grease or polish (hand areas: lower roughness, slightly darker) → dust (up-facing, diffuse, raises albedo, raises roughness, kills specular) → water rings (roughness change *only*, no colour). Dust must **reduce** specular. A dusty top that still shows a sharp highlight reads as CG. The 2008 weathering survey cited in `photoreal-tricks.md` covers the catalogue.

### A7. Geometry detail, bevels, displacement
- Use real bevels (geometry, 0.5–2 mm) on hero silhouettes, since the Bevel shader node does not change silhouettes. Use the Bevel node for everything else. `shading.md` §3 covers bump vs normal.
- **True displacement** ([Cycles manual](https://docs.blender.org/manual/en/latest/render/materials/components/displacement.html)) only where the relief changes the silhouette or the shadow at grazing light: the cotto floor near the camera (worn tile edges, grout recess about 2–3 mm), the beam adze marks, and the rush seat. At 6° sun, grazing light makes bump-only floors look painted.
- **Contact.** Objects must touch or interpenetrate by ≤0.5 mm. A 1 mm gap under a book reads as floating when the contact shadow is missing.

### A8. Example-based and neural texture synthesis (offline)
- **Image quilting** ([Efros & Freeman 2001](https://people.eecs.berkeley.edu/~efros/research/quilting.html)) and **sliced-Wasserstein neural synthesis** ([Heitz et al. 2021](https://openaccess.thecvf.com/content/CVPR2021/html/Heitz_A_Sliced_Wasserstein_Loss_for_Neural_Texture_Synthesis_CVPR_2021_paper.html)) both make a large non-repeating texture from one CC0 scan. Synthesise once at 8k and bake it. It needs no runtime support and no shader changes.
- **Where it pays here:** the cotto floor, the rug, and the meadow ground near the window, as near-field texture from a CC0 scan. Procedural noise looks noise-like in these places, and a photo exemplar carries natural statistics (B1) for free.

### A9. Spectral rendering and glass
- Cycles is RGB. The new Blender 5 sky model uses hero-wavelength sampling internally ([release notes](https://developer.blender.org/docs/release_notes/5.0/rendering/); [Wilkie et al. 2014](https://cgg.mff.cuni.cz/~wilkie/Website/EGSR_14.html)). No dispersive glass appears in frame, so full spectral rendering gains nothing here.
- **Period glass [practice].** A 1974 cascina window may still hold older drawn sheet glass rather than float glass, and drawn glass has slight waviness. Because the exterior plate is rendered with the glass invisible to the camera, add the distortion in the composite: a low-frequency displacement of 0.5–2 px, independent per pane, plus a faint reflection of the room (4% per surface). This is a strong "real old window" cue at almost no cost.

### A10. Light and sky
- **Sky models.** Blender 5's Multiple Scattering sky replaces the single-scattering (Nishita) model as default and is notably better near sunset ([Blender 5.0 notes](https://developer.blender.org/docs/release_notes/5.0/rendering/)). The code already uses it for camera rays. The problem is the stacked grades on top of it (Finding 1). The Prague model ([Wilkie et al. 2021](https://cgg.mff.cuni.cz/publications/skymodel-2021/)) adds post-sunset radiance and finite-distance attenuation (aerial perspective), so it is the reference to compare the haze against. It is not available in Blender.
- **Hošek–Wilkie** covers only the sun above the horizon and clear skies. **Bruneton** precomputed scattering is real-time oriented. Neither offers anything over Blender 5's model for this shot.
- **Practical lamps.** For the night frames, use an IES profile ([Cycles IES node](https://docs.blender.org/manual/en/latest/render/shader_nodes/textures/ies.html)) of a fabric or opal shade: a soft up/down split with a bright rim at the shade edge. Use inverse-square falloff, no custom falloff. A lamp visible in frame must also have a slightly hotter bulb seen through the shade, and the shade's inside must be lighter than its outside.

### A11. Denoising pitfalls
- OIDN preserves texture only where the **albedo and normal guide passes** carry it. It smears detail that lives elsewhere: roughness-only variation (water rings, polish, fingerprints), texture seen through volumes (the room sunbeam), detail behind rough or dirty glass, and glossy reflections. The manual recommends at least Color + Albedo ([Denoise node](https://www.blender.org/manual/en/compositing/types/filter/denoise.html)). Prefilter "None" keeps the most detail but needs clean guide passes.
- **Recipes [practice]:**
  1. Denoise at the supersampled size, then downsample. The plate already does this (SS=2). Do the same for the interior keys, because the plaster and wood micro-texture is in the interior.
  2. Use OIDN Quality High with the Accurate prefilter.
  3. Blend 10–20% of the noisy image back in, only where `|denoised − noisy|` is within the expected noise σ. This restores lost micro-contrast and looks like grain.
  4. Denoise light groups or passes separately when glossy detail matters (the brass, the clock glass).
- **Check:** compare a 512 px crop at 100% of the denoised output against a 4× sample reference with no denoising, using [FLIP](https://github.com/NVlabs/flip). Watch the cotto, the rush seat and the book spines.

---

## B. Perception: what makes the eye accept or reject CG

### B1. Natural-image statistics
Natural images have a roughly 1/f amplitude spectrum and heavy-tailed wavelet coefficient distributions. CG departs from both, mostly at the finest scales (see `photoreal-tricks.md` §4: Field, Lyu & Farid). In practice, every surface needs energy at all scales down to the pixel, without a band that dominates. Two failure modes are common. "Clean CG" has missing fine scales. "Procedural noise" has a single dominant mid-band, which is what the terrain waves are.

**Luminance-histogram skewness also carries material meaning.** A positively skewed histogram (a few bright highlights on a darker body) reads as glossier and darker ([Motoyoshi et al. 2007](https://www.nature.com/articles/nature05724)). So the way to make varnished walnut read as varnished is sparse, sharp highlight structure, not a higher overall specular value.

### B2. Repetition and randomisation
- **Viewing geometry [calc].** The 15" MacBook Air panel has 224 ppi, so 1 px = 0.113 mm. At 55 cm, 1 px ≈ 0.71 arcmin and 1° ≈ 85 px. Contrast sensitivity peaks around 3–5 cycles/degree, which is periods of **17–28 px**. Repeats and regular patterns with periods of about 15–100 px are the most visible: tile courses, book spines, vine rows, roof tiles, panelling. Single-pixel detail (1 px CA, 1 px grain) is below acuity at that distance. It only changes perceived texture and tone. Grain must be ≥1.5–2 px in structure to read as grain.
- **How much randomisation.** The eye detects a lattice from very few repeats [practice: 3 aligned repeats are usually enough]. Jitter must be large compared with the period, roughly ≥10% of it in position or scale, plus variation in a second attribute (value ±10–15%, hue ±3–5°, rotation). Use at least 5 variants for anything seen more than 10 times (books, tiles, vines).

### B3. "Too clean / too perfect" cues
In rough order of how fast they are noticed **[practice, consistent with Rademacher et al. 2001 in `photoreal-tricks.md`]**:
1. Floating objects or missing contact shadows.
2. Exact geometric primitives: perfect circles, exact parallels, exact right angles, identical repeats.
3. Uniform roughness, meaning highlights of identical shape and size across a surface.
4. Razor edges with no bevel highlight.
5. Uniform colour across large areas.
6. Over-saturation.

Highlights are the strongest material cue. Their shape, sharpness and breakup tell the brain the surface's roughness and its micro-geometry ([Motoyoshi et al. 2007](https://www.nature.com/articles/nature05724), and the [Anderson & Kim follow-up](https://pmc.ncbi.nlm.nih.gov/articles/PMC6279370) cited there). Spend effort on roughness maps for the clock glass, brass, varnish and the window glass.

### B4. Colour constancy and white balance with mixed light
- The visual system discounts the illuminant only partly. A photograph shows the cast that the eye would partly correct, and viewers expect photos of sunset interiors to look warm. Colour-appearance models express this as a degree of adaptation D < 1 ([CIECAM02](https://en.wikipedia.org/wiki/CIECAM02)).
- **Practical rule [practice].** Set the white balance to the *skylight-plus-sun* mix of the room, about 4800–5200 K, not to the sun. Then the sun patch stays clearly warm, skylit shadows go slightly cool, and a tungsten lamp at 2700 K reads distinctly orange. This is how real photographs of such rooms look. Neutralising every source makes the room look like an evenly lit CG render.
- Physical consistency matters more than the WB choice. The visible sky colour must match the colour it casts (Finding 1).

### B5. Dusk vision (Purkinje)
Rod vision at mesopic levels shifts perception toward blue and reduces colour saturation and acuity ([Kirk & O'Brien 2011](https://www.escholarship.org/uc/item/1jn327c5)). It applies only to the 22:00 and 00:00 night frames: a blue shift, lower saturation and a slight loss of fine contrast, while keeping the lamp warm. Do not apply it at 20:30 (Finding 4).

### B6. Glare, aerial perspective, scale and atmosphere
- Glare and veiling glare are already in `lens.md`.
- **Aerial perspective as layering [matte-painting practice].** Painters exaggerate the value step between successive ridges and keep each ridge flat in value internally. The eye reads depth from those *steps*, not from the absolute haze. Physical Koschmieder haze over 1–3 km of Langhe hills gives smaller steps than a matte painter would use. This is a perceptual cheat and is acceptable: give each ridge band a slight extra contrast compression and a stronger step at the ridge line.
- **Scale cues.** Known-size objects in the exterior set the scale for everything else: a vine post (≈1.8 m), a tractor, a door, a pylon, a car. One or two at 300–800 m are worth more than more terrain detail.

### B7. Lens and camera: real vs over-done
The post chain exists (`lens.md`). The open question is strength. Effects that are noticed as *effects* read as fake. Rules of thumb [practice]:
- Vignette ≤0.5 EV at the corners.
- CA under 1.5 px at the corners. At this ppi, 1 px is invisible anyway (B2), so it is safe.
- Bloom only from true radiance, never a threshold glow on mid-tones.
- Grain visible only in flat dark areas at 100%.

**Halation** (a red-orange fringe around bright edges, from light reflected back through film) dates the image as film and fits 1974. Use it only around the window edge and the sun patch, and at very low strength.

For grain structure, physically based film grain ([Newson et al. 2017](https://ipol.im/pub/art/2017/192)) shows that grain grows in the mid-tones and has a clumped structure, not Gaussian per-pixel noise. A static grain image with 2–3 px clumps fits B2 better than per-pixel noise.

### B8. Attention and saliency in a wallpaper
- Viewers fixate near the image centre and on high-contrast, high-detail, face or text-like regions ([Judd et al. 2009](https://people.csail.mit.edu/tjudd/WherePeopleLook)). On a desktop, though, the wallpaper is mostly seen **peripherally**, around windows.
- **Peripheral vision pools statistics** over regions that grow with eccentricity ([Freeman & Simoncelli 2011](https://pmc.ncbi.nlm.nih.gov/articles/PMC3164938)). In the periphery, a texture only needs the right statistics, not the right content, so the noise-like parts of the frame can be cheaper. The fixated parts are the clock, the window, the desk and the notes. Those need real structure: correct object shapes, readable writing and true highlights.
- **All-day comfort [practice].** Low-saliency zones should sit where macOS draws chrome:
  - the menu bar strip, about the top 24–37 pt;
  - the right-hand icon column;
  - the Dock area at the bottom.

  Strong local contrast or tiny bright specks in those zones pull attention every time the eye passes. Isolated 1–3 px bright points anywhere (fireflies, pin glints, dust sparkles) read as **dead pixels or dirt on the screen**. Remove them or make them at least 4 px with a falloff.

### B9. Temporal perception for crossfades and loops
- **Change blindness.** Slow or masked changes in an unattended scene go unnoticed even when large ([Rensink et al. 1997](https://www.cs.ubc.ca/~rensink/flicker/abs.97.3a.html)). A one-minute crossfade of the sun patch is invisible *unless it produces a local motion transient or a double edge*. Motion detection, not change detection, is the risk. Sun-patch handling is already in `realtime-overlays.md` §2.
- **Global steps are the giveaway.** Exposure or white balance that jumps at a key-frame boundary is far more visible than local change, because the whole field moves at once. Interpolate exposure and WB per minute, smoothly (C1 of the table).
- **"Alive vs artificial" motion [practice, consistent with natural-scene statistics].** Natural motion has 1/f-like temporal spectra and no exact period. Any loop shorter than about 20–30 s, or any single sinusoid, reads as mechanical once noticed. Drive grass, leaves and cloud drift with the sum of 3–4 incommensurate frequencies, with amplitude in proportion to 1/f. The pendulum is the one thing that *should* be exactly periodic.

---

## C. Screen-specific and "perceptual cheat" items

1. **Display P3.** The MacBook panel is P3. A sRGB-tagged wallpaper is shown correctly but wastes the panel's gamut. A P3-tagged image ([ICC Display P3](https://color.org/chardata/rgb/DisplayP3.xalter)) with **unchanged** values would look over-saturated. If the output is P3, render with the AgX → P3 display transform in the compositor. Do not reinterpret sRGB numbers as P3. Be cautious anyway: extra saturation is the last thing this scene needs (Finding 1).
2. **Banding and codec.** Sky gradients and the dim plaster gradient band at 8 bits and block at low bitrate. Dithering before quantisation is the standard fix ([INSIDE rendering, GDC 2016](https://gdcvault.com/play/1023002/contactUs); [blue-noise dithering](https://momentsingraphics.de/BlueNoise.html)). Here the cheapest fix is to apply **static blue-noise dither plus the grain in the player shader after decode**, and remove the grain from the baked frames. The codec then spends its bits on content, and the grain stays crisp and static.
3. **Local contrast ("clarity").** Archviz and landscape photographers boost mid-frequency local contrast. Do it with an edge-aware decomposition to avoid halos: [Local Laplacian filters (Paris et al. 2011)](https://people.csail.mit.edu/sparis/publi/2011/siggraph), or base/detail separation ([Bae et al. 2006](https://people.csail.mit.edu/soonmin/photolook)). Apply it at low strength to the interior mid-tones only, masked away from the sky and the far hills (they must stay soft for aerial perspective) and from the low-saliency zones. It recovers what AgX's low-contrast curve and OIDN take away.
4. **Archviz light-mixing cheats [practice].** Use the existing light groups (`no-rerender-tricks.md` §3) as a LightMix:
   - lift the skylight group slightly, so cool shadow fill reads;
   - trim the sun patch so it does not dominate the frame;
   - add an invisible warm "bounce" card near the sun patch, which strengthens the floor-to-wall bounce;
   - add a faint rim or kicker on the clock case edge facing the window, to separate the dark walnut from the dark wall.

   All of these are biased, and all are standard in archviz stills.
5. **Darkened corners and edges.** A vignette is already there. Matte painters also darken the *top* of an interior frame (ceiling, beams) a little more than physics gives, to hold the eye in the frame. Here this also suits the menu-bar zone.
6. **Legibility of overlays.** Keep the clock dial and the cork-board notes free of high-frequency texture behind the live overlay content. The overlays need clean, mid-value backgrounds to stay readable all day.

---

## E. Detail where the eye lands: silhouettes and edges

The user's principle is to add small, detailed bits where the eye lands, and to put micro-geometry on silhouettes and visible edges rather than remeshing uniformly. The literature and industry practice support it.

- **Silhouettes carry shape.** The occluding contour is the strongest single shape cue, and a polygonal or perfectly straight outline is read at once. LOD research built whole methods on this. *Silhouette clipping* ([Sander et al. 2000](https://hhoppe.com/proj/silclip/)) renders a coarse mesh with a texture but clips it to the high-resolution silhouette, because interior detail can be faked by shading and the outline cannot. The same reasoning is why normal maps fail first at the outline.
- **Edges carry highlights.** A 0.5–2 mm bevel catches a line of specular light that separates planes (`shading.md` §7). Because the eye fixates on contours and on high-contrast transitions ([Judd et al. 2009](https://people.csail.mit.edu/tjudd/WherePeopleLook)), the edge is where detail per triangle pays most.
- **Irregular outlines [practice].** Matte painters and archviz artists break straight silhouettes: chipped stone arrises, splintered beam corners, broken plaster at the reveal, frayed paper edges, a dented clock-hood moulding. Real arrises are rarely straight over more than about 20 cm in old timber or stone.
- **How to do it procedurally.**
  1. Find silhouette-prone and visible edges from the fixed camera: edges whose two faces have opposite `dot(normal, view)` signs, plus convex edges with a dihedral angle above about 30°.
  2. Subdivide only there, in a band about 5–20 mm wide in geometry nodes.
  3. Displace with chip and splinter noise (Voronoi F1 minus F2 for conchoidal chips on stone and cotto, anisotropic stretched noise along the grain for wood splinters), masked by a use-and-exposure mask.
  4. Leave flat interiors coarse, with bump only.
  The cost is a few thousand extra faces per object, versus millions for uniform micro-displacement.
- **Targets in this frame, ordered by saliency:**
  - the window reveal and sill edge, which is backlit and so shows the silhouette against the bright exterior;
  - the clock hood and case corners;
  - the desk front edge and corners;
  - the beam undersides;
  - the cork-board frame;
  - the book head edges and the paper corners on the cork board;
  - the vine posts and the meadow wall coping outside.
- **The backlit window edge is special.** At 20:30 the sun is about 10° right of the window axis (`sun_langhe_2026-07-15.csv`: 294.85° vs the 285° window). Every object seen against the window shows its outline in silhouette. Outline irregularity therefore matters more there than anywhere else in the frame.

---

## F. Distant vegetation and terrain when blades are sub-pixel

**Geometry check [calc].** The view looks almost into the sun: the window axis is about 285°, the sun is at 295° and 5.7° up. The landscape is **backlit**. The canopy hot spot (opposition effect: the brightness surge with the sun behind the viewer, caused by shadow hiding, [Hapke et al. 1996](https://ntrs.nasa.gov/api/citations/19970021464/downloads/19970021464.pdf)) is in the anti-solar direction, behind the camera, so **do not model it**. What does matter in the forward-scatter direction:
1. We see mostly the shadowed sides of plants. Vegetation reads darker and lower in contrast than when front-lit.
2. Leaf transmission and grass sheen give bright, warm rims along canopy tops and field edges.
3. Specular glints on vine and hazel leaves merge into a soft forward lobe.

**Methods, ordered by fit for Cycles nodes:**

| Method | What it gives | Cycles route | Fit |
|---|---|---|---|
| Footprint-based procedural LOD | Removes sub-pixel noise (sparkle, moiré) by fading octaves whose period is under about 2 px | Distance from camera → pixel footprint `≈ d · (hfov/W)` (82°/2880 px ≈ 0.5 mrad, so 1 m at 2 km is 1 px) **[calc]**. Fade each noise octave by `smoothstep(2fp, fp, period)` and replace it with its mean. | **High**, nodes only |
| Normal → roughness (Toksvig / LEAN) | When bump detail is below the pixel, its slope variance must become roughness, or highlights stay too sharp and sparkle (Toksvig 2005, *JGT* 10(3), compared in [Han et al. 2007](https://www.cs.columbia.edu/cg/normalmap/normalmap.pdf); [LEAN, Olano & Baker 2010](https://userpages.cs.umbc.edu/olano/papers/lean/)) | Fade out the bump by footprint (above) and add `σ²_slope` of the removed octaves to roughness². Analytic for noise with a known amplitude. | **High**, nodes only |
| Canopy BRDF (RPV) | A semi-empirical field/canopy reflectance: amplitude × Minnaert bowl shape × Henyey–Greenstein forward/back lobe, plus a hot-spot term ([Rahman, Pinty & Verstraete 1993](https://eradiate.readthedocs.io/en/latest/rst/reference_api/generated/autosummary/eradiate.scenes.bsdfs.RPVBSDF.html); [RAMI definition](https://rami-benchmark.jrc.ec.europa.eu/_www/definition.php)) | Approximate in nodes: Diffuse plus Sheen (forward-rim lobe), plus Translucent at 10–20% for the backlit glow, weighted by `dot(view, sun)`. A true RPV needs OSL (section G). | Medium |
| SAIL-family canopy models | Physically derived turbid-medium canopy reflectance, standard in remote sensing | Overkill here. Use only to sanity-check the darkening and rim strength. | Low |
| Volumetric texture or shell grass | Gives fields and woods a soft, light-scattering edge and depth with no blades ([Neyret 1998](https://evasion.inrialpes.fr/~Fabrice.Neyret/publis/tvcg98-eng.html)) | A thin volume slab (0.5–1 m tall, Principled Volume with anisotropy ≈ +0.5) over the meadow at 50–300 m, or 3–6 stacked alpha shells. The volume costs GPU time. | Medium, at 50–300 m only |
| Impostors | Pre-rendered tree or vine cards facing the camera | The camera is fixed, so one render per species and lighting key is enough. Light them with the same sun. This suits 300 m – 2 km trees. | High (fixed camera) |
| Matte-painting practice [practice] | Distant fields are painted as value and colour patches. Texture only at field edges, a rim on the ridges facing the sun, and haze. Detail is suggested by a few hedgerows and trees, never by uniform noise. | Camera-projected painted or synthesised texture on the DEM beyond about 2 km. Since the camera never moves, projection has no parallax cost. | **High**, fixed camera |

**Top 3 for the hills:**
1. Footprint LOD with Toksvig roughness: noise octaves below 2 px fade to their mean, and their slope variance goes to roughness.
2. A backlit canopy shading term: Sheen plus Translucent weighted by sun–view alignment, giving dark faces, warm rims and no hot spot.
3. Beyond about 2 km, camera-projected land-cover patches (matte-painting style) with field-edge hedges, instead of procedural noise.

---

## G. Custom renderer work: OSL, compositor passes, Cycles patches

OSL runs on the GPU only through OptiX (since Blender 3.5). Image loading inside OSL, AO and Bevel are limited there ([3.5 notes](https://developer.blender.org/docs/release_notes/3.5/cycles/)). Test any OSL shader on the target GPU first, as `shading.md` item 4 says.

| Rank | Item | Route | Gain | Effort | Owner |
|---|---|---|---|---|---|
| 1 | Anti-aliased procedural detail | OSL `filterwidth(P)` / `aastep` to band-limit noise and grain per sample. The node-only version is the footprint LOD in F. | High: removes sparkle and moiré on terrain, vine rows, roof tiles and cotto | S (nodes) – M (OSL) | scene-ext-hills, scene-ext-vineyard (shared node group from scene-walls2) |
| 2 | Glass imperfections | Compositor: per-pane low-frequency warp of the exterior plate (0.5–2 px), dirt and smear mask, 4% room reflection. Everything stays in 2D because the plate is rendered with the glass invisible. | High: period cue on the most-viewed area | S | scene-gpu-plate2 (pane masks from scene-walls2) |
| 3 | Film halation and real aperture bokeh | Compositor: halation as a red-weighted wide blur of highlights above the AgX shoulder, added back under the highlight. Aperture-shaped bokeh only applies to defocused highlights, and the frame is nearly all in focus, so skip it unless the near desk edge is defocused. | Medium: period film cue | S | scene-gpu-plate2 |
| 4 | Canopy BRDF (RPV) for hills and vineyard | OSL closure mix with Minnaert k, HG Θ and a dot(view, sun) weight. A node approximation is in F. | Medium (node approximation gets ~80% of it) | M | scene-ext-hills |
| 5 | Dust as a scatter layer | Principled with Sheen (roughness 0.5–0.8) plus a raised albedo and a specular reduction on up-facing surfaces. A true thin-film or scattering layer needs OSL `layer()` closures or a Cycles patch, which is not worth it at this distance. | Medium on sunlit tops, the sill and the clock hood | S (nodes) | scene-details |
| 6 | Spectral sky | Blender 5's Multiple Scattering sky already uses hero wavelengths internally (A10). A spectral Cycles patch buys nothing visible here. | Low | L | – (skip) |
| 7 | Lateral CA | Already in the `lens.md` post chain. At this ppi, 1 px is below acuity (B2). | Low | done | – |

Do not patch Cycles. Every gain above is reachable with nodes, OSL on OptiX or compositor passes.

---

## D. Ranked actions

Ranked by realism gained per hour of work. Cost = render-time impact / effort. Type: **P** = physical, **C** = perceptual cheat.

| # | Action | Why | Type | Cost | Owner |
|---|---|---|---|---|---|
| 1 | Make the camera sky and the lighting sky one sky. Drop the 1.75× saturation node and the (2.7, 0.95, 0.28) sunward multiply. Keep Multiple Scattering for both and tune aerosol once. | Visible sky must match cast light (B4, Finding 1). Removes over-saturation. Fixes the blue-lit hills under a peach sky. | P | 0 / 2–4 h, then re-check exposure | scene-ext-sky |
| 2 | Remove the 0.03–0.10 camera-sky scale. Let AgX compress, and set the window's relative exposure in post. | Restores the 4–6 stop window/interior ratio and true bloom (Finding 2). | P | 0 / 1–2 h | scene-ext-sky + scene-gpu-plate2 |
| 3 | Grain and blue-noise dither in the player after decode. Remove baked grain from the frames. Grain as a static 2–3 px clumped texture, stronger in the mid-tones. | At about 52 KB/frame the codec destroys grain and bands the sky (Finding 3, C2). | C | 0 / 3–4 h | scene-gpu-plate2 (player hook in scene-loops) |
| 4 | Interior keys: denoise at SS=2 then downsample, OIDN High + Accurate, 10–20% noise-matched blend-back. Check with FLIP crops. | Plaster, wood and rush detail is lost to OIDN smearing (A11). | P/C | +interior spp ×4 px (interior is 5% of budget) / 3 h | scene-gpu-plate2 |
| 5 | Silhouette and edge micro-geometry: subdivide only a 5–20 mm band on camera-visible convex and silhouette edges, then chip (stone, cotto), splinter (beams, posts) and fray (paper). Window reveal and sill first (backlit outline). | The outline is the strongest shape cue and can't be faked by shading. The eye lands on edges (E). | P | +few k faces per object / 4–6 h | scene-walls2, scene-hero-furniture2, scene-details |
| 6 | Hex tiling (Mikkelsen) node group applied to every image and noise texture on large surfaces: cotto, plaster, beams, meadow ground, rug. | Removes periodicity in the 15–100 px band where the eye is most sensitive (A1, B2). | P | ~0 / 4–6 h | scene-walls2 (node group), reused by props2 and ext-meadow |
| 7 | Break perfect primitives: lathe parts ±0.3–1% ellipse and wobble, glass rings as partial and doubled arcs, clock dial and bob slightly dented, pins tilted ±5°. | Exact circles are a first-glance CG cue (B3, Finding 5). | P | 0 / 2–3 h | scene-hero-furniture2, scene-details |
| 8 | Roughness maps on every glossy hero surface: fingerprints and polish on the clock glass and brass, wipe marks on the window glass, water rings as roughness only. | Highlight shape and breakup is the strongest material cue (B1, B3). | P | 0 / 4 h | scene-hero-furniture2, scene-details |
| 9 | Use-driven wear masks (hands, feet, drawer, latch, traffic path) multiplied with curvature; per-radius accessibility dirt (2 mm creases, 50 mm corners). | Uniform curvature grunge reads procedural (A2). | P | 0 / 4–6 h | scene-hero-furniture2, scene-walls2 |
| 10 | Distant fields: footprint LOD (octaves under 2 px fade to mean), removed slope variance goes to roughness (Toksvig), backlit canopy term (Sheen + Translucent by sun–view alignment). No hot spot: it is behind the camera. | Sub-pixel noise sparkles. The view is backlit (F). | P | 0 / 4 h | scene-ext-hills, scene-ext-vineyard |
| 11 | DEM-driven land cover: vineyards on S/SW *sorì*, woods on steep N slopes and flow-accumulation lines, hazel and meadow between. Two-pass Poisson placement with competition. | Patterns a viewer expects from the region. Replaces noise patches (A3). | P | ~0 / 1 day | scene-ext-hills, scene-ext-vineyard |
| 12 | Ridge-band layering: extra value step at each ridge, flat value inside a band, beyond Koschmieder. | Depth read from steps (B6). Matte-painting convention. | C | 0 / 2 h | scene-aerial |
| 13 | Low-saliency zones: soften local contrast in the menu-bar strip, the right icon column and the Dock area. Despeckle isolated 1–3 px highlights everywhere. Keep dial and note backgrounds low in texture contrast behind the live overlays. | All-day comfort. Specks read as dead pixels (B8). | C | 0 / 2 h | scene-gpu-plate2 |
| 14 | White balance at about 5000 K with partial adaptation, interpolated per minute together with exposure. No per-key jumps. Output sRGB, or a true AgX → Display P3 transform; never P3-tag sRGB values. | Warm sun and cool fill read as photo (B4). Global steps are the visible temporal artefact (B9). | P/C | 0 / 2 h | scene-gpu-plate2 |
| 15 | Low-strength local-Laplacian clarity on interior mid-tones, masked off the sky, hills and low-saliency zones. | Recovers micro-contrast lost to AgX and OIDN (C3). | C | 0 / 3 h | scene-gpu-plate2 |
| 16 | Beyond about 2 km: camera-projected land-cover patches (matte-painting style) with field-edge hedges; impostor cards for 300 m – 2 km trees. | Fixed camera makes projection free. Patches read as land, noise reads as noise (F). | C | −render time / 1 day | scene-ext-hills |
| 17 | Halation (window edge, sun patch only) and per-pane glass warp in the compositor. No bokeh (frame nearly all in focus). | Period film and glass cues at no render cost (G). | C | 0 / 3 h | scene-gpu-plate2 |
| 18 | Contact audit: every object touching or ≤0.5 mm interpenetrating. Books, rug, chair feet, clock base, pot. Script-check gaps. | Floating objects are the top "fake" cue (B3, A7). | P | 0 / 2 h | scene-hero-props2, scene-hero-furniture2 |
| 19 | True displacement on the near cotto floor (grout recess, worn edges), beam adze marks and the rush seat. Bump elsewhere. | 6° sun is grazing: bump-only reads painted (A7). | P | +5–15% interior time / 4 h | scene-walls2, scene-hero-furniture2 |
| 20 | Per-tile cotto firing colour, wax build-up at the walls, traffic dulling. Synthesised from one CC0 scan (quilting or SW synthesis) if procedural looks noisy. | Natural statistics in the largest near surface (A5, A8). | P | 0 / 4 h | scene-walls2 |
| 21 | Layered materials: dust reduces specular and raises roughness, grease lowers roughness, patina on brass. Dust must kill highlights. | A dusty top with a sharp highlight reads CG (A6). | P | 0 / 3 h | scene-details |
| 22 | LightMix: skylight +, sun patch trim, warm bounce card, kicker on the clock edge. | Archviz separation and fill (C4). | C | 0 (light groups exist) / 2 h | scene-gpu-plate2 |
| 23 | Gully-aligned sub-DEM normal detail, normals pre-filtered by distance. | Kills faceting and moiré at low sun (A4). | P | 0 / 4 h | scene-ext-hills |
| 24 | One or two scale anchors at 300–800 m (tractor, pylon, farm car, vine posts readable). | Fixes the size of the landscape (B6). | P | small / 2 h | scene-ext-vineyard, scene-ext-meadow |
| 25 | Paper: cockling, corner curl, fibre bump, backlit translucency on the cork-board notes. | Paper is fixated (notes overlay). Flat cards read CG (A5). | P | 0 / 2 h | scene-details |
| 26 | Meadow: clumped placement, 20–40% dry or brown stems in July, seed heads catching backlight. | Uniform green comb (A3). | P | small / 3 h | scene-ext-meadow |
| 27 | Loop motion driven by 3–4 incommensurate frequencies with 1/f amplitudes. No loop period under 30 s except the pendulum. | Exact periods read mechanical (B9). | C | 0 / 2 h | scene-loops |
| 28 | Night frames only: mesopic shift (blue, desaturate, slight blur), lamp IES profile, bulb visible hotter through the shade. | Purkinje shift is correct only at night (B5, A10). | P | 0 / 3 h | scene-gpu-plate2, scene-details |

**What we are doing wrong now (summary):** stacked sky grades (over-saturated, and a mismatched lighting sky). A camera sky scaled 10–30× down. Grain baked into a 52 KB/frame movie. Exact lathe circles and glass rings. Straight, unbroken silhouettes on backlit edges. Interior denoised at final size. Curvature-only wear. Noise-driven land cover with no ecology.

**Not recommended:**
- Spectral rendering: no visible dispersion in frame.
- Hošek–Wilkie or Bruneton skies: Blender 5's multiple-scattering sky is at least as good here.
- Erosion simulation on the real DEM.
- Generative interpolation between frames (`realtime-overlays.md` already rejects it).
- Purkinje shift at 20:30.
- A canopy hot spot (opposition effect): the view is backlit, so it is behind the camera.
- Patching Cycles: nodes, OSL on OptiX and compositor passes cover every gain in G.
