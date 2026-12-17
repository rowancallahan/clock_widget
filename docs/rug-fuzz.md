# Wool pile, fuzz and the rug: how light interacts, what we render

Scope: `scene/interior/rug.py` (antique hand-knotted wool rug, 2.0 x 3.0 m). Citations are from memory of the literature and were **not** re-checked online (no DOIs verified); the benchmark numbers are measured here.

## How light behaves on a wool pile

1. **Asperity scattering** (Koenderink & Pont, "The secret of velvety skin", *Machine Vision and Applications* 14, 2003). A sparse layer of fine, forward-scattering fibres over a surface gives a bright rim that grows toward grazing angles *and* away from the light (the "velvet" or "peach fuzz" look); it is not a Fresnel effect. A diffuse BRDF plus a retro/grazing lobe approximates it.
2. **Fibre BSDFs.** Wool is a cylinder with a scaly cuticle (IOR ~1.55, high radial roughness), so the standard hair lobes apply: R, TT, TRT. Chiang, Bitterli, Tappan, Burley, "A Practical and Controllable Hair and Fur Model for Production Path Tracing" (*EGSR/CGF* 2016; Disney's model) is Cycles' *Principled Hair* "Chiang" model. Huang, Hullin, Hanika, "A Microfacet-based Hair Scattering Model" (*CGF*, EGSR 2022) is the "Huang" model added in Blender 4.0. Both need fibres as geometry (curves), one primitive per strand.
3. **Sheen.** Zeltner, Burley, Chiang, "Practical Multiple-Scattering Sheen Using Linearly Transformed Cosines" (SIGGRAPH 2022 talks) is the Principled BSDF sheen lobe in Blender 4+. It models a dense layer of fibres statistically (multiple scattering included) on a surface: no extra geometry, correct grazing brightening. Cycles' separate *Sheen BSDF* (microfibre / Ashikhmin) is the same idea with a tint of its own.
4. **Volumetric micro-flake cloth.** Jakob, Arbree, Moon, Bala, Marschner, "A Radiative Transfer Framework for Rendering Materials with Anisotropic Structure" (SIGGRAPH 2010); Zhao, Jakob, Marschner, Bala, "Building Volumetric Appearance Models of Fabric using Micro CT Imaging" (SIGGRAPH 2011); Heitz, Dupuy, Crassin, Dachsbacher, "The SGGX Microflake Distribution" (SIGGRAPH 2015). The pile is a slab of oriented flakes (SGGX: a symmetric 3x3 matrix per voxel gives anisotropy and orientation). Most faithful for velvet and carpet; needs a voxel/OpenVDB volume and a renderer with microflake phase functions. Cycles has none, so we did not use it.
5. **Shell and fin textures.** Kajiya & Kay, "Rendering Fur with Three Dimensional Textures" (SIGGRAPH 1989); Lengyel, Praun, Finkelstein, Hoppe, "Real-Time Fur over Arbitrary Surfaces" (I3D 2001): stacked offset shells (alpha-cut fibre cross-sections) plus fins at silhouettes. Real-time technique; in a path tracer the same trick is a few offset alpha-clipped shells, which costs more rays than it saves and shows banding at grazing angles. Not used.
6. **Archviz carpet practice** (practitioner knowledge, no formal source): displacement or bump from a height map for the knots + a sheen lobe on the base + optionally a sparse stray-fibre layer of hair curves ("fuzz"). Real strand carpets are reserved for hero close-ups because of the cost measured below.

## What the rug does

* **Pile mesh** (final): one vertex per 2 mm, height = knot height (dark corroded dyes lower, traffic zones worn down to 3 mm, 8 mm mean pile, bilinear between knots, 0.5 mm tuft dome), 1 mm/px bump and colour maps; waves up to 8 mm, never below the floor (asserted).
* **Wear:** traffic ellipses plus noise patches; where the pile is worn through the **warp threads** show (pale undyed wool, ~1 mm stripes in the colour and bump maps). **Selvedge:** raised cord (+1 mm) with overcast wrap stitches; kilim ends and twisted fringe unchanged.
* **Shader:** Principled BSDF (sheen weight 0.6, Zeltner lobe) mixed 30 % with a microfibre Sheen BSDF tinted by the dye, as the asperity stand-in.
* **Fuzz** (`RugFuzz`, final): 300 000 / m^2 stray fibres, 1.2-3.8 mm, thinned in worn zones, Principled Hair (Chiang, IOR 1.55, roughness 0.5, radial 0.7, coat 0.1), colour from the rug image at the root through the curve's `surface_uv_coordinate`.
* `INT_QUALITY=preview` (default): 8 mm-pitch proxy mesh, no fuzz, short fringe; objects carry `proxy=True`.

## Experiment: real fibres vs displaced pile + fuzz

`scene/interior/rug_bench.py`: a 0.56 x 0.40 m patch (14 000 knots) at the 20:30 sun elevation (5.7 deg), low grazing camera, 64 spp, CPU (4 cores), 1000x600. Memory is the RSS growth during the render (sampled every 0.1 s). `scene/previews/hero_rug_grazing.png` shows the three panels.

| variant | curves | render | vs A | extra memory | extrapolated to the full 6 m^2 rug |
|---|---|---|---|---|---|
| A displaced pile | 0 | 17.6 s | 1.0x | (baseline) | 0 |
| B pile + fuzz | 46 k | 24.6 s | 1.4x | +0.04 GB | ~1.2 GB (1.2 M curves) |
| C strand pile, 6 strands/knot + fuzz | 130 k | 67.8 s | 3.9x | +0.14 GB | ~3.8 GB (2.3 M strands) |

Rule: keep real fibres if <= 4 GB extra and <= 2x render time. **C fails the time limit** (3.9x) although memory fits, so the hero rug is **B**. C stays available (`RUG_FIBRES=1 INT_QUALITY=final`) for isolated extreme close-ups. Looks: C is dense and soft but reads as long fur unless strands are thicker/shorter (that would cost more); B keeps the knot structure and adds the grazing halo.

## Credits

Koenderink & Pont; Chiang et al.; Huang et al.; Zeltner et al.; Heitz et al.; Zhao et al.; Jakob et al.; Kajiya & Kay; Lengyel et al. (all ideas only, no code taken). Blender 5.3 Cycles (GPL) is the renderer. Spine type: Bodoni Moda (SIL OFL 1.1; Indestructible Type / Owen Earl), downloaded at run time from github.com/google/fonts into `scene/cache`, not redistributed. OFL is not on the MIT/BSD/Apache/CC0 list in the brief; it is the licence of every free Didone checked, so this is the one exception (swap `FONT_URL` in `books.py` to change it).
