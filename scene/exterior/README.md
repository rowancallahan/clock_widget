# Exterior modules (`--ext a,b,c`)
One file per component, each with `apply(B, room, el, az)`:
- `B` is the build module (use `B.new_obj`, `B.mesh_from`, terrain helpers, `B.WALL_AZ`, `B.CRATE_U`, ...)
- `room` is the room parent object (room-local coords: -X is out of the main window)
- `el, az` are the sun's elevation and azimuth.
A module may delete or replace built-in objects; say so in its docstring.
Order matters: ground/terrain first, then vegetation, then distant features.

## sky.py (`--ext sky`)
- `SKY_MODE=proc` (default: Nishita + procedural gradient/clouds) or `hdri` (optional photo sky for the evening, grey-pink in practice). `EXT_QUALITY=preview|final`: final downloads the largest HDRI (16-24k), uses 7 haze layers, volume step rate 0.5, 1024 steps.
- HDRIs (Poly Haven, **CC0**, downloaded on first use into `scene/cache/hdri/`, not committed): `kloppenheim_06` (sunset altocumulus; 8k preview, 16k final) for the evening (`cloud_layers` was tried for 15:00 but looked grey; 15:00 uses the Nishita sky). Rotated/tilted so the HDRI's sun lands on the Sun lamp; its own sun is clamped and replaced by our orange limb-darkened disc; room lighting still uses the approved Nishita sky.
- Interface for other modules: `sky.SKY` dict (`sun_dir`, `sun_color`, `horizon_rgb`, `mode`, `world`), filled by build_sky. Clouds in the world shader are off in hdri mode; the clouds agent can add geometry/volumes in front of it.
- Lighting: the approved interior Sun is kept for the room only (light linking, collection `IntLit`). A second, ~2.5x stronger deep-orange `SunExt` (transmittance at airmass ~9) lights the exterior (`ExtLit`: objects by name prefix or lying beyond the window wall; override strength with `SUN_EXT`). Long raking shadows come from this. Haze begins 2.5 km out (`NEAR_CLEAR`), so the near field is clear.
- Not done: real sunset photo comparison (`ext_sky_vs_ref.png`): Openverse image hosts (flickr) are blocked by the proxy and Wikimedia Commons rate-limits (429).
- Update: procedural sky clouds are off by default (`SKY_CLOUDS=1` re-enables; the cloud agents own clouds). Sun disc is a real 0.53 deg disc (radiance 60) that clips white with an orange aureole. `SunExt` ~2500 K, `SkyFillExt` (blue, exterior-only) fills shade, haze has its own unshadowed sun copy (`SunFog`). A faint vertical band near x=210 in the 20:30 close-up is not yet explained.
