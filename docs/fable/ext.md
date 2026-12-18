# Exterior Fable
Branch scene-fable-ext. Module scene/exterior/polish_ext.py (--ext ...,polish_ext,aerial).
Scope: everything outside the window. That's the near meadow, cart path, vineyard rows, cypresses and trees, village, hills 0.5-8 km (keep the canopy/footprint shader; add detail, never bare), Alps, sky/haze at 20:30 and 15:00. Custom OSL is allowed.
Priorities: far hills not bare; foreground tufts and flowers not paper-like; path ruts; shadow contact under trees and posts; repetition breakup; believable scale ladder.
Hills handoff: the hills now use the real DEM to 60 km, with a far-field parcel map. Still to do: the OSL footprint-LOD canopy shader (sqrt(area(P)) band-limit), grass BRDF (backlit forward scatter, sheen, self-shadow; no hotspot), hazelnut and tree-clump instances, and the DEM aspect land-cover assert. Notes in scene/exterior/README.md (hills section).
