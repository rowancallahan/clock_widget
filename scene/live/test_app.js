// Browser test of the live app (headless Chromium, file:// like the WKWebView/screensaver). Captures screenshots with a mocked clock;
// live/test_measure.py measures them (hand angles from pixels, sectors and notes against the renders) and asserts.
// usage: node test_app.js WEBDIR OUTDIR [cpu]      (cpu: also the 60 s real-time CPU measurement)
"use strict";
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const assert = (c, m) => { if (!c) throw new Error("assert: " + m); };
const [web, out, cpuArg] = process.argv.slice(2); fs.mkdirSync(out, {recursive: true});
const M = JSON.parse(fs.readFileSync(path.join(web, "sprites/meta.json"))), W = M.W, H = M.H, url = "file://" + path.resolve(web, "index.html");
const T = JSON.parse(fs.readFileSync(path.join(path.dirname(path.resolve(web)), "sprites/dial/test_ref.json")));
const R = {W, H, shots: []}, blocked = [];
async function open(browser, q, {tz = "Europe/Rome", time, cal, dsf = 1} = {}) {
  const ctx = await browser.newContext({viewport: {width: W, height: H}, deviceScaleFactor: dsf, timezoneId: tz});
  const page = await ctx.newPage(); const errs = [];
  page.on("pageerror", e => errs.push(e.message)); page.on("console", m => m.type() === "error" && errs.push(m.text()));
  await page.route("**/*", r => r.request().url().startsWith("file:") ? r.continue() : (blocked.push(r.request().url()), r.abort()));
  if (cal) await page.addInitScript(c => { window.CALENDAR_OVERRIDE = c; }, cal);
  if (time !== undefined) { await page.clock.install({time}); await page.clock.pauseAt(time + 1); }   // paused: time moves only with runFor
  await page.goto(url + "?alive=0&" + q);   // exact pixels: without the grain and movement
  const ready = () => page.evaluate(() => document.documentElement.dataset.ready === "1");
  if (time !== undefined) { for (let i = 0; !(await ready()); i++) { assert(i < 600, "app not ready"); await page.clock.runFor(20); await page.waitForTimeout(50); } }
  else await page.waitForFunction(() => document.documentElement.dataset.ready === "1", null, {timeout: 120000});
  assert(!errs.length, "page errors: " + errs.join(" | "));
  return {ctx, page, errs};
}
async function shot(page, name, extra) {   // after any background rebuild (movie frames load as real I/O, outside the mocked clock)
  let waited = false;
  for (let i = 0; await page.evaluate(() => window.__live.building); i++) { assert(i < 3000, "background rebuild stuck"); await page.waitForTimeout(20); waited = true; }
  if (waited) await page.clock.runFor(1);   // the rebuild's follow-up tick
  const f = path.join(out, name + ".png"); await page.screenshot({path: f}); R.shots.push({name, file: f, ...extra});
}
async function contrastShots(browser) {
  // 2c) hand contrast and face composites at 08:50 and 03:00, real light and the sample calendar: each hand alone + its no-hands frame, and the whole app
  for (const hm of (process.env.CONTRAST_TIMES || "08:50 03:00").split(" ")) {   // CONTRAST_TIMES="12:00 20:30 23:30": at the light keys
    const t = Date.parse(`2026-07-15T${hm}:00+02:00`), n = hm.replace(":", "");
    let r = await open(browser, "only=none&notes=0", {time: t - 500}); await r.page.clock.runFor(600); await shot(r.page, `contrast_ref_${n}`, {kind: "contrast_ref"}); await r.ctx.close();
    for (const k of ["hour", "minute", "second"]) {
      r = await open(browser, `only=${k}&notes=0`, {time: t - 500}); await r.page.clock.runFor(600);
      await shot(r.page, `contrast_${n}_${k}`, {kind: "contrast", layer: k, local: hm, ref: path.join(out, `contrast_ref_${n}.png`)}); await r.ctx.close(); }
    r = await open(browser, "", {time: t - 500}); await r.page.clock.runFor(600); await shot(r.page, `face_${n}`, {kind: "face", local: hm}); await r.ctx.close();
  }
}
async function compositeShots(browser) {
  // TEST_ONLY=composite: the whole app (sample meetings, a running 25-min Pomodoro) at CONTRAST_TIMES, full frame + the clock face at 2x
  const bx = Object.values(M.layers).map(l => l.box), p = 24;
  const x0 = Math.max(0, Math.min(...bx.map(b => b[0])) - p), y0 = Math.max(0, Math.min(...bx.map(b => b[1])) - p);
  const clip = {x: x0, y: y0, width: Math.min(W, Math.max(...bx.map(b => b[2])) + p) - x0, height: Math.min(H, Math.max(...bx.map(b => b[3])) + p) - y0};
  const nb = JSON.parse(fs.readFileSync(path.join(web, "..", "sprites", "notes", "ref.json"), "utf8")).box;   // the notes board (notes_ref crop) at 2x too
  const board = {x: Math.max(0, nb[0] - p), y: Math.max(0, nb[1] - p), width: Math.min(W, nb[2] + p) - Math.max(0, nb[0] - p), height: Math.min(H, nb[3] + p) - Math.max(0, nb[1] - p)};
  for (const hm of (process.env.CONTRAST_TIMES || "08:50").split(" ")) {
    const t = Date.parse(`2026-07-19T${hm}:00+02:00`), n = hm.replace(":", "");
    const r = await open(browser, "", {time: t - 3000, dsf: 2}); await r.page.clock.runFor(600);
    await r.page.evaluate(q => window.setPomodoro(q), {start: t - 5 * 60e3, end: t + 20 * 60e3, kind: "work"}); await r.page.clock.runFor(2400);   // lands on hh:mm:00: second sprite 0
    const st = await r.page.evaluate(() => ({pomo: !!window.__live.pomo, mask: window.__live.pomoMask.reduce((a, b) => a + b, 0)})); assert(st.pomo && st.mask > 0, "no Pomodoro drawn at " + hm);
    await shot(r.page, `app_${n}`, {kind: "app", local: hm});
    const f = path.join(out, `app_${n}_face2x.png`); await r.page.screenshot({path: f, clip}); R.shots.push({name: `app_${n}_face2x`, file: f, kind: "face2x", clip});
    const fb = path.join(out, `app_${n}_board2x.png`); await r.page.screenshot({path: fb, clip: board}); R.shots.push({name: `app_${n}_board2x`, file: fb, kind: "board2x", clip: board});
    assert(!r.errs.length, "page errors: " + r.errs.join(" | ")); await r.ctx.close();
  }
}
async function paletteShots(browser) {
  // 4a) sector readability: every palette colour (ics.js PAL) as a 1-hour meeting, 08:00..14:00, plus the bare dial, at each PALETTE_LIGHTS light, no hands
  const PAL = process.env.PALETTE ? JSON.parse(process.env.PALETTE)   // PALETTE='["#...",...]': try candidate colours (up to 12, one per hour from 08:00) without editing ics.js
    : JSON.parse(/const PAL=(\[[^\]]*\])/.exec(fs.readFileSync(path.join(web, "ics.js"), "utf8"))[1]);
  assert(PAL.length >= 1 && PAL.length <= 12, "PALETTE: 1..12 colours");
  const cal = PAL.map((c, i) => ({title: "Palette " + i, start: `${String(8 + i).padStart(2, "0")}:00`, end: `${String(9 + i).padStart(2, "0")}:00`, color: c}));
  for (const lt of (process.env.PALETTE_LIGHTS || "15:00 20:30 23:30").split(" ")) {   // the wedges must read in day and night light (dimmer dial)
    const n = lt.replace(":", "");
    const dk = await (async () => { const r = await open(browser, "only=none&notes=0"); const k = await r.page.evaluate(() => window.DIAL.keys.map(k => k.t)); await r.ctx.close(); return k; })();
    assert(dk.includes(+lt.slice(0, 2) * 60 + +lt.slice(3)), `palette light ${lt} is not a dial relight key of this set (${dk}): it would only repeat another key's light`);
    for (const [nm, q] of [[`palette_on_${n}`, `only=none&notes=0&light=${lt}`], [`palette_off_${n}`, `only=none&notes=0&light=${lt}&sectors=0`]]) {
      const {ctx, page} = await open(browser, q, {time: Date.parse("2026-07-15T07:30:00+02:00"), cal});
      await shot(page, nm, {kind: "palette", pal: PAL, light: lt}); await ctx.close(); } }
}
(async () => {
  const browser = await chromium.launch();
  if (process.env.TEST_ONLY === "palette") {   // palette tuning on a dial relight set: only the two palette shots
    await paletteShots(browser); await browser.close(); fs.writeFileSync(path.join(out, "shots.json"), JSON.stringify(R, null, 1)); console.log("palette shots:", R.shots.length); return;
  }
  if (process.env.TEST_ONLY === "composite") {
    await compositeShots(browser); await browser.close(); fs.writeFileSync(path.join(out, "shots.json"), JSON.stringify(R, null, 1)); console.log("composite shots:", R.shots.length); return;
  }
  if (process.env.TEST_ONLY === "notesnight") {   // notes ink per light key on the notes_night.py test movie: app with and without the notes at NOTES_TIMES
    for (const hm of (process.env.NOTES_TIMES || "15:00").split(" ")) for (const q of ["only=none&sectors=0", "only=none&sectors=0&notes=0"]) {
      const {ctx, page} = await open(browser, `${q}&light=${hm}`, {time: Date.parse("2026-07-15T15:00:00+02:00")});
      await shot(page, `${q.includes("notes=0") ? "notes_blank" : "notes_app"}_${hm.replace(":", "")}`, {kind: "notesnight", light: hm,
        notesKey: await page.evaluate(() => window.__live.notesKey || null)}); await ctx.close(); }
    await browser.close(); fs.writeFileSync(path.join(out, "shots.json"), JSON.stringify(R, null, 1)); console.log("notes night shots:", R.shots.length); return;
  }
  if (process.env.TEST_ONLY === "contrast") {   // suite.sh --contrast-only
    await contrastShots(browser); await browser.close(); fs.writeFileSync(path.join(out, "shots.json"), JSON.stringify(R, null, 1)); console.log("contrast shots:", R.shots.length); return;
  }
  // 1) static reference: nothing drawn but the base (+ notes), no sectors
  { const {ctx, page} = await open(browser, "only=none&sectors=0&light=15:00", {time: Date.parse("2026-07-15T08:00:00+02:00")});
    await shot(page, "ref_nohands", {kind: "ref"}); await ctx.close(); }
  // 2) hand angles at fixed local times (Europe/Rome, July: +02:00), each hand alone; a DST spring-forward and fall-back crossing
  const TIMES = [["2026-07-15T03:00:00+02:00", "03:00:00"], ["2026-07-15T09:41:30+02:00", "09:41:30"], ["2026-07-15T12:00:00+02:00", "12:00:00"],
    ["2026-07-15T15:15:45+02:00", "15:15:45"], ["2026-07-15T23:59:59+02:00", "23:59:59"]];
  for (const k of ["hour", "minute", "second"]) {
    const {ctx, page} = await open(browser, `only=${k}&sectors=0&light=15:00`, {time: Date.parse("2026-07-15T02:59:58+02:00")});
    for (const [iso, hms] of TIMES) {
      await page.clock.setSystemTime(Date.parse(iso) - 1300); await page.clock.runFor(1400);   // a jump in Date: the app's pending tick (<= 1 s) repaints, then the full second
      await shot(page, `${k}_${hms.replace(/:/g, "")}`, {kind: "hand", layer: k, local: hms});
    }
    // minute (and hour) rollover: 10:59:59 -> 11:00:00 -> 11:00:01, timers running
    await page.clock.setSystemTime(Date.parse("2026-07-15T10:59:57.700+02:00")); await page.clock.runFor(1500);
    await shot(page, `${k}_105959`, {kind: "hand", layer: k, local: "10:59:59"});
    await page.clock.runFor(1000); await shot(page, `${k}_110000`, {kind: "hand", layer: k, local: "11:00:00"});
    await page.clock.runFor(1000); await shot(page, `${k}_110001`, {kind: "hand", layer: k, local: "11:00:01"});
    // sleep / wake: hidden page (no repaints), the machine sleeps 2 h 13 min 17.4 s (Date jumps, no timers), then it is shown again
    const p0 = await page.evaluate(() => { Object.defineProperty(document, "hidden", {configurable: true, get: () => true});
      document.dispatchEvent(new Event("visibilitychange")); return window.__live.paints; });
    await page.clock.runFor(5000);
    const p1 = await page.evaluate(() => window.__live.paints); assert(p1 === p0, `${k}: repainted while hidden (${p0} -> ${p1})`);
    await page.clock.setSystemTime(Date.parse("2026-07-15T13:13:18.500+02:00"));   // 10:59:61 + 2:13:17.4 + 0.1
    await page.evaluate(() => { Object.defineProperty(document, "hidden", {configurable: true, get: () => false}); document.dispatchEvent(new Event("visibilitychange")); });
    await page.clock.runFor(100); await shot(page, `${k}_wake_131318`, {kind: "hand", layer: k, local: "13:13:18"});
    await ctx.close();
    // DST: Europe/Rome spring forward 2026-03-29 02:00 CET -> 03:00 CEST, fall back 2026-10-25 03:00 CEST -> 02:00 CET
    const d = await open(browser, `only=${k}&sectors=0&light=15:00`, {time: Date.parse("2026-03-29T00:59:57Z")});
    await d.page.clock.runFor(1200); await shot(d.page, `${k}_dst_015958`, {kind: "hand", layer: k, local: "01:59:58", note: "2026-03-29 CET"});
    await d.page.clock.runFor(3000); await shot(d.page, `${k}_dst_030001`, {kind: "hand", layer: k, local: "03:00:01", note: "2026-03-29 CEST after spring forward"});
    await d.page.clock.setSystemTime(Date.parse("2026-10-25T00:59:57.700Z")); await d.page.clock.runFor(1500);
    await shot(d.page, `${k}_dst_025959`, {kind: "hand", layer: k, local: "02:59:59", note: "2026-10-25 CEST"});
    await d.page.clock.runFor(2000); await shot(d.page, `${k}_dst_020001`, {kind: "hand", layer: k, local: "02:00:01", note: "2026-10-25 CET after fall back"});
    await d.ctx.close();
  }
  // 2b) clock sprites lit per key: at 03:00:01.5 every part sits on a sprite angle (pendulum at -amp); light pinned to each key
  for (const sk of (M.sprite_keys || [])) {
    const hm = sk.name.slice(0, 2) + ":" + sk.name.slice(2);
    for (const k of ["hour", "minute", "second", "pendulum"]) {
      const {ctx, page} = await open(browser, `only=${k}&sectors=0&notes=0&light=${hm}`, {time: Date.parse("2026-07-15T03:00:01.500+02:00")});
      await shot(page, `key_${sk.name}_${k}`, {kind: "spritekey", key: sk.name, layer: k}); await ctx.close(); }
  }
  await contrastShots(browser);
  // 3) pendulum: one sample per app frame (8 fps, 125 ms) over 5 s, across a minute boundary (16:59:58 -> 17:00:03)
  { const t0 = Date.parse("2026-07-15T16:59:58+02:00"), {ctx, page} = await open(browser, "only=pendulum&sectors=0&light=15:00", {time: t0 - 1000});
    const now = await page.evaluate(() => Date.now()); assert(now < t0, "app load ran past t0");
    await page.clock.runFor(t0 - now);   // land on t0 exactly: shots on the 125 ms frame grid, whatever the load time
    for (let i = 0; i <= 40; i++) {
      const t = await page.evaluate(() => Date.now()); await shot(page, `pend_${String(i).padStart(2, "0")}`, {kind: "pend", t_ms: t});
      await page.clock.runFor(125);
    }
    await ctx.close(); }
  // 4) lit sectors: the 3 sample events (real albedos) at the test render's lighting, no hands, vs dial/test_ref.png
  { const cal = T.events.map(([h0, h1, c], i) => ({title: "Sample " + i, start: `${String(Math.floor(h0)).padStart(2, "0")}:${String(Math.round(h0 % 1 * 60)).padStart(2, "0")}`,
      end: `${String(Math.floor(h1)).padStart(2, "0")}:${String(Math.round(h1 % 1 * 60)).padStart(2, "0")}`, albedo: c}));
    const {ctx, page} = await open(browser, `only=none&light=${T.light}`, {time: Date.parse("2026-07-15T08:00:00+02:00"), cal});
    await shot(page, "sectors_test", {kind: "sectors", box: T.box}); await ctx.close(); }
  await paletteShots(browser);
  // 4b) the macOS path: a FAKE .ics handed to setCalendarICS (one timed event 09:00-10:00, one all-day event that must not show)
  { const ics = ["BEGIN:VCALENDAR", "BEGIN:VEVENT", "UID:a", "DTSTART:20260715T090000", "DTEND:20260715T100000", "SUMMARY:Standup", "END:VEVENT",
      "BEGIN:VEVENT", "UID:b", "DTSTART;VALUE=DATE:20260715", "DTEND;VALUE=DATE:20260716", "SUMMARY:Holiday", "END:VEVENT", "END:VCALENDAR"].join("\r\n");
    for (const [q, name] of [["only=none&notes=0&light=15:00", "ics_on"], ["only=none&notes=0&light=15:00&sectors=0", "ics_off"]]) {
      const {ctx, page} = await open(browser, q, {time: Date.parse("2026-07-15T08:00:00+02:00")});
      const n = await page.evaluate(t => window.setCalendarICS(t), ics); assert(n === 1, "setCalendarICS kept " + n + " events (want 1)");
      await page.clock.runFor(1100); await shot(page, name, {kind: "ics"}); await ctx.close(); }
  }
  // 4c) Pomodoro (outer band, from now to the end) over the sample meetings: on / off / stopped / expired, plus the drawn coverage mask
  { const cal = T.events.map(([h0, h1, c], i) => ({title: "Sample " + i, start: `${String(Math.floor(h0)).padStart(2, "0")}:${String(Math.round(h0 % 1 * 60)).padStart(2, "0")}`,
      end: `${String(Math.floor(h1)).padStart(2, "0")}:${String(Math.round(h1 % 1 * 60)).padStart(2, "0")}`, albedo: c}));
    const t0 = Date.parse("2026-07-15T08:50:00+02:00"), P = {start: t0 - 5 * 60e3, end: t0 + 20 * 60e3, kind: "work"};   // overlaps the 09:00 meeting; no meeting edge at "now"
    const {ctx, page} = await open(browser, "only=none&notes=0&light=15:00", {time: t0, cal});
    await shot(page, "pomo_off", {kind: "pomo"});
    await page.evaluate(p => window.setPomodoro(p), P); await page.clock.runFor(1100);
    const st = await page.evaluate(() => ({pomo: window.__live.pomo, mask: Array.from(window.__live.pomoMask)}));
    assert(st.pomo && st.mask.some(v => v > 0), "no Pomodoro drawn"); await shot(page, "pomo_on", {kind: "pomo", state: st, end: P.end});
    await page.clock.runFor(36000);   // the start edge follows the minute hand (6 deg/min, ticking)
    const stb = await page.evaluate(() => ({pomo: window.__live.pomo, mask: Array.from(window.__live.pomoMask)})); await shot(page, "pomo_on36", {kind: "pomo", state: stb, end: P.end});
    await page.evaluate(() => window.setPomodoro(null)); await page.clock.runFor(1100);
    const st2 = await page.evaluate(() => ({pomo: window.__live.pomo, sum: window.__live.pomoMask.reduce((a, b) => a + b, 0)}));
    assert(st2.pomo === null && st2.sum === 0, "Pomodoro still drawn after stop"); await shot(page, "pomo_stopped", {kind: "pomo"});
    await page.evaluate(p => window.setPomodoro(p), P); await page.clock.runFor(1100);
    await page.clock.setSystemTime(P.end + 500); await page.clock.runFor(1100);   // past its end: the next tick rebuilds without it
    const st3 = await page.evaluate(() => ({pomo: window.__live.pomo, sum: window.__live.pomoMask.reduce((a, b) => a + b, 0)}));
    assert(st3.pomo === null && st3.sum === 0, "Pomodoro still drawn after its end"); await shot(page, "pomo_expired", {kind: "pomo"});
    await page.evaluate(() => window.setPomodoro(null)); await page.clock.runFor(1100); await shot(page, "pomo_expired_ref", {kind: "pomo"});
    await ctx.close(); }
  // 5) notes: app text vs the NOTE_TEXT=1 render; blank = notes off
  for (const q of ["only=none&sectors=0", "only=none&sectors=0&notes=0"]) {
    const {ctx, page} = await open(browser, q, {time: Date.parse("2026-07-15T15:00:00+02:00")});
    await shot(page, q.includes("notes=0") ? "notes_blank" : "notes_app", {kind: "notes"}); await ctx.close(); }
  // 6) walkthrough: the whole app with the SAMPLE calendar at 4 times of day
  for (const hm of ["08:15", "11:50", "15:20", "18:40"]) {
    const {ctx, page} = await open(browser, "", {time: Date.parse(`2026-07-15T${hm}:07+02:00`)});
    await page.clock.runFor(1000); await shot(page, `walk_${hm.replace(":", "")}`, {kind: "walk", local: hm}); await ctx.close(); }
  // 6b) movie background (when the build has one): the room alone at frame times and between two frames, and the whole app there
  if (!/window\.MOVIE=null/.test(fs.readFileSync(path.join(web, "sprites/movie.js"), "utf8"))) {
    for (const hm of ["06:00", "09:00", "12:00", "20:30", "22:00", "23:30"]) {
      for (const [q, kind] of [["only=none&sectors=0&notes=0", "movie"], ["", "movie_app"]]) {
        const {ctx, page} = await open(browser, q, {time: Date.parse(`2026-07-15T${hm}:07+02:00`)});
        await shot(page, `${kind}_${hm.replace(":", "")}`, {kind, local: hm}); await ctx.close(); }
    }
  }
  // 7) power: real time, everything on, CPU seconds of all Chromium processes over 60 s
  if (cpuArg === "cpu") {
    const {ctx, page} = await open(browser, "");
    await page.waitForTimeout(3000);
    const tick = () => require("child_process").execSync("cat /proc/[0-9]*/stat 2>/dev/null; true", {encoding: "utf8"}).split("\n")   // utime + stime of every chrome process
      .filter(l => /\((chrome|headless_shell|chromium)[^)]*\)/.test(l)).reduce((s, l) => { const f = l.slice(l.lastIndexOf(")") + 2).split(" "); return s + (+f[11] + +f[12]); }, 0);
    const c0 = tick(), p0 = await page.evaluate(() => window.__live.paints); await page.waitForTimeout(60000);
    const cpu = (tick() - c0) / 100, paints = await page.evaluate(() => window.__live.paints) - p0;   // USER_HZ = 100
    R.cpu = {seconds_per_minute: cpu, paints_per_minute: paints}; console.log(`CPU: ${cpu.toFixed(2)} s per minute (all Chromium processes), ${paints} repaints/min`);
    await ctx.close();
  }
  await browser.close();
  assert(!blocked.length, "network requests (must be none): " + blocked.join(", "));
  fs.writeFileSync(path.join(out, "shots.json"), JSON.stringify(R, null, 1)); console.log("shots:", R.shots.length, "->", out);
})();
