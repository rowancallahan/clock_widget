// Drive scene/live/player_rig.html in headless Chromium with a made-up clock at 15:00 and save the patched base layer.
// usage: node test_player.js playerdir today.json out.png      (playerdir has index.html + sprites/{meta.json,base.jpg,*.png})
const {chromium} = require("playwright"), http = require("http"), fs = require("fs"), path = require("path");
const [dir, today, out] = process.argv.slice(2);
const srv = http.createServer((q, r) => { const u = q.url.split("?")[0]; const f = path.join(dir, u === "/" ? "index.html" : u);
  const t = {".html": "text/html", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".ttf": "font/ttf"}[path.extname(f)];
  fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, {"content-type": t}); r.end(b); } }); }).listen(0, async () => {
  const b = await chromium.launch(), ctx = await b.newContext({timezoneId: "UTC", viewport: {width: 1000, height: 700}}), pg = await ctx.newPage();
  await pg.clock.setFixedTime(new Date("2026-12-17T15:00:00Z")); const errs = [];
  const T = JSON.parse(fs.readFileSync(today, "utf8")), f = x => T.date.replace(/-/g, "") + "T" + x.replace(":", "") + "00";   // the app keeps state in localStorage: seed it from today.json
  await pg.addInitScript(([todos, ics]) => { localStorage.setItem("clock.todos", JSON.stringify(todos)); localStorage.setItem("clock.ics", JSON.stringify(ics)); },
    [T.todos.map(t => ({t, done: false})), "BEGIN:VCALENDAR\n" + T.events.map(e => `BEGIN:VEVENT\nDTSTART:${f(e.start)}\nDTEND:${f(e.end)}\nEND:VEVENT\n`).join("") + "END:VCALENDAR"]);
  pg.on("pageerror", e => errs.push(String(e))); pg.on("console", m => m.type() === "error" && errs.push(m.text()));
  await pg.goto(`http://localhost:${srv.address().port}/?anyday&perSheet=5`); await pg.waitForFunction("typeof RLkey !== 'undefined' && RLkey !== undefined", null, {timeout: 60000}).catch(() => {});
  if (errs.length || (await pg.$eval("#err", e => e.textContent))) { console.log("PAGE ERRORS:", errs, await pg.$eval("#err", e => e.textContent)); process.exitCode = 1; }
  else { const data = await pg.evaluate(async () => { const bl = await base.convertToBlob(), a = new Uint8Array(await bl.arrayBuffer()); let s = ""; for (const c of a) s += String.fromCharCode(c); return btoa(s); });
    fs.writeFileSync(out, Buffer.from(data, "base64")); console.log("saved", out); }
  await b.close(); srv.close(); });
