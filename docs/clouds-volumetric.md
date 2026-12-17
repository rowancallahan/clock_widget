# Volumetric clouds in Cycles

Implementation: `scene/exterior/clouds_vol.py` (`--ext clouds_vol`). Test rig: `scene/lookdev/test_clouds_vol.py`.
It replaces the sphere "cotton ball" clouds with real participating media.

## Research summary

| Source | What we took |
|---|---|
| Schneider & Vos, [Real-time Volumetric Cloudscapes of Horizon Zero Dawn](https://www.advances.realtimerendering.com/s2015/The%20Real-time%20Volumetric%20Cloudscapes%20of%20Horizon%20-%20Zero%20Dawn%20-%20ARTR.pdf), SIGGRAPH 2015 | Base shape = Perlin-Worley fbm (Worley billows dilated by Perlin: `w + p(1-w)`); shape x per-type **height gradient** (flat base, rounded top); **erosion** by high-frequency noise that eats thin edges more than dense cores; curl-noise distortion for wispy edges; Beer-Powder and dual-lobe HG as the cheap multiple-scatter look. |
| Schneider, [Nubis: Authoring Realtime Volumetric Cloudscapes with the Decima Engine](https://advances.realtimerendering.com/s2017/Nubis%20-%20Authoring%20Realtime%20Volumetric%20Cloudscapes%20with%20the%20Decima%20Engine%20-%20Final%20.pdf), SIGGRAPH 2017 | Artists author low-frequency shape; detail is added procedurally at render time. We store only the pre-threshold shape field in the grid and apply threshold + erosion in the shader, so crispness does not depend on grid resolution. Also: rendering of the sun-facing "silver lining" via strong forward lobe. |
| Hillaire, [Physically Based Sky, Atmosphere and Cloud Rendering in Frostbite](https://media.contentapi.ea.com/content/dam/eacom/frostbite/files/s2016_pbs_frostbite_sky_clouds.pdf), 2016; [A Scalable and Production Ready Sky and Atmosphere Rendering Technique](https://diglib.eg.org/handle/10.1111/cgf14050), EGSR 2020 | Physical extinction/albedo for cloud droplets (albedo ~1, sigma_t of 0.01-0.1 /m), multiple scattering approximated as octaves of attenuated, de-anisotropised single scattering; aerial perspective matters for distant clouds (not done here, see limits). |
| Wrenninge, Kulla, Lundqvist, "Oz: The Great and Volumetric" (SIGGRAPH 2013) and Wrenninge, [Production Volume Rendering](https://graphics.pixar.com/library/ProductionVolumeRendering/paper.pdf) (course notes; book, CRC 2012/2017) | Production practice: high albedo, octave-based multiple scattering for art direction, step size tied to the feature size of the density. Cycles already path-traces true multiple scattering, so we only need enough `volume_bounces`. |
| Kallweit et al., [Deep Scattering: Rendering Atmospheric Clouds with Radiance-Predicting Neural Networks](https://arxiv.org/pdf/1709.05418), SIGGRAPH Asia 2017 (Disney); the Disney Moana cloud dataset (CC BY-SA 3.0, published by Walt Disney Animation Studios) | Reference for cloud optical properties: cloud droplets, mean free path 10-50 m in the core, albedo 0.99999 (so scattering orders in the hundreds), strongly forward Mie phase. We use Cycles' physical **Mie** phase (droplet diameter 18 um) rather than a hand-tuned lobe; the dual-lobe HG (g = +0.85 / -0.25, 65/35) is kept as `CLOUDS_PHASE=HG`. |
| Blender manual / source, Principled Volume, Volume Scatter | Principled Volume has a **single** HG lobe (`Anisotropy`). The Volume Scatter node (Blender 4.5+/5.x) also offers Fournier-Forand, Draine, Rayleigh and **Mie** (`Diameter` in um); Volume Scatter closures can be mixed with a Mix Shader, which is how the dual lobe is built. Bounces: `Scene > Light Paths > Volume bounces`; stepping: `volume_step_rate`, `volume_max_steps`. |
| VFX practice (Houdini / Blender artists) | Cumulus: metaball/sphere hierarchy as proxy (big lobes, then bubbles on their upper surface, flat base), then noise displacement/erosion. Altocumulus: thin layer, cellular (Worley) coverage elongated in rows, ragged edge. Cirrus: stretched anisotropic noise, sheared, strongly warped, very low optical depth. All volumes are lit by one sun and sky dome with 16+ volume bounces. |

## Method

1. **Density** (numpy, 3D Perlin gradient noise + Worley cellular noise, fbm, curl warp). Per type:
   - `cumulus`: ~20 big lobes in a mound, 6 bubbles per lobe, 4 per bubble (2 generations; compact (1-d^2)^2 kernels, flat base), x `pw` Perlin-Worley modulation, curl-warped. `decay` (0..1) for evening dissipation: thinner, ragged, higher threshold.
   - `tower`: same lobes stacked in a column (congestus / distant Alpine towers).
   - `alto`: 2D-ish Worley cloudlets (rows) x large-scale coverage x thin profile, ragged field outline.
   - `cirrus`: wind-stretched fbm, sheared and curl-warped, Gaussian height profile.
   The grid stores the **pre-threshold shape field** `f / 2` (16-bit PNG, 3D texture atlas, cached in `scene/cache/clouds_vol/`).
   OpenVDB writing is not possible: `pyopenvdb`/`openvdb` are not on PyPI and Blender has no VDB writer. A volume-shader atlas lookup with manual z-trilinear interpolation is the substitute.
2. **Shader**: `f` - erosion noise (Cycles fbm noise, 6 octaves at 28-400 m) -> smoothstep threshold -> core density ramp x peak extinction (`sigma`: cumulus 0.1, altocumulus 0.03, cirrus 0.0009, towers 0.012 /m; towers are large so the same optical depth needs a lower sigma).
3. **Scattering**: Volume Scatter (Mie, 18 um) with albedo 0.995 + Volume Absorption for the remaining 0.5 %. `volume_bounces` 24 (final) / 8-16 (draft).
4. **Light**: the scene's Sun (about 1.5 W/m2 at 5.7 deg, tuned for the room) is negligible next to the unscaled Nishita sky for clouds, so a second sun ("CloudSun", 25 W/m2 x sin(el)^0.35, same warm colour ramp) is added whose ray visibility is restricted to **volume scatter** (light linking does not reach volumes; visibility flags do). It does not light the room or terrain.
5. **Layout** (house = z 0, azimuth clockwise from N): two decaying towering cumulus over the Alps (85-110 km, tops 11-13 km), three evening cumulus remnants (7-15 km, base 1.5-1.6 km), three altocumulus fields (18-36 km, 3.3-4.3 km), one cirrus sheet (40 km, 8.8 km, streaks along ~15 deg so they run across the view instead of fanning).

## Limits / not done
- No aerial perspective on far clouds; use the `--atmos` haze from `build.py` or a world volume.
- 512^3 grids are supported (`CLOUDS_VOL_RES=final` uses up to 576x416x64 for fields, 448^2 for cumulus); bake time is ~minutes per cloud on 4 cores (parallel across clouds).
- Light linking / volume guiding were evaluated: linking does not affect volume lighting; guiding is CPU-only.

## Render tests (4-core CPU, draft grids = 0.45x of final)
- `scene/previews/clouds_vol_2030.png`, `clouds_vol_1500.png`: real scene, window view, 1280x828, 48 spp, 16 volume bounces, `--ext clouds_vol`: 165-183 s each.
- `clouds_vol_hero4x.png`: hero cumulus alone at ~4x window zoom (9 deg hfov), 1280x828, 128 spp, 32 bounces, no atmosphere: 1011 s.
- `clouds_vol_compare.png`: hero vs. a real photo.

**Final frame estimate (2880x1864, ~6.5x the pixels of the 1280 test).** CPU scaling: 175 s x 6.5 x (512 spp / 48) x ~1.4 (24 vs 16 bounces, denser grids) = ~4.4 CPU-core-hours-equivalent on this 4-core box (~4.5 h wall). On a modern GPU (20-40x this CPU for volumes) expect ~8-15 min; adaptive sampling and the denoiser should cut it. Not measured on GPU. Memory: `CLOUDS_VOL_RES=final` is 262 Mvoxels in 9 atlases = 0.5 GB as stored (16-bit, 1 channel), up to ~2-4 GB if Cycles expands the atlas to RGBA half/float (not verified); atlas PNGs on disk ~100 MB. Bake of all final grids: tens of minutes on 4 cores (cached afterwards).

## Honest assessment vs. photos
Form (cauliflower lobes, flat base, self-shadowing, translucent rims) is close to real cumulus. Colour is not yet: real evening clouds near the sun are strongly golden/pink with a deep blue sky behind; ours are too neutral and the scene's sky background is flat. Needs sky grading/aerial perspective (other branch) and probably a stronger orange `CLOUD_SUN` ramp. Altocumulus cloudlets are blobbier than the photographed ones.

## Reference photographs (licence CC BY-SA 4.0; credit "Rubbish computer" / Famartin, Wikimedia Commons)
- https://commons.wikimedia.org/w/index.php?curid=108072055 (Altocumulus at sunset; used in `clouds_vol_compare.png`)
- https://commons.wikimedia.org/w/index.php?curid=119241816 (Altocumulus at sunset, Galley Common)
- https://commons.wikimedia.org/w/index.php?curid=128699148 (Altocumulus shortly after sunset, New Jersey)
- https://commons.wikimedia.org/wiki/Altocumulus (category); Cloud Appreciation Society gallery for Alpine/Italian sunsets (not redistributable).
No Piedmont-specific Commons photo was found; Commons was rate-limiting this container, so only one photo was downloaded.
