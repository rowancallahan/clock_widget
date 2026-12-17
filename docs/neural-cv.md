# Neural / CV methods for the study-scene wallpaper

Status: literature review plus one small CPU prototype (`scene/neural_interp.py`). Read with `realtime-overlays.md`, `no-rerender-tricks.md`, `scene/live/`.
Provenance: **licences** were read from the GitHub pages this session (2026-12-17). **Paper claims** are recalled from the papers' abstracts unless a link was opened; I did not re-measure any network except as stated in section 7. Numbers marked (est) are judgement. "24 GB offline" means: one run on the rented GPU, no live network on the Mac.

Fixed facts of our pipeline that decide most verdicts: we already hold exact Cycles passes (diffuse/gloss colour, direct, indirect, Normal, Z, Cryptomatte), the scene is static except light, and the result is a wallpaper that is looked at for hours, so **temporal consistency and faithfulness beat per-frame "improvement"**.

## Summary table

| # | Method family | Gain for us | Main risk | Offline 24 GB? | Verdict |
|---|---|---|---|---|---|
| 1 | Intrinsic decomposition / relighting (RGB↔X, IntrinsicAnything, LightIt, IC-Light) | none: Cycles passes are exact | albedo drift, flicker, non-commercial licences | yes | **No** |
| 2 | Learned frame interpolation (RIFE, FILM, EMA-VFI, VFIMamba) | small, only for sparse midday gaps | smears hard light edges, patch appearance | yes, trivially | **Only candidate** (conditional, see §7) |
| 3 | NeRV-style implicit video | none vs HEVC/AV1 | needs hours of per-video training, no HW decode | yes, but pointless | **No** |
| 4 | Temporal / spatial denoise beyond OIDN | small | blur of fine texture | yes | **No** (spend samples instead) |
| 5 | Photoreal enhancement (EPE, ControlNet refiners) | negative to marginal | composition/identity change, flicker | yes | **No** |
| 6 | Neural radiance cache / path guiding | render-time only | NRC not available in Cycles; guiding CPU-only per docs | n/a | **No** |

## 1. Intrinsic decomposition and relighting (daily albedo swaps)

Our baseline (`no-rerender-tricks.md` §1): `new = beauty + (DiffDir+DiffInd) × (new_col − old_col)`, exact where the surface is diffuse, no network, ~0 mW. It needs only that the passes exist.

| Method | Source | Quality gain vs exact passes | Risks | Compute | Offline on 24 GB | Code licence |
|---|---|---|---|---|---|---|
| RGB↔X | [arXiv 2405.00666](https://arxiv.org/abs/2405.00666), SIGGRAPH 2024; [repo](https://github.com/zheng95z/rgbx) | none: it *estimates* albedo/irradiance we have exactly; X→RGB can re-synthesise but is a diffusion model at ≤ ~1 Mpx | albedo/shading leakage at shadow edges, resolution cap, no temporal guarantee | SD-class, seconds per frame on a 24 GB card (est) | yes | Adobe Research License (custom, non-commercial research) |
| IntrinsicAnything | [arXiv 2404.11593](https://arxiv.org/abs/2404.11593), ECCV 2024; [repo](https://github.com/zju3dv/IntrinsicAnything) | none; object-centric inverse rendering from multi-view | object-only, not room scenes | minutes per object | yes | Project Registration License v1.0 (custom: research free, company use needs registration) |
| LightIt | [arXiv 2403.10615](https://arxiv.org/abs/2403.10615), CVPR 2024 (recalled) | none; single-image relight with shading/normal guidance | shading is learned, not Cycles' | SD-class | yes | not checked |
| IC-Light | [repo](https://github.com/lllyasviel/IC-Light), ICLR 2025 | none; changes albedo and detail (already judged in `no-rerender-tricks.md` §5) | albedo drift, not temporally consistent | SD-class | yes | Apache-2.0 (a bundled BRIA RMBG 1.4 component is non-commercial) |
| DiffusionRenderer | [arXiv 2501.18590](https://arxiv.org/abs/2501.18590), CVPR 2025 (recalled) | none; video inverse + forward rendering | model weights under NVIDIA terms, heavy | 24 GB tight (est) | maybe | not checked |

Verdict: **do not use.** An estimator is strictly worse than the exact data. The only legitimate use is a region we cannot re-render and have no passes for, which does not exist here. Two of the three checked licences also forbid commercial use.

## 2. Shadow-aware time interpolation between keyframes

| Method | Source | Gain | Risks | Compute | Offline 24 GB | Licence |
|---|---|---|---|---|---|---|
| RIFE / Practical-RIFE | [arXiv 2011.06294](https://arxiv.org/abs/2011.06294), ECCV 2022; [repo](https://github.com/hzwer/ECCV2022-RIFE), [Practical-RIFE](https://github.com/hzwer/Practical-RIFE) | smooth sun-patch motion where keyframes are ≥ 10 min apart | trained on 8-bit natural video; smears hard-edged light, cannot create a patch that has no source, may re-texture fine detail | ~0.1 s per 1080p pair on a GPU, CPU ~seconds at 360 px (est) | yes, < 2 GB VRAM | MIT (code and Practical-RIFE weights) |
| FILM | [arXiv 2202.04901](https://arxiv.org/abs/2202.04901); [repo](https://github.com/google-research/frame-interpolation) | designed for large motion | slower; repo archived 2025-10 | seconds per pair | yes | Apache-2.0 |
| EMA-VFI, VFIMamba | [EMA-VFI](https://github.com/MCG-NJU/EMA-VFI) (CVPR 2023), [VFIMamba](https://github.com/MCG-NJU/VFIMamba) (NeurIPS 2024) | better benchmark scores than RIFE on large motion (self-reported) | same domain gap | seconds per pair | yes | Apache-2.0 (README asks to follow the licences of components they build on, e.g. RIFE) |
| Large-motion / diffusion VFI | [SGM-VFI](https://arxiv.org/abs/2404.06913), [EDEN, CVPR 2025](https://cvpr.thecvf.com/virtual/2025/poster/32760), [LDF-VFI](https://arxiv.org/html/2601.14959) | claimed gains on large motion | generative: invents texture, inconsistent over a *series* | 10–100× RIFE | yes | not checked |
| Time-lapse relighting | e.g. sky/time-of-day relight GANs, diffusion relight | unneeded: sun position is known | changes composition | — | — | — |

Honest limit: the previous doc (`realtime-overlays.md` §2) proposed running RIFE on the **sun light group only**, in linear light. That is the right shape: light adds linearly, so interpolating one group avoids touching albedo texture. Section 7 tests the idea with a classical flow stand-in.

## 3. Neural compression of the frame movie

| | NeRV / HNeRV | HEVC Main10 / AV1 10-bit |
|---|---|---|
| Source | [NeRV, arXiv 2110.13903](https://arxiv.org/abs/2110.13903) NeurIPS 2021; [HNeRV, arXiv 2304.02633](https://arxiv.org/abs/2304.02633) CVPR 2023; [repos](https://github.com/haochen-rye/NeRV), [HNeRV](https://github.com/haochen-rye/HNeRV) | VideoToolbox / libx265 / SVT-AV1 |
| Quality gain | at similar bits, NeRV-type is roughly H.264-class to HEVC-class on short 720p–1080p clips (paper claims, recalled); no evidence at 2880×1864 10-bit HDR | HEVC/AV1 are 10-bit, HDR-tagged, tuned for this |
| Risks | per-video overfitting (hours of training per clip), blur of film grain / fine texture, **no hardware decode: a network must run on the Mac to show each frame**, which breaks the power budget in `realtime-overlays.md` §7 | none |
| Compute | training hours on a GPU per clip; decode needs a conv net per frame | HW decode, ~ms |
| Offline 24 GB | yes, but a ~5 Mpx video needs model/crop tricks | yes |
| Licence | none found on either repo (no LICENSE file) | x265 GPL, SVT-AV1 BSD-3 |

Verdict: **no.** We play one frame per minute; decode cost is not the issue and HW HEVC already gives ~0.2–1 MB/frame (`no-rerender-tricks.md` §7). A neural decoder would move work from an ASIC to the GPU for no size win.

## 4. Temporal and spatial denoising beyond single-frame OIDN

- Baseline: [Intel OIDN](https://github.com/RenderKit/oidn) (Apache-2.0), already in `fast-iteration.md`, uses albedo + normal as aux inputs; Cycles passes both.
- Learned video denoisers (e.g. BasicVSR++, [arXiv 2104.13371](https://arxiv.org/abs/2104.13371), CVPR 2022, recalled) and kernel-predicting temporal denoisers: trained on camera or specific render noise, can blur fine paper/wood texture, and our noise is Monte Carlo noise with a **fixed seed** per pixel.
- Better, free option: keep the same Cycles seed across frames so noise is static, then cross-frame averaging of the *unchanged* regions is exact (also helps the near-identical 1-minute frames). Or just add samples: 5 GPU-hours buys more than any network gains.
- Quality gain: small (est ≤ 1 dB PSNR over OIDN at 1024 spp). Risk: texture smoothing, flicker if the net is per-frame. Compute: seconds/frame. Offline 24 GB: yes. Licence: varies, OIDN Apache-2.0.
- Verdict: **no.** Denoise with OIDN, using the albedo/normal passes, once per frame.

## 5. Photoreal enhancement passes over CG frames

| Method | Source | Gain | Risks | Compute | Offline 24 GB | Licence |
|---|---|---|---|---|---|---|
| Enhancing Photorealism Enhancement (EPE) | [arXiv 2105.04619](https://arxiv.org/abs/2105.04619), TPAMI 2023; [repo](https://github.com/isl-org/PhotorealismEnhancement) | strong on driving scenes (Cityscapes/KITTI domain); its G-buffer-conditioned design is the closest to our setup | trained on street scenes; indoor domain gap; shifts colour and adds texture, so it **changes the look**; per-frame, flicker | ~1 s per 1080p frame (est) | yes | none stated; repo archived 2024-09, Intel discontinued |
| REGEN | [arXiv 2508.17061](https://arxiv.org/abs/2508.17061) | real-time variant of the same idea | same domain gap | real time on GPU | yes | not checked |
| Diffusion refiner + ControlNet depth/normal from our passes, strength 0.1–0.3 | [ControlNet, arXiv 2302.05543](https://arxiv.org/abs/2302.05543) (Apache-2.0, [repo](https://github.com/lllyasviel/ControlNet)); [diffusers](https://github.com/huggingface/diffusers) (Apache-2.0); video consistency: [AnimateDiff 2307.04725](https://arxiv.org/abs/2307.04725), [Rerender-A-Video 2306.07954](https://arxiv.org/abs/2306.07954) | plausible extra micro-detail (plaster, wood); our renders are at 1024 spp so the gap is mostly material realism | at low strength still re-draws text, book spines, hand-written notes and clock numerals; tile seams at 2880×1864; **flicker between minutes** unless consistency tricks are applied; composition drift; ControlNet 1.1 repo is "research use" with no licence file | ~10–30 s per 2880×1864 frame in tiles (est), ~100 frames → ~1 GPU-hour (est) | yes | code Apache-2.0; checkpoints carry their own licences (not checked) |

Cheapest safe variant (already in `no-rerender-tricks.md` §5): enhance **DiffCol once** and keep every keyframe consistent because light multiplies it. That removes flicker by construction but needs the recombine-from-passes pipeline and still risks changed text. It is a look-dev decision, not a quality fix.
Verdict: **no.** The renders are already photoreal-grade; the failure modes (altered notes/text, flicker, drift) are the ones a wallpaper cannot hide.

## 6. Neural aids inside the offline render

| Method | Source | Status for us |
|---|---|---|
| Neural radiance caching | [Müller et al., Real-time Neural Radiance Caching, SIGGRAPH 2021](https://arxiv.org/abs/2106.12372) (recalled); NVIDIA RTXGI/NRC SDK, tiny-cuda-nn (BSD-3) | Real-time renderers only; **not in Cycles**, no maintained Cycles integration known. Needs a renderer rewrite for a 5 GPU-hour budget: no |
| Path guiding (OpenPGL) | [OpenPGL](https://github.com/OpenPathGuidingLibrary/openpgl) Apache-2.0; Cycles since 3.4 | Blender manual: "not supported on any GPU" ([manual, found by search](https://docs.blender.org/manual/en/dev/render/cycles/gpu_rendering.html)); a [devtalk thread on hybrid GPU guiding](https://devtalk.blender.org/t/hybrid-path-guiding-for-gpu/39491) says there is no timeline. **I could not read the 5.x release notes** (docs host blocked here). In `bpy 5.3.1` the properties `use_guiding`, `use_surface_guiding`, `use_volume_guiding`, `guiding_training_samples` exist, which only shows the setting exists, not GPU support. Test on the rented GPU: render the same frame with `scene.cycles.use_guiding = True` and `device='GPU'`, and assert it either errors or matches the CPU-guided noise level before trusting it |
| OIDN, OptiX denoise | already used | fine |

Gain if it worked: guiding helps mostly with hard indirect light (sun through a window onto a room), exactly our case; typical claims are a few × lower variance at equal time (recalled). Risk: guiding on CPU only means it costs the CPU rental instead of the GPU, and the budget is GPU-hours. Verdict: **no** unless the 5.3 GPU test passes; then it is a free-lunch render option, not a neural method in the output.

## 7. Prototype: frame interpolation, measured

Setup: `LAYOUT=headon2 RES_W=360 --samples 16` (360×233, 16 spp noisy), bpy 5.3.1 on CPU, 4 cores, ~60 s per frame. Frames at 16:44–17:28 (sun at 40–35° elevation, patch on the desk and chair). Script: `scene/neural_interp.py DIR`. Results: `scene/previews/neural_errors.txt` (all rows), `scene/previews/neural_interp_sheet.png` (columns: A, B, true middle, crossfade, flow, |flow−true|×4).

**What was and was not run.** RIFE/FILM could not run: PyTorch's index and Hugging Face are blocked in this container, and RIFE weights are not on PyPI/GitHub. The "flow" method is a **classical stand-in**: OpenCV DIS optical flow both ways, mid-time backward warp of each keyframe, fwd/bwd consistency weights, blend in linear light. It is a lower bound on what a learned VFI would do; it is **not** a measurement of RIFE.

Error vs true in-between render (MAE on 0–255 sRGB; PSNR dB; edge = XOR area of the top-10 % bright mask ÷ its perimeter ≈ mean boundary shift in px):

| keys → middle (gap) | crossfade MAE / PSNR | flow MAE / PSNR | hold A MAE / PSNR |
|---|---|---|---|
| 16:56,17:04 → 17:00 (8) | 0.219 / 47.99 | 0.235 / 49.66 | 0.278 / 43.61 |
| 16:52,17:08 → 17:00 (16) | 0.341 / 42.22 | 0.349 / 43.84 | 0.435 / 39.82 |
| 16:44,17:16 → 17:00 (32) | 0.604 / 37.25 | 0.594 / 38.52 | 0.766 / 34.97 |
| 16:44,17:28 → 17:08 (44) | 0.654 / 37.18 | 0.663 / 37.70 | 1.001 / 34.21 |

Edge error stayed 0.03–0.07 px for all methods, so **this metric cannot discriminate here**: in this camera framing the sun-lit area is small and the view is slowly changing.
Findings, stated without spin:
1. Crossfade is already within ~0.6/255 MAE at a 32-min gap in this view. Flow gains **1–1.6 dB PSNR** at ≥ 16-min gaps and nothing at ≤ 8 min. MAE is slightly *worse* for flow at small gaps. The residual (right column of the sheet) sits on the chair/desk edges where sun patches move, so flow helps where motion exists but is limited.
2. Noise floor: 16 spp noise makes a true-vs-true floor of roughly 0.1–0.2 MAE (the 1.5 px-blur column), so differences below ~0.1 MAE are not significant. I did not render a repeat at one timestamp to measure it directly.
3. **Content discontinuities dominate the error, not motion.** The first pair (16:48/16:52) lost its numbers to pink note rectangles that appear in some renders only (see top of the sheet), and 19:04→19:06 jumps by ~4/255 MAE with nothing moving (an exposure/lamp-state step). Interpolation across such steps is wrong whatever the method; keyframes need identical scene state, or the step must be a scalar weight. This is a pipeline finding independent of neural methods.
4. Sun patches in this `headon2` view are mostly off-frame; the test at 360 px does not cover the case that justifies VFI (a patch moving ~80 px per 10 min at full res). A fair test needs a framing with a large moving patch and the full-res sun group.

## Recommendation

**Do not put any neural method into the final pipeline yet.** The measured gain of even flow-based interpolation over crossfade in this view is ≤ ~1.6 dB at 16–32 min gaps and zero at ≤ 8 min, and the render budget (5 GPU-hours) is enough for 1-minute frames wherever the sun moves.

If one method is to be allowed, it is **offline frame interpolation (Practical-RIFE, MIT) applied to the sun light group only, in linear light, for the sparse midday stretch**, and only if this gate passes on the real full-res passes: drop every other keyframe, interpolate, and require lower held-out error than crossfade **and** no change in fine texture (compare the DiffCol-normalised ratio, not the beauty). Everything else in §1, §3–§6 either duplicates data we have exactly, costs more power than it saves, or changes the picture.

Next tests before the GPU run: (a) fix keyframe scene state (notes, exposure, lamp) so adjacent frames differ only by sun; (b) repeat §7 with the sun group EXR at 720 px in a framing where a patch is on the wall/floor; (c) run Practical-RIFE on the same pairs where weights are reachable; (d) the `use_guiding` GPU test in §6.
