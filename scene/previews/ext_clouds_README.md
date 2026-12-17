# Exterior clouds (`--ext clouds`, scene/exterior/clouds.py)

**Winner: A, photographic dome** (default `CLOUDS_MODE=photo`). Compare: `ext_clouds_compare_ABC_2030.png`.
- A photo: camera/transmission-only dome of a Poly Haven HDRI crop, azimuth-rotated so the image sun sits at the scene sun azimuth (20:30: az 294.9; 15:00: az 224.4), HDRI sun clamped (SunDisc stays the only sun). 8k source (`CLOUDS_RES=16k` is available for the final).
- B volumetric (`CLOUDS_MODE=volume`): `clouds_vol.py` numpy cumulus (hierarchical lobes + fBm warp + Worley erosion, Schneider/Nubis) and altocumulus sheet -> OpenVDB (geometry-nodes Volume Cube -> `Volume.grids.save`; pyopenvdb is not on PyPI) -> dual-lobe Principled Volume (g .85/-.3), 24-64 volume bounces, cloud-only sun light-linked. Reads as foam/cartoon next to the photo; the altocumulus sheet is worst. Not good enough for the 4x crop.
- C hybrid (`CLOUDS_MODE=hybrid`): photo + 2 volumetric cumulus. Hero clouds look pasted on (lighting/colour mismatch with the photo clouds), so worse than A.

## Files
`ext_clouds_photo_{2030,1500}_{full,window,crop}.png`, `ext_clouds_photo_2030_4x.png` (4x pixel crop), `ext_clouds_{volume,hybrid}_*`, `ext_clouds_vs_reference_2030.png` (render vs the source photograph). Previews are draft-quality CPU renders (64 spp, 1440 px).

## Caveats
- Window sees scene az 312-342, el up to ~27 (camera in the SE corner), the sun (az 295) is just outside it. The sector next to the sun is featureless haze, so 20:30 uses `CLOUDS_AZ_OFFSET=22` (image sector 22 deg further from the sun; shading direction off by 22 deg).
- HDRI sun el 8.0 vs scene 5.7 (no elevation shift). 15:00 uses kloofendal_48d_partly_cloudy (sun el 48 vs 61), sun is out of view.
- The dome replaces the camera-visible sky colour (sky agent's gradient only lights the room / shows below the dome). Exposure `CLOUDS_GAIN` 0.6 and the warm low-elevation grade are eyeballed; re-tune after merging the sky branch.
- 4x crop is limited by 8k source (~23 px/deg vs ~33 px/deg at 2880 wide, hfov 88); use 16k for the final.
- Reference photos: Wikimedia Commons blocked/rate-limited (HTTP 429/403) from this sandbox, so no real Langhe sunset photo was downloaded. Comparison is against the source photograph itself. Candidate references to check by hand: https://commons.wikimedia.org/wiki/File:Vineyards_in_Langhe.jpg (CC BY 2.0), https://commons.wikimedia.org/wiki/File:Monviso_from_San_Marzano_Oliveto.jpg (CC BY-SA 3.0, Gerald Smith), https://commons.wikimedia.org/wiki/File:Langhe.jpg, https://commons.wikimedia.org/wiki/Category:Langhe . These are not sunsets.

## Credits (all CC0, Poly Haven)
kloppenheim_06 (Greg Zaal) https://polyhaven.com/a/kloppenheim_06 ; kloofendal_48d_partly_cloudy (Greg Zaal) https://polyhaven.com/a/kloofendal_48d_partly_cloudy . Also evaluated: evening_road_01 (Sergej Majboroda), cloud_layers, industrial_sunset, grasslands_sunset, kloppenheim_03.
Methods: Schneider 2015/2017 (Horizon Zero Dawn clouds), Wrenninge 2012 (production volume rendering), Hillaire 2020 (aerial perspective).
Usage: `python build.py --time 20:30 --terrain --ext clouds` (env: CLOUDS_MODE, CLOUDS_HDRI, CLOUDS_GAIN, CLOUDS_AZ_OFFSET, CLOUDS_RES, CLOUDS_SUNBOOST, CLOUDS_AP). Assets download into scene/cache (gitignored).
