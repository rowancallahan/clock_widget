// node test.js : serves this folder, loads the page in Chromium, asserts no console errors, writes shot_*.png
const { chromium } = require("playwright");
const http = require("http"), fs = require("fs"), path = require("path");
const types = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".glb": "model/gltf-binary", ".jpg": "image/jpeg" };
const srv = http.createServer((q, r) => {
  const f = path.join(__dirname, q.url.split("?")[0] === "/" ? "index.html" : q.url.split("?")[0]);
  r.setHeader("Content-Type", types[path.extname(f)] || "application/octet-stream"); r.end(fs.readFileSync(f));
}).listen(8123);
(async () => {
  const b = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1, permissions: ["clipboard-read", "clipboard-write"] });
  const p = await ctx.newPage();
  const errs = [];
  p.on("console", (m) => { console.log("console:", m.type(), m.text()); if (m.type() === "error") errs.push(m.text()); });
  p.on("pageerror", (e) => { console.log("pageerror", e); errs.push(String(e)); });
  await p.goto("http://localhost:8123/");
  await p.waitForFunction(() => window.__walk && window.__walk.frames > 0, null, { timeout: 40000 });
  const st = () => p.evaluate(() => ({ ...window.__walk.S, frames: window.__walk.frames }));
  const s0 = await st(); console.log("reset", s0);
  await p.waitForTimeout(500);
  await p.screenshot({ path: path.join(__dirname, "shot_reset.png") });
  await p.waitForTimeout(500);
  const idle = (await st()).frames; await p.waitForTimeout(1000);
  if ((await st()).frames !== idle) throw new Error("idle but still drawing");
  await p.mouse.move(640, 400); await p.mouse.down(); await p.mouse.move(540, 380, { steps: 8 }); await p.mouse.up(); await p.waitForTimeout(300);
  const sd = await st(); console.log("after drag", sd);
  if (Math.abs(sd.yaw - s0.yaw) < 5) throw new Error("drag did not turn");
  await p.screenshot({ path: path.join(__dirname, "shot_after_drag.png") });
  await p.keyboard.press("KeyR"); await p.waitForTimeout(200);
  await p.keyboard.down("ArrowUp"); await p.waitForTimeout(1000); await p.keyboard.up("ArrowUp");
  await p.waitForTimeout(300);
  const s1 = await st(); console.log("after W", s1);
  await p.screenshot({ path: path.join(__dirname, "shot_after_w.png") });
  const moved = Math.hypot(s1.x - s0.x, s1.y - s0.y); if (!(moved > 0.3 && moved < 3)) throw new Error("bad move " + moved);
  // clamp: walk far forward + wheel + copy + reset
  await p.keyboard.down("KeyW"); await p.waitForTimeout(4000); await p.keyboard.up("KeyW");
  const s2 = await st();
  const a = 55 * Math.PI / 180, lx = Math.cos(a) * s2.x + Math.sin(a) * s2.y, ly = -Math.sin(a) * s2.x + Math.cos(a) * s2.y;
  console.log("local", lx, ly);
  if (Math.abs(lx) > 1.8 - 0.25 + 1e-6 || Math.abs(ly) > 2.1 - 0.25 + 1e-6) throw new Error("outside clamp");
  await p.mouse.move(640, 400); await p.mouse.wheel(0, 200); await p.waitForTimeout(200);
  if ((await st()).vfov <= s0.vfov) throw new Error("wheel");
  await p.keyboard.press("KeyP"); await p.waitForTimeout(300);
  console.log("copied", await p.evaluate(() => navigator.clipboard.readText()));
  await p.keyboard.press("KeyR"); await p.waitForTimeout(200);
  const s3 = await st(); if (Math.abs(s3.x - s0.x) > 1e-6 || Math.abs(s3.vfov - s0.vfov) > 1e-6) throw new Error("reset");
  if (errs.length) throw new Error("console problems:\n" + errs.join("\n"));
  console.log("OK"); await b.close(); srv.close();
})().catch((e) => { console.error(e); process.exit(1); });
