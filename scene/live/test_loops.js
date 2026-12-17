// Wind/dapple layer in the real wallpaper: node test_loops.js packdir outdir
// packdir = pack.py output whose frames were made with mock_frames.sh LOOPS=1 (needs 19:00 and 20:00 frames).
// Fake clock (UTC) so the frame change and the crossfade are deterministic. Writes outdir/w###.png (full page, 24 fps, 6 s
// across the 19:30 frame change). Any assert failure or page error ends the run.
const {chromium} = require("playwright"), assert = require("assert"), {spawn} = require("child_process");
const [dir, out] = process.argv.slice(2), PORT = 8767, URL = `http://localhost:${PORT}/`;
const srv = spawn("python3", ["-m", "http.server", String(PORT), "-d", dir], {stdio: "ignore"});
(async () => {
  await new Promise(r => setTimeout(r, 1000));
  const b = await chromium.launch({args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]});
  const ctx = await b.newContext({timezoneId: "UTC", viewport: {width: 1440, height: 932}}), p = await ctx.newPage(), errs = [];
  p.on("pageerror", e => errs.push(String(e))); p.on("console", m => m.type() === "error" && errs.push(m.text()));
  await p.clock.install({time: new Date("2026-12-17T19:28:30Z")});
  // the Mac app's user script: defines __setPaused before the page runs (here it only records calls)
  await p.addInitScript(() => { window.__hostCalls = 0; window.__setPaused = () => { window.__hostCalls++; }; });
  await p.goto(URL);
  for (let i = 0; i < 300 && !(await p.evaluate(() => document.body.dataset.up && window.LOOPS_OK)); i++) {
    await p.evaluate(() => { window.LOOPS_OK = !!document.querySelector("#loops"); }); await p.clock.runFor(100);
  }
  assert.equal(await p.evaluate(() => document.body.dataset.frame), "19:00");
  assert.equal(await p.$eval("#err", e => e.textContent), "");

  // layer order: after both background <img>, before glow, dust, sprites and notes
  const order = await p.evaluate(() => [...document.getElementById("stage").children].map(e => e.id || e.tagName.toLowerCase()));
  const ci = order.indexOf("loops"); assert(ci > order.indexOf("bgA") && ci > order.indexOf("bgB") && ci < order.indexOf("glowwrap"), "layer order " + order);

  // drawn from the page's single timer: count draws
  await p.evaluate(() => { const c = document.querySelector("#loops"); window.__draws = 0;
    const gl = c.getContext("webgl"), d0 = gl.drawArrays.bind(gl); gl.drawArrays = (...a) => { window.__draws++; return d0(...a); }; });
  await p.clock.runFor(1000); const n1 = await p.evaluate(() => window.__draws); assert(n1 >= 15 && n1 <= 20, "draws per s at 18 fps: " + n1);
  // Mac app pause: the host hook is still called, and the setTimeout loop (player + loops) stops
  await p.evaluate(() => window.__setPaused(true)); const c0 = await p.evaluate(() => window.__draws);
  await p.clock.runFor(2000); assert.equal(await p.evaluate(() => window.__draws), c0, "drew while paused by the host");
  assert.equal(await p.evaluate(() => window.__hostCalls), 1, "host hook not chained");
  await p.evaluate(() => window.__setPaused(false)); await p.clock.runFor(1000);
  assert(await p.evaluate(c => window.__draws > c + 10, c0), "did not resume after the host unpaused");
  // hidden page: same
  await p.evaluate(() => { Object.defineProperty(document, "hidden", {get: () => true, configurable: true}); document.dispatchEvent(new Event("visibilitychange")); });
  const c1 = await p.evaluate(() => window.__draws); await p.clock.runFor(1500); assert.equal(await p.evaluate(() => window.__draws), c1, "drew while hidden");
  await p.evaluate(() => { Object.defineProperty(document, "hidden", {get: () => false, configurable: true}); document.dispatchEvent(new Event("visibilitychange")); });

  // record 6 s across 19:30 (nearest frame flips 19:00 -> 20:00, 4 s crossfade of <img> and canvas together)
  const box = await p.evaluate(() => { const r = document.querySelector("#loops").getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round); });
  console.log("canvas css box", box);
  const now = await p.evaluate(() => new Date().toISOString()); await p.clock.runFor(new Date("2026-12-17T19:29:57Z") - new Date(now));
  const win = [];
  for (let i = 0; i < 144; i++) {
    await p.clock.runFor(1000 / 24);
    await p.screenshot({path: `${out}/w${String(i).padStart(3, "0")}.png`});
    if (i % 24 === 0) win.push(await p.evaluate(() => document.body.dataset.frame));
  }
  console.log("frames during capture", win);
  assert(win[0] === "19:00" && win[win.length - 1] === "20:00", "frame change not captured");
  assert.equal(await p.$eval("#err", e => e.textContent), ""); assert.deepEqual(errs, []);
  console.log("OK"); await b.close(); srv.kill();
})().catch(async e => { console.error(e); srv.kill(); process.exit(1); });
