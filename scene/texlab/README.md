# texlab — computed surface-wear maps

numpy/scipy generators that turn physical wear (scratches, touch, dust, fingerprints, stains, crazing) into **map sets** a
shader can read: the wear changes *how light reflects* (roughness, normal, coat, anisotropy, specular), not polygons.
Consumer: the "grime v2" node group. Everything is deterministic (`seed`, names → SHA-256 → numpy `Generator`).

```
pip install numpy scipy pillow        # bpy==5.3.1 only for demo.py / export_meshes.py
python scene/texlab/make.py           # draft: <=2048 px, ~3 min total. --final: up to 8192 px. --only NAME, --force, --seed N
python scene/texlab/demo.py           # scene/previews/texlab_{brass,glass,board}.png  (left: plain, right: texlab maps)
```
Cache: `scene/texlab/out/<name>/` (gitignored). A target is rebuilt only if its parameters, resolution, seed or any texlab `*.py` changed.
Resolution per target = next pow2 of `screen_px * pack` (final-frame pixels of the longest extent x UV-atlas dilution), clamped 256..max-res;
hero surfaces reach 8192 with `--final` (≈8 GB RAM per 8k map set). Features that the texel size cannot resolve are skipped with a printed
note (craquelure) or band-limited by construction (scratches, fingerprints), never silently aliased.

## Map set  `<name>_<map>.png`, `<name>.json`
All PNGs are **16-bit**, linear, load as **Non-Color** (no sRGB transfer). `<name>.json` holds `size_m`, `texel_um`, `tileable`, `ranges`.
Delta maps are neutral at 0.5: `delta = (v - 0.5) * 2 * RANGE` with RANGE = rough 0.5, spec 0.5, color 0.25, height 100 um.

| file | channels | meaning | grime v2 wiring |
|---|---|---|---|
| `_normal` | RGB | tangent-space normal, **OpenGL (+Y up)**, slopes physical (um/um), from `_height` | Normal Map node (strength 1) → Principled Normal (Bump/Coat Normal combine if the base has its own) |
| `_height` | grey | signed groove(-)/film(+) depth, ±100 um | optional: true displacement/bump; already baked into `_normal` |
| `_rough` | grey | roughness delta | `Roughness = clamp(base + delta, 0, 1)` |
| `_spec` | grey | specular delta | `Specular IOR Level = clamp(0.5 + delta, 0, 1)` |
| `_color` | RGB | albedo delta (linear) | `Base Color = max(base + delta, 0)` (colour mix at weight 1) |
| `_coat` | grey 0..1 | oily / lacquer film mask (low-roughness) | `Coat Weight = mask`, `Coat Roughness ~0.03` (glass: weight ×0.6, roughness 0) |
| `_aniso` | RGB | **RG = strength·(cos 2θ, sin 2θ)** encoded `0.5+0.5x`, **B = strength 0..1** | `Anisotropic = B`; rotation: `θ = ½·atan2(2G−1, 2R−1)`; Tangent from UV tangent node (UV map `UVMap`) |
| `_aniso_rot` | grey | `θ/2π`, θ∈[0,π) streak angle in UV space (x = U) | `Anisotropic Rotation` (direct; do NOT filter across the wrap, use `_aniso` RG if mip-filtering matters) |
| `_dust` | grey 0..1 | settled dust, 0..1 = 0..200 um (`dust_max_um`) | already folded into rough/spec/color; use as mask to drive a sheen/fuzz layer: `Sheen Weight = dust*0.5` |

Doubled-angle encoding makes the direction filter-safe (θ and θ+π are the same streak). Layers from different generators are merged in
`MapSet.add` (height/rough/spec/color additive, coat/dust screen-union, aniso vector sum clipped to unit length), so a set is already the
*sum* of everything listed for that target in `targets.py`/`pipeline.py`. `demo.py:wire()` is a working reference of the wiring above.

Per-object sets use the object's UVs (square 0..1, uniform texel density, non-overlapping; `texel_um` in the json is physical).
`tile_*` sets are tileable (10 cm, wrap-safe) for use via object/generated coords at `scale = 1/0.1 m`.

## Generators
| module | what | physical basis |
|---|---|---|
| `scratches.py` | random-walk + cubic-Bezier scratches, circular polishing swirls, dominant direction + spread | V-grooves 5-50 um wide, depth = ratio·width; groove **volume** conserved when rasterised → sub-texel scratches become shallower/softer, never aliased; direction map for anisotropic streaks |
| `touch.py` | hotspot (point/segment) → heat via distance, facing test, numpy raycast occlusion; polish core + grime halo; per-vertex heat too | rubbed cores lose micro-roughness; dirt/oil collects just outside the rub zone |
| `dust.py` | gravity settling × cosine-ray sky exposure (numpy raycast), edge brushing, wipe masks/strokes, clumping | up-facing open ≈1, walls ≈0.28, undersides 0; `rough += .55d, spec -= .5d, colour += .05d` |
| `fingerprints.py` | ridge = ½+½cos 2πφ, φ = whorl/arch/loop + minutiae as unit phase dislocations; pressure envelope, sparse placement (optionally ∝ a heat map) | 0.5 mm pitch, ~14×18 mm; oil lowers roughness on brass; band-limited if pitch < 4 texels |
| `stains.py` | coffee-ring water ring, sun-fade dose map | rim pile-up profile, pinned wobbly edge; dose = n·sun · exp(−depth/L) |
| `crazing.py` | Voronoi crack network with dropped edges + propagation sim (random-walk cracks stopping at T-junctions, stress shadow); `varnish` (hairline V) and `leather` (soft, stretched) presets | F2−F1 border distance, domain-warped |
| `bake.py` | UV rasteriser (pos/normal), Möller–Trumbore numpy raycast, island padding, box proxy mesh, `uv_of_point` | fields are evaluated at ≤256² on the surface, upsampled bilinearly, padded into islands |

Real geometry: `export_meshes.py` (run inside Blender) writes `out/meshes/<target>.npz`; `make.py` prefers it to the proxy box.
Hotspots in `targets.py` are bbox-normalised so they carry over. `screen_px` values there are estimates, refine from the camera solve.

## Credits / licences
All code is original (MIT with the repo). Methods credited in file headers: Möller & Trumbore 1997 (ray–triangle), Worley 1996 (cellular F1/F2),
Deegan et al. 1997 (coffee-ring), Larkin & Fletcher 2007 (fingerprint phase model). Papers are cited for the idea only; no code or data adapted.

## Limits (be aware)
- Touch/dust fields use Euclidean (not geodesic) distance and per-island UV edges (box proxies: true geometric edges; real meshes: UV seams ≈ edges only if unwrapped that way).
- 8k hero sets are memory-hungry (float32 accumulators); lower `--max-res` or split the object UVs.
- Craquelure needs cells ≥ 6 texels: at draft res large surfaces (desk) skip it (printed).

## Procedural shader versions: `nodes.py` (resolution-independent)
Blender node groups generated in Python (no images, no UVs): fed a **position in metres** (Geometry > Position, or Texture Coordinate > Object), every `Scale`
is features/metre, so detail stays sharp at any zoom and is stable per world/object. Import:
```python
import sys; sys.path.insert(0, "scene/texlab"); import nodes
n = nodes.instance(nt, "TL_WoodPores", geometry.outputs["Position"], Scale=900.0)   # builds the group on first use
nodes.hook(nt, bsdf, n, rough=1.0, bump=0.3)       # Height->Bump->Normal (chains an existing Normal link), Roughness += delta (clamped)
```
Outputs on all groups: `Height` (0..1, 0.5 flat → Bump), `Roughness` (delta), `Mask`. Extras: `Color` (multiply factor, 1 = unchanged) on DustCrevice/WoodPores/PaperFibre; `Tangent`+`Anisotropy` on MicroScratches.

| group | inputs (besides Vector) | notes |
|---|---|---|
| `TL_MicroScratches` | Scale 600, Density, Width, Direction, Spread, Strength | 3 stretched-noise ridge layers; `Tangent`=Direction → Principled Tangent, `Anisotropy` → Anisotropic |
| `TL_DustCrevice` | Scale, Amount, CreviceDistance | up-facing (world normal Z) × AO crevice weighting (Cycles AO node, needs Cycles; EEVEE approximates) × clumping |
| `TL_Fingerprint` | Scale 55, RidgesPerPrint, Sparsity, Strength | one candidate print per Voronoi cell, random rotation/existence, ridge sine + warp; Roughness delta is negative (oil) |
| `TL_WoodPores` | Scale, Grain, Density, RingScale | slit pores along `Grain`, earlywood/latewood rings |
| `TL_LeatherGrain` | Scale, Depth, Wear | pebble creases (Voronoi edge) + wrinkles; rubbed tops smoother |
| `TL_PlasterTrowel` | Scale, Strength | per-cell stroke direction, lap ridges, mottling |
| `TL_PaperFibre` | Scale, Density, Strength | 4 orientations of fine stretched noise + cloudy formation |
| `TL_StonePitting` | Scale, Density, Depth | two pit size classes (Voronoi radius threshold) + fine grain |

`python scene/texlab/nodes_demo.py` renders `scene/previews/texlab_nodes.png` (each group at 1× and 6× zoom, left/right pairs, row-major in the order above).
**Honest status:** all eight build and render under Blender 5.3 (bpy). Scratches, wood, leather, plaster, paper and pitting read as intended; they are first-pass looks,
not tuned against references. `TL_Fingerprint` is the weakest: at the demo's sample count its ridges are barely resolved (needs a close camera, Scale ≈ 40 and Sparsity ≈ 0).
`TL_DustCrevice` is only meaningful on curved/occluded geometry (flat plane shows just the clump noise). The plaster 'Wave' bands show a cell-border discontinuity.
