// The page as ClockSaver.swift runs it: a copy of web/ with calendar.js = [] (and the app's todos.js), file:// only, then
// setCalendarICS(<calendar.ics>). Asserts: page ready, no errors, the .ics events arrive, and no non-file request at all.
// usage: node mac/saver/test_saver.js WEBDIR        (headless Chromium stands in for the WKWebView)
"use strict";
const {chromium} = require("playwright"), fs = require("fs"), os = require("os"), path = require("path");
const assert = (c, m) => { if (!c) throw new Error("assert: " + m); };
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "saver-web-")); fs.cpSync(process.argv[2], dir, {recursive: true});
fs.writeFileSync(path.join(dir, "calendar.js"), "window.CALENDAR=[];\n");
const d = new Date(), day = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`;
const ics = ["BEGIN:VCALENDAR", "BEGIN:VEVENT", `DTSTART:${day}T100000`, `DTEND:${day}T110000`, "SUMMARY:saver test", "END:VEVENT", "END:VCALENDAR"].join("\r\n");
(async () => {
  const browser = await chromium.launch(), page = await browser.newPage({viewport: {width: 640, height: 400}});
  const errs = [], blocked = [];
  page.on("pageerror", e => errs.push(e.message)); page.on("console", m => m.type() === "error" && errs.push(m.text()));
  await page.route("**/*", r => r.request().url().startsWith("file:") ? r.continue() : (blocked.push(r.request().url()), r.abort()));
  await page.goto("file://" + path.join(dir, "index.html"));
  await page.waitForFunction(() => document.documentElement.dataset.ready === "1", null, {timeout: 120000});
  const n = await page.evaluate(t => window.setCalendarICS(t), ics);
  await page.waitForTimeout(1500);
  assert(n === 1, "setCalendarICS returned " + n);
  assert(!errs.length, "page errors: " + errs.join(" | "));
  assert(!blocked.length, "network requests (must be none): " + blocked.join(", "));
  console.log("saver page ok: 1 event from .ics, no errors, no network");
  await browser.close(); fs.rmSync(dir, {recursive: true});
})();
