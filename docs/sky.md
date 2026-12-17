# Sky, sun and haze notes (scene/exterior/sky.py)

## Valley haze (Po basin, July evening)
Haze is a humid, aerosol-rich boundary layer sitting on the plain, not a uniform fog. SkyHaze therefore uses height-dependent density
`d = d0 * exp(-(z - z_floor) / H)` with `z_floor` at the plain (~250 m asl, i.e. room z = -202 m), `H = 420 m`, floor extinction
1.25e-4 /m (visibility ~15-20 km at the floor) and almost clear air above ~1.2 km. It is built from nested homogeneous boxes (6 in preview,
12 in final) so Cycles keeps analytic volumes. The first 2.5 km from the window are clear. Lines of sight to the Alps rise out of the layer
within ~20 km, so their upper parts read while their bases dissolve.

Literature check (web search only, abstracts read, not full papers; the papers do not address Alpine visibility or the inversion cap directly):
- Rosati et al., ACP 16, 4539 (2016, airship + lidar, Po Valley, June 2012): extinction is highest in the mixed layer near the ground and lower
  in the residual layer above; single-scattering albedo 0.83-0.95 (absorbing, continental aerosol).
- Bucci et al., ACP 18, 5371 (2018, PEGASOS lidar, Po Valley 2012): aerosol is detected mainly below ~2000 m asl, with a vertical distribution
  following the daily boundary-layer cycle; Saharan dust layers can mix in.
- The ENEA San Pietro Capofiume lidar climatology of boundary-layer height gives the seasonal PBL depth. Typical summer afternoon heights of
  1-2 km, with a shallower evening/residual layer, are consistent with my choice of ~1.2 km "almost clear" and an exponential profile.
- UNVERIFIED: that Alpine peaks routinely stand out above the layer on July evenings is from general experience, not from these abstracts.

## Interface
`sky.SKY`: `sun_dir`, `sun_color`, `horizon_rgb`, `mode`, `world`, `ext_sun`. Clouds stay off (`SKY_CLOUDS=1` for the old procedural ones).
