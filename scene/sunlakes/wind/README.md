# Reed wind simulation (Sun Lakes)

Simulates the reed band (phragmites, cattail, broken culms; hanging willow twigs as a stretch) in a gusty breeze and bakes a short loop
that tiles in time. CPU prototype in numpy; the same kernel runs on CuPy (`bake_gpu.py`, not run here).

| file | what |
|---|---|
| `reedsim.py` | the model: stem table -> rods, the periodic wind field, the time stepper (array code on `xp`) |
| `bake.py` | CPU entry point: simulate, close the loop, measure the seam, write the bake |
| `bake_band.py` | the whole band from `veg_reeds.export_stems` on the CPU: 4 processes, merged; lodged culms (> 50 deg) stay still |
| `bake_gpu.py` | the same on CuPy, for a production bake (untested: no GPU allowed in this session) |
| `apply.py` | apply a bake to vertices (compact formula, full rod deformation, `.pc2` writer) |
| `preview.py` | GIFs and plots in `out/wind/` |

```
P=/tmp/claude-0/s/219103107253/scratchpad/layout_venv/bin/python      # needs numpy, scipy, PIL; matplotlib for preview.py
cd scene/sunlakes/wind
$P bake.py --synthetic 2000 --season july      # 16 s loop, 30 fps, 2000 stems: about 2 min on one core
$P bake.py --synthetic 2000 --season photo
$P bake.py --seamstudy                         # seam error against warm-up length
$P bake.py --twigs 400                         # hanging willow twigs
$P bake.py --stems <export_stems npz>          # the real band, from veg_reeds.export_stems()
$P preview.py reed_loop_july
```

## Model

**Rod.** Each stem is a chain of 8 rigid segments clamped at its pivot along the instance's lean. The coordinates are the horizontal
components (u, v) of each segment's unit direction, so the rod cannot stretch and there is no constraint solve. Twist is ignored.
Mass is lumped at the nodes (culm + leaves + seed head). Bending springs between segments have k = EI / l, with EI falling as
(diameter)^4 to the tip. The equations are the exact multibody ones for that chain (full 16 x 16 mass matrix per stem, centripetal
term, gravity), stepped at 240 Hz with the bending stiffness and material damping implicit. Formulae: docstring of `reedsim.py`.

**Forces.** Gravity; aerodynamic drag 1/2 rho CdA |U_n| U_n on each node, from the wind relative to the moving node, normal to the
segment (so the air also damps the motion); a cheap neighbour term that pulls each node towards the mean velocity and displacement
of the same node on the 6 nearest stems (rate 3 /s and 6 /s^2, stronger near the top). There is no collision.

**Wind.** U(x, y, z, t) = prof(z) (U_mean + u'(x, y, t)).
- Mean: 3.5 m/s at reed height (2 m), within the 2-5 m/s asked for. Direction 200 deg in the CGF, the default of veg_reeds' analytic wind.
- Gusts: along-wind and cross-wind components, each a sum of 288 travelling plane waves. Amplitudes follow the Kaimal surface-layer
  spectra at 2 m (u* = 0.33 m/s from a log profile with z0 = 0.03 m). The streamwise wavenumber is omega / U (frozen turbulence
  carried by the mean wind), so gust fronts cross the band at 3.5 m/s. Cross-wind wavenumbers are drawn so that the lateral
  coherence is the Davenport form exp(-6 f dy / U).
- `gust` = 1.5 scales the amplitudes: sigma_u = 0.88 m/s, sigma_v = 0.71 m/s (turbulence intensity 25 %). The neutral Kaimal total
  would be 0.73 and 0.55 m/s; the extra stands for a convective July afternoon and for the energy below 1 / T that a periodic
  field cannot hold. This is a look parameter, not a measured value.
- Profile: exp(2 (z / h_c - 1)) inside the canopy (h_c = 85th percentile of stem height), logarithmic above it.

**Parameters** (`reedsim.KINDS`; all per kind and season, scaled with stem height, EI also times the stem's `stiff` attribute):

| kind | season | base dia. | E | leaves kg/m | leaf drag width | head mass, CdA | damping | median f1 |
|---|---|---|---|---|---|---|---|---|
| phragmites (hollow) | july | 9 mm | 5 GPa | 0.010 | 22 mm | 3 g, 0.008 m2 | 0.04 | 0.78 Hz |
| phragmites | photo (dry) | 9 mm | 9 GPa | 0.003 | 15 mm | 1.5 g, 0.006 m2 | 0.025 | 1.66 Hz |
| cattail clump + spike | july | 12 mm | 1 GPa | 0.030 | 60 mm | 20 g, 0.004 m2 | 0.06 | 0.81 Hz |
| cattail | photo | 12 mm | 1.5 GPa | 0.008 | 35 mm | 8 g, 0.004 m2 | 0.04 | 1.52 Hz |
| broken phragmites | both | as phragmites, no plume | | | | | | 1.15 / 2.14 Hz |
| willow twig (hangs) | july | 3 mm | 3 GPa | 0.012 | 12 mm | none | 0.05 | pendulum, about 0.5 Hz |

These are textbook-order values, tuned so that a 3.5 m/s breeze gives a median tip lean of about 8 deg in July. They are not
measured on these plants. Stems that would sag more than 12 deg under their own weight at rest are stiffened (x1.6 per pass) until
they stand: 138 of 2000 in the July patch. Without that a few stems lodge and leave the range the coordinates can describe.

**Rest pose.** The simulation first relaxes every stem without wind. All baked displacements are relative to that pose, which is
what the Blender prototype mesh represents.

## Seamless loops

1. Every wave of the wind field has a frequency that is a multiple of 1 / T, so the wind repeats exactly every T seconds.
2. The stems are damped, so under periodic forcing they settle onto a periodic motion. Simulate a warm-up, then record T seconds
   starting at wind time 0. The state one period later is then almost the same state.
3. A 1 s crossfade removes what is left: the first 30 loop frames are blended from the frames one period later, with weight 1 at
   frame 0. The step from the last frame to frame 0 is then exactly a simulated step.

Measured on the July bake (2000 stems, T = 16 s, 8 s warm-up), tip position:
- plain cut, no crossfade: 0.003 mm RMS, 0.035 mm worst stem. One frame of normal motion is 8.7 mm RMS, so the seam is 0.04 % of a frame step;
- with the crossfade: 0 at the seam; the blend changes any frame step by at most 0.003 mm RMS.

Warm-up study (500 stems, `seamstudy_july.json`, plain cut, RMS / worst): 1 s 50 / 284 mm; 2 s 7.1 / 23 mm; 4 s 0.25 / 1.1 mm;
8 s 0.002 / 0.013 mm; 16 s 0.00002 / 0.0001 mm. So 8 s of warm-up is enough and the crossfade is only insurance.
Loop length is free (T x fps must be an integer). 16 s is the default: shorter loops lose more slow gust energy and repeat visibly.

## Bake format

`out/wind/<name>.npz`, the file veg_reeds reads (`bake_to_exr(npz, exr)`; stem order = `stem_id`):

| key | shape, type | meaning |
|---|---|---|
| `tip` | (F, S, 2) float16 | tip displacement from rest, m, CGF x / y. veg_reeds applies `tip * sway^2` |
| `tip2` | (F, S, 2) float16 | second bend mode: add `tip2 * sway^2 (1 - sway)` |
| `dz` | (F, S) float16 | tip height change, m: apply `dz * sway^3` instead of veg_reeds' `-0.5 |D|^2 sway^3 / hgt` |
| `fps`, `T` | float32 | 30, 16 |
| `stem_id` | (S,) int32 | |
| `meta` | json string | season, wind and loop parameters |

`data/cache/wind/<name>_full.npz` (not committed) holds the rod itself: `q` (F, S, 8, 2) float16 = segment directions (u, v),
`q_rest`, `seg_len`, `sgn`, `pivot`, `kind`, `hgt`. `apply.deform()` moves vertices rigidly with the rod, so leaves and plumes turn
with the stem.

How well the compact form reproduces the rod (July, all nodes, all frames):
- `tip * sway^2` alone: 3.6 mm RMS, 36 mm worst. With `tip2`: 0.9 mm RMS, 10 mm worst.
- Height: veg_reeds' formula is off by 57 mm RMS at the tip, because it ignores the stem's lean (a leaning stem that bends downwind
  rises or falls linearly with the displacement). `dz * sway^3` leaves 4 mm RMS over the nodes.

Size for 20,000 stems, 16 s at 30 fps (480 frames), scaled from the 2000-stem files:

| content | size |
|---|---|
| `tip` only, raw float16 | 38 MB |
| `tip` + `tip2` + `dz`, npz | 88 MB |
| full rod, npz | 283 MB (307 MB raw) |

Float16 resolves 0.1 mm at 1 m of displacement. Baking at 15 fps and interpolating would halve these; the stems move below 2 Hz.

## Cost

CPU, one core of this shared machine: 15.4 ms per step for 2000 stems = 7.7 us per stem per step; 3.7 s of wall time per simulated
second; the 16 s July loop (8 s warm-up + 16 s + 1 s, 6000 steps) took 93 s plus 18 s for the rest pose.
A third of the step is the batched 16 x 16 solve.

Production bake, 20,000 stems, 16 s at 30 fps (25 s simulated, 6000 steps):
- CPU, measured rate: 20,000 x 6000 x 7.7 us = about 15 min on one core. The stems only couple through 6 neighbours, so it splits over cores.
- GPU (estimate, nothing was run): CuPy is bound by about 60 array calls and one batched solve per step, roughly 5-10 ms per step,
  so 30-60 s per loop. A fused Warp or Taichi kernel should be 10x faster again.
- So one loop does not need a GPU. A GPU pays off for many loops (seasons x wind speeds x directions) or 200k+ stems.

## Driving Cycles renders, and the optical-flow plan

Geometry: `bake_to_exr` + `set_baked` in veg_reeds drive the geometry-nodes rig from the `tip` image (channels B and A are free: `dz`
fits in B, `tip2` needs a second image). For exact rod motion, `apply.deform()` + `apply.write_pc2()` give a point cache that the
Mesh Cache modifier plays back with no Python at render time.

Rendering all 480 frames of a loop for every time of day is too much. Plan, following the Langhe "wind loops via optical flow from a few rendered
loops" idea (docs/no-rerender-tricks.md, trick B):
1. Render the moving vegetation as its own layer (reeds, willow; alpha, holdout for everything in front), over a static background plate.
2. Render keyframes only: every 8th frame (60 of 480; the last keyframe's successor is frame 0, so the keyframes close the loop too).
3. Flow between neighbouring keyframes. Here it does not have to be estimated from the images: the bake gives every stem's motion,
   so project it through the camera (or use Cycles' Vector pass on the keyframes) for exact forward and backward flow. Use RAFT / RIFE
   on the rendered pairs only as a fallback or to refine leaf detail the rod does not carry.
4. In-between frames: warp both neighbouring keyframes along the flow and blend by time, as in trick B. Store the flow as 2 x 16f per pair.
5. The flow depends on geometry only, not on the light. Compute it once per loop and reuse it for every time-of-day pass: only the
   60 keyframes are rendered per sun position, or fewer with the sun-pass interpolation the Langhe app already uses.
6. Thin stems occlude each other, which is where flow warping fails. Split the band into two or three depth layers (front edge,
   middle, back) and warp each on its own; keep the keyframe spacing short enough that a tip moves less than its own spacing
   (8 frames at 8.7 mm per frame is 7 cm; test 4 and 8).
7. Use the same noise seed and denoiser settings for all keyframes, so the loop does not shimmer at the keyframe rate.

## Results of the prototype runs (`out/wind/*.json`)

| run | stems | median / 95th pct. tip lean | sway (std of the tip, m) | seam, plain cut (mm RMS) | ms per step |
|---|---|---|---|---|---|
| `reed_loop_july` | 2000 | 7.6 / 18.0 deg | 0.10 | 0.003 | 15.4 |
| `reed_loop_photo` (dry) | 2000 | 2.6 / 9.1 deg | 0.056 | 0.00001 | 12.4 |
| `twig_loop_july` (wind x 0.5 inside the crown) | 400 | 9.3 / 16.2 deg | 0.085 | 0.036 | 2.2 |

The willow run only shows that the kernel handles hanging twigs (`sgn = -1`). Its stems are a made-up crown shell, not the trees
of veg_tree, and leaf flutter is not modelled. For twigs `tip * sway^2` fits worse (9.6 mm RMS; 2.0 mm with `tip2`).

Previews: `<name>_camera.gif` (the photo's provisional camera, plus a plan view of the gust speed), `<name>_side.gif` (a slab seen
side-on), `<name>_tips.png` (tip displacement over two loops), `<name>_seam.png` (seam error). The patch is synthetic
(`reedsim.synthetic_stems`, the statistics of `veg_reeds.stem_points` on a 12 m stretch of the band), not the exported band.

## Open questions for veg

1. Run `export_stems()` and bake on the real band. The bake needs `pivot, idx, rot, stiff, hgt, stem_id`. Kind comes from `idx`
   (0-5 phragmites, 6-9 cattail, 10-12 broken): say if the prototype counts change.
2. Which cattail instances have a spike? The sim gives every cattail a 20 g head. A per-stem flag in the export would fix that.
3. `hgt` for a cattail is the leaf clump; the spike stalk is 1.08 x that. A broken culm's `sway` runs along the folded path.
   Both are simulated as plain rods of length `hgt`.
4. The height channel: please take `dz` (image channel B) as `dz * sway^3` in place of the `-0.5 |D|^2 sway^3 / hgt` formula.
   Is a second image for `tip2` wanted? It only matters at close range (3.6 -> 0.9 mm RMS).
5. Amplitude: the July bake leans the phragmites about 0.37 m at the tip on average, with 0.12 m of sway. The analytic wind
   defaults are 0.05 m and 0.10 m. Say which look is wanted; `--U` and `--gust` set it.
6. Wind direction is 200 deg in the CGF, copied from the node group. The real July wind there should come from the camera's
   heading in the world frame (camera.py), which was not available here.
7. Leaves and plumes shear with the `sway^2` offset instead of turning with the stem. `apply.deform()` does the rigid version if wanted.
8. The willow: twig roots, lengths and a `sway` attribute would have to come from veg_tree for a real bake.
