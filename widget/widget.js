const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const system = ({ ground = { light: "#FFFFFF", dark: "#1F1F1F" }, well = { light: "#F4F4F4", dark: "#2C2C2C" }, ink = { light: "#1A1A1A", dark: "#EFEFEF" }, gray = { light: "#1A1A1AB3", dark: "#EFEFEFB3" }, accent = ink, muted = { light: "#1A1A1A9E", dark: "#EFEFEF8C" } } = {}) => {
  const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: ink, lineLimit: 1, ...o }), pill = (label, color, { icon, font = 15, ...o }) => HStack({ spacing: 6, clip: "capsule", ...o }, icon ? Icon(icon, { font: 17, weight: "semibold", color }) : null, t(label, font, "semibold", { color, padding: { trailing: icon ? 4 : 0 } }));
  return { ground, well, ink, gray, accent, muted, t, second: (s, font = 15, o = {}) => t(s, font, "regular", { color: gray, ...o }),
    round: (icon, label, action, args, o = {}) => Button({ action, args }, Icon(icon, { label, font: 17, color: gray, width: 32, height: 32, ...o })),
    hero: (label, value, font = 34, o = {}) => VStack({ align: "leading", spacing: 2 }, t(label, 15, "regular", { color: gray }), t(value, font, "bold", { contentTransition: "numericText", accentable: true, ...o })),
    root: { containerBackground: { linear: [ground, "#3A1608"], from: "top", to: "bottom" }, tint: accent, color: ink, lineGap: 3, padding: 4, ...FULL } }; };
const DAY = 86400000;
const dayAt = (year, month, day) => Date.UTC(year, month - 1, day) / DAY;
const FORMATS = new Map(), formatOf = (locale, options) => { const key = locale + JSON.stringify(options); if (!FORMATS.has(key)) FORMATS.set(key, new Intl.DateTimeFormat(locale, options)); return FORMATS.get(key); };
const dayOf = (when, zone) => {
  if (typeof when === "string" && /^\d{4}-\d{2}-\d{2}([T ][\d:.]+)?$/.test(when)) return dayAt(+when.slice(0, 4), +when.slice(5, 7), +when.slice(8, 10));
  if (typeof when === "number" && Math.abs(when) < 1e7) return when;
  const date = new Date(typeof when === "number" && when >= 1e9 && when < 4e9 ? when * 1000 : when ?? NaN), p = {};
  if (isNaN(date)) return NaN;
  for (const { type, value } of formatOf("en-US", { timeZone: zone, year: "numeric", month: "numeric", day: "numeric" }).formatToParts(date)) p[type] = +value;
  return dayAt(p.year, p.month, p.day);
};
const sayDay = (day, locale, options = { weekday: "short", month: "short", day: "numeric" }) => formatOf(locale, { ...options, timeZone: "UTC" }).format(new Date(day * DAY));

// Mahogany, brass and a cream dial: the look of the Today clock page. Dark in both modes.
const WOOD = "#4A1E0C", CREAM = "#F6EEDD", BRASS = "#C8962F", INK = "#16110C", PAL = ["#2F6F73", "#9A3340", "#3F5A99", "#A8761C", "#5D4A8F", "#3D7A4F"];
const { ink, gray, t, second, hero, round, root: base } = system({ ground: WOOD, well: "#5E2712", ink: "#F3E8D6", gray: "#F3E8D6B3", accent: BRASS, muted: "#F3E8D68C" });
const EVERY = 30, STEP = 300000, LATE = (EVERY - 1) * 60000, TEN = 600000, HOUR = 3600000, LEFT = { maxWidth: "infinity", frameAlign: "leading" };
const CALL = /^https:\/\/(meet\.google\.com\/[a-z]+-[a-z]+-[a-z]+|zoom\.us\/j\/\d+)(\?|$)/, EVENT = /^https:\/\/www\.google\.com\/calendar\/event\?/, safe = (u, form) => (form.test(u) && !/[\\\s]/.test(u) ? String(u) : "");
const pad = n => String(n).padStart(2, "0"), stamp = d => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" + pad(d.getHours()) + ":00:00";
// Colors follow the page: the place of the event among the day's events, all-day ones too.
const rowsOf = ({ data: d }) => { if (d && d.timeZone && d.events === undefined && !d.nextPageToken) return [];
  if (!d || !Array.isArray(d.events)) throw new Error("list_events gave another shape");
  const all = d.events.filter(e => e && e.status !== "cancelled" && !/^workingLocation$/i.test(e.eventType || "") && !e.attendees?.some?.(p => p?.self && p.responseStatus === "declined"))
    .map(e => ({ e, a: Date.parse(e.start?.dateTime || (e.start?.date || "") + "T00:00:00") })).filter(x => !isNaN(x.a)).sort((x, y) => x.a - y.a);
  return all.map(({ e, a }, i) => ({ title: String(e.summary || "Busy"), a, b: Date.parse(e.end?.dateTime), c: i % PAL.length, open: safe(e.htmlLink, EVENT), join: safe(e.hangoutLink || e.conferenceUrl, CALL), timed: !!e.start?.dateTime && /^default$/i.test(e.eventType || "default") }))
    .filter(e => e.timed && e.b > e.a).map(({ timed, ...e }) => e); };
const pick = (list, now) => { const on = list.findLast(e => e.a <= now && e.b > now), next = list.find(e => e.a > now); return on && !(next && next.a - now <= TEN && now - on.a >= TEN) ? on : next; };
const clockOf = ctx => formatOf(ctx.locale, { hour: "numeric", minute: "2-digit", hour12: ctx.units.hours === 12, timeZone: ctx.timeZone });
const partsNow = ctx => { const p = {}; for (const { type, value } of formatOf("en-US", { timeZone: ctx.timeZone, hour: "numeric", minute: "numeric", hourCycle: "h23" }).formatToParts(new Date(ctx.now))) p[type] = +value; return p; };

// The dial. Angles go clockwise from 12. r is a share of the dial's side.
const at = (deg, r) => { const a = deg * Math.PI / 180; return [0.5 + r * Math.sin(a), 0.5 - r * Math.cos(a)]; };
const r4 = v => Math.round(v * 1e4) / 1e4;
const hand = (deg, len, w, tail) => { const [tx, ty] = at(deg, len), [bx, by] = at(deg + 180, tail), [lx, ly] = at(deg, len * 0.2), [px, py] = at(deg - 90, w), [qx, qy] = at(deg + 90, w);
  return [["M", r4(bx), r4(by)], ["L", r4(lx + px - 0.5), r4(ly + py - 0.5)], ["L", r4(tx), r4(ty)], ["L", r4(lx + qx - 0.5), r4(ly + qy - 0.5)], ["Z"]]; };
const ticks = (step, r1, r2) => Array.from({ length: 360 / step }, (_, i) => i * step).filter(d => step < 30 ? d % 30 : true).flatMap(d => { const [x1, y1] = at(d, r1), [x2, y2] = at(d, r2); return [["M", r4(x1), r4(y1)], ["L", r4(x2), r4(y2)]]; });
const arc = (d1, d2, r) => { const [x, y] = at(d1, r); return [["M", r4(x), r4(y)], ["A", 0.5, 0.5, r, d1 - 90, d2 - 90]]; };
const angleOf = (ms, ctx) => { const p = partsNow({ ...ctx, now: ms }); return ((p.hour % 12) + p.minute / 60) * 30; };
const LET = { I: [0.34, [[0.17, 0, 0.17, 1, 1], [0, 0, 0.34, 0, 0], [0, 1, 0.34, 1, 0]]], V: [0.8, [[0, 0, 0.4, 1, 1], [0.8, 0, 0.4, 1, 0], [-0.12, 0, 0.2, 0, 0], [0.62, 0, 0.92, 0, 0]]],
  X: [0.8, [[0, 0, 0.8, 1, 1], [0.8, 0, 0, 1, 0], [-0.1, 0, 0.22, 0, 0], [0.58, 0, 0.9, 0, 0], [-0.1, 1, 0.22, 1, 0], [0.58, 1, 0.9, 1, 0]]] };
const ROMAN = ["XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI"];
const roman = (list, rc, h) => { const thick = [], thin = [];
  for (const i of list) { const word = ROMAN[i], a = i * Math.PI / 6, u = [Math.sin(a), -Math.cos(a)], t = [Math.cos(a), Math.sin(a)];
    let x0 = -([...word].reduce((w, c) => w + LET[c][0], 0) + 0.06 * (word.length - 1)) / 2;
    for (const c of word) { const [w, strokes] = LET[c];
      for (const [x1, y1, x2, y2, k] of strokes) { const pt = (lx, ly) => [r4(0.5 + u[0] * rc + (x0 + lx) * h), r4(0.5 + u[1] * rc + (ly - 0.5) * h)]; (k ? thick : thin).push(["M", ...pt(x1, y1)], ["L", ...pt(x2, y2)]); }
      x0 += w + 0.06; } }
  return [thick, thin]; };
function face(ctx, D, bare = false) {
  const s = ctx.state, now = ctx.now, p = partsNow(ctx), end = now + 12 * HOUR;
  const all = D >= 180, h = all ? 0.066 : 0.12, rc = all ? 0.34 : 0.3, [thick, thin] = roman(all ? [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11] : [0, 3, 6, 9], rc, h);
  const nums = [Path({ d: arc(0, 359.9, rc), stroke: "#EAE0CA", lineWidth: (h + 0.035) * D, width: D, height: D }),
    Path({ d: thick, stroke: INK, lineWidth: D * h * 0.17, width: D, height: D }), Path({ d: thin, stroke: INK, lineWidth: Math.max(0.8, D * h * 0.06), width: D, height: D })];
  const bands = s.events.filter(e => e.b > now && e.a < end).map(e => { const a = Math.max(e.a, now), b = Math.min(e.b, end), d1 = angleOf(a, ctx), d2 = d1 + Math.max(4, (b - a) / HOUR * 30);
    return Path({ d: arc(d1, Math.min(d2, d1 + 359), 0.43), stroke: PAL[e.c], lineWidth: D * 0.035, width: D, height: D, privacy: true }); });
  const win = (word, y) => Text(word, { font: 13, weight: "bold", design: "serif", color: INK, padding: { horizontal: 5 }, background: "#FFFDF6", border: { color: BRASS, width: 1.5 }, offset: { x: 0, y: y * D } });
  const ha = ((p.hour % 12) + p.minute / 60) * 30, ma = p.minute * 6, label = "Clock face";
  return ZStack({ width: D, height: D },
    Circle({ fill: { angular: ["#F3D77A", "#8A5F15", "#E8C45A", "#7E5512", "#F3D77A"] }, width: D, height: D }),
    Circle({ fill: CREAM, width: D - 6, height: D - 6 }),
    Path({ d: arc(0, 359.9, 0.49), stroke: "#3A2A1840", lineWidth: 2, width: D, height: D }),
    bands,
    Path({ d: ticks(6, 0.458, 0.48), stroke: INK, lineWidth: 1, width: D, height: D }),
    Path({ d: ticks(30, 0.45, 0.485), stroke: INK, lineWidth: Math.max(2.5, D * 0.018), width: D, height: D }),
    nums,
    Path({ d: [...hand(ha, 0.25, 0.04, 0.06), ...hand(ma, 0.445, 0.03, 0.07)], fill: "#00000038", width: D, height: D, offset: { x: D * 0.012, y: D * 0.018 } }),
    Path({ d: hand(ha, 0.25, 0.04, 0.06), fill: INK, accentable: true, width: D, height: D, label }),
    Path({ d: hand(ma, 0.445, 0.03, 0.07), fill: INK, accentable: true, width: D, height: D }),
    Circle({ fill: { radial: ["#FFF3B8", BRASS, "#6E4A10"], radius: D * 0.04 }, width: D * 0.075, height: D * 0.075 }),
    bare || !all ? null : win(sayDay(dayOf(now, ctx.timeZone), ctx.locale, { weekday: "short" }).toUpperCase() + " " + sayDay(dayOf(now, ctx.timeZone), ctx.locale, { day: "numeric" }) + " · " + (p.hour < 12 ? "AM" : "PM"), 0.085));
}

// The case of the Today page's clock, in its units (300 wide). full: crest to feet (476 tall); else crest and hood (366 tall).
const WOODV = { linear: ["#C27540", "#8F4421", "#5A2612"], from: "top", to: "bottom" }, WOODX = { linear: ["#341507", "#8F4421", "#86401F", "#341507"], from: "leading", to: "trailing" };
const COL = { linear: ["#341507", "#E09A62", "#8F4421", "#2A1006"], from: "leading", to: "trailing" }, BRASSG = { linear: ["#FFF3B8", "#E8C45A", "#A87A22", "#F3D77A", "#7E5512"], from: "topLeading", to: "bottomTrailing" };
const box = (x, y, w, h, kid) => ZStack({ align: "topLeading", width: w, height: h, frameAlign: "topLeading", offset: { x, y } }, kid);
const norm = (cmds, x0, y0, w, h) => cmds.map(([c, ...v]) => [c, ...v.map((n, i) => r4(i % 2 ? (n - y0) / h : (n - x0) / w))]);
const TYMP = [["M", 8, 58], ["C", 40, 58, 52, 36, 80, 30], ["C", 96, 27, 106, 26, 118, 26], ["L", 118, 50], ["L", 182, 50], ["L", 182, 26], ["C", 194, 26, 204, 27, 220, 30], ["C", 248, 36, 260, 58, 292, 58], ["Z"]];
const SCROLL = [["M", 10, 58], ["C", 40, 58, 52, 36, 80, 30], ["C", 96, 27, 106, 26, 118, 26], ["M", 290, 58], ["C", 260, 58, 248, 36, 220, 30], ["C", 204, 27, 194, 26, 182, 26]];
const WIN = [["M", 0, 0.323], ["Q", 0, 0, 0.5, 0], ["Q", 1, 0, 1, 0.323], ["L", 1, 0.9], ["Q", 1, 1, 0.92, 1], ["L", 0.08, 1], ["Q", 0, 1, 0, 0.9], ["Z"]];
const DOOR = [["M", 0, 1], ["L", 0, 0.36], ["Q", 0, 0, 0.5, 0], ["Q", 1, 0, 1, 0.36], ["L", 1, 1], ["Z"]];
const CORNERS = [["M", 0, 0], ["L", 0.34, 0], ["Q", 0.1, 0.1, 0, 0.34], ["Z"], ["M", 1, 0], ["L", 0.66, 0], ["Q", 0.9, 0.1, 1, 0.34], ["Z"], ["M", 0, 1], ["L", 0.34, 1], ["Q", 0.1, 0.9, 0, 0.66], ["Z"], ["M", 1, 1], ["L", 0.66, 1], ["Q", 0.9, 0.9, 1, 0.66], ["Z"]];
const DENT = Array.from({ length: 36 }, (_, i) => { const x = (2 + i * 8.2) / 294, w = 5 / 294; return [["M", r4(x), 0], ["L", r4(x + w), 0], ["L", r4(x + w), 1], ["L", r4(x), 1], ["Z"]]; }).flat();
const GL = [["M", 0, 0.18], ["Q", 0, 0, 0.5, 0], ["Q", 1, 0, 1, 0.18], ["L", 1, 1], ["L", 0, 1], ["Z"]];
const TUBE = Array.from({ length: 7 }, (_, i) => { const x = r4((8 + i * 19.5) / 132), len = r4((140 - Math.abs(i - 3) * 10 - i * 3) / 140); return [["M", x, 0], ["L", x, len]]; }).flat();
const LYRE = [["M", 0.5, 0], ["C", 0, 0.2, 0, 0.7, 0.2, 1], ["M", 0.5, 0], ["C", 1, 0.2, 1, 0.7, 0.8, 1]];
const CABLE = [104, 150, 196].flatMap(x => [["M", r4((x - 84) / 132), 0], ["L", r4((x - 84) / 132), 1]]);
const EGGS = Array.from({ length: 22 }, (_, i) => { const x = (4 + i * 13.3) / 294, w = 8.4 / 294; return [["M", r4(x), 0], ["Q", r4(x), 1, r4(x + w / 2), 1], ["Q", r4(x + w), 1, r4(x + w), 0], ["Z"]]; }).flat();
const GRAIN = (() => { const r = (n => () => (n = n * 16807 % 2147483647) / 2147483647)(9), d = [];
  for (let i = 0; i < 34; i++) { const x = 0.02 + i * 0.029 + r() * 0.01, a = (r() - 0.5) * 0.03; d.push(["M", r4(x), 0], ["C", r4(x + a), 0.3, r4(x - a), 0.6, r4(x + a * 0.5), 1]); } return d; })();
const WEIGHTG = { linear: ["#6E4A10", "#E2BB55", "#FFF1B8", "#C8962F", "#5E3E0C"], from: "leading", to: "trailing" };
function grand(ctx, W, full) {
  const s = W / 300, H = (full ? 610 : 366) * s;
  const R = (x, y, w, h, fill, o = {}) => box(x * s, y * s, w * s, h * s, Rectangle({ fill, width: w * s, height: h * s, ...o }));
  const P = (x, y, w, h, d, paint) => box(x * s, y * s, w * s, h * s, Path({ d, width: w * s, height: h * s, ...paint }));
  const C = (cx, cy, r, fill) => box((cx - r) * s, (cy - r) * s, 2 * r * s, 2 * r * s, Circle({ fill, width: 2 * r * s, height: 2 * r * s }));
  const D = 226 * s;
  return ZStack({ align: "topLeading", width: W, height: H },
    Rectangle({ fill: "clear", width: W, height: H }),
    full ? [R(24, 596, 44, 14, WOODV, { cornerRadius: 3 * s }), R(232, 596, 44, 14, WOODV, { cornerRadius: 3 * s }),
      R(30, 572, 240, 26, WOODX), R(48, 576, 204, 18, "#7A3519", { border: { color: "#F2D6A080", width: 0.6 * s }, cornerRadius: 2 * s }), R(22, 556, 256, 16, WOODV, { cornerRadius: 2 * s }),
      R(40, 364, 220, 194, WOODX), P(40, 364, 220, 194, GRAIN, { stroke: "#1A0602", lineWidth: 1.2 * s, opacity: 0.1 }),
      R(46, 372, 10, 180, COL), R(244, 372, 10, 180, COL), R(64, 372, 172, 182, WOODV, { cornerRadius: 3 * s }),
      P(74, 382, 152, 166, GL, { fill: { linear: ["#0C0402", "#2A1209", "#0C0402"], from: "leading", to: "trailing" } }),
      P(84, 395, 132, 140, TUBE, { stroke: "#C9A048", lineWidth: 4.5 * s }), P(83, 395, 132, 140, TUBE, { stroke: "#FFF1B8", lineWidth: 1.1 * s, opacity: 0.8 }), R(84, 392, 132, 3, BRASSG),
      R(148.8, 395, 2.4, 112, BRASSG), P(132, 430, 36, 80, LYRE, { stroke: BRASS, lineWidth: 2 * s }), C(150, 522, 17, { radial: ["#FFF8D0", "#F2D270", "#B88A2A", "#5E3E0C"], radius: 17 * s }),
      P(84, 395, 132, 18, CABLE, { stroke: "#D8B45A", lineWidth: 1 * s }), R(95, 412, 18, 56, WEIGHTG, { cornerRadius: 2.5 * s }), R(141, 412, 18, 56, WEIGHTG, { cornerRadius: 2.5 * s }), R(187, 412, 18, 56, WEIGHTG, { cornerRadius: 2.5 * s }),
      P(74, 382, 152, 166, GL, { fill: { linear: ["#FFFFFF2E", "#FFFFFF00", "#FFFFFF00", "#FFFFFF1A", "#FFFFFF00"], from: "topLeading", to: "bottomTrailing" } }),
      P(74, 382, 152, 166, GL, { stroke: BRASS, lineWidth: 2 * s })] : null,
    R(14, 357, 272, 9, WOODV), R(2, 348, 296, 10, WOODV, { cornerRadius: 2 * s }),
    R(6, 88, 288, 262, WOODX), P(6, 88, 288, 262, GRAIN, { stroke: "#1A0602", lineWidth: 1.2 * s, opacity: 0.1 }), R(12, 94, 276, 250, "clear", { border: { color: "#F2D6A073", width: 0.6 * s } }),
    R(9, 98, 13, 244, COL), R(278, 98, 13, 244, COL), R(6, 94, 19, 6, BRASSG), R(275, 94, 19, 6, BRASSG),
    R(24, 92, 252, 252, WOODV), R(32, 100, 236, 236, CREAM, { border: { color: BRASS, width: 2.6 * s } }),
    P(32, 100, 236, 236, CORNERS, { fill: BRASSG }),
    box((150 * s) - D / 2, (218 * s) - D / 2, D, D, face(ctx, D)),
    R(3, 78, 294, 11, "#5E2712"), P(3, 79, 294, 6, DENT, { fill: "#9A4A24" }), P(3, 89, 294, 4, EGGS, { fill: "#6B2D14" }), R(0, 66, 300, 12, WOODV, { cornerRadius: 2 * s }), R(4, 56, 292, 11, WOODV, { cornerRadius: 2 * s }),
    P(0, 20, 300, 40, norm(TYMP, 0, 20, 300, 40), { fill: { linear: ["#A24F27", "#753319"], from: "top", to: "bottom" } }),
    P(0, 20, 300, 40, norm(SCROLL, 0, 20, 300, 40), { stroke: "#8F4421", lineWidth: 9.5 * s, lineCap: "round" }),
    C(118, 26, 10, BRASSG), C(182, 26, 10, BRASSG),
    P(138, 34, 24, 23, DOOR, { fill: "#120603" }), P(138, 34, 24, 23, DOOR, { stroke: BRASS, lineWidth: 2.2 * s }),
    C(150, 16, 7, { radial: ["#FFF8D0", "#F2D270", "#B88A2A", "#5E3E0C"], radius: 7 * s }));
}

widget = {
  layout: 2,
  initialState: { events: [], more: false, at: 0, flips: {} }, refreshMinutes: EVERY,
  leftOut: { small: ["refresh"], medium: ["flip", "refresh"] },
  async load(ctx) {
    const d = new Date(ctx.now), from = new Date(d.getFullYear(), d.getMonth(), d.getDate()), to = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1, 12);
    const r = await connector.call("list_events", { startTime: stamp(from), endTime: stamp(to), orderBy: "startTime", pageSize: 40 }), ahead = rowsOf(r).filter(e => e.b > ctx.now);
    ctx.state.events = ahead.slice(0, 14); ctx.state.more = ahead.length > 14 || !!r.data?.nextPageToken; ctx.state.at = ctx.now;
  },
  // The face moves on every 5 minutes, 75 minutes ahead; a reload every 30 makes the next ones.
  timeline(ctx) { const big = ["large", "extraLarge", "extraWide"].includes(ctx.family), xl = ctx.family === "extraLarge", step = xl ? 3 * STEP : big ? 2 * STEP : STEP, k = xl ? 5 : big ? 7 : 15, first = Math.ceil((ctx.now + 1000) / step) * step, marks = Array.from({ length: k }, (_, i) => first + i * step), last = marks[k - 1];
    const ev = ctx.state.events.flatMap(e => [e.a - TEN, e.a, e.a + TEN, e.b]).filter(x => x <= last);
    return [...new Set([...marks, ...ev, ctx.loadError ? ctx.state.at + LATE + 1000 : 0])].filter(x => x > ctx.now && x <= last).sort((x, y) => x - y).map(at => ({ at, state: {} })); },
  relevantNow(ctx) { return ctx.state.events.some(e => ctx.now >= e.a - TEN && ctx.now < e.a + TEN); },
  actions: { async refresh(ctx) { await widget.load(ctx); }, async flip(ctx) { const f = ctx.family === "extraWide" ? "large" : ctx.family; ctx.state.flips = { ...ctx.state.flips, [f]: !ctx.state.flips?.[f] }; } },
  lockScreen: {
    circular: ctx => { const n = ctx.state.events.filter(e => e.b > ctx.now).length;
      return VStack({ spacing: 0 }, Icon("calendar", { font: 17, label: "Events left today" }), Text(String(n), { font: 20, weight: "semibold", lineLimit: 1, minScale: 0.6 })); },
    rectangular: ctx => { const it = pick(ctx.state.events, ctx.now), hm = x => clockOf(ctx).format(new Date(x));
      return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" },
        Text(it ? (it.a <= ctx.now ? "Now" : "Next · " + hm(it.a)) : "Today", { font: 15, weight: "semibold", lineLimit: 1, privacy: true }),
        Text(it ? it.title : "No more events", { font: 15, lineLimit: 2, privacy: true })); },
    inline: ctx => { const it = pick(ctx.state.events, ctx.now);
      return Text(it ? (it.a <= ctx.now ? "Now " : clockOf(ctx).format(new Date(it.a)) + " ") + it.title : "No more events", { lineLimit: 1, privacy: true }); },
  },
  extraWide: ctx => widget.render(ctx),
  render(ctx) {
    const f = ctx.family, s = ctx.state, now = ctx.now, it = pick(s.events, now), clock = clockOf(ctx), hm = x => clock.format(new Date(x)), P = { privacy: true };
    const rows = s.events.filter(e => e.b > now), first = it ? [it, ...rows.filter(e => e !== it)] : rows;
    const empty = !s.at ? "Opening" : s.more || (ctx.loadError && now - s.at > LATE) ? "Not loaded" : "Nothing else today";
    // 1 text a row: the time, then the title, so that long titles wrap and stay whole.
    const row = (h, lines) => e => (x => e.open ? Link(e.open, x) : x)(HStack({ spacing: 10, align: "top", height: h, ...LEFT }, Circle({ fill: PAL[e.c], width: 10, height: 10, padding: { top: 3 }, ...P }),
      t((e.a <= now ? "Now" : hm(e.a)) + " · " + e.title, 13, "semibold", { ...P, lineLimit: lines, textAlign: "leading", ...LEFT }),
      e === it && e.join ? Link(e.join, t("Join", 13, "semibold", { color: INK, background: BRASS, clip: "capsule", height: 32, padding: { horizontal: 14 }, fixedSize: true })) : null));
    const none = h => t(empty, 15, "semibold", { height: h, ...LEFT, frameAlign: "topLeading" });
    const again = (o = {}) => round("arrow-clockwise", "Refresh", "refresh", {}, o);
    const corner = (h, btn) => (head, kids) => ZStack({ align: "topTrailing", ...FULL }, List({ id: "events", spacing: 0 }, Header({ height: 32, padding: { trailing: 32 } }, t(head, 15, "semibold", LEFT)), kids), btn);
    const list = (room, lines, head, extra, bare) => { const n = Math.max(1, Math.floor((room - 34) / 48)), h = Math.floor((room - 34) / n);
      if (bare) return List({ id: "events", spacing: 0 }, Header({ height: 32, padding: { trailing: 72 } }, t(head, 15, "semibold", LEFT)), first.length ? first.map(row(h, lines)) : [none(h)]);
      return ZStack({ align: "topTrailing", ...FULL }, List({ id: "events", spacing: 0 }, Header({ height: 32, padding: { trailing: extra ? 72 : 32 } }, t(head, 15, "semibold", LEFT)), first.length ? first.map(row(h, lines)) : [none(h)]),
        HStack({ spacing: 8 }, again({ frameAlign: "trailing" }), extra || null)); };
    const head = first.length + (s.more ? "+" : "") + " left today";
    const flipped = !!s.flips?.[f === "extraWide" ? "large" : f], flip = Button({ action: "flip" }, Icon(flipped ? "clock" : "list-bullets", { label: flipped ? "Show the clock" : "Show today's events", font: 17, color: gray, width: 32, height: 32, frameAlign: "topTrailing" }));
    const WALL = { containerBackground: { linear: ["#23413A", "#16291F"], from: "top", to: "bottom" }, tint: BRASS, color: ink };
    if (f === "small") {
      if (flipped) return VStack({ ...base, spacing: 0, align: "leading" }, HStack({ height: 32, ...LEFT }, Spacer(), flip), List({ id: "events", spacing: 0 }, first.length ? first.map(row(ctx.height - 96, 4)) : [none(ctx.height - 96)]));
      return ZStack({ ...base, align: "topTrailing" }, HStack({ ...FULL, frameAlign: "bottomLeading" }, face(ctx, 112, true)), flip); }
    if (f === "large" || f === "extraLarge") { const full = f === "extraLarge";
      if (flipped) return ZStack({ ...base, ...WALL }, list(ctx.height - 40, 2, head, flip));
      const W = full ? Math.min(330, (ctx.height - 24) * 300 / 610) : 260;
      return ZStack({ ...WALL, fullBleed: true, padding: 0, align: "topTrailing", ...FULL }, HStack({ ...FULL }, grand(ctx, W, full)), HStack({ padding: { top: 20, trailing: 20 } }, flip)); }
    const date = hero(sayDay(dayOf(now, ctx.timeZone), ctx.locale, { weekday: "long" }) + (partsNow(ctx).hour < 12 ? " · AM" : " · PM"), sayDay(dayOf(now, ctx.timeZone), ctx.locale, { month: "short", day: "numeric" }), 28);
    const room = ctx.height - 40;
    if (f === "medium") return HStack({ ...base, spacing: 16, align: "center" }, face(ctx, 122), List({ id: "events", spacing: 0 }, first.length ? first.map(row(room - 26, 4)) : [none(room - 26)]));
    if (f === "extraWide") return ZStack({ ...base, ...WALL, align: "topTrailing" }, flipped ? list(room, 2, head, null, true)
      : HStack({ spacing: 32, align: "center", ...FULL }, HStack({ width: (ctx.width - 72) / 2 }, grand(ctx, (room - 16) * 300 / 366, false)), list(room, 2, head, null, true)), HStack({ spacing: 8 }, again(), flip));
    return VStack({ ...base, spacing: 16, align: "leading" }, HStack({ maxWidth: "infinity" }, face(ctx, 240)), list(room - 256, 2, head));
  },
};
