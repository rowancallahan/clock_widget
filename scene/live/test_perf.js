// Flag-off perf guard: node test_perf.js packdir record|check   (baseline in perf_baseline.json, kept next to this file)
// Measures the wallpaper at a fixed fake clock (17:30 UTC, beam on): bytes transferred on load, JS heap after a forced GC, canvas clears (dust draws) per minute (20 s x 3).
// check: every number within 2% of the baseline. The heap is the median of 3 loads.
const {chromium} = require("playwright"), assert = require("assert"), fs = require("fs"), {spawn} = require("child_process");
const [dir, mode] = process.argv.slice(2), PORT = 8767, BASE = __dirname + "/perf_baseline.json"; assert(["record", "check"].includes(mode));
const srv = spawn("python3", ["-m", "http.server", String(PORT), "-d", dir], {stdio: "ignore"});
const med = a => a.sort((x, y) => x - y)[a.length >> 1];
(async () => {
  await new Promise(r => setTimeout(r, 1000)); const b = await chromium.launch(), runs = [];
  for (let i = 0; i < 3; i++) {
    const ctx = await b.newContext({timezoneId: "UTC", viewport: {width: 1440, height: 932}}), p = await ctx.newPage(), cdp = await ctx.newCDPSession(p); let bytes = 0;
    cdp.on?.("Network.loadingFinished", e => bytes += e.encodedDataLength); await cdp.send("Network.enable");
    await p.clock.setFixedTime(new Date("2026-12-17T17:30:00Z")); await p.goto(`http://localhost:${PORT}/`); await p.waitForFunction("document.body.dataset.up && document.body.dataset.frame");
    await p.waitForTimeout(4000);
    await p.evaluate(() => { window.__n = 0; const f = CanvasRenderingContext2D.prototype.clearRect; CanvasRenderingContext2D.prototype.clearRect = function (...a) { if (this.canvas.id === "dust") window.__n++; return f.apply(this, a); }; });
    await p.waitForTimeout(20000); const n = await p.evaluate(() => window.__n);
    await cdp.send("HeapProfiler.collectGarbage"); const m = await cdp.send("Performance.getMetrics").catch(() => ({metrics: []})); await cdp.send("Performance.enable"); const m2 = await cdp.send("Performance.getMetrics");
    runs.push({bytes, heap: m2.metrics.find(x => x.name === "JSHeapUsedSize").value, drawsPerMin: n * 3}); await ctx.close();
  }
  const r = {bytes: med(runs.map(x => x.bytes)), heap: med(runs.map(x => x.heap)), drawsPerMin: med(runs.map(x => x.drawsPerMin))}; console.log(JSON.stringify(r), JSON.stringify(runs));
  if (mode === "check") {   // flag off loads nothing extra; flag on loads the module
    for (const on of [false, true]) { const ctx = await b.newContext({timezoneId: "UTC"}), p = await ctx.newPage(), urls = []; p.on("request", q => urls.push(q.url()));
      await p.goto(`http://localhost:${PORT}/${on ? "?interactive=1" : ""}`); await p.waitForFunction("document.body.dataset.up"); await p.waitForTimeout(1500);
      assert.equal(urls.some(u => u.includes("interactive.js")), on, "interactive.js requested: " + on); assert.equal(await p.evaluate(() => document.body.dataset.interactive === "1"), on); await ctx.close(); }
  }
  if (mode === "record") fs.writeFileSync(BASE, JSON.stringify(r, null, 1)); else { const B = JSON.parse(fs.readFileSync(BASE));
    for (const k of Object.keys(B)) assert(Math.abs(r[k] / B[k] - 1) <= 0.02, `${k}: ${r[k]} vs baseline ${B[k]} (${(100 * (r[k] / B[k] - 1)).toFixed(1)}%)`); console.log("OK within 2%"); }
  await b.close(); srv.kill();
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
