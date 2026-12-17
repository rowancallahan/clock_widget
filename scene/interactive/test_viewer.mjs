// Headless check of the viewer per tier: no console/page/request errors, every asset loaded, tri counts within budget, FPS, screenshot.
// Usage: node test_viewer.mjs [default|low ...]   (Chromium via Playwright; GPU flags if any, SwiftShader otherwise)
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), 'viewer');
const BUDGET = { default: 400e3, low: 150e3 };
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.ktx2': 'image/ktx2' };
const server = http.createServer((req, res) => {
  const f = path.join(ROOT, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  assert.ok(f.startsWith(ROOT));
  if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404).end(); return; }
  res.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }).end(fs.readFileSync(f));
}).listen(0);
const port = server.address().port;

const browser = await chromium.launch({ args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const report = {};
for (const tier of process.argv.slice(2).length ? process.argv.slice(2) : ['default', 'low']) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 932 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(`console: ${m.text()}`));
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  page.on('requestfailed', (r) => errors.push(`requestfailed: ${r.url()}`));
  page.on('response', (r) => r.status() >= 400 && errors.push(`http ${r.status()}: ${r.url()}`));
  await page.goto(`http://localhost:${port}/index.html?tier=${tier}`);
  for (let t = 0; !errors.length && !(await page.evaluate(() => window.__stats?.loaded || window.__stats?.errors.length)); t++) {
    assert.ok(t < 360, `${tier}: not loaded after 180 s`);
    await page.waitForTimeout(500);
  }
  assert.deepEqual(errors, [], `${tier}: errors while loading`);
  await page.waitForTimeout(6000);   // DPR adaption + a stable FPS window
  const s = await page.evaluate(() => ({ ...window.__stats, gl: (() => { const g = document.querySelector('canvas').getContext('webgl2'); const e = g.getExtension('WEBGL_debug_renderer_info'); return e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : g.getParameter(g.RENDERER); })() }));
  const tierJson = JSON.parse(fs.readFileSync(path.join(ROOT, 'assets', tier, 'tier.json')));
  // pause hook: no frames while paused
  await page.evaluate(() => window.__setPaused(true));
  const f0 = await page.evaluate(() => window.__stats.frames);
  await page.waitForTimeout(1500);
  assert.equal(await page.evaluate(() => window.__stats.frames), f0, `${tier}: frames rendered while paused`);
  await page.evaluate(() => window.__setPaused(false));
  await page.waitForTimeout(1000);
  assert.ok(await page.evaluate(() => window.__stats.frames) > f0, `${tier}: no frames after unpause`);
  const shot = path.join(ROOT, 'shots', `${tier}.png`);
  fs.mkdirSync(path.dirname(shot), { recursive: true });
  await page.screenshot({ path: shot });
  assert.deepEqual([...errors, ...s.errors], [], `${tier}: errors`);
  assert.ok(s.loaded, `${tier}: not loaded`);
  assert.equal(s.assets, s.assetsExpected, `${tier}: assets ${s.assets}/${s.assetsExpected}`);
  assert.equal(s.sceneTris, tierJson.total_tris, `${tier}: scene tris ${s.sceneTris} != tier.json ${tierJson.total_tris}`);
  assert.ok(s.tris > 0 && s.tris <= BUDGET[tier], `${tier}: renderer drew ${s.tris} tris (budget ${BUDGET[tier]})`);
  assert.ok(s.sceneTris <= BUDGET[tier], `${tier}: scene ${s.sceneTris} tris`);
  report[tier] = { renderer: s.gl, fps: +s.fps.toFixed(1), dpr: s.dpr, drawnTris: s.tris, sceneTris: s.sceneTris, calls: s.calls, mb: +tierJson.mb.toFixed(2), shot: path.relative(process.cwd(), shot) };
  await page.close();
}
await browser.close();
server.close();
console.log(JSON.stringify(report, null, 1));
