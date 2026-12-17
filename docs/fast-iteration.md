# Fast CPU previews of the study scene

Setup: `bpy==5.3.1`, Python 3.13, 4 CPU cores, scene from `build.py --time 15:00 --quality draft --no-render`
(1k textures, 657 objects, 337k faces). All renders 1280×800, fresh process per run, time = `bpy.ops.render.render` wall time
(sync + BVH + sampling + denoise), one run each (noise about ±1 s).
Reference = 256 spp, adaptive off, OIDN, 464 s. RMSE = 8-bit sRGB PNG vs reference, range 0–1 (half-res runs upscaled with Lanczos first).
The reference is itself a denoised render with `build.py`'s bounces (4), so RMSE measures distance to it, not to ground truth. Single seed.

`build.py` already sets OIDN ACCURATE + albedo/normal passes, adaptive sampling 0.01, 4 bounces, clamp indirect 10,
filter glossy 1 and light tree on, so "baseline" below is the 16 spp run with those defaults.

## Results

| # | Variant | Time (s) | RMSE |
|---|---|---|---|
| | **Baseline 16 spp** (build.py defaults) | 29.7 / 29.9 / 30.0 | 0.0073 |
| 1 | 8 spp | 16.6 | 0.0089 |
| 1 | 32 spp | 62.3 | 0.0061 |
| 1 | 64 spp | 117.8 | 0.0051 |
| 1 | 16 spp, denoise off | 30.3 | 0.0490 |
| 1 | 16 spp, prefilter none / fast | 30.7 / 31.0 | 0.0076 / 0.0084 |
| 1 | 16 spp, passes RGB / +albedo | 30.3 / 30.8 | 0.0126 / 0.0086 |
| 1 | 16 spp, OIDN quality fast / balanced | 30.3 / 30.8 | 0.0088 / 0.0082 |
| 1 | 64 spp, adaptive off / 0.01 / 0.03 / 0.1 | 116 / 118 / 99 / 89 | 0.0051 / 0.0051 / 0.0054 / 0.0056 |
| 1 | 64 spp, adaptive 0.1, min 8 spp | 33.1 | 0.0073 |
| 2 | 16 spp, max bounces 2 / 3 / 8 | 29.6 / 29.7 / 30.7 | 0.0097 / 0.0086 / 0.0088 |
| 2 | clamp indirect 0 / 3, filter glossy 0 / 2 | 29.4–30.1 | 0.0073–0.0074 |
| 2 | caustics off | 28.8 | 0.0085 |
| 2 | Fast GI replace, AO bounces 1 / 3 | 17.0 / 29.0 | 0.0563 / 0.0076 |
| 2 | Fast GI add, AO bounces 1 | 33.1 | 0.0387 |
| 3 | 50 % res + upscale, 32 / 64 / 128 spp | 15.6 / 29.2 / 54.1 | 0.0174 / 0.0166 / 0.0161 |
| 4 | persistent data, 3 renders with a moved object | 29.8 / 28.9 / 30.7 | same as no persistent data |
| 4 | no persistent data, same 3 renders | 30.3 / 29.8 / 30.4 | 0.0080 |
| 4 | border render, 20 % of frame, persistent data | 6.0 / 5.9 | n/a (region only) |
| 5 | EEVEE, 4 TAA samples (software GL) | 15.2 | 0.362 |
| 5 | EEVEE, default samples (software GL) | 170.8 | 0.362 |
| 6 | texture limit 1024 / 512 / 256 | 29.5 / 29.7 / 30.0 | 0.0073 |
| 6 | simplify subdivision 0 | 29.4 | 0.0073 |
| 7 | light tree off, 16 / 32 spp | 24.7 / 47.7 | 0.0086 / 0.0072 |

## Findings

- **Cost is per sample, per pixel.** 1.65–1.9 s per spp at 1280×800, about 2 s fixed. Bounces, clamp, glossy filter,
  caustics, texture limit and simplify do not change the time. The draft textures are already 1k, and there are no subsurf modifiers.
- **Denoising is nearly free** (under 1 s) and the biggest gain. Without it RMSE is 6.7× higher. Albedo + normal passes cut
  RMSE by 42 % against RGB only at the same time. The OIDN quality setting makes no measurable difference.
- **Full res with few samples beats half res with many.** 16 spp full-res (30 s, 0.0073) vs 64 spp half-res (29 s, 0.0166).
  The upscale blur sets a floor of about 0.016. Half res only makes sense for layout.
- **Adaptive sampling** saves 15–25 % at 64 spp but costs RMSE. With a 16 spp budget it has little to work with.
  Use threshold 0.1 with min 4 as a cheap guard.
- **Light tree** is on by default. Off saves 17 % of the time but is a little worse per second, so keep it on.
- **Fast GI** (replace, 1 AO bounce) is 1.75× faster but RMSE jumps about 8× (flat light). Not usable for lighting checks.
- **Persistent data** gives nothing: scene sync is a small part of the time. **Border render** is proportional to area (5× for 20 %)
  and is the only real "one object changed" speed-up.
- **EEVEE** only works headless with software GL: needs `apt install libegl1 libgl1-mesa-dri`, otherwise the process aborts
  (`libEGL.so.1` missing). It renders in 15 s at 4 samples, but with no GI, flat light and the wrong exposure. Good for placement
  only, and the half-res Cycles layout preset is faster and shows the real light.

## Recommendation

`python scene/render_fast.py <blend> --preset layout|look|final --out x.png` (always writes 1280×800):

| Preset | Settings | Time | RMSE |
|---|---|---|---|
| `layout` | 50 % res, 16 spp, adaptive 0.1 / min 4, OIDN accurate + albedo + normal, upscaled | 8.5 s | 0.0205 |
| `look` | 100 % res, 12 spp, adaptive 0.1 / min 4, same OIDN | 23 s | 0.0080 |
| `final` | 100 % res, 64 spp, adaptive 0.01, same OIDN | 114 s | 0.0051 |

Moving one object: `--border x0,y0,x1,y1 --base previous.png` re-renders only that region and pastes it over the previous image (4.3 s
for a box covering 14 % of the frame at `look`). Because the cost is per sample, more speed only comes from fewer pixels or fewer samples.
`scene/previews/fast_iter_sheet.png` shows six variants cropped at native pixels.

Reproduce: `pip install bpy==5.3.1 pillow`, then `python scene/build.py --time 15:00 --quality draft --no-render --out scene/out/study.png`
(`fetch.py` is a library with no main; the build downloads the Poly Haven assets itself), then `render_fast.py scene/out/study.blend ...`.
