# Grime v2: one light wear layer

`python scene/build.py --quality draft --hero --materials --grime [GRIME]` -> `lookdev/grime.py: apply(scene, strength=GRIME)`.
`GRIME` (0..1, bare `--grime` = 0.35) is the single global knob; every mask is multiplied by it. 0.35 is only readable up close or in raking light.
Replaces v1 (dust/grime/smudge). With `--grime` on, `build.finish_materials` zeroes `grunge()` dirt/dust (it keeps only roughness/specular breakup), so nothing is applied twice.
Brass fingerprints from `lookdev/materials.py` are separate (high-frequency) and are not repeated here: v2 only adds roughness prints on glass, varnish, brass handles.

One node group `Grime_v2` is inserted in front of Base Color / Roughness / Coat / Sheen / Metallic of every interior Principled BSDF (`GrimeV2` node; asserts no double wiring).
Per-object variation comes from Object Info Random.

| mask | driver | effect |
|---|---|---|
| dust | normal Z (up-facing) x two-octave noise x (1 - touch*noise) | paler, rougher, sheen, less coat/metal |
| cavity | AO (outside, 6 cm) x noise | darker albedo |
| edge | AO "inside" (1.2 cm) = convex edges x fine noise | lighter, glossier, less coat (rubbed paint/varnish) |
| finger | voronoi blobs gated by per-cell hash, concentric ridges, smear noise | roughness on glass, brass, varnish |
| rings | thin voronoi circles on up-facing surfaces | darker, glossier ring (cups) |
| fade | up-facing x proximity to the window wall x noise | desaturate and lighten (sun fading) |

Per-material gains (`KIND` in grime.py): dust gain, touch (handles, desk, brass), fingerprint gain, rings (desk only).
Exterior, sky, bulbs, ink and note ink are skipped.
