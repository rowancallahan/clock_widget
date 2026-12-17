// Screenshot of the real pack with made-up to-dos and a fake calendar.  node shot_real.js packdir out.png
const {chromium} = require("playwright"), {spawn} = require("child_process"), assert = require("assert");
const [dir, out] = process.argv.slice(2), P = 8766, srv = spawn("python3", ["-m", "http.server", String(P), "-d", dir], {stdio: "ignore"});
const ICS = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20261217T130000\nDTEND:20261217T143000\nSUMMARY:Fake A\nEND:VEVENT\nBEGIN:VEVENT\nDTSTART:20261217T170000\nDTEND:20261217T183000\nSUMMARY:Fake B\nEND:VEVENT\nBEGIN:VEVENT\nDTSTART:20261217T193000\nDTEND:20261217T213000\nSUMMARY:Fake C\nEND:VEVENT\nEND:VCALENDAR";
(async () => { await new Promise(r => setTimeout(r, 1000));
  const b = await chromium.launch(), ctx = await b.newContext({timezoneId: "UTC", viewport: {width: 1440, height: 932}}), pg = await ctx.newPage(), errs = [];
  pg.on("pageerror", e => errs.push(String(e))); pg.on("console", m => m.type() === "error" && errs.push(m.text()));
  await pg.clock.setFixedTime(new Date("2026-12-17T20:30:00Z"));
  await pg.addInitScript(i => { localStorage.setItem("clock.todos", JSON.stringify(i[0])); localStorage.setItem("clock.ics", JSON.stringify(i[1])); },
    [[["call the vet", "pay rent", "buy stamps", "email Marta", "water plants"].map((t, i) => ({t, done: i == 1}))][0], ICS]);
  await pg.goto(`http://localhost:${P}/`); await pg.waitForFunction("document.body.dataset.half && document.body.dataset.up", null, {timeout: 120000});
  await pg.waitForTimeout(3000); await pg.screenshot({path: out}); assert.equal(await pg.$eval("#err", e => e.textContent), ""); assert.deepEqual(errs, []);
  console.log("saved", out); await b.close(); srv.kill(); })().catch(e => { console.error(e); srv.kill(); process.exit(1); });
