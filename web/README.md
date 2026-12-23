# The earlier clock

The first version, a Victorian clock with a simulated gear train and a cuckoo, is still in this repository (paths from its root):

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
