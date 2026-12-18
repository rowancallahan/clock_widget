# Fable detail pass: shared rules (1 hour, self-paced loop)
Repo rowancallahan/clock_widget, base branch scene-layout (latest merge). Victorian grandfather-clock "Today" wallpaper: photoreal Blender/Cycles study in a Langhe cascina, 15 July 1974, retired owner who doesn't farm much, better-off house.
Build: LAYOUT=headon2 WAINSCOT=b python scene/build.py --time 20:30 --materials --grime --ext sky,hills,vineyard,settlements,meadow,alps,coherence,<yours>,aerial --int furniture,details,coherence,<books>,<yours> --samples 16 --out ...  (aerial must stay last; needs scipy, pillow, numpy, pyproj, rasterio).
Rules: write fail-fast code with asserts and no try/except. No human or animal hair or fur. Never change the pinned notes ("call / the vet", "pay / rent"). No 3D clouds. Don't commit any calendar data. No model names in commits. Commit trailer:
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01MfKuVbTzA6GRsDMMCq7F99
"Hidden" means unseen from the whole walk volume (x 0.5-2.9, y -1.4-1.2, z 1.0-1.8, yaw +-70, pitch +-25), reflections included.
Own ONLY your module file. Other agents are editing the rest at the same time. If a fix needs another file, write it as a small patch in docs/fable-<side>-patches.md and tell the boss.
LOOP for 60 min: render a 960px crop of one area -> list its 3 worst photoreal faults (magnifying-glass level: edges, contact shadows, scale cues, repetition, colour, wear logic) -> fix -> re-render -> keep the fix only if it is better. Every ~10 min, commit and push to your branch and send the boss (session_01MfKuVbTzA6GRsDMMCq7F99) a before/after pair plus one line. At 60 min: push, send a final summary with a contact sheet, then stop.
OSL in pip bpy 5.3.1 (verified on CPU): the oslquery python module is missing, so Script-node auto-sockets fail. Compile with _cycles.osl_compile(src, dst), set node.mode="EXTERNAL", node.filepath=src, and add sockets by hand (node.outputs.new("NodeSocketColor", name, identifier=name)). Pixel footprint = sqrt(area(P)), which grows with distance. Band-limit each octave: fade it when wavelength < 2*footprint. Example: scratchpad osltest/fw.osl (path in boss session).

## When something looks off: three levers (user's direction)
Try them in this order of cost, and use whichever fixes it:
1. **Shading tricks (cheapest, preferred first).** Custom or paper BRDFs and light-response behaviour per surface:
   - layered coats (wax or varnish) with Fresnel-capped specular;
   - sheen for dust and tacky wax;
   - retro-reflection or backscatter (rough clay, cloth, canopies);
   - SSS or translucency (leaves, paper, fruit);
   - anisotropy along the grain;
   - footprint-LOD procedural detail in OSL (sqrt(area(P))) for far surfaces, e.g. a "blurred grass" texture on the hills.
   You may write your own OSL or node math, or implement methods from papers.
2. **A better skin.** Procedural or generated maps wrapped over the surface: wear, use, dirt, fade, decals, hex-tiled images. This is often the biggest win, though not always.
3. **More geometry.** Only at silhouettes and close-up hero edges (we already have plenty of polygons).
User notes (23:55Z):
- Wood reads slightly too shiny everywhere; it should be old wax, mildly tacky.
- The floor (cotto) and the window are liked; keep them.
- The far hills are close, but they fade out too flatly.

## Hyperrealism / "portal" notes (see hyperreal.md next to this brief)
- Keep everything sharp: no depth of field.
- Local contrast at a 4–12 px radius only, never 1 px.
- Gloss must come from the shader, not post. Highlights have to agree with the shading.
- Sun glare: a Gaussian halo with σ 1–3° and k≈0.1. No starbursts and no lens ghosts.
- Avoid halos, over-saturation, pure black shadows and repetition.
- Dither 10-bit output, and dither again after the crossfade.

## Eye-matched view (user, 00:10Z)
- Target: the image should look "seen with a human eye" from about 50 cm in front of a 15-inch MacBook Air.
- Vision rules:
  - The eye refocuses, so there is no depth of field.
  - Add a faint veiling glare around bright sources (Vos/CIE disability-glare PSF, k≈0.1).
  - At 20:30 the shadows get a slight mesopic blue shift (Purkinje).
  - Never add chromatic aberration, vignetting or bokeh. Those are camera artefacts, not eye artefacts.
- Size: distant mountains read slightly larger than geometric (moon-illusion / size constancy). The Alps may be scaled about 1.1–1.25× in apparent size; the telephoto is only for them.
- The camera FOV A/B is handled by the boss. Do not change the camera.
- Known bug (walls2 owns it, do not fix): the ceiling beams sink into the back wall with no pocket or bearing, and the wiring passes through a beam.
