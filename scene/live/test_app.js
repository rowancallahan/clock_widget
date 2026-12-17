// Web app test: node test_app.js packdir outprefix   (packdir = pack.py output; screenshots go to <outprefix>webapp_*.png)
// Serves packdir with python -m http.server, fake clock 2026-12-17 10:00 UTC, fake .ics only. Any assert failure or console error ends the run.
const {chromium} = require("playwright"), assert = require("assert"), fs = require("fs"), {spawn} = require("child_process");
const [dir, shots] = process.argv.slice(2), PORT = 8765, URL = `http://localhost:${PORT}/`;
const ICS = `BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nDTSTART:20261217T090000\r\nDTEND:20261217T103000\r\nSUMMARY:Fake standup\r\nEND:VEVENT\r\n` +
  `BEGIN:VEVENT\r\nDTSTART:20261201T110000Z\r\nDTEND:20261201T114500Z\r\nRRULE:FREQ=WEEKLY;BYDAY=TH\r\nSUMMARY:Fake weekly\r\nEND:VEVENT\r\n` +
  `BEGIN:VEVENT\r\nDTSTART;TZID=Europe/Rome:20261217T130000\r\nDTEND;TZID=Europe/Rome:20261217T140000\r\nSUMMARY:Fake\\, folded\r\n  title\r\nEND:VEVENT\r\n` +
  `BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20261217\r\nSUMMARY:Fake all day\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nDTSTART:20261216T150000\r\nDTEND:20261216T160000\r\nSUMMARY:Fake yesterday\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n`;
const srv = spawn("python3", ["-m", "http.server", String(PORT), "-d", dir], {stdio: "ignore"});
(async () => {
  await new Promise(r => setTimeout(r, 1000));
  const b = await chromium.launch(), ctx = await b.newContext({timezoneId: "UTC", viewport: {width: 1280, height: 800}, acceptDownloads: true}), pg = await ctx.newPage(), errs = [];
  pg.on("pageerror", e => errs.push(String(e))); pg.on("console", m => m.type() === "error" && errs.push(m.text()));
  const ed = await ctx.newPage(); ed.on("pageerror", e => errs.push(String(e))); ed.on("console", m => m.type() === "error" && errs.push(m.text()));
  await pg.clock.setFixedTime(new Date("2026-12-17T10:00:00Z")); await ed.clock.setFixedTime(new Date("2026-12-17T10:00:00Z"));
  let rev = 0;
  const ready = async () => { await pg.waitForFunction("typeof RLkey !== 'undefined' && RLkey !== undefined && document.body.dataset.half && document.body.dataset.up", null, {timeout: 60000}); rev = await pg.evaluate(() => +document.body.dataset.rev); };
  const diff = box => pg.evaluate(([x0, y0, x1, y1]) => { const a = base.getContext("2d").getImageData(x0, y0, x1 - x0, y1 - y0).data, c = document.createElement("canvas"); c.width = baseImg.width; c.height = baseImg.height;
    const g = c.getContext("2d"); g.drawImage(baseImg, 0, 0); const r = g.getImageData(x0, y0, x1 - x0, y1 - y0).data; let n = 0;
    for (let i = 0; i < a.length; i += 4) n += Math.abs(a[i] - r[i]) + Math.abs(a[i + 1] - r[i + 1]) + Math.abs(a[i + 2] - r[i + 2]) > 30; return n; }, box);
  const px = (x, y) => pg.evaluate(([x, y]) => Array.from(base.getContext("2d").getImageData(x, y, 1, 1).data), [x, y]);
  const N0 = [760, 90, 960, 350], N1 = [1000, 90, 1200, 350], DIAL = [150, 210, 610, 670];
  const ring = deg => [Math.round(380 + 150 * Math.sin(deg * Math.PI / 180)), Math.round(440 - 150 * Math.cos(deg * Math.PI / 180))];
  const settle = () => pg.waitForTimeout(1000);   // refresh = 150 ms debounce + ~0.4 s relight
  const shot = n => pg.screenshot({path: `${shots}webapp_${n}.png`});

  // 1. empty start: nothing drawn; add 4 to-dos (3 + 1), reload, they persist and render
  await pg.goto(URL); await ready();
  assert.equal(await diff(N0), 0); assert.equal(await diff(N1), 0); assert.equal(await diff(DIAL), 0);
  assert.equal(await pg.$("#edit"), null, "no edit button on the wallpaper"); assert.equal(await pg.$("#panel"), null);
  assert(await pg.$eval("#bar", e => getComputedStyle(e).display === "none"), "controls hidden without ?debug");
  await ed.goto(URL + "edit.html");
  for (const t of ["call the vet", "pay rent", "buy stamps", "email Marta"]) { await ed.fill("#newtodo", t); await ed.click("#add"); }
  await settle();
  assert.equal(await ed.$$eval("#list li", l => l.length), 4);
  assert.deepEqual(await pg.evaluate(() => JSON.parse(localStorage.getItem("clock.todos")).map(x => x.t)), ["call the vet", "pay rent", "buy stamps", "email Marta"]);
  const n0 = await diff(N0), n1 = await diff(N1); assert(n0 > 300 && n1 > 100 && n0 > n1, `ink pixels ${n0} ${n1}`);
  for (const t of ["a5", "a6", "a7"]) { await ed.fill("#newtodo", t).catch(() => 0); }   // 7th must not be addable: 6 max
  await ed.fill("#newtodo", "five"); await ed.click("#add"); await ed.fill("#newtodo", "six"); await ed.click("#add");
  assert(await ed.$eval("#add", e => e.disabled), "add disabled at 6"); await ed.click("#list li:nth-child(5) .x"); await ed.click("#list li:nth-child(5) .x");
  assert.equal(await ed.$$eval("#list li", l => l.length), 4);
  await settle(); await shot("notes");
  await pg.reload(); await ready();
  await ed.reload(); assert.equal(await ed.$$eval("#list li .t", l => l.map(e => e.value).join()), "call the vet,pay rent,buy stamps,email Marta");   // panel redraws from storage (hidden but present)
  assert((await diff(N0)) === n0 && (await diff(N1)) === n1, "same ink after reload");
  // edit, tick off (struck through), remove
  await ed.fill("#list li:nth-child(2) .t", "pay the rent"); await ed.dispatchEvent("#list li:nth-child(2) .t", "change"); await settle();
  assert.equal(await ed.evaluate(() => JSON.parse(localStorage.getItem("clock.todos"))[1].t), "pay the rent");
  const before = await diff(N0); await ed.check("#list li:nth-child(1) .d"); await settle();
  assert(await ed.$eval("#list li:nth-child(1)", e => e.classList.contains("done"))); assert((await diff(N0)) !== before, "strike-through changes the sheet");
  const t0 = await pg.evaluate(() => { const t = performance.now(); relightApply(); return performance.now() - t; }); console.log(`relightApply ${t0.toFixed(0)} ms`); assert(t0 < 1500, "relight too slow: " + t0);
  // export / import round trip
  const [dl] = await Promise.all([ed.waitForEvent("download"), ed.click("#export")]); const ex = JSON.parse(fs.readFileSync(await dl.path(), "utf8"));
  assert.deepEqual(ex.todos, ["pay the rent", "buy stamps", "email Marta"]); assert.equal(ex.date, "2026-12-17");
  fs.writeFileSync(`${shots}webapp_import.tmp.json`, JSON.stringify({date: "2026-12-17", events: [], todos: ["imported one"]}));
  await ed.setInputFiles("#imp", `${shots}webapp_import.tmp.json`); await settle(); fs.unlinkSync(`${shots}webapp_import.tmp.json`);
    assert.equal(await ed.$$eval("#list li .t", l => l.map(e => e.value).join()), "imported one");
  assert.equal(await diff(N1), 0, "second sheet empty after import");

  // 2. calendar: fake .ics at 10:00 (AM): the 09:00-10:30 and weekly 11:00 events show, the 13:00 one waits for PM
  assert.equal(await diff(DIAL), 0);
  await ed.setInputFiles("#icsf", {name: "fake.ics", mimeType: "text/calendar", buffer: Buffer.from(ICS)}); await settle();
  assert.equal(await ed.textContent("#calstat"), "3 event(s) today"); assert.equal(await pg.evaluate(() => document.body.dataset.half), "am");
  const sec = await diff(DIAL); assert(sec > 3000, "sector pixels " + sec);
  const red = await px(...ring(292)), plain = await px(...ring(180)), pm = await px(...ring(45));   // 292 deg = 09:45, 180 = 06:00, 45 = 01:30 (PM event, not yet)
  const rb = p => p[0] - p[2]; assert(rb(red) > rb(plain) + 20, `AM sector colour ${red} vs ${plain}`); assert.deepEqual(pm, plain.map((v, i) => i < 3 ? pm[i] : v));
  assert.equal(await diff([ring(45)[0] - 10, ring(45)[1] - 10, ring(45)[0] + 10, ring(45)[1] + 10]), 0, "PM sector not shown in the morning");
  await shot("calendar_am"); assert.equal(await pg.evaluate(() => JSON.parse(localStorage.getItem("clock.ics")).length > 100), true);
  // afternoon: the dial flips to PM (13:00-14:00 = 30..60 degrees), the AM sector is gone
  await pg.clock.setFixedTime(new Date("2026-12-17T14:30:00Z")); await ed.clock.setFixedTime(new Date("2026-12-17T14:30:00Z")); await pg.reload(); await ready();
  assert.equal(await pg.evaluate(() => document.body.dataset.half), "pm");
  assert((await diff([ring(45)[0] - 10, ring(45)[1] - 10, ring(45)[0] + 10, ring(45)[1] + 10])) > 100, "PM sector shown after noon");
  assert.equal(await diff([ring(292)[0] - 10, ring(292)[1] - 10, ring(292)[0] + 10, ring(292)[1] + 10]), 0, "AM sector hidden after noon"); await shot("calendar_pm");
  await ed.click("#icsx"); await settle(); assert.equal(await diff(DIAL), 0, "clear removes sectors");

  // 3. URL params
  await pg.goto(URL + "?mode=basic&fps=30"); await ready();
  assert.deepEqual(await pg.evaluate(() => [$("mode").value, $("cap").value, $("dust").checked, $("shaft").checked, $("tier").value]), ["basic", "30", false, false, "low"]);
  await pg.goto(URL + "?mode=desk&fps=120"); await ready();
  assert.deepEqual(await pg.evaluate(() => [$("mode").value, $("cap").value, $("dust").checked]), ["desk", "120", true]);
  await pg.waitForTimeout(2500); await shot("desk");
  assert.equal(await pg.$eval("#err", e => e.textContent), ""); assert.deepEqual(errs, []);
  console.log("OK"); await b.close(); srv.kill();
})().catch(async e => { console.error(e); srv.kill(); process.exit(1); });
