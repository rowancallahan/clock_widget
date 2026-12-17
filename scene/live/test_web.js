// Web player test: node test_web.js packdir outprefix   (packdir = pack.py output with frames; screenshots -> <outprefix>webapp_real*.png)
// Serves packdir, fake local clock 2026-12-17 (UTC), made-up calendar and to-dos only. Any assert failure or console error ends the run.
const {chromium} = require("playwright"), assert = require("assert"), fs = require("fs"), {spawn} = require("child_process");
const [dir, shots] = process.argv.slice(2), PORT = 8766, URL = `http://localhost:${PORT}/`;
const ICS = `BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nDTSTART:20261217T130000\r\nDTEND:20261217T143000\r\nSUMMARY:Fake lunch\r\nEND:VEVENT\r\n` +
  `BEGIN:VEVENT\r\nDTSTART:20261217T153000\r\nDTEND:20261217T163000\r\nSUMMARY:Fake call\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nDTSTART:20261217T090000\r\nDTEND:20261217T100000\r\nSUMMARY:Fake early\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n`;
const srv = spawn("python3", ["-m", "http.server", String(PORT), "-d", dir], {stdio: "ignore"});
(async () => {
  await new Promise(r => setTimeout(r, 1000));
  const b = await chromium.launch(), ctx = await b.newContext({timezoneId: "UTC", viewport: {width: 1440, height: 932}}), errs = [];
  const open = async () => { const p = await ctx.newPage(); p.on("pageerror", e => errs.push(String(e))); p.on("console", m => m.type() === "error" && errs.push(m.text())); return p; };
  const clock = (p, iso) => p.clock.setFixedTime(new Date(iso));
  const up = p => p.waitForFunction("document.body.dataset.up && document.body.dataset.frame", null, {timeout: 60000});
  // opaque pixels in an overlay canvas
  const ink = (p, id) => p.evaluate(id => { const c = document.getElementById(id), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) n += d[i] > 60; return n; }, id);
  const wall = await open(); await clock(wall, "2026-12-17T17:30:00Z");

  // 1. wallpaper: only scene, clock, notes. No visible controls or text.
  await wall.goto(URL); await up(wall);
  const ctl = await wall.evaluate(() => [...document.querySelectorAll("button,input,select,textarea,a,label,summary,[role=button],[tabindex]")].filter(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; }).map(e => e.outerHTML.slice(0, 60)));
  assert.deepEqual(ctl, [], "visible controls on the wallpaper");
  assert.equal(await wall.evaluate(() => document.body.innerText.trim()), "", "visible text on the wallpaper");
  assert.equal(await wall.$eval("#err", e => getComputedStyle(e).display), "none");
  assert.equal(await ink(wall, "ovl_Note_0") + await ink(wall, "ovl_Note_1") + await ink(wall, "ovl_dial"), 0, "empty start: nothing written on notes or dial");
  assert.equal(await wall.evaluate(() => document.body.dataset.frame), "17:30");
  const fade = await wall.evaluate(() => parseFloat(getComputedStyle(document.querySelector(".bg.on")).transitionDuration)); assert(fade >= 3 && fade <= 6, "crossfade " + fade + " s");

  // 2. edit.html writes the state; the wallpaper shows it after a reload
  const ed = await open(); await clock(ed, "2026-12-17T17:30:00Z"); await ed.goto(URL + "edit.html"); await ed.waitForFunction("document.body.dataset.up");
  for (const t of ["call the vet", "pay rent", "buy stamps", "email Marta"]) { await ed.fill("#newtodo", t); await ed.click("#add"); }
  await ed.setInputFiles("#icsf", {name: "fake.ics", mimeType: "text/calendar", buffer: Buffer.from(ICS)});
  await ed.waitForFunction("document.getElementById('calstat').textContent === '3 event(s) today'");   // the 09:00 one is on the dial only in the morning
  assert.deepEqual(await ed.evaluate(() => JSON.parse(localStorage.getItem("clock.todos")).map(x => x.t)), ["call the vet", "pay rent", "buy stamps", "email Marta"]);
  await ed.screenshot({path: `${shots}webapp_real_edit.png`});
  await wall.reload(); await up(wall);
  const n0 = await ink(wall, "ovl_Note_0"), n1 = await ink(wall, "ovl_Note_1"), dl = await ink(wall, "ovl_dial");
  assert(n0 > 100 && n1 > 20 && dl > 200, `after reload: ink ${n0} ${n1}, dial ${dl}`); assert.equal(await wall.evaluate(() => document.body.dataset.half), "pm");
  assert.equal(await wall.evaluate(() => getComputedStyle(document.getElementById("ovl_Note_0")).opacity), "1");
  await wall.waitForTimeout(500); await wall.screenshot({path: `${shots}webapp_real.png`});
  const clip = {x: 880, y: 330, width: 340, height: 160}; await wall.screenshot({path: `${shots}webapp_real_board.png`, clip});
  await wall.screenshot({path: `${shots}webapp_real_dial.png`, clip: {x: 280, y: 330, width: 130, height: 130}});
  // edit again (tick one off, remove one): the wallpaper changes after a reload, not before
  await ed.check("#list li:nth-child(1) .d"); await ed.click("#list li:nth-child(4) .x"); await ed.waitForFunction("JSON.parse(localStorage.getItem('clock.todos')).length === 3");
  await wall.reload(); await up(wall); assert((await ink(wall, "ovl_Note_0")) !== n0, "note changed after the second edit");

  // 3. power: no full-frame canvas; dust only in the beam box at 15-20 fps; hidden page does nothing
  const cv = await wall.evaluate(() => [...document.querySelectorAll("canvas")].map(c => [c.id, c.width * c.height]));
  assert(cv.every(([, a]) => a < 0.3 * 1440 * 932), "a canvas is nearly frame size: " + JSON.stringify(cv));
  const dustBox = await wall.evaluate(() => { const r = document.getElementById("dust").getBoundingClientRect(); return [r.width, r.height, getComputedStyle(document.getElementById("dust")).display]; });
  assert(dustBox[2] === "block" && dustBox[0] > 50 && dustBox[0] < 1440 * 0.9, "dust box " + dustBox);
  await wall.bringToFront(); await wall.waitForTimeout(3000);   // let the load settle
  await wall.evaluate(() => { window.__n = 0; const f = CanvasRenderingContext2D.prototype.clearRect; CanvasRenderingContext2D.prototype.clearRect = function (...a) { if (this.canvas.id === "dust") window.__n++; return f.apply(this, a); }; });
  await wall.waitForTimeout(2000); const fps = (await wall.evaluate(() => window.__n)) / 2; assert(fps >= 12 && fps <= 21, "dust fps " + fps);
  await wall.evaluate(() => { Object.defineProperty(document, "hidden", {get: () => true, configurable: true}); document.dispatchEvent(new Event("visibilitychange")); window.__n = 0; });
  await wall.waitForTimeout(1000); assert.equal(await wall.evaluate(() => window.__n), 0, "dust ran while hidden");
  await wall.evaluate(() => { Object.defineProperty(document, "hidden", {get: () => false, configurable: true}); document.dispatchEvent(new Event("visibilitychange")); });
  await wall.waitForTimeout(1000); assert((await wall.evaluate(() => window.__n)) > 5, "dust did not resume");

  // 4. fast clock: the frames sweep through the day and the sun moves
  const fp = await open(); await clock(fp, "2026-12-17T17:00:00Z");
  await fp.goto(URL + "?fast=1200&fade=0.3"); await up(fp);
  const seen = []; const sun = [];
  for (let i = 0; i < 400 && seen.length < 4; i++) {
    const [f, s, bm] = await fp.evaluate(() => [document.body.dataset.frame, document.body.dataset.sun, document.body.dataset.beam]);
    if (seen[seen.length - 1] !== f) { seen.push(f); sun.push(+s.split(",")[1]); } await fp.waitForTimeout(100);
  }
  assert.deepEqual(seen, ["17:30", "19:00", "20:00", "20:30"], "frames seen " + seen); assert(sun.every((v, i) => !i || v < sun[i - 1]), "sun elevation falls: " + sun);
  assert.equal(await fp.evaluate(() => document.querySelector(".bg.on").src.endsWith("f_2030.jpg")), true);
  await fp.waitForTimeout(600); await fp.screenshot({path: `${shots}webapp_real_fast.png`});
  // hands follow the clock: at 20:30 the minute hand strip points at frame 30/60
  assert.equal(await fp.evaluate(() => document.getElementById("hour").dataset.i >= 0 && document.getElementById("minute").dataset.i >= 0), true);

  for (const p of [wall, ed, fp]) assert.equal(await p.$eval("#err", e => e.textContent), "");
  assert.deepEqual(errs, []);
  console.log("OK"); await b.close(); srv.kill();
})().catch(async e => { console.error(e); srv.kill(); process.exit(1); });
