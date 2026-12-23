# Clock Scene

A Mac desktop wallpaper and screensaver: a study in a farmhouse in the Langhe hills, Italy, with a grandfather clock that tells your real time. The light in the room and outside follows the time of day.

![The study at 1:47 pm, with a Pomodoro running](previews/clock_app.jpg)

![6:20 am, 10:10 am, 5 pm and 8:45 pm](previews/clock_day.jpg)

## Install

You need macOS 13 or later and about 3 GB free. Open **Terminal** and paste:

```
cd ~/Downloads && curl -fL https://github.com/rowancallahan/clock_widget/archive/refs/heads/download.tar.gz | tar xzf - && bash clock_widget-download/install.sh
```

It downloads about 500 MB, builds the app on your Mac and starts it. When it's done you can delete `clock_widget-download` from Downloads. If it says `swiftc` is missing, run `xcode-select --install`, then paste the line again.

You get:
- **The wallpaper**: `~/Applications/Clock Scene.app`, running, with a 🕰 in the menu bar.
- **The screensaver**: choose **Clock Scene** in System Settings > Screen Saver.

## Use

Everything is in the 🕰 menu:

| Menu | What it does |
|---|---|
| Desktop / Full screen | Wallpaper behind your icons, or the whole screen (Esc goes back) |
| Start 25 min: one day of work | A whole day in 25 minutes: the light and the clock hands run from 5:40 am to 9:25 pm. Your meetings step aside, and a red ring around the dial shrinks to nothing as the day ends. Afterwards the real time comes back |
| Break 5 min, Long break 15 min, Stop | A Pomodoro: a coloured band on the clock that shrinks to nothing |
| Edit notes… | Opens the two notes on the board |
| Calendar link… | Shows your meetings as coloured slices on the clock |
| Light: clock hands only | The picture follows the time of day and the hands turn; nothing else moves. Uses almost nothing |
| Rich: pendulum and quiet movement | The default. The pendulum swings, the light drifts, leaves stir, glass and brass gleam, all barely visible. Low Power Mode switches to Light |
| Quiet movement (slider) | How strong the movement in Rich is: left is off, 1 is the barely visible default, far right is exaggerated so you can check that it works. The line above says whether it is being drawn |
| Uses … % of one core | What the clock costs your Mac right now |
| Start at login | Starts the clock when you log in |

In full screen, **P** starts or pauses the Pomodoro, **B** starts a break and **Esc** stops it.

### Calendar

The clock shows timed meetings in the next 12 hours; all-day events are left out. To add yours: in Google Calendar, open Settings > your calendar > Integrate calendar, copy the **secret address in iCal format**, and paste it into **Calendar link…**. It is saved only on your Mac, in `~/Clock/ical.txt`, and checked every 5 minutes and when you open the menu, though Google itself can take a while to pass changes on. Anyone with that address can read your calendar, so don't share it.

### Notes

The two notes on the board are two text files on your Mac:

- `~/Clock/note-1.md`: the left note
- `~/Clock/note-2.md`: the right note

Edit them with **Edit notes…** in the menu or any editor; the board follows within a few seconds. Long text wraps and gets smaller. Simple markdown works: headings, lists and **bold** lose their marks, and `- [x] done` is crossed out. An empty file is a blank note.

Any program or agent that can write files on your Mac can use them. For example, tell your agent: "Keep my top three tasks in `~/Clock/note-1.md`, one per line as `- [ ] task`, and tick them off when they are done." Or from Terminal: `echo "- [ ] water the plants" >> ~/Clock/note-2.md`

### If something looks wrong

The app writes what happened (page reloads, screen changes, failed calendar downloads) to `~/Library/Logs/Clock Scene.log`.

## Uninstall

Quit Clock Scene from the 🕰 menu, then:

```
rm -rf ~/Applications/"Clock Scene.app" ~/Library/"Screen Savers/Clock Scene.saver" ~/Library/"Application Support"/Clock ~/Library/Logs/"Clock Scene.log" ~/Clock/ical.txt ~/Clock/note-[12].md ~/Library/Containers/com.apple.ScreenSaver.Engine.legacyScreenSaver/Data/Library/"Application Support"/Clock
```

## How it works

The room is a Blender scene rendered as 354 pictures through one July day, with one every minute around sunrise and sunset. The app fades between them and draws the hands, pendulum, meetings, Pomodoro and notes on top, lit to match. The page itself makes no network requests; the app only downloads your calendar.

- `scene/`: the Blender scene. `scene/gpurender/` renders and packs it, `scene/live/` is the live clock page.
- The `download` branch: the ready-to-install package (large; to work on the code only, clone with `--single-branch`).
- `mac/`: the app, the screensaver and the installer ([details](mac/README.md)). Each change is built and run on a Mac by GitHub Actions.

## Credits

Contains modified Copernicus Sentinel data (2024). Mountains: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under Copernicus by the European Union and ESA; all rights reserved. Nearer terrain: [Terrain Tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md). Models and textures: [Poly Haven](https://polyhaven.com) (CC0). Handwriting: Caveat (SIL OFL).

---

# The earlier clock

The first version, a Victorian clock with a simulated gear train and a cuckoo, is still here:

- `mac/clock-desktop.html`: the standalone clock page (generated, see below).
- `web/index.html`: the full "Today" page (clock, tower, movement, schedule) as it runs as a Claude artifact with the Google Calendar connector.
- `web/src/`: pieces inlined into the page. `web/index.html` is the source of truth: some later fixes were made only there, so `sim.js` and `cal.js` can lag behind it.
  - `sim.js`: gear train solver.
  - `cal.js`: calendar work.
  - `bird/`: 3D cuckoo, doors, choreography and the cuckoo mechanism.
  - `ical.js`: iCal parser for the desktop copy.
  - `mkdesk.py`: builds the desktop copy: `python3 web/src/mkdesk.py web/index.html web/src/ical.js mac/clock-desktop.html`.
- `web/tools/`: checks.
  - `node web/tools/kin2.js`: gear ratios and mesh phases.
  - `node web/tools/asserts.js <abs path to page>`: loads every view in Chromium and counts failed asserts and errors. Needs Playwright.
- `widget/`: the iPhone widget (Claude app) source: `widget.js`, `widget.json`.
