# Clock Scene

A Mac wallpaper, screensaver and Pomodoro timer. A grandfather clock shows the real time, and the light in the room follows the time of day.

![The room at 1:47 pm](previews/clock_app.jpg)

## Install

Needs macOS 13 or later and 3 GB free. Paste into Terminal:

```
cd ~/Downloads && curl -fL https://github.com/rowancallahan/clock_widget/archive/refs/heads/download.tar.gz | tar xzf - && bash clock_widget-download/install.sh
```

- The download is about 500 MB.
- If `swiftc` is missing, run `xcode-select --install`, then paste the line again.
- For the screensaver, pick **Clock Scene** in System Settings > Screen Saver.

## Use

Click 🕰 in the menu bar.

| Menu | |
|---|---|
| Desktop / Full screen | Wallpaper, or the whole screen (Esc to leave) |
| Start 25 min | Pomodoro. The clock runs through a whole day in 25 minutes; the red ring is the time left |
| Break / Long break / Stop | 5 minutes, 15 minutes, stop |
| Edit notes… | Edit the two notes on the board |
| Calendar link… | Show your meetings on the clock |
| Light | Only the hands and the daylight change. Lowest power use |
| Rich | Adds the pendulum and slight movement (default). The slider sets how much |
| Start at login | |

Full screen keys: **P** start or pause, **B** break, **Esc** stop.

### Notes

The notes are two files: `~/Clock/note-1.md` (left) and `~/Clock/note-2.md` (right). Edit them by hand, or let a script or an agent on your Mac write them. The board updates within a few seconds. `- [x] task` is crossed out.

### Calendar

In Google Calendar: Settings > your calendar > Integrate calendar. Copy the **secret address in iCal format** and paste it into **Calendar link…**.

- Shows timed meetings in the next 12 hours, not all-day events.
- Checked every 5 minutes. Google can take longer to pass on changes.
- The link stays on your Mac. Don't share it: anyone who has it can read your calendar.

### Problems

See `~/Library/Logs/Clock Scene.log`.

## Uninstall

Quit from the 🕰 menu, then:

```
rm -rf ~/Applications/"Clock Scene.app" ~/Library/"Screen Savers/Clock Scene.saver" ~/Library/"Application Support"/Clock ~/Library/Logs/"Clock Scene.log" ~/Library/Containers/com.apple.ScreenSaver.Engine.legacyScreenSaver/Data/Library/"Application Support"/Clock
```

Your notes and calendar link stay in `~/Clock`. Delete that folder too if you don't need them.

## Code

- `mac/`: app, screensaver, installer
- `scene/live/`: the clock page
- `scene/`: the Blender scene, rendered as 354 pictures of one day
- `web/`, `widget/`: [an earlier clock](web/README.md)
- `download` branch: the install package. To get only the code, clone with `--single-branch`

## Credits

Contains modified Copernicus Sentinel data (2024). Mountains: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under Copernicus by the European Union and ESA; all rights reserved. Nearer terrain: [Terrain Tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md). Models and textures: [Poly Haven](https://polyhaven.com) (CC0). Handwriting: Caveat (SIL OFL).
