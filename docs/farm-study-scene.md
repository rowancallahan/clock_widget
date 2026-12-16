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
