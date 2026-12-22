// Live wallpaper / screensaver player: pre-rendered base + clock sprites + lit meeting sectors + to-do notes. The dial box is always drawn
// from the relight layers (sectors or not), feathered into the base over D.feather px. Works from file:// (data comes
// in as scripts: sprites/meta.js, sprites/dial.js, sprites/font.js, calendar.js, todos.js; images are only drawn, never read back).
// Low power: one timer; pendulum at 8 fps and hands once a second (on the tick) on small overlay canvases, background + sectors once a
// minute; stops while hidden.
// Time: hour/minute/second hands step with the escapement tick (whole local seconds); pendulum = amp * sin(pi * t), t = epoch seconds,
// i.e. a seconds pendulum (period 2 s, through the centre on every tick). Hands between sprite angles: the nearest sprite turned by the
// residual in its own dial plane (affine at the pivot of the plane homography, sprite.angle step / 2 at most).
// URL (tests): hands=0, only=<layer>, light=HH:MM (sector lighting and movie background time), notes=0, sectors=0.
"use strict";
const assert = (c, m) => { if (!c) throw new Error("assert: " + m); };
const M = window.META, D = window.DIAL, Q = new URLSearchParams(location.search), RAD = Math.PI / 180;
assert(M && D && M.layers && D.keys.length, "meta.js / dial.js");
let CAL = window.CALENDAR_OVERRIDE || window.CALENDAR; const TODOS = window.TODOS;
assert(Array.isArray(CAL), "calendar.js must set window.CALENDAR = [...]");
const ready = () => document.documentElement.dataset.ready === "1";
window.setCalendarICS = text => {   // the macOS app downloads the .ics and hands the text here (today and tomorrow, timed events only)
  const a = new Date(); a.setHours(0, 0, 0, 0);
  CAL = icsParse(text, a.getTime(), a.getTime() + 48 * 3600e3).filter(e => !e.allDay)
    .map(e => ({title: e.title, start: new Date(e.start).toISOString(), end: new Date(e.end).toISOString(), color: e.color}));
  lastMin = -1; if (ready() && !timer && !building && !document.hidden) frame();   // rebuild the sectors now (before load: the first build uses it)
  return CAL.length;
};
assert(TODOS && Object.keys(M.notes.quads).every(k => typeof TODOS[k] === "string"), "todos.js must give a text for every note");
const W = M.W, H = M.H, C = document.getElementById("c"), X = C.getContext("2d"); C.width = W; C.height = H;
const ORDER = ["pendulum", "hour", "minute", "second"];
const show = k => Q.get("only") ? Q.get("only") === k : (Q.get("hands") === "0" ? k === "pendulum" : true);

// ---- 3x3 helpers
const mul = (A, B) => A.map((r, i) => [0, 1, 2].map(j => r[0] * B[0][j] + r[1] * B[1][j] + r[2] * B[2][j]));
function inv(m) {
  const [a, b, c] = m[0], [d, e, f] = m[1], [g, h, i] = m[2], A = e * i - f * h, B = f * g - d * i, Cc = d * h - e * g, det = a * A + b * B + c * Cc;
  assert(Math.abs(det) > 1e-12, "singular homography");
  return [[A / det, (c * h - b * i) / det, (b * f - c * e) / det], [B / det, (a * i - c * g) / det, (c * d - a * f) / det], [Cc / det, (b * g - a * h) / det, (a * e - b * d) / det]];
}

// ---- clock: angles (deg, clockwise from 12) from the local wall time
function clockState(ms) {
  const d = new Date(ms), s = d.getSeconds(), m = d.getMinutes() + s / 60, h = d.getHours() % 12 + m / 60;
  return {hour: h * 30, minute: m * 6, second: s * 6, pendulum: M.amp * Math.sin(Math.PI * ms / 1000)};
}
const L = {};
for (const k of ORDER) {
  const l = M.layers[k]; assert(l.H && l.pivot && l.angles.length, "layer geometry " + k);
  L[k] = {...l, Hi: inv(l.H), img: null, fw: 0};
}
function pose(k, deg) {   // nearest sprite + affine canvas transform for the residual rotation about the pivot
  const l = L[k], a = l.angles; let i = 0, bd = 1e9;
  for (let j = 0; j < a.length; j++) { const dd = ((deg - a[j]) % 360 + 540) % 360 - 180; if (Math.abs(dd) < Math.abs(bd)) { bd = dd; i = j; } }
  const step = k === "pendulum" ? a[1] - a[0] : 360 / a.length; assert(Math.abs(bd) <= step / 2 + 1e-6, `residual ${bd} > step/2 (${k})`);
  const c = Math.cos(bd * RAD), s = Math.sin(bd * RAD), P = mul(mul(l.H, [[c, s, 0], [-s, c, 0], [0, 0, 1]]), l.Hi);
  const [px, py] = l.pivot, w = P[2][0] * px + P[2][1] * py + P[2][2], fx = (P[0][0] * px + P[0][1] * py + P[0][2]) / w, fy = (P[1][0] * px + P[1][1] * py + P[1][2]) / w;
  const A = (P[0][0] - fx * P[2][0]) / w, B = (P[1][0] - fy * P[2][0]) / w, Cc = (P[0][1] - fx * P[2][1]) / w, Dd = (P[1][1] - fy * P[2][1]) / w;
  const T = [A, B, Cc, Dd, fx - A * px - Cc * py, fy - B * px - Dd * py], [x0, y0, x1, y1] = l.box;
  const xs = [], ys = []; for (const [x, y] of [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]) { xs.push(T[0] * x + T[2] * y + T[4]); ys.push(T[1] * x + T[3] * y + T[5]); }
  return {i, T, b: [Math.floor(Math.min(...xs)) - 2, Math.floor(Math.min(...ys)) - 2, Math.ceil(Math.max(...xs)) + 2, Math.ceil(Math.max(...ys)) + 2]};
}

// ---- background: base + lit sectors + notes (rebuilt when the minute, the calendar or the to-dos change)
const bg = document.createElement("canvas"), G = bg.getContext("2d"); bg.width = W; bg.height = H;
let base, sectorC = null, notesC = null, notesOn = false, notesKey = "";
const half = (() => { const t = new Float32Array(65536); for (let h = 0; h < 65536; h++) {
  const s = h & 0x8000 ? -1 : 1, e = (h >> 10) & 31, f = h & 1023;
  t[h] = s * (e === 0 ? f * 2 ** -24 : e === 31 ? (f ? NaN : Infinity) : (1 + f / 1024) * 2 ** (e - 15)); } return t; })();
const b64u8 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const f16 = s => { const u = new Uint16Array(b64u8(s).buffer), o = new Float32Array(u.length); for (let i = 0; i < u.length; i++) o[i] = half[u[i]]; assert(o.every(Number.isFinite), "dial layer not finite"); return o; };
assert(D.keys.every((k, i) => !i || D.keys[i - 1].t < k.t), "dial keys must be sorted by time");
const LUT = new Uint16Array(b64u8(D.lut.data).buffer); assert(LUT.length === D.lut.n ** 3 * 3, "lut size");
const enc = v => v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055, dec = v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
function lut(r, g, b, out) {   // exposed linear Rec.709 -> display-linear Rec.709 (AgX, Display P3 -> sRGB gamut), trilinear in log2
  const n = D.lut.n, lo = D.lut.lo, k = (n - 1) / (D.lut.hi - lo), mn = 2 ** lo, t = [r, g, b].map(x => Math.min(Math.max((Math.log2(Math.max(x, mn)) - lo) * k, 0), n - 1 - 1e-6));
  const i = t.map(Math.floor), f = t.map((x, j) => x - i[j]);
  for (let ch = 0; ch < 3; ch++) {
    let o = 0;
    for (let dr = 0; dr < 2; dr++) for (let dg = 0; dg < 2; dg++) for (let db = 0; db < 2; db++)
      o += (dr ? f[0] : 1 - f[0]) * (dg ? f[1] : 1 - f[1]) * (db ? f[2] : 1 - f[2]) * LUT[(((i[0] + dr) * n + i[1] + dg) * n + i[2] + db) * 3 + ch];
    out[ch] = dec(o / 65535);
  }
}
const VF = Math.hypot((W - 1) / 2, (H - 1) / 2) / Math.tan(Math.acos(D.vig ** 0.25));
const vig = (x, y) => Math.cos(Math.atan(Math.hypot(x - (W - 1) / 2, y - (H - 1) / 2) / VF)) ** 4;
const keyCache = new Map();
function keyData(i) {
  if (!keyCache.has(i)) { if (keyCache.size > 2) keyCache.delete(keyCache.keys().next().value); const k = D.keys[i]; keyCache.set(i, {none: f16(k.none), d0: f16(k.d0), d1: f16(k.d1)}); }
  return keyCache.get(i);
}
const hexLin = h => { assert(/^#[0-9a-f]{6}$/i.test(h), "event colour " + h); return [1, 3, 5].map(i => dec(parseInt(h.slice(i, i + 2), 16) / 255)); };
function events(ms) {   // the next 12 hours of the calendar as dial arcs (deg) with linear albedo; HH:MM = today, or ISO date-times
  const day = new Date(ms); day.setHours(0, 0, 0, 0);
  const t = v => /^\d\d:\d\d$/.test(v) ? day.getTime() + (+v.slice(0, 2) * 60 + +v.slice(3)) * 60000 : Date.parse(v);
  const out = [];
  for (const e of CAL) {
    const s = Math.max(t(e.start), ms), en = Math.min(t(e.end), ms + 12 * 3600e3); assert(Number.isFinite(s) && Number.isFinite(en), "event time " + e.title);
    if (en <= s) continue;
    const d0 = new Date(s), a0 = (d0.getHours() % 12 + d0.getMinutes() / 60 + d0.getSeconds() / 3600) * 30;
    out.push({a0, span: (en - s) / 3600e3 * 30, c: e.albedo || hexLin(e.color)});
  }
  return out;
}
function lightMin(ms) {   // minute of day that sets the light (dial relight, clock sprites, movie); ?light=HH:MM pins it (tests)
  const lt = Q.get("light"), d = new Date(ms); return lt ? +lt.slice(0, 2) * 60 + +lt.slice(3) : d.getHours() * 60 + d.getMinutes();
}
function keyPair(ts, tm) {   // sorted key minutes -> [a, b, w]: the keys around tm (wrapping midnight), linear in time; the dial, sprites and movie share it
  assert(ts.length && ts.every((t, i) => !i || ts[i - 1] < t), "keys must be sorted");
  let a = ts.length - 1; for (let i = 0; i < ts.length; i++) if (ts[i] <= tm) a = i;
  const b = (a + 1) % ts.length, span = ((ts[b] - ts[a]) % 1440 + 1440) % 1440 || 1440;
  return [a, b, ts.length === 1 ? 0 : (((tm - ts[a]) % 1440 + 1440) % 1440) / span];
}
// ---- Pomodoro: state from the macOS app (setPomodoro), on the MINUTE scale like a kitchen timer (6 deg per minute): a wedge from the minute
// hand to the end minute (25 min = 150 deg), in the OUTER band of the sector annulus (r from POMO_R to R1), in its own colours, lit by the same
// relight layers as the meeting sectors (hour scale, full band, underneath). Each tick only the band pixels the wedge edges swept are re-shaded.
let POMO = null;
const POMO_COL = {work: "#e0245e", break: "#8bd450", long: "#f2c14e"}, POMO_R = D.r0 + 0.6 * (D.r1 - D.r0);   // raspberry, lime, amber: outside the meeting palette (PAL)
const minDeg = t => { const d = new Date(t); return (d.getMinutes() + (d.getSeconds() + d.getMilliseconds() / 1000) / 60) * 6; };
function pomoArc(ms) {   // -> {a0, span, c} or null. a0 = the minute hand (whole seconds, it ticks); running: to the end; paused: now + remaining
  if (!POMO) return null;
  const s = Math.floor(ms / 1000) * 1000, e = POMO.paused ? s + POMO.paused : POMO.end;
  return e > s ? {a0: minDeg(s), span: (e - s) / 60e3 * 6, c: hexLin(POMO_COL[POMO.kind])} : null;
}
window.setPomodoro = p => {   // {start, end, kind: "work"|"break"|"long"} in epoch ms, or {kind, paused: remaining ms}, or null (stop). One revolution: <= 60 min
  assert(p === null || (POMO_COL[p.kind] && (p.paused > 0 ? p.paused <= 3600e3 : Number.isFinite(p.start) && p.end > p.start && p.end - p.start <= 3600e3)), "setPomodoro (<= 60 min) " + JSON.stringify(p));
  POMO = p; if (ready() && SEC) { pomoTick(Date.now()); X.drawImage(bg, ...D.box.slice(0, 2), D.box[2] - D.box[0], D.box[3] - D.box[1], ...D.box.slice(0, 2), D.box[2] - D.box[0], D.box[3] - D.box[1]); update(["hour", "minute", "second"], clockState(Date.now())); }
};
let LIFT = 1;   // the room's gain at this minute (M.lift: gpurender/daylift.py, per movie frame), the same curve as there: y' = 1 - (1 - y)^g on linear luminance
const liftK = (r, g, b) => { if (LIFT <= 1) return 1; const y = Math.min(Math.max(0.2126 * r + 0.7152 * g + 0.0722 * b, 1e-6), 0.9995); return (1 - (1 - y) ** LIFT) / y; };
function liftAt(ms) {
  if (!M.lift || !window.MOVIE) return 1;
  const F = window.MOVIE.frames, [a, b, w] = keyPair(F.map(f => f.t), lightMin(ms)), g = f => { assert(M.lift[f.name] >= 1, "lift " + f.name); return M.lift[f.name]; };
  return g(F[a]) * (1 - w) + g(F[b]) * w;
}
let GEO = null, SEC = null;   // per-subsample angle / radius of the dial box (fixed), and the last sector build (lighting, events, pixels)
function geo() {
  if (GEO) return GEO;
  const [bx0, by0, bx1, by1] = D.box, w = bx1 - bx0, h = by1 - by0, Hi = inv(D.H), TH = new Float32Array(w * h * 16), RR = new Float32Array(w * h * 16), band = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let inb = false;
    for (let k = 0; k < 16; k++) {
      const X_ = bx0 + x + (k % 4 + 0.5) / 4, Y_ = by0 + y + ((k >> 2) + 0.5) / 4, q = Hi[2][0] * X_ + Hi[2][1] * Y_ + Hi[2][2];
      const u = (Hi[0][0] * X_ + Hi[0][1] * Y_ + Hi[0][2]) / q, v = (Hi[1][0] * X_ + Hi[1][1] * Y_ + Hi[1][2]) / q, j = (y * w + x) * 16 + k;
      TH[j] = ((Math.atan2(u, v) / RAD) % 360 + 360) % 360; RR[j] = Math.hypot(u, v); inb = inb || (RR[j] >= POMO_R && RR[j] < D.r1);
    }
    if (inb) band.push(y * w + x);
  }
  return GEO = {w, h, TH, RR, band};
}
const inArc = (th, a) => ((th - a.a0) % 360 + 360) % 360 < a.span;
function shade(i) {   // pixel i of the dial box: coverage and colour of the Pomodoro (outer band) over the meetings, the relight layers, LUT, vignette
  const {w, h, TH, RR} = GEO, {ev, pa, A, B, wt, px, pm} = SEC, x = i % w, y = (i - x) / w, o = [0, 0, 0];
  let m = 0, cr = 0, cg = 0, cb = 0; pm[i] = 0;
  for (let k = 0; k < 16; k++) {
    const th = TH[i * 16 + k], r = RR[i * 16 + k];
    if (pa && r >= POMO_R && r < D.r1 && inArc(th, pa)) { m += 1 / 16; pm[i] += 1 / 16; cr += pa.c[0] / 16; cg += pa.c[1] / 16; cb += pa.c[2] / 16; continue; }
    for (const e of ev) if (((th - e.a0) % 360 + 360) % 360 < e.span) { m += 1 / 16; cr += e.c[0] / 16; cg += e.c[1] / 16; cb += e.c[2] / 16; }
  }
  const cc = m > 0 ? [cr / m, cg / m, cb / m] : [0, 0, 0], mm = Math.min(m, 1), p = i * 3, lin = [0, 0, 0];
  for (let ch = 0; ch < 3; ch++) { const v = j => A[j][p + ch] * (1 - wt) + B[j][p + ch] * wt; lin[ch] = v("none") + mm * (v("d0") + cc[ch] * v("d1")); }
  lut(lin[0], lin[1], lin[2], o); const vg = vig(D.box[0] + x, D.box[1] + y) * liftK(...o), q4 = i * 4;
  for (let ch = 0; ch < 3; ch++) px[q4 + ch] = Math.round(Math.min(Math.max(enc(o[ch] * vg), 0), 1) * 255);
  px[q4 + 3] = Math.round(Math.min(Math.max((Math.min(x, w - 1 - x, y, h - 1 - y) + 0.5) / D.feather, 0), 1) * 255);   // feather into the base
}
function pomoInfo(ms) { live.pomo = SEC.pa && {a0: SEC.pa.a0, span: SEC.pa.span, r: POMO_R, box: D.box.slice(), at: Math.floor(ms / 1000) * 1000}; }
function buildSectors(ms) {   // L = none + m (d0 + c d1), keys blended in linear light, then the LUT and the vignette
  const {w, h} = geo(), [a, b, wt] = keyPair(D.keys.map(k => k.t), lightMin(ms)), c = document.createElement("canvas"); c.width = w; c.height = h;
  const g = c.getContext("2d"), im = g.createImageData(w, h), A = keyData(a);
  SEC = {ev: Q.get("sectors") === "0" ? [] : events(ms), pa: pomoArc(ms), A, B: wt > 0 ? keyData(b) : A, wt, im, px: im.data, pm: live.pomoMask = new Float32Array(w * h), c};
  for (let i = 0; i < w * h; i++) shade(i);
  g.putImageData(im, 0, 0); pomoInfo(ms); return c;
}
function pomoTick(ms) {   // re-shade the band pixels whose Pomodoro coverage changed (the edges moved, it started, paused or ended); refresh bg there
  const old = SEC.pa, pa = pomoArc(ms); SEC.pa = pa; pomoInfo(ms);
  if (!old && !pa) return;
  const {w, TH, RR, band} = GEO; let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
  for (const i of band) {
    let diff = false;
    for (let k = 0; k < 16 && !diff; k++) { const th = TH[i * 16 + k], r = RR[i * 16 + k]; if (r >= POMO_R && r < D.r1) diff = (!!old && inArc(th, old)) !== (!!pa && inArc(th, pa)); }
    if (!diff) continue;
    shade(i); const x = i % w, y = (i - x) / w; x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x + 1); y1 = Math.max(y1, y + 1);
  }
  if (x1 < 0) return;
  SEC.c.getContext("2d").putImageData(SEC.im, 0, 0, x0, y0, x1 - x0, y1 - y0);
  const [bx, by] = D.box; G.drawImage(MV && movieC ? movieC : base, bx + x0, by + y0, x1 - x0, y1 - y0, bx + x0, by + y0, x1 - x0, y1 - y0);   // room, then the sectors over it
  G.drawImage(SEC.c, x0, y0, x1 - x0, y1 - y0, bx + x0, by + y0, x1 - x0, y1 - y0);
  X.drawImage(bg, bx + x0, by + y0, x1 - x0, y1 - y0, bx + x0, by + y0, x1 - x0, y1 - y0); live.pomoTicks = (live.pomoTicks || 0) + 1;
}
function inkAt(ms) {   // -> [note -> display-space ink multiplier, key]: per movie frame (notes_ref), blended like the movie frames (movieBlend); no movie: the base frame's
  const N = M.notes; if (!MV) return [N.inkmul, "base"];
  const [a, b, w] = movieBlend(lightMin(ms)), A = N.inkkeys[a], B = N.inkkeys[b]; assert(A && B, `no ink multiplier for movie frame ${a}/${b}`);
  return [Object.fromEntries(Object.keys(N.quads).map(nm => [nm, A[nm].map((v, i) => v * (1 - w) + B[nm][i] * w)])), `${a}|${b}|${w.toFixed(3)}`];
}
function buildNotes(inks) {   // the to-dos in Caveat on the paper texture (build.add_note_text layout), warped onto each Note_* mesh, ink multiplied
  const N = M.notes, [tw, th] = N.tex, c = document.createElement("canvas"); c.width = W; c.height = H; const g = c.getContext("2d");
  for (const [nm, q] of Object.entries(N.quads)) {
    const t = document.createElement("canvas"); t.width = tw; t.height = th; const tg = t.getContext("2d");
    const k = inks[nm]; assert(k && k.length === 3, "ink multiplier " + nm);
    tg.fillStyle = `rgb(${k.map(v => Math.round(v * 255)).join(",")})`; tg.font = `${N.size}px Caveat`; tg.textAlign = "center"; tg.textBaseline = "alphabetic";
    const lines = TODOS[nm].split("\n"), y0 = Math.floor((th - N.line * lines.length) / 2) - N.lift;
    lines.forEach((ln, i) => tg.fillText(ln, tw / 2, y0 + i * N.line + tg.measureText(ln).actualBoundingBoxAscent));   // PIL anchor "mt": y = top of the line's ink
    let src = t, sw = tw, sh = th;   // pre-minify by halving (smoothed) to ~2x the note's screen width: one bilinear step would drop thin strokes
    const scr = Math.hypot(q.px[1][0] - q.px[0][0], q.px[1][1] - q.px[0][1]);
    while (sw / 2 >= 2 * scr) { const h2 = document.createElement("canvas"); h2.width = Math.round(sw / 2); h2.height = Math.round(sh / 2);
      const hg = h2.getContext("2d"); hg.imageSmoothingQuality = "high"; hg.drawImage(src, 0, 0, h2.width, h2.height); src = h2; sw = h2.width; sh = h2.height; }
    const ink = document.createElement("canvas"); ink.width = W; ink.height = H; const ig = ink.getContext("2d");
    for (const f of q.faces) for (const tri of [[f[0], f[1], f[2]], [f[0], f[2], f[3]]]) {
      const s = tri.map(i => [q.uv[i][0] * sw, (1 - q.uv[i][1]) * sh]), d = tri.map(i => q.px[i]);
      const [[u0, v0], [u1, v1], [u2, v2]] = s, [[x0, y0_], [x1, y1], [x2, y2]] = d, det = (u1 - u0) * (v2 - v0) - (u2 - u0) * (v1 - v0);
      if (Math.abs(det) < 1e-9) continue;
      const a = ((x1 - x0) * (v2 - v0) - (x2 - x0) * (v1 - v0)) / det, cc = ((x2 - x0) * (u1 - u0) - (x1 - x0) * (u2 - u0)) / det;
      const b = ((y1 - y0_) * (v2 - v0) - (y2 - y0_) * (v1 - v0)) / det, dd = ((y2 - y0_) * (u1 - u0) - (y1 - y0_) * (u2 - u0)) / det;
      const cx = (x0 + x1 + x2) / 3, cy = (y0_ + y1 + y2) / 3, grow = p => [p[0] + Math.sign(p[0] - cx) * 0.5, p[1] + Math.sign(p[1] - cy) * 0.5];
      ig.save(); ig.beginPath(); d.map(grow).forEach(([x, y], j) => j ? ig.lineTo(x, y) : ig.moveTo(x, y)); ig.closePath(); ig.clip();
      ig.setTransform(a, b, cc, dd, x0 - a * u0 - cc * v0, y0_ - b * u0 - dd * v0); ig.drawImage(src, 0, 0); ig.restore();
    }
    g.save(); g.globalCompositeOperation = "source-over"; g.drawImage(ink, 0, 0); g.restore();
  }
  return c;
}
// ---- movie background (sprites/movie.js + one script per frame, data: URLs so a file:// page may read the pixels): the two frames around the
// minute, crossfaded in linear light (frames.json blend table when the whole movie is there, else linear in time between the frames present)
const MV = window.MOVIE || null, DEC8 = Float32Array.from({length: 256}, (_, i) => dec(i / 255)), ENC = Uint8Array.from({length: 4097}, (_, i) => Math.round(enc(i / 4096) * 255));
const frameData = new Map();
const loadScript = src => new Promise((ok, no) => { const e = document.createElement("script"); e.onload = ok; e.onerror = () => no(new Error("missing " + src)); e.src = src; document.head.appendChild(e); });
async function movieFrame(name) {   // -> ImageData of frame HHMM (keeps the last 3)
  if (!frameData.has(name)) {
    window.MOVIE_FRAMES = window.MOVIE_FRAMES || {}; await loadScript(`sprites/movie/${name}.js`);
    const im = await load(window.MOVIE_FRAMES[name]); delete window.MOVIE_FRAMES[name]; assert(im.width === W && im.height === H, "movie frame size " + name);
    const c = document.createElement("canvas"); c.width = W; c.height = H; const g = c.getContext("2d", {willReadFrequently: true}); g.drawImage(im, 0, 0);
    if (frameData.size > 2) frameData.delete(frameData.keys().next().value); frameData.set(name, g.getImageData(0, 0, W, H));
  }
  return frameData.get(name);
}
function movieBlend(tm) {   // minute of day -> [frame a, frame b, w]
  const hm = m => String(Math.floor(m / 60) % 24).padStart(2, "0") + ":" + String(Math.floor(m % 60)).padStart(2, "0");
  if (MV.blend) { const e = MV.blend[hm(tm)]; assert(e, "blend table has no " + hm(tm)); return [e[0].replace(":", ""), e[1].replace(":", ""), e[2]]; }
  const f = MV.frames, [a, b, w] = keyPair(f.map(x => x.t), tm); return [f[a].name, f[b].name, w];
}
let movieKey = "";
async function background(ms) {   // the room at this minute into G (no sectors, no notes)
  if (!MV) { G.drawImage(base, 0, 0); return; }
  const [a, b, w] = movieBlend(lightMin(ms)), key = `${a}|${b}|${w.toFixed(4)}`;
  if (key === movieKey && movieC) { G.drawImage(movieC, 0, 0); return; }
  const A = await movieFrame(a), B = w > 0 ? await movieFrame(b) : A, out = new ImageData(W, H), o = out.data, pa = A.data, pb = B.data;
  for (let i = 0; i < o.length; i += 4) {
    for (let ch = 0; ch < 3; ch++) o[i + ch] = ENC[Math.round((DEC8[pa[i + ch]] * (1 - w) + DEC8[pb[i + ch]] * w) * 4096)];
    o[i + 3] = 255;
  }
  movieC = movieC || document.createElement("canvas"); movieC.width = W; movieC.height = H; movieC.getContext("2d").putImageData(out, 0, 0);
  movieKey = key; live.movie = key; G.drawImage(movieC, 0, 0);
}
let movieC = null;
// ---- clock sprites lit per key (M.sprite_keys, data-URL strips): the two keys around the minute blended in linear light, premultiplied
const SKEYS = M.sprite_keys || null, stripData = new Map(); let spriteKey = "";
async function strip(name, k) {   // -> ImageData of key `name`'s strip for layer k
  const id = `${name}_${k}`;
  if (!stripData.has(id)) {
    window.SPRITE_STRIPS = window.SPRITE_STRIPS || {}; await loadScript(`sprites/keys/${id}.js`);
    const im = await load(window.SPRITE_STRIPS[id]); delete window.SPRITE_STRIPS[id];
    const c = document.createElement("canvas"); c.width = im.width; c.height = im.height; const g = c.getContext("2d", {willReadFrequently: true}); g.drawImage(im, 0, 0);
    if (stripData.size > 3 * ORDER.length) stripData.delete(stripData.keys().next().value); stripData.set(id, g.getImageData(0, 0, im.width, im.height));
  }
  return stripData.get(id);
}
async function buildSprites(ms) {
  if (!SKEYS) return;
  const [a, b, w] = keyPair(SKEYS.map(x => x.t), lightMin(ms)), key = `${a}|${b}|${w.toFixed(4)}`; if (key === spriteKey) return;
  for (const k of ORDER) {
    const A = await strip(SKEYS[a].name, k), B = w > 0 ? await strip(SKEYS[b].name, k) : A, out = new ImageData(A.width, A.height), o = out.data, pa = A.data, pb = B.data;
    assert(A.width === B.width && A.height === B.height && A.width === L[k].fw * L[k].angles.length, "strip size " + k);
    for (let i = 0; i < o.length; i += 4) {
      const aa = pa[i + 3] / 255 * (1 - w), ab = pb[i + 3] / 255 * w, al = aa + ab; o[i + 3] = Math.round(al * 255); if (al <= 0) continue;
      const v = [0, 1, 2].map(ch => (DEC8[pa[i + ch]] * aa + DEC8[pb[i + ch]] * ab) / al), lk = liftK(...v);
      for (let ch = 0; ch < 3; ch++) o[i + ch] = ENC[Math.round(Math.min(v[ch] * lk, 1) * 4096)];
    }
    const c = document.createElement("canvas"); c.width = A.width; c.height = A.height; c.getContext("2d").putImageData(out, 0, 0); L[k].img = c;
  }
  spriteKey = key; live.spriteKey = key;
}
async function buildBg(ms) {
  G.globalCompositeOperation = "source-over"; await background(ms); LIFT = live.lift = liftAt(ms); await buildSprites(ms);
  sectorC = buildSectors(ms); if (sectorC) G.drawImage(sectorC, D.box[0], D.box[1]);
  if (notesOn) { const [ik, key] = inkAt(ms); if (key !== notesKey) { notesC = buildNotes(ik); notesKey = live.notesKey = key; } }   // the ink follows the light (movie frames)
  if (notesC) { G.globalCompositeOperation = "multiply"; G.drawImage(notesC, 0, 0); G.globalCompositeOperation = "source-over"; }
}

// ---- painting. The big canvas holds the background (repainted once a minute); the moving parts live on two small overlay canvases
// (dial hands, pendulum) placed over it, so a 10 fps pendulum update re-rasters a few thousand pixels, not the whole frame.
const cur = {}, live = window.__live = {paints: 0, pixels: 0, sectorBuilds: 0};
const uni = (a, b) => !a ? b : !b ? a : [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];
const hit = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
const stage = document.getElementById("stage"); stage.style.width = W + "px"; stage.style.height = H + "px";
function fit() { const s = Math.max(innerWidth / W, innerHeight / H); stage.style.transform = `translate(${(innerWidth - W * s) / 2}px,${(innerHeight - H * s) / 2}px) scale(${s})`; }
addEventListener("resize", fit); fit();
function overlay(keys, angles) {   // the union of every pose the parts can take (+2 px), clipped to the frame
  let R = null; for (const k of keys) for (const a of angles(k)) R = uni(R, pose(k, a).b);
  const r = [Math.max(0, R[0]), Math.max(0, R[1]), Math.min(W, R[2]), Math.min(H, R[3])], c = document.createElement("canvas");
  c.width = r[2] - r[0]; c.height = r[3] - r[1]; Object.assign(c.style, {position: "absolute", left: r[0] + "px", top: r[1] + "px"}); stage.appendChild(c);
  return {keys, r, g: c.getContext("2d")};
}
const ANG = k => k === "pendulum" ? Array.from({length: 81}, (_, i) => M.amp * (i / 40 - 1)) : Array.from({length: 720}, (_, i) => i / 2);
let OV = [overlay(["hour", "minute", "second"], ANG), overlay(["pendulum"], ANG)];
if (hit(OV[0].r, OV[1].r)) { for (const o of OV) o.g.canvas.remove(); OV = [overlay(ORDER, ANG)]; }   // tiny frames: the paddings overlap, one overlay keeps the draw order
function paintOverlay(o) {   // bg slice + the overlay's parts, in the frame's coordinates shifted by the overlay origin
  const g = o.g, [x0, y0, x1, y1] = o.r; g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(bg, x0, y0, x1 - x0, y1 - y0, 0, 0, x1 - x0, y1 - y0);
  for (const k of ORDER) {
    const p = cur[k]; if (!p || !show(k) || !o.keys.includes(k)) continue;
    const l = L[k], [bx0, by0, bx1, by1] = l.box, T = p.T; g.setTransform(T[0], T[1], T[2], T[3], T[4] - x0, T[5] - y0);
    g.drawImage(l.img, p.i * l.fw, 0, l.fw, l.img.height, bx0, by0, bx1 - bx0, by1 - by0);
  }
  live.paints++; live.pixels += (x1 - x0) * (y1 - y0);
}
function update(keys, st) { for (const k of keys) cur[k] = pose(k, st[k]); for (const o of OV) if (o.keys.some(k => keys.includes(k))) paintOverlay(o); }
const PEND_MS = 125;   // pendulum at 8 fps: each frame costs ~4 ms CPU in headless Chromium whatever its size; 10 fps measured 2.8-3.3 s CPU/min at 1440
let lastSec = -1, lastMin = -1, lastPend = -1e9, timer = 0, building = false, lastBuild = 0;
function frame() {
  timer = 0; if (document.hidden || building) return;
  const ms = Date.now(), st = clockState(ms), sec = Math.floor(ms / 1000), min = Math.floor(ms / 60000);
  if (min !== lastMin) {   // new minute: rebuild the background
    lastMin = min; lastBuild = ms; building = live.building = true;
    buildBg(ms).then(() => { building = live.building = false; live.sectorBuilds++; X.drawImage(bg, 0, 0); update(ORDER, clockState(Date.now()));
      lastSec = Math.floor(Date.now() / 1000); lastPend = Date.now(); if (!document.hidden) timer = setTimeout(frame, 0); });
    return;
  }
  if (sec !== lastSec) { lastSec = sec; if (SEC && (POMO || SEC.pa)) pomoTick(ms); update(["hour", "minute", "second"], st); }   // the Pomodoro edge follows the minute hand
  if (show("pendulum") && ms - lastPend >= PEND_MS - 5) { lastPend = ms; update(["pendulum"], st); }
  const next = show("pendulum") ? PEND_MS - ms % PEND_MS : 1000 - ms % 1000;
  timer = setTimeout(frame, Math.max(5, next));
}
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { clearTimeout(timer); timer = 0; }
  else if (!timer) { lastMin = -1; frame(); }   // wake: full repaint at the current time
});
const load = src => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error("missing " + src)); i.src = src; });
(async () => {
  base = await load("sprites/base.jpg"); assert(base.width === W && base.height === H, "base size");
  for (const k of ORDER) { const l = L[k]; l.img = await load(`sprites/${k}.png`); l.fw = l.img.width / l.angles.length; assert(Number.isInteger(l.fw), "strip " + k); }
  if (Q.get("notes") !== "0") {
    assert(window.CAVEAT_B64, "font.js"); const ff = new FontFace("Caveat", `url(data:font/ttf;base64,${window.CAVEAT_B64})`);
    document.fonts.add(await ff.load()); assert(document.fonts.check(`${M.notes.size}px Caveat`), "Caveat not loaded"); notesOn = true;
  }
  const ms0 = Date.now(); lastMin = Math.floor(ms0 / 60000); lastBuild = ms0; await buildBg(ms0); live.sectorBuilds++; X.drawImage(bg, 0, 0); update(ORDER, clockState(ms0));
  lastSec = Math.floor(ms0 / 1000); lastPend = ms0; frame(); document.documentElement.dataset.ready = "1";
})();
