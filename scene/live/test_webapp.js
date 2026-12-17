// Headless check of the daily web app (player.html + fixture sprites). usage: node test_webapp.js   (from anywhere)
// Serves player.html at / and fixture/sprites at /sprites/, with a FAKE calendar at /fake.ics (made-up events, no real data).
// Clock is fixed to 2026-12-17 15:00 UTC. Plain asserts: the first failure throws and the process exits non-zero.
const {chromium} = require("playwright"), http = require("http"), fs = require("fs"), path = require("path"), assert = require("assert");
const HERE = __dirname, OUT = path.join(HERE, "..", "previews");
const FAKE_ICS = `BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//fake//test//EN\r
BEGIN:VEVENT\r\nUID:1@fake\r\nDTSTART:20261217T090000Z\r\nDTEND:20261217T100000Z\r\nSUMMARY:Fake standup\r\nEND:VEVENT\r
BEGIN:VEVENT\r\nUID:2@fake\r\nDTSTART:20261217T130000Z\r\nDTEND:20261217T143000Z\r\nSUMMARY:Fake review\\, with comma\r\nEND:VEVENT\r
BEGIN:VEVENT\r\nUID:3@fake\r\nDTSTART;TZID=Europe/Rome:20261217T160000\r\nDURATION:PT1H\r\nSUMMARY:Fake\r\n  folded title\r\nEND:VEVENT\r
BEGIN:VEVENT\r\nUID:4@fake\r\nDTSTART;VALUE=DATE:20261217\r\nDTEND;VALUE=DATE:20261218\r\nSUMMARY:Fake all-day\r\nEND:VEVENT\r
BEGIN:VEVENT\r\nUID:5@fake\r\nDTSTART:20261218T090000Z\r\nDTEND:20261218T100000Z\r\nSUMMARY:Fake tomorrow\r\nEND:VEVENT\r
END:VCALENDAR\r\n`;
const TYPES = {".html": "text/html", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".ttf": "font/ttf"};
const srv = http.createServer((q, r) => {
  const u = q.url.split("?")[0]; if (u === "/fake.ics") { r.writeHead(200, {"content-type": "text/calendar"}); return r.end(FAKE_ICS); }
  const f = u === "/" ? path.join(HERE, "player.html") : path.join(HERE, "fixture", u);
  assert(f.startsWith(HERE), "path escape");
  fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, {"content-type": TYPES[path.extname(f)]}); r.end(b); } });
});
const diff = (pg, name) => pg.evaluate(n => { const [x0, y0, x1, y1] = RL.regions[n].box, w = x1 - x0, h = y1 - y0, c = new OffscreenCanvas(W, H).getContext("2d");
  c.drawImage(baseImg, 0, 0); const a = c.getImageData(x0, y0, w, h).data, b = base.getContext("2d").getImageData(x0, y0, w, h).data; let s = 0;
  for (let i = 0; i < a.length; i += 4) s += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]); return s; }, name);
(async () => {
  await new Promise(r => srv.listen(0, r)); const url = `http://localhost:${srv.address().port}/`;
  const b = await chromium.launch(), ctx = await b.newContext({timezoneId: "UTC", viewport: {width: 960, height: 760}, deviceScaleFactor: 2, acceptDownloads: true});
  const pg = await ctx.newPage(); await pg.clock.setFixedTime(new Date("2026-12-17T15:00:00Z"));
  const errs = []; pg.on("pageerror", e => errs.push(String(e))); pg.on("console", m => m.type() === "error" && errs.push(m.text()));
  const ready = () => pg.waitForFunction("window.APPREADY === true", null, {timeout: 60000});
  const settle = () => pg.waitForTimeout(700);

  // 1. config params and hidden-by-default panel
  await pg.goto(url + "?mode=basic&fps=30&anyday"); await ready();
  assert.equal(await pg.inputValue("#mode"), "basic"); assert.equal(await pg.inputValue("#cap"), "30");
  assert.equal(await pg.$eval("#panel", e => e.hidden), true, "panel must start hidden");
  assert.equal(await pg.$eval("#edBtn", e => getComputedStyle(e).opacity), "0", "edit button must start invisible");
  assert.equal(await pg.$eval("#ampm", e => e.textContent), "PM dial");
  assert.equal(await diff(pg, "Note_0"), 0, "no to-dos yet, notes untouched"); assert.equal(await diff(pg, "dial"), 0, "no events yet, dial untouched");

  // 2. to-dos: add 4 (3 fill sheet 0, the 4th overflows to sheet 1), tick one off
  await pg.click("#edBtn"); assert.equal(await pg.$eval("#panel", e => e.hidden), false);
  for (const t of ["call the vet", "pay rent", "buy stamps", "water plants"]) { await pg.fill("#todoNew", t); await pg.press("#todoNew", "Enter"); }
  assert.equal(await pg.$$eval("#todoList .row", r => r.length), 4);
  await pg.check("#todoList .row:nth-child(2) input[type=checkbox]"); await settle();
  assert.deepEqual(await pg.evaluate("STATE.todos"), [{text: "call the vet", done: false}, {text: "pay rent", done: true}, {text: "buy stamps", done: false}, {text: "water plants", done: false}]);
  assert((await diff(pg, "Note_0")) > 2000, "sheet 0 shows 3 to-dos"); assert((await diff(pg, "Note_1")) > 300, "4th to-do overflowed onto sheet 1");
  assert.equal(await diff(pg, "Note_2"), 0, "sheet 2 stays blank"); assert.equal(await pg.$eval("#cap3", e => e.textContent), "(4/12)");
  const n0 = await diff(pg, "Note_0");

  // 3. persistence: reload, no state passed in
  await pg.reload(); await ready(); await settle();
  assert.deepEqual(await pg.evaluate("STATE.todos.map(t => t.text + (t.done ? ' [x]' : ''))"), ["call the vet", "pay rent [x]", "buy stamps", "water plants"]);
  assert.equal(await diff(pg, "Note_0"), n0, "same render after reload"); assert.equal(await pg.$$eval("#todoList .row", r => r.length), 4);

  // 4. edit + remove
  assert.equal(await pg.$eval("#panel", e => e.hidden), true); await pg.keyboard.press("e"); assert.equal(await pg.$eval("#panel", e => e.hidden), false, "key e opens the panel");
  await pg.fill("#todoList .row:nth-child(1) input[type=text]", "call the dentist"); await pg.press("#todoList .row:nth-child(1) input[type=text]", "Tab");
  await pg.click("#todoList .row:nth-child(4) button"); await settle();
  assert.deepEqual(await pg.evaluate("STATE.todos.map(t => t.text)"), ["call the dentist", "pay rent", "buy stamps"]);
  assert.equal(await diff(pg, "Note_1"), 0, "overflow sheet empty again");

  // 5. calendar from a file (fake .ics), PM dial at 15:00; today only, all-day and tomorrow skipped
  await pg.setInputFiles("#icsFile", {name: "fake.ics", mimeType: "text/calendar", buffer: Buffer.from(FAKE_ICS)}); await settle();
  const ev = await pg.evaluate("STATE.events.map(e => [e.start, e.end, e.title])");
  assert.deepEqual(ev, [["09:00", "10:00", "Fake standup"], ["13:00", "14:30", "Fake review, with comma"], ["16:00", "17:00", "Fake folded title"]]);
  const dialPM = await diff(pg, "dial"); assert(dialPM > 20000, "PM sectors drawn: " + dialPM);
  // 6. calendar from a URL typed by the user
  await pg.evaluate("STATE.events = []; changed()"); await settle(); assert.equal(await diff(pg, "dial"), 0);
  await pg.fill("#icsUrl", url + "fake.ics"); await pg.click("#icsGo"); await settle();
  assert.equal(await pg.evaluate("STATE.events.length"), 3); assert.equal(await diff(pg, "dial"), dialPM, "same sectors from URL as from file");
  // 7. AM/PM: at 09:00 local the dial shows the AM events instead
  await pg.clock.setFixedTime(new Date("2026-12-17T09:00:00Z")); await pg.evaluate("relightApply()"); await settle();
  assert.equal(await pg.$eval("#ampm", e => e.textContent), "AM dial"); assert.deepEqual(await pg.evaluate("sectorsOf(TODAY, 9).length"), 1);
  assert.equal(await pg.evaluate("sectorsOf(TODAY, 15).length"), 2); await pg.clock.setFixedTime(new Date("2026-12-17T15:00:00Z")); await pg.evaluate("relightApply()"); await settle();
  assert.equal(await diff(pg, "dial"), dialPM);

  // 8. export
  const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#exportBtn")]); const ex = JSON.parse(fs.readFileSync(await dl.path(), "utf8"));
  assert.equal(ex.date, "2026-12-17"); assert.equal(ex.events.length, 3); assert.equal(ex.todos.length, 3);

  // screenshots
  await pg.evaluate("document.getElementById('panel').hidden = true"); await pg.mouse.move(500, 5);
  await pg.screenshot({path: path.join(OUT, "webapp_full.png")});
  const cb = await pg.$eval("#c", e => { const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, k: r.width / 960}; });
  const clip = (x0, y0, x1, y1) => ({x: cb.x + x0 * cb.k, y: cb.y + y0 * cb.k, width: (x1 - x0) * cb.k, height: (y1 - y0) * cb.k});
  await pg.screenshot({path: path.join(OUT, "webapp_dial.png"), clip: clip(0, 110, 170, 330)}); await pg.screenshot({path: path.join(OUT, "webapp_board.png"), clip: clip(590, 225, 710, 335)});
  await pg.evaluate("document.getElementById('panel').hidden = false"); await pg.screenshot({path: path.join(OUT, "webapp_panel.png")});
  assert.deepEqual(errs, [], "console errors: " + errs.join(" | "));

  // 9. bad config fails loudly (banner), not silently
  for (const q of ["?mode=bogus", "?fps=144"]) {
    const p2 = await ctx.newPage(); await p2.goto(url + q); await p2.waitForFunction("document.getElementById('err').style.display === 'block'", null, {timeout: 20000});
    assert(/must be/.test(await p2.$eval("#err", e => e.textContent)), q); await p2.close();
  }
  await b.close(); srv.close(); console.log("webapp test: all assertions passed");
})().catch(e => { console.error(e); process.exit(1); });
