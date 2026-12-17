# Photoreal Cycles shading (Blender 5.3)

Why: the study scene looked flat and its albedo was wrong. This page is the reference the audit (`scene/lookdev/audit_albedo.py`) and the fixes (`scene/lookdev/shading_fix.py`, `build.py --shading`) follow.

**Source confidence.** `[V]` = checked against the cited page in this session. `[W]` = working value from general knowledge of measured reflectance data (spectral libraries, paint/paper/wood datasheets), *not* re-verified here; treat as +-30 % until measured. Ranges are **linear** albedo (what the DiffCol pass holds), luminance = Rec.709 weights.

## 1. Albedo ranges (linear, diffuse reflectance)

Absolute limits for any non-emissive dielectric: Adobe/Substance recommend about 30-240 sRGB (0.013-0.87 linear) [W: [Adobe PBR guide](https://substance3d.adobe.com/tutorials/courses/the-pbr-guide-part-1)]; Unity's validator flags non-metals outside **50-243 sRGB** (0.032-0.90 linear) and metals below 186 sRGB [V: [Unity material validator](https://docs.unity.com/en-us/engine/6000.7/manual/materials-and-shaders/materials/troubleshooting/material-validator-validate.md)]. The audit uses the looser 0.012-0.90. Pure black (0) and pure white (1) do not exist.

| Material | Linear luminance (typical) | Typical linear RGB | Notes |
|---|---|---|---|
| Lime plaster / whitewash, fresh | 0.65-0.85 | (0.78, 0.74, 0.66) | [W] |
| Lime plaster, aged, warm wash | 0.40-0.65 | (0.64, 0.55, 0.40) | the study wall target; ochre only through tint, never below 0.35 |
| White ceiling paint, aged | 0.65-0.80 | (0.74, 0.69, 0.58) | [W] |
| Walnut, finished | 0.05-0.15 (up to 0.25 sapwood) | (0.20, 0.10, 0.045) | [W]; dark heartwood ~0.05 |
| Mid-brown wood (oak, worn desk) | 0.08-0.30 | (0.22, 0.13, 0.07) | [W] |
| Cork (board) | 0.15-0.35 | (0.42, 0.29, 0.17) | [W] |
| Paper, white | 0.70-0.88 | (0.80, 0.78, 0.72) | brightener paper reaches 0.88 [W] |
| Paper, aged / cream | 0.45-0.70 | | [W] |
| Brass (F0, polished) | 0.75-0.85 | **(0.91, 0.78, 0.42)** | from sRGB (244, 228, 173) [V: [Sceneform standard properties](https://developers.google.com/static/sceneform/develop/standard_properties.pdf)]; [Filament](https://google.github.io/filament/Materials.html) lists (0.98, 0.90, 0.59), whose colour space is ambiguous in the doc |
| Brass, tarnished | 0.30-0.55 | | metals have no diffuse: the value lives in Base Color with Metallic = 1 |
| Leather, dark brown | 0.03-0.12; tan 0.15-0.30; black 0.02-0.04 | | [W] |
| Terracotta (fired clay) | 0.25-0.40 | (0.45, 0.20, 0.12) | [W] |
| Glass | **no albedo**: Base Color white/near-white tint only, Transmission 1, IOR 1.45-1.52 | | window glass reflects ~4 % per surface; IOR 1.0 gives zero reflection |
| Fabric / wool | 0.03-0.40 | | saturated dyes: keep max channel < 0.8 [W] |

Rule of thumb: the mean of a surface sets exposure, the texture sets contrast. Fix the mean with a gain on Base Color, never by cranking exposure.

## 2. Principled BSDF v2 settings

Inputs documented in the [Blender Principled BSDF manual](https://docs.blender.org/manual/en/dev/render/shader_nodes/shader/principled.html) [V]; model from [Burley 2012](https://media.disneyanimation.com/uploads/production/publication_asset/48/asset/s2012_pbs_disney_brdf_notes_v3.pdf) and [Burley 2015](https://blogs.disneyanimation.com/technicalpapers/) (BSDF with subsurface).

- **IOR / Specular IOR Level.** Level 0.5 means IOR 1.5, F0 = 4 %. Dielectrics stay 0.3-0.6 (lime plaster ~0.3, glossy lacquer 0.5). Do not use Level to fake metal; Metallic is 0 or 1, with fractional values only on thin transition pixels (tarnish masks).
- **Roughness.** No real surface is 0 or 1. Floors/lacquer 0.3-0.5, satin wood 0.35-0.6, plaster/paper/fabric 0.75-0.95, polished brass 0.15-0.3, tarnished 0.35-0.5, window glass 0.0-0.05 with smudges. Vary it with texture (section 5): roughness variation is most of what makes reflections read as real.
- **Coat** (Weight 1 = full layer; use a mask, not 0.3 everywhere): polished walnut/varnish Coat 0.15-0.4 at Coat Roughness 0.1-0.3; leave bare wood and paper at 0.
- **Sheen**: cloth, velvet, dusty surfaces (Weight 0.2-0.6, Roughness 0.3-0.5, tint near base colour). Never on wood or metal except as a dust layer (grime.py does this).
- **Subsurface** (Weight 0 or 1 in principle; small values are an artistic blend): *paper* Weight 0.15-0.25, Radius (1, 0.7, 0.5), Scale about 3 mm; *leaves* Weight 0.3-0.5, Radius (0.5, 1, 0.3), Scale 1-3 mm (thin, translucent green; add Transmission-like back-lighting via a Translucent BSDF mix for sun-through-leaf). Skin/wax/marble: Weight 1.
- **Thin glass.** One-sided pane = thin-walled in practice: IOR 1.0 transmits cleanly but kills reflections. Use a Fresnel-weighted Glossy mix (IOR 1.5) over a clear transmission layer instead.

## 3. Bump vs normal vs displacement

Per the [Cycles displacement manual](https://docs.blender.org/manual/en/4.3/render/materials/components/displacement.html) [V]: *Bump Only* changes shading only (cheapest, no silhouette/self-shadow change); *Displacement Only* moves geometry; *Displacement and Bump* uses displacement for large forms, bump for fine detail. Manual tip: once the mesh is finely subdivided, drop the bump to save memory.

| Use | For |
|---|---|
| **Bump node** (height -> normal) | procedural micro detail, plaster trowel, pores, pin holes, fibres; world-scale `Distance` in metres (0.5-6 mm) |
| **Normal map** | baked/scanned detail where you have a map (Poly Haven / ambientCG); Strength 0.8-1.0; chain a Bump on top via its Normal input |
| **Bevel node** | 1-4 mm rounded edges on hard-edged furniture: free highlight on every edge (the single cheapest "CG-flat" cure) |
| **True displacement + adaptive subdivision** | only where silhouette or parallax matters at final distance: cobbles, rough stone, deep plaster at grazing light, rug pile in close-ups. Cycles Experimental/Adaptive: Subdivision Surface modifier with *Adaptive Subdivision*, dicing rate about 1 px (0.5 for hero close-ups), Material -> Displacement = *Displacement and Bump*, and the displacement Midlevel 0.5 with Scale in metres. Memory grows fast: set Offscreen Scale > 1, cap Max Subdivisions, and use it per object |

The study camera is 1.5-3 m from planes with fine detail under 1 mm, so bump + normal + bevel is the right default; displacement is reserved for the final GPU pass on the plaster wall and floor if grazing sun shows flat relief ([Cycles adaptive subdivision](https://docs.blender.org/manual/en/latest/render/cycles/object_settings/adaptive_subdiv.html)).

## 4. Edge wear, AO dirt, micro-roughness

Real surfaces are defined by where they differ from the clean base:

- **Edge wear**: Bevel node normal vs geometry normal (`1 - dot`) = edge mask; break it up with noise. Wood edges: paler (finish rubbed off), rougher. Painted/lacquered: base colour shows. Brass edges: polished (brighter, roughness -0.1..-0.2).
- **AO dirt**: Ambient Occlusion node (`only_local`, 5-20 cm) -> darken albedo 20-40 % toward a brown-grey, raise roughness; heavier near the floor and in corners.
- **Dust**: up-facing (world normal Z) x AO x noise -> pale, rough, a little sheen. Worked surfaces (desk, floor) get less.
- **Micro-roughness variation**: add two noise octaves (macro 1-3 m, fine 2-5 cm) to roughness, amplitude +-0.1-0.15, plus fingerprints/smudges on glass and brass. Uniform roughness is the second most common CG tell.
- **Per-object variation**: Object Info `Random` shifts texture offset, brightness (+-15 %) and hue (+-3 %) so identical boards/books differ.

Existing passes: `materials.py` (textures, trowel, tarnish), `grime.py` (dust/grime/smudge); `shading_fix.py` adds the bevel and edge wear.

## 5. Colour management: AgX and exposure

Cycles renders scene-linear; the view transform maps it to the display. AgX ([Blender colour management](https://docs.blender.org/manual/en/latest/render/color_management.html), [sobotka/AgX](https://github.com/sobotka/AgX)) compresses highlights and desaturates bright saturated areas gracefully instead of clipping. Consequences:

- Judge albedo in the DiffCol pass, never from the beauty image: AgX is deliberately low contrast, so it also looks "flat" unless the albedo and lighting have real contrast. Use a Look (Punchy / Medium-High Contrast) only after the physical values are right.
- Exposure is a camera setting: meter it so mid-grey wall (0.18) lands near display 0.45-0.5 (AgX puts 0.18 near 0.5). Do not compensate dark albedo with exposure: it makes light sources and sky clip while shadows stay muddy. In this scene, raising wall/ceiling albedo 1.6-3.7x meant dropping exposure by 0.5 EV.
- Check clipping with a false-colour view or the histogram; sun-lit plaster should peak below ~4.0 scene-linear before AgX.

## 6. Interior light-path settings

From the [Cycles light paths manual](https://docs.blender.org/manual/en/latest/render/cycles/render_settings/light_paths.html) [V as a reference, values are practice]:

- **Max bounces 12, Diffuse 8, Glossy 4-6, Transmission 8-12, Volume 0-2.** A room is lit almost entirely by indirect light (window -> floor -> wall -> ceiling): 4 total bounces, the old draft default, removes the last 30-50 % of the bounce light.
- **Caustics: off** (reflective + refractive). They only create fireflies in rooms (sun on brass, glass).
- **Clamp Indirect ~10, Direct 0.** Light tree on. Keep Filter 1.5.
- **Light portals** over windows (area light with *Portal* in the world) cut interior noise 2-5x for sky-lit rooms.
- **Denoise**: OpenImageDenoise with Albedo + Normal, Accurate prefilter; do not rely on it below ~32 spp for the final.
- **Adaptive sampling** threshold 0.01 for finals.

## 7. Why renders look "CG-flat"

1. **Wrong mean albedo**: too-dark plaster/ceiling means no bounce light, so the room has no gradient. Here plaster was 0.35 (should be ~0.55) and the ceiling 0.20 (should be ~0.7).
2. **Missing bounces**: 4 bounces in a room.
3. **Uniform roughness/specular**: no variation in reflections, no fingerprints or wear.
4. **Razor-sharp edges**: no bevels, so no edge highlights.
5. **Unrelated materials**: neighbouring woods differing 4x in lightness (clock 0.03 vs wainscot 0.14).
6. **Over-clean**: no AO dirt, dust or wear; or the opposite, uniform noise grunge everywhere.
7. **Colour pipeline**: dark albedo rescued by exposure, saturated textures at 1.0, AgX without contrast in the light.
8. **No micro-detail at the viewing scale**: texel density too low (blur), no normal/bump, no per-object variation.

## 8. Audit results (this scene, 20:30 headon2)

`python scene/lookdev/audit_albedo.py scene/out/before.blend --out scene/out/audit_before` prints per-material mean, p5/p95 and the share of pixels inside the table above, plus a false-colour image (blue = too dark, red = too bright, magenta/yellow = beyond the absolute limits, green = in range). Findings and fixes (mean linear luminance):

| Material | Before | Target | Fix |
|---|---|---|---|
| PlasterUp (upper wall, 209k px) | 0.35 | 0.56 | gain (1.38, 1.64, 2.00) |
| Plaster (lower wall) | 0.28 | 0.46 | gain ~1.6 |
| Ceiling | 0.20 | 0.69 | gain ~3.0-4.2 |
| Desk | 0.04 | 0.13 | gain ~2.7-3.7 |
| Clock case wood | 0.03 | ~0.07 | x2.2 on brown non-metal texels |
| Book_C12, Cork | 0.52, 0.34 | 0.37, 0.31 | gain 0.7, 0.9 |
| Post-its | 0.45-0.51 | 0.58-0.65 | gain ~1.25 |
| Wainscot, floor, rug, leather, brass | in range | | unchanged |

Audit false positives handled in the script: glass (DiffCol is 0 for transmissive surfaces) is skipped, metals are read from GlossCol.

Other changes: bevelled normals + edge wear on wood/brass/books, plaster roughness floor 0.8 and specular level 0.3, thin-sheet subsurface on paper, light-path settings from section 6, -0.5 EV. Before/after: `scene/previews/shading_before.png`, `scene/previews/shading_after.png` (20:30, 1440 px, 32 spp, draft CPU).

**After the fixes** (`audit_after`, `scene/previews/shading_audit_{before,after}.png`): 11 of 13 flagged materials now sit in range (PlasterUp 0.56, Ceiling 0.69, Desk 0.115, Cork 0.31, Book_C12 0.36, post-its 0.59-0.64). Still flagged: `Ink` (near-black ink, intentional) and the clock atlas (0.048 mean; the dial/enamel texels below 0.012 are the 11 % out of range; the case wood is about 1.5x brighter, short of the 0.07 target). Render time at 1440 px / 32 spp on 4 CPU cores: 6 min before, 4.4 min after.
