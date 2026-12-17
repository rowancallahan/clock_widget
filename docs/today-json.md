# `today.json`

The daily input for the clock wallpaper: today's calendar events (dial sectors) and to-dos (two notes on the cork board).
Default location `~/Clock/today.json`. Never commit a real one; `scene/relight/today.example.json` is made-up.

```json
{
  "date": "2026-12-17",
  "events": [
    {"start": "09:00", "end": "10:30", "title": "Example standup", "color": "#d94f38"}
  ],
  "todos": ["call the vet", "pay rent", "buy stamps"]
}
```

| field | rule |
|---|---|
| `date` | `YYYY-MM-DD`, local date. The browser player refuses a file for another day (add `?anyday` to the player URL to test). |
| `events[]` | at most 12. Exactly the keys `start`, `end`, `title`, `color`. |
| `start`, `end` | 24 h `HH:MM`, `start < end`. No event crosses midnight: split it in two. |
| `color` | `#rrggbb` (sRGB). |
| `title` | string, kept for the app's own use. Not drawn on the dial. |
| `todos` | at most 10 strings, 1 to 28 characters, no newlines. Items 0 to 4 go on `Note_0`, 5 to 9 on `Note_1`. Five lines of Caveat fit a US Letter sheet. |

No extra keys, no missing keys: the loaders `assert` and stop. (`scene/relight/today.py`, and `checkToday` in `scene/live/player.html`.)

## Dial placement (12 hour)

The dial has 12 hours, the day has 24. Before 12:00 the dial shows events that overlap 00:00 to 12:00. From 12:00 it shows those that overlap 12:00 to 24:00. An event that straddles noon is clipped to the half being shown. Angle is clockwise from 12 o'clock, 30 degrees per hour. The player re-evaluates this each 30 s, so the dial flips at noon without a reload.

Each event is a pie sector between 0.045 m and 0.125 m from the centre (dial plane). It is a **glaze**: the colour multiplies the dial's own base colour, `new = old × ((1 − 0.85) + 0.85 × colour)`, so numerals and print stay visible through it.

## Two ways to use it

1. **Python, full quality**: `python scene/relight/relight.py key.exr geo.json today.json out.png --blend scene.blend --hour 15`. Reads the multilayer EXR of one key time and writes the PNG.
2. **Browser, no Python**: `scene/live/player.html` keeps to-dos and the calendar in `localStorage` (edit panel: the faint pencil button, bottom right; 3 to-dos per sheet, 6 in all) and recolours small crops (see `scene/relight/crops.py`). `Export`/`Import` in the panel read and write this `today.json` format (import needs today's date, or `?anyday`). Calendar: a local `.ics` file or a URL typed into the panel (timed VEVENTs of today; DAILY/WEEKLY recurrence; floating and TZID times are taken as local). Only active when the sprite set was packed with `relight/` crops. Anything wrong throws and shows a red banner. URL params: `mode=desk|basic`, `fps=30|60|120`. Test: `sh scene/live/test_app.sh`.

## Notes and caveats

- Load with `scene/relight/today.load(path)`; it returns the validated dict.
- The loader does not read a calendar. Something else (a script, the Mac app) writes this file. Keep real calendar data out of the repo.
- Handwriting is Caveat (`scene/overlay/Caveat.ttf`), dark blue ink, rendered into the note's UV space.
