"use strict";
// Shared by player.html (wallpaper) and edit.html: app state in localStorage ("clock.*"), today.json format, .ics parsing.
// Everything asserts; nothing is caught. A failure ends up in the red #err banner of the page.
const assert = (c, m) => { if (!c) throw new Error("assert: " + m); };
{ const show = m => { const e = document.getElementById("err"); e.style.display = "block"; e.textContent += m + "\n"; };   // no recovery: failures stay on screen
  addEventListener("error", e => show(e.message)); addEventListener("unhandledrejection", e => show(String(e.reason && e.reason.stack || e.reason))); }
const $ = id => document.getElementById(id), Q = new URLSearchParams(location.search);
const SHEET = 3;   // to-dos per Letter sheet; two sheets on the board
const HEXRE = /^#[0-9a-f]{6}$/i, HMRE = /^([01]\d|2[0-3]):[0-5]\d$/, hmv = s => +s.slice(0, 2) + +s.slice(3) / 60;
const dayStr = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const hm2 = d => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
const ls = (k, d) => JSON.parse(localStorage.getItem("clock." + k) ?? JSON.stringify(d)), lsSet = (k, v) => localStorage.setItem("clock." + k, JSON.stringify(v));
// state = {todos: [{t, done}], icsText, icsUrl}
function readState() {
  const s = {todos: ls("todos", []), icsText: ls("ics", ""), icsUrl: ls("icsurl", "")};
  assert(s.todos.every(x => typeof x.t === "string" && typeof x.done === "boolean") && s.todos.length <= SHEET * 2, "todos shape");
  return s;
}
function writeState(s) { lsSet("todos", s.todos); lsSet("ics", s.icsText); lsSet("icsurl", s.icsUrl); }
async function fetchIcs(url) { const r = await fetch(url); assert(r.ok, "calendar URL: HTTP " + r.status); return r.text(); }

function checkToday(d) {
  assert(Object.keys(d).sort().join() === "date,events,todos", "today.json keys");
  assert(/^\d{4}-\d\d-\d\d$/.test(d.date), "date"); assert(Array.isArray(d.events) && d.events.length <= 12, "events");
  for (const e of d.events) {
    assert(Object.keys(e).sort().join() === "color,end,start,title", "event keys " + JSON.stringify(e));
    assert(HMRE.test(e.start) && HMRE.test(e.end) && hmv(e.start) < hmv(e.end) && HEXRE.test(e.color), "event " + JSON.stringify(e));
  }
  assert(Array.isArray(d.todos) && d.todos.length <= 10 && d.todos.every(t => typeof t === "string" && t.length > 0 && t.length <= 28), "todos");
  assert(d.date === dayStr(new Date()) || Q.has("anyday"), `today.json is for ${d.date}, local date is ${dayStr(new Date())}`);
}
const PALETTE = ["#d94f38", "#2a8fa8", "#6a9e3f", "#d9a421", "#8a5aa8", "#c46a8a"];
function icsDate(v) {   // -> {d: Date, allDay}; floating and TZID times are taken as local, "Z" as UTC
  const m = /^(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?$/.exec(v); assert(m, "ics date " + v);
  if (!m[4]) return {d: new Date(+m[1], m[2] - 1, +m[3]), allDay: true};
  return {d: m[7] ? new Date(Date.UTC(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6])) : new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]), allDay: false};
}
function parseIcs(text, day) {   // today's timed VEVENTs as [{start,end,title,color}]; RRULE: DAILY and WEEKLY(+BYDAY) only, others counted as skipped
  assert(/BEGIN:VCALENDAR/.test(text), "not an .ics file");
  const t0 = new Date(day.getFullYear(), day.getMonth(), day.getDate()), t1 = new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1), out = []; let ev = null, skipped = 0;
  for (const ln of text.replace(/\r?\n[ \t]/g, "").split(/\r?\n/)) {
    if (ln === "BEGIN:VEVENT") ev = {}; else if (ln === "END:VEVENT") {
      assert(ev.DTSTART, "VEVENT without DTSTART"); const a = icsDate(ev.DTSTART.v), b = ev.DTEND ? icsDate(ev.DTEND.v) : a; let s = a.d, e = b.d;
      if (a.allDay) { ev = null; continue; }
      if (ev.RRULE) {
        const r = Object.fromEntries(ev.RRULE.v.split(";").map(x => x.split("=")));
        const wd = ["SU", "MO", "TU", "WE", "TH", "FR", "SA"][t0.getDay()], ok = !r.INTERVAL || r.INTERVAL === "1";
        const hit = ok && s < t1 && (!r.UNTIL || icsDate(r.UNTIL).d >= t0) && !r.COUNT && !ev.EXDATE?.v.includes(dayStr(t0).replace(/-/g, "")) &&
          (r.FREQ === "DAILY" || (r.FREQ === "WEEKLY" && (r.BYDAY ? r.BYDAY.split(",").includes(wd) : s.getDay() === t0.getDay())));
        if (!hit) { skipped += !ok || r.COUNT || !["DAILY", "WEEKLY"].includes(r.FREQ); ev = null; continue; }
        const dur = e - s; s = new Date(t0.getFullYear(), t0.getMonth(), t0.getDate(), s.getHours(), s.getMinutes()); e = new Date(+s + dur);
      }
      const cs = new Date(Math.max(s, t0)), ce = new Date(Math.min(e, t1));
      if (cs < ce) out.push({start: hm2(cs), end: +ce === +t1 ? "23:59" : hm2(ce), title: (ev.SUMMARY?.v ?? "").slice(0, 60), color: PALETTE[out.length % PALETTE.length]});
      ev = null;
    } else if (ev) { const i = ln.indexOf(":"), [n, ...par] = ln.slice(0, i).split(";"); ev[n.toUpperCase()] = {v: ln.slice(i + 1), par}; }
  }
  const ok = out.filter(e => hmv(e.start) < hmv(e.end)).sort((x, y) => hmv(x.start) - hmv(y.start)).slice(0, 12);
  return {events: ok, msg: `${ok.length} event(s) today` + (skipped ? `, ${skipped} unsupported recurring skipped` : "")};
}
function buildToday(s) {   // state -> {today (today.json shape, checked), msg}
  const day = new Date(), {events, msg} = s.icsText ? parseIcs(s.icsText, day) : {events: [], msg: "no calendar"};
  const today = {date: dayStr(day), events, todos: s.todos.map(x => x.t)}; checkToday(today); return {today, msg};
}
function exportToday(s) { return {date: dayStr(new Date()), events: buildToday(s).today.events, todos: s.todos.filter(x => !x.done).map(x => x.t)}; }
function importToday(s, d) {   // replaces to-dos and calendar with a today.json
  checkToday(d); assert(d.todos.length <= SHEET * 2, "too many to-dos for the sheets"); s.todos = d.todos.map(t => ({t, done: false})); s.icsUrl = "";
  s.icsText = "BEGIN:VCALENDAR\n" + d.events.map(e => { const f = x => d.date.replace(/-/g, "") + "T" + x.replace(":", "") + "00";
    return `BEGIN:VEVENT\nDTSTART:${f(e.start)}\nDTEND:${f(e.end)}\nSUMMARY:${e.title}\nEND:VEVENT\n`; }).join("") + "END:VCALENDAR";
}
