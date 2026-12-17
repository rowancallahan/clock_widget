# Photoreal tricks: why CG reads as a toy, and what makes it read as a photo

Scope: the Langhe study scene, 15 July, ~20:30 local (sun ~6° up), final GPU path-trace at 2880×1864.
Sources are cited from memory and were **not re-fetched** in this pass. Verify the exact numbers before quoting them. Numbers marked (≈) are rules of thumb.

## 1. Why CG reads as a miniature / toy

| Cause | Mechanism | Rule to apply here |
|---|---|---|
| **Detail density per metre** | A real surface has detail at every scale (1/f spectrum, Field 1987). CG usually stops at one or two scales, so a 10 m house looks like a 10 cm model. | Every object needs 3+ scale bands: form (m), feature (10 cm), grain (1 mm). Roofs need tile courses and ridge caps, walls need windows plus shutters, sills and drainpipes. |
| **No small clutter** | Real places are littered with antennas, chimneys, gutters, washing lines, bins, cars, ladders, stacked wood. | Village: chimneys with caps on ≥50% of roofs, dishes or antennas on ~20%, a few cars and tractors. Fields: bales, sheds, pylons, hedges. |
| **Edges too sharp/clean** | Real edges are rounded (1–3 mm bevel catches a highlight line), chipped and dirty. | Bevel every hero edge ~2 mm. Break silhouettes with noise displacement. |
| **Tilt-shift / shallow DOF** | Blur that grows with distance is the cue the visual system uses for "close and small" (Held et al. 2010; Vishwanath & Blaser 2010). | A landscape seen through a window must be sharp to infinity. Blur circle on the sensor c = f²/(N·(s−f)) for a point at infinity when focused at s. 35 mm, f/8, focus 3 m gives c≈0.052 mm, ≈4 px at 2880 px. At f/16 it is ≈2 px. Never defocus the village or hills as an "atmosphere" trick. Keep any DOF to the near interior only. |
| **Camera too high / too close for the scale** | High-angle views of roads and roofs read as a model railway. Short subject distance with a wide FOV exaggerates perspective. | Keep the horizon near the camera height. Hide the base of the village behind trees and a foreground ridge. Break road ribbons with hedges, trees and walls. |
| **Over-saturation, uniform colour** | Real surfaces have narrow gamuts (albedo S mostly <0.5) and hue drift. Toy plastic has a single saturated hue. | Keep chroma low. Vary hue ±5° and value ±15% across any large surface at the 1–10 m scale. |
| **Plastic specular** | Dielectric F0=0.04, but real surfaces carry dust, so roughness is rarely below 0.4. Smooth uniform gloss reads as plastic. | Roughness map with noise 0.4–0.8. Specular at 0.3–0.5 on foliage. No uniform clearcoat. |
| **Wrong aerial perspective** | Koschmieder: contrast C(d)=C0·exp(−σd), σ≈3.912/V. Detail, saturation and contrast must fall with distance, and the colour must go to the horizon sky colour. | V≈15–20 km on a July Po-valley evening, so σ≈0.2–0.26/km. Transmittance: 1.6 km ≈0.65–0.7, 5 km ≈0.3, 10 km ≈0.1, 20 km ≈0.01. Alps at ~50+ km are only a faint silhouette. Haze colour = sampled horizon sky colour. |
| **Wrong light ratio / flat soft light** | Low sun gives direct:sky illuminance of ~3–5:1 (≈8–10:1 at noon). Hard directional shadows and warm/cool separation (2500–3500 K sun, 8000–12000 K shade) make the scene read as large. | Use a real sun disk 0.53° across, not a pale dot. Warm lit sides, cool shadow sides. |
| **Evenly spaced or repeated instances** | The visual system detects lattice regularity instantly. | Poisson-disk with clustering, ±30% scale, random yaw, 3–5 variants minimum. Never a row at constant spacing, except real planted rows, and those still need ±5% jitter. |
| **Perfectly straight lines / perfect geometry** | Real buildings, rows and posts lean, sag and drift. | Jitter vertices (1–2 cm per metre of wall), roof ridges ±0.5° and lean on posts ±2°. |
| **Lack of wear** | Merillou & Ghazanfarpour (2008) survey: weathering is the main realism cue for man-made objects. | Dirt in creases, rain streaks under sills, faded sun side, edge rub, dust on tops. |
| **Wrong texel density** | Texture detail that is the wrong size for the object makes it look like a scale model. Magnified, blurry or tiled texture shows. | ≥ 2–4 texels/mm on hero objects. Break tiling with a macro mask at 1–5 m and 10–50 m scales. |

## 2. What makes images read as photographs

**Sensor and lens**
- **Exposure / dynamic range.** Real sensors clip at ~12–14 stops and roll off highlights softly. Windows with exterior in golden light are 4–6 stops above a lamp-lit interior.
- **Tone mapping.** Use AgX or Filmic (Blender 4.x default AgX, from Troy Sobotka's work) or ACES instead of clipping to sRGB. Hue-preserving desaturation of highlights is what keeps a sun disc white and a sky gradient orange→white without posterised bands.
- **Vignetting.** cos⁴θ natural falloff plus mechanical vignette: 0.3–0.7 stop at the corners.
- **Chromatic aberration.** Lateral CA of 0.5–1 px at the corners on a 2880 px frame. Subtle, radial.
- **Veiling glare / bloom.** Real glare is from scatter in the lens (Spencer et al. 1995, "Physically-based glare effects for digital images"; Ritschel et al. 2009). It comes from true radiance. Clip the sun to 1e4+ in linear and bloom from it, not from a threshold. A window with bright sky should lift interior blacks slightly.
- **Grain matched to ISO.** ISO 400–800 interior: luminance noise σ≈1–2% in midtones, stronger in shadows, with slight chroma noise. Add after tone mapping, scaled to luminance.
- **White balance.** Pick one illuminant (e.g. 5000–5500 K) and let the sun be warm relative to it. A lamp at 2700 K and daylight at 6500 K should not both look neutral.

**Believable imperfection**
- The "70% rule" of archviz: community lore, not a paper. The first 70% (model, light, material) is plausible, and the last 30% is imperfection: asymmetry, wear, dust, clutter, scratches, fingerprints, slight blur and noise. Treat it as a checklist, not a measurement.
- Randomness at several scales, no two similar items identical.
- Micro-detail in shadows: do not let shadow areas go to flat black or flat colour. Add normal and roughness detail and low-level bounce so dark wood still shows grain.

**Edges / anti-aliasing**
- Photos are slightly soft at the pixel level (optical low-pass filter and demosaicing), and edges carry 1–1.5 px of blur. A perfectly crisp 1 px edge from a 16–64 sample render looks CG. Use a 1.0–1.5 px Gaussian filter (Blender filter width 1.5) and render at the final res, not downsampled from sharp.

**Reference matching**
- Pick a real photo: Langhe, July, golden hour, window view. Match histogram (luma and per-channel) and colour with a Reinhard et al. 2001 "Color transfer between images" style mean/σ transfer in Lab, only for diagnosis. Fix the cause in the scene (haze, saturation, exposure), then use the transfer to check.
- Compare at the same crop scale, and compare the sky, the shadows and the far hills separately.

## 3. Per-element tricks

**Distant village (1.6 km)**
- Apply Koschmieder haze at σ≈0.22/km, so T≈0.70. Contrast of village-to-hill drops to ~70%, and saturation drops with it.
- Aggregate detail: at 1.6 km a 10 m house is ~20 px wide, so show roof colour and wall tone with only 1–2 px windows, not individual glowing squares.
- Lit windows: at 20:30 in July (sunset ~21:00) practically none are lit. Allow ≤3–5% of windows with dim 2700 K and low exposure, never bright glare.
- Roof colour range: terracotta Langhe roofs are desaturated and varied (albedo ~0.25–0.35, S ≈0.35), with moss, lichen, and darker tiles.
- Orient buildings along contours and streets, with varied heights, setbacks and gardens. Add dark cypresses (≈0.03–0.06 albedo) and trees between houses.
- Sunlit/shadowed sides carry most of the form: the sun is low, so every west-facing wall is warm and bright, east-facing walls are cool and dark.

**Hills / vegetation at distance**
- Replace noisy mid-frequency terrain textures beyond ~2 km with low-passed land-cover colour: patches of 100–400 m (vineyard stripes, woods, fields), edges mostly along contours and tracks.
- Atmospheric value ladder: each ridge ~25–40% closer to the sky colour than the one in front. Use at least 4 visible layers.
- Trees in July are green, with dark shadow side and warm highlights. Gold or orange belongs to October.
- Woods at distance: texture, not geometry, with a dark-green canopy mottled ±15% and a rough canopy edge.

**Clouds**
- Cumulus: flat base at constant altitude (~1.5–2.5 km), cauliflower tops, billows at ratio ~1:3:9. Erode the edges with 3 octaves of noise. Edges are crisp only on the lit top, soft and wispy elsewhere. Not spheres.
- Cloud colour at sunset: sun-lit sides orange/pink (relative luminance 1.0), shadow bases cool grey-violet (~0.25–0.35). Never pure white at sunset. Multi-scatter and "powder" darkening at edges (Schneider 2015, Horizon Zero Dawn; Hillaire 2015, Frostbite; Wrenninge 2012 and Kallweit et al. 2017 for multiple scattering).
- Perspective: clouds towards the horizon are smaller, flatter, closer together and hazed. Fill the sky with layered cover (30–60%) and cirrus above.
- Cloud shadows on the land (patches 10–25% darker).

**Sky near the sun**
- Sun disk 0.53°, radiance ~1e9 cd/m² (clip to white and bloom). Glow aureole: Mie forward scatter, 10–20° wide, strong haze colour shift.
- Sky luminance gradient: horizon bright and warm, zenith darker and bluer, with the anti-solar side pinkish ("Belt of Venus"). Preetham et al. 1999 and Hošek & Wilkie 2012 for the analytic sky. Bruneton & Neyret 2008 for the full atmosphere.
- Keep the sky HDRI resolution above the render's angular sampling. An 8k HDRI at ~50° FOV gives ~1100 px per 50°, which is less than 2880 px, so detail is blurry. Use a procedural sky or a 16k HDRI plus a real sun lamp.

**Interior–exterior exposure through a window**
- At golden hour the exterior is ~4–6 stops brighter than the lamp-lit interior. Real photos pick one: expose for the exterior (interior goes dark, window is detailed), or expose for the interior (window blows out to a bright, soft, bloomed rectangle). Composite or HDR-blend is the third way, with a subtle halo.
- Window glass: slight reflectance (4% per surface) plus dust and a mullion shadow on the sill. Add a tiny bit of exterior veiling glare onto the interior.
- Colour: exterior warm orange, interior shadow cool, with the lamp as the lone 2700 K source.

## 4. Perceptual science: what judges of realism actually respond to

- **Rademacher, Lengyel, Cutrell, Whitted (2001), "Measuring the Perception of Visual Realism in Images"** (EGWR). Soft shadows and surface roughness/irregularity increased perceived realism most. Number of objects and colour variety had much smaller effect. Takeaway: spend on soft shadow quality and surface irregularity first.
- **Fan et al.** on perceived photorealism (verify exact citation). Findings summarised in the literature: judgement is dominated by global image statistics (colour distribution, contrast, sharpness) and by lighting plausibility, not by geometry count.
- **Wilson / Kerr** on soft shadows and surface roughness (verify exact citation): consistent with Rademacher et al., where irregular bump and roughness and penumbra softness correlate with realism rating.
- **Lyu & Farid (2005), "How realistic is photorealistic?"**: natural photographs have statistics (wavelet coefficient distributions) that CG deviates from, mostly in the finest scales. Supports adding fine noise, grain and micro-detail.
- **Field (1987)**: natural images have a ~1/f amplitude spectrum, so CG with missing fine detail or too much mid-frequency noise (as with the terrain "waves") is detectably unnatural.
- **Held et al. (2010)** and **Vishwanath & Blaser (2010)**: blur gradients drive perceived scale. This is the quantitative basis for the miniature effect.

Ranking of what matters most, summarising the above for this scene: (1) lighting plausibility and soft shadows, (2) surface irregularity and roughness, (3) aerial perspective and tonal range, (4) fine-scale statistics (grain, micro-detail), (5) geometry count.
