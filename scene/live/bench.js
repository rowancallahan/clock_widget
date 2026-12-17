// Frame-cost comparison of player_rig.html (canvas2D) vs player_gl.html (WebGL2). usage: node bench.js http://localhost:8123
// (a) sync cost: call draw() 300x on a simulated 1/cap clock, forcing a GPU/raster flush at the end; ms per cap tick.
// (b) process CPU: all chromium processes' utime+stime over 8 s of the real rAF loop, as % of one core (headless software GL).
const {chromium} = require('playwright'), fs = require('fs'), base = process.argv[2];
const cpu = () => { let t = 0; for (const d of fs.readdirSync('/proc').filter(x => /^\d+$/.test(x))) { try {
  if (!/chrom|headless_shell/.test(fs.readFileSync(`/proc/${d}/cmdline`, 'utf8'))) continue;
  const f = fs.readFileSync(`/proc/${d}/stat`, 'utf8').split(') ')[1].split(' '); t += (+f[11] + +f[12]) / 100; } catch (e) {} } return t; };
(async () => {
  const b = await chromium.launch({args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
  const idle = async () => { const p = await b.newPage(); await p.waitForTimeout(500); const c = cpu(); await p.waitForTimeout(8000); const r = (cpu() - c) / 8; await p.close(); return r; };
  const base0 = await idle(), out = [];
  for (const mode of ['desk', 'basic']) for (const pl of ['player_rig', 'player_gl']) {
    const p = await b.newPage({viewport: {width: 960, height: 800}}); const errs = []; p.on('pageerror', e => errs.push(e.message));
    await p.goto(`${base}/${pl}.html`); await p.waitForTimeout(1500);
    await p.selectOption('#mode', mode); if (mode === 'desk') await p.selectOption('#tier', 'medium');
    await p.waitForTimeout(2000);
    const cap = +await p.inputValue('#cap');
    const ms = await p.evaluate(async ([cap]) => {
      const sync = () => typeof gl !== 'undefined' ? gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)) : X.getImageData(0, 0, 1, 1);
      let now = 1e5; for (let i = 0; i < 30; i++) draw(now += 1000 / cap); sync();
      const a = performance.now(); for (let i = 0; i < 300; i++) draw(now += 1000 / cap); sync(); return (performance.now() - a) / 300;
    }, [cap]);
    await p.waitForTimeout(500); const c0 = cpu(); await p.waitForTimeout(8000); const c = (cpu() - c0) / 8 - base0;
    out.push({mode, player: pl, cap, ms_per_tick: +ms.toFixed(3), cpu_pct_core: +(100 * c).toFixed(1), stat: await p.textContent('#stat'), errs});
    await p.close();
  }
  console.log('idle browser cpu %core (subtracted): ' + (100 * base0).toFixed(1)); console.table(out.map(({stat, errs, ...r}) => r)); console.log(out.map(o => o.mode + ' ' + o.player + ': ' + o.stat + ' ' + o.errs).join('\n'));
  await b.close();
})();
