# Later: the study that looks out on a farm

Status: plan only. The current goal is the 2D clock wallpaper in `mac/`.

## The scene

- A study with bookshelves; the grandfather clock stands in a corner.
- A window looks out on a summer farm: a field, a tree, hay bales in the distance, a low hill.
- Beside the window: a bulletin board and a desk carrying the day's to-dos and calendar, next to the ones on the clock.
- Always summer for now. Seasons could change weekly later.

## Rule: render the scene once, run almost nothing live

Everything but the clock's moving parts and the paper on the board is pre-rendered offline, path-traced for a photoreal look with as much CPU as it takes. At run time the app only blends images and draws a few small layers, so battery use stays close to a still wallpaper.

### Offline (Blender, Cycles)

1. **Model the scene** and fix the camera. Before rendering, an explore mode (below) is used to choose the viewport.
2. **Sun keyframes:** one render per sun position through a summer day, every 20 to 30 minutes, about 40 in all. The sun's position changes shadows, so it needs real renders.
3. **Light passes per keyframe**, kept separate in linear light: sun, sky, interior lamp, clock face lamp. Light adds linearly, so at run time `image = sun*a + sky*b + lamp*c` gives any brightness and tint, such as a warmer evening or a hazy sky, from the same few renders. This is the main trick: few renders, continuous lighting.
4. **Weather variants:** clear, partly cloudy, overcast, and possibly rain on the glass, as different sky and sun weights plus a few extra renders where the look really differs.
5. **Masks:**
   - the window, so cloud shadows can move over the field only;
   - the clock's hands, pendulum, cuckoo door and date windows;
   - the board and desk paper, so live text can be mapped onto them.
6. **Optional motion:** short looping clips for grass and leaves (10 to 20 s, low resolution, inside the window mask only).

Storage estimate: about 40 keyframes × 4 passes × 3 weathers as HEIC/AVIF at screen size gives roughly 150 to 300 MB.

### At run time (the Mac app)

- **Lighting:** pick the two keyframes either side of the current sun time and cross-fade them over minutes, so no change is visible. Re-weight the passes about once a minute. This is a GPU image blend (Core Image or Metal), almost free.
- **Clouds:** a soft noise texture drifting slowly, multiplied into the sun pass through the window mask. Clouds then pass over the field without any re-rendering.
- **Weather:** a free weather feed (no key needed, such as Open-Meteo) picks the variant every 30 to 60 minutes. Changes cross-fade.
- **The clock** has two layers:
  - The case and face are pre-rendered with everything else.
  - Hands, pendulum, cuckoo and date drums are live layers. They use the existing gear simulation and are tinted by the same light weights, so they match the room.
  - The pendulum could also be a short pre-rendered loop (one swing is 2 s, so 60 frames), timed to the real seconds.
- **Paper on the board and desk:** to-dos and calendar are drawn as text, warped onto the paper with the board's perspective and multiplied by its lighting. They change only when the data changes.
- **Battery:**
  - lighting updates at most once a minute;
  - live layers run at 30 fps, or lower on battery;
  - drawing stops completely when the desktop is covered (macOS window occlusion).

### Explore mode

A lightweight real-time version of the same scene (glTF exported from Blender, shown with three.js or SceneKit) to walk around in and set the viewport. Once the camera is chosen, the offline renders are made from it. Explore mode is never the wallpaper.

## Open questions and risks

- **Photoreal needs real assets:** books, wood, plants, hay and the tree. Modelling everything procedurally will look good but not photoreal. CC0 libraries (for example Poly Haven) would close most of that gap but need network access when the assets are made.
- **Where to render:** Cycles on this Linux box runs on CPU only and is slow. The Mac's GPU, through Metal, is faster.
- **Matching the clock:** the live layers have to match the pre-rendered case exactly in perspective and lighting. Rendering the hands and pendulum as their own Blender passes at a few angles and rotating them live is the safe way.

## Decisions (Dec 2026)

- **Place and day:** the Langhe hills, Piedmont, northern Italy (44.65° N, 8.02° E, 400 m), 15 July.
  - Sunrise 05:56, solar noon 13:33, sunset 21:10 (CEST). The sun peaks at 66.8°.
  - `docs/sun_langhe_2026-07-15.csv` gives elevation and azimuth every 10 minutes (pvlib, SPA algorithm).
  - That makes 91 keyframes with the sun up, and about 102 including twilight. Night is a few lamp-lit frames.
- **Window faces west-southwest (azimuth about 250°):** morning light is soft and indirect, and in the afternoon and evening sun crosses the floor and the clock.
- **View:**
  - The window takes only part of the frame and the landscape is far away, so plants need no close-up detail.
  - A field sloping down to the left, with one lone broadleaf tree on the slope.
  - The tree's base sits below the crest, so the trunk never meets the ground in view.
- **No photo backplates (HDRIs) for the view:** a photo's sun is fixed and can't follow the day.
  - The sky is Blender's physical sky model, driven by the sun table above.
  - Terrain, the tree and one or two volumetric clouds are real 3D.
- **Clouds:** one or two volumetric clouds. Their positions come from a formula of the time of day, so each frame is reproducible with no simulation. They drift a few degrees over the whole day. No wind, no rain, no hail.
- **Rendering:** at Retina size, about 100 frames.
  - On a cloud GPU (NVIDIA, Cycles with OptiX), each frame takes minutes; the whole set is a few hours.
  - On this session's 4 CPUs, each frame takes an hour or more.
  - The render script downloads the CC0 assets by ID itself, so the machine needs no hand-copied files.

## Live notes and clock events without re-rendering

The camera never moves, so every note and the clock dial sit at the same pixels in all ~100 keyframes.
Per keyframe we render, besides the beauty image:

- **Blank beauty**: notes and dial rendered with plain white paper / plain dial (no text).
- **Light map**: for note and dial pixels only, `beauty_white / albedo_white` = how much light lands there
  (sun patch, shadow, lamp). Stored as a small greyscale PNG.
- Once, for the whole scene: **`overlay.json`** with each note's 4 screen-space corners (`Note_0..11`)
  and the dial centre + ellipse, plus an occlusion mask for anything in front of them.

At runtime the app draws the to-do text (handwriting font) into each note's quad and the event arcs
onto the dial ellipse with a perspective warp, multiplies by that keyframe's light map, and composites
under the occlusion mask. Cross-fading keyframes cross-fades the light maps too, so text darkens
with the evening light. Editing a to-do or getting a new event costs one 2D composite, never a render.

## Live layers, decided (Dec 2026)

The 2D painted overlay was rejected: it looked painted on. The live parts are rendered by Blender in the scene's real light.

**Clock hands: pre-rendered.** They are 3D, chunky, stand off the dial and cast shadows, so they are rendered, never drawn.
- Each hand is rendered alone in a small dial-sized crop, with the dial as a Cycles *shadow catcher*. That gives a hand layer with colour, coverage and its own shadow.
- Positions: minute hand 60, hour hand 144 (every 5 min), second hand 60.
- Lighting: the dial's light changes slowly, so these crops are rendered at one lighting keyframe every 30 min (34 keyframes) and cross-faded between them.
- That is about 264 crops × 34 keyframes ≈ 9,000 small renders, a few hours on one GPU.
- Stacking at runtime: dial → hour (+shadow) → minute (+shadow) → second. Hands do not shadow each other; that is acceptable.

**Day's events: big highlighted pie sectors on the dial, updated daily, no re-render.**
- With each dial crop we also store the diffuse light passes (direct + indirect) and the dial's albedo.
- A new event colouring is a new albedo: the dial texture with tinted sectors. The result is `beauty + light × (new_albedo − old_albedo)`, the standard albedo-swap / relight trick. It is exact for the flat, matte dial paint and instant for every keyframe.
  In the draft clock asset the dial is metallic (paint in GlossCol, DiffCol about 0), so the swap is applied to both the diffuse and glossy albedo. Tested against a true re-render: dial RMSE 3.4/255 (noise floor 1.6). See `scene/relight/README.md`; data format in `docs/today-json.md`.

**To-do notes:** the same albedo swap on the notes (flat matte paper). A real region re-render stays available as a check.

## Live vs pre-rendered vs re-render (laptop-friendly plan)

| Part | How | Cost on the Mac | Toggle |
|---|---|---|---|
| Room, view, daylight | 102 keyframes (every 10 min), cross-faded | 2-image blend, about 1 fps is enough | no |
| Evening light change | the same cross-fade, plus an optional live warmth/exposure grade | negligible | no |
| Pendulum swing | 16 pre-rendered frames per lighting keyframe, played as a sine | small region at 30 fps | yes |
| Hands (h/m/s) | pre-rendered sprites with shadows, per 30-min lighting keyframe | 1 small redraw per second | seconds hand yes |
| Calendar slices on dial | albedo swap: stored dial light × new colours, computed once per change | ms, once | no |
| To-do notes | same albedo swap on the notes | ms, once | no |
| Dust in sunbeams | Metal particles masked by a pre-rendered per-keyframe "sunbeam mask" | GPU, low | yes (off on battery) |
| Lens dust / shimmer | Metal overlay | GPU, very low | yes |
| New furniture, camera, note layout | real re-render on a GPU box | offline | n/a |

Data in: the existing iCal link, plus a local JSON (`~/Clock/today.json`: events and to-dos) or a URL the app polls.
Battery: on battery or when hidden, the pendulum and dust pause and the seconds hand stops. macOS reports both (power source and window occlusion).
