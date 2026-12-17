# Daily relight (dial sectors + to-do notes), no re-render

Data format: [`docs/today-json.md`](../../docs/today-json.md). Needs `pip install bpy==5.3.1 OpenEXR numpy pillow` (bpy only for `geo.py`, `blend_tools.py`, the view transform in `save_png`, `crops.py tone`).

| file | what |
|---|---|
| `relight.py` | `relight(exr, {object: new_albedo})`, EXR + Cryptomatte reader, dial glaze, Caveat note ink, light-pass smoothing |
| `geo.py` | once per layout: dial plane homography + UV triangles, note meshes in pixels (`python geo.py scene.blend W H geo.json`) |
| `today.py` | loader/validator for `today.json`, AM/PM sector placement |
| `crops.py` | browser path: per-key small PNG crops + view-transform LUT for `scene/live/player.html` |
| `blend_tools.py`, `test_relight.py`, `test_player.py/.js` | test rig: blank baseline, ground-truth texture swap, RMSE, headless Chromium |

`new = beauty + (DiffDir+DiffInd)(newD − DiffCol) [+ (GlossDir+GlossInd)(newG − GlossCol)]`, inside the Cryptomatte mask of each object.

## Things that differ from the plan
- **The dial is metallic in this asset**, not matte: DiffCol is about 0.005 and the paint lives in GlossCol. A DiffCol-only swap changes nothing. The dial is therefore swapped on both diffuse and glossy albedo (the glaze multiplies the base colour). The notes are diffuse only. If a final dial texture is truly matte, nothing changes in the code.
- `Clock_Body` is the whole clock case, so the dial is selected by Cryptomatte `Clock_Body` plus the projected dial plane (homography from `geo.py`). Notes use per-pixel UV from the rasterised note mesh (they curl).
- The raw light passes are noisy while Combined is denoised, so light is smoothed with a normal/depth/shading-guided bilateral filter before use (`smooth_light`). Without it the dial RMSE roughly doubles at 256 spp. At the GPU run's 1024 spp it matters less but stays on.
- The EXRs for the browser crops must come from the scene without moving parts, like the sprite base.

## Test: relight vs a true re-render (960 x 621, 256 spp, CPU, 15:00, `LAYOUT=headon2`)
Ground truth: same scene, dial atlas and note textures changed on disk, re-rendered with a different noise seed. RMSE in 8-bit display units (0 to 255):

| region | relit vs truth | no relight vs truth |
|---|---|---|
| dial, changed pixels (6599) | 3.44 | 24.03 |
| notes, changed pixels (325) | 1.67 | 9.60 |
| all changed pixels | 3.38 | 23.34 |
| unchanged pixels in same objects (noise floor) | 1.56 | 1.47 |
| whole frame | 1.30 | 2.76 |

Browser path (8-bit crops, grey tone LUT, JPEG base): dial 3.39, notes 2.17, whole frame 1.80 vs truth. It differs from the Python path by 2.2 / 1.3 / 1.5.
Limits: the notes are only 25 to 60 px tall at 960 px wide, so the handwriting is a few pixels; it should be re-checked at 2880. One scene, one time of day, one seed.

## Web app (scene-webapp)
`scene/live/player.html` is now a daily app: hidden edit panel (button bottom right, or key `e`), to-dos in localStorage (3 per sheet, overflow to the next sheet, tick = struck through), a calendar from a `.ics` file or URL (today only; all-day events and RRULE recurrence are not drawn; TZID is read as local time; a URL needs CORS), export/import of `today.json`, and `?mode=desk|basic&fps=30|60|120&bar=0|1&src=file`. Test: `node scene/live/test_webapp.js` (fixture sprites in `scene/live/fixture`, regenerate with `make_fixture.py`). The RMSE table above was measured with the earlier layout (5 lines on 2 sheets); the notes row is not comparable with the 3-per-sheet layout until the truth render is redone.
