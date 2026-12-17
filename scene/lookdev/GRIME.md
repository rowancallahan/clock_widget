# Surface wear (dust, grime, smudges)

`python scene/build.py --quality draft --grime [strength]` calls `lookdev/grime.py: apply(scene, strength=1.0, seed=7)`.
Crops: `python scene/lookdev/grime_crops.py <scene.blend> <out_prefix>`.

## Method
- **Dust** = world-normal Z (up-facing) x local AO (dust slightly heavier in sheltered spots) x two-octave noise breakup.
  Pale albedo (mix <= 0.4), roughness pulled toward 0.9, Sheen Weight +0.5, metallic reduced up to 50 %. Desk/floor/rug x0.6.
- **Grime** = 1 - AO ("Only Local", 0.1 m) remapped, x broad noise; albedo darkened by <= 0.4.
- **Smudge** = vertically stretched noise x fine noise; adds roughness: +0.08 on glass, +0.25 on brass.
- All noise is 4D with the seed as W, so output is reproducible. Pointiness was not used: the scene meshes are low-poly boxes.

## Sources
- Blender manual, Ambient Occlusion node (Only Local, weathering in corners): https://docs.blender.org/manual/en/dev/render/shader_nodes/input/ao.html
- Substance 3D Designer Dust generator (dust in occluded areas facing up, from AO + world-space normals): https://helpx.adobe.com/substance-3d-designer/substance-compositing-graphs/nodes-reference-for-substance-compositing-graphs/node-library/mesh-based-generators/mask-generators/dust.html
- Substance 3D Painter Dirt generator (curvature + AO + world normal): https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/effects/generators/dirt
- Substance 3D Painter Metal Edge Wear (edge wear reference, not implemented): https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/effects/generators/metal-edge-wear
- BlenderNation, procedural dust material for Cycles (up-facing normal mask): https://www.blendernation.com/2015/03/18/download-cycles-procedural-dust-material/

## Draft render times (CPU, 640x400, 12 samples, 15:00)
| crop | before | after |
|---|---|---|
| desk | 9.4 s | 15.3 s |
| sill | 7.1 s | 10.2 s |
| hood | 9.0 s | 14.2 s |
