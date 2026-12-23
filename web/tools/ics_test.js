// The calendar parser (web/src/ical.js) against the examples of RFC 5545, section 3.8.5.3, and the cases that went wrong before.
// usage: node web/tools/ics_test.js   (runs itself in several zones)
"use strict"; const fs = require("fs"), path = require("path"), cp = require("child_process");
if (!process.env.TZ_RUN) { for (const z of ["America/Los_Angeles", "America/New_York", "Europe/Rome", "Asia/Tokyo", "UTC"]) cp.execFileSync(process.execPath, [__filename], {env: {...process.env, TZ: z, TZ_RUN: "1"}, stdio: "inherit"}); console.log("ICS_OK"); process.exit(0); }
const src = fs.readFileSync(path.join(__dirname, "../src/ical.js"), "utf8"), PAL = ["#111111"];
const {icsParse, skipped} = new Function("PAL", src.slice(src.indexOf("let ICS_SKIPPED"), src.indexOf("let icalTimer")) + "return {icsParse, skipped: () => ICS_SKIPPED}")(PAL);
const cal = (...ev) => ["BEGIN:VCALENDAR", ...ev.flatMap(e => ["BEGIN:VEVENT", ...e, "END:VEVENT"]), "END:VCALENDAR"].join("\r\n");
const F = z => new Intl.DateTimeFormat("sv", {timeZone: z, dateStyle: "short", timeStyle: "short"});
const run = (z, a, b, ...ev) => icsParse(cal(...ev), Date.parse(a), Date.parse(b)).map(e => F(z).format(e.start));
let n = 0; const eq = (name, got, want) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) { console.log("FAILED", process.env.TZ, name, "\n got", got, "\nwant", want); process.exit(1); } };
const NY = "America/New_York", S = (d, r, tz = NY) => [`DTSTART;TZID=${tz}:${d}`, "DURATION:PT1H", "UID:u", "RRULE:" + r], y97 = ["1997-01-01", "1999-01-01"];
const d9 = (l, y = 1997) => l.map(x => `${y}-${x} 09:00`);
eq("daily 10", run(NY, ...y97, S("19970902T090000", "FREQ=DAILY;COUNT=10")), d9(["09-02", "09-03", "09-04", "09-05", "09-06", "09-07", "09-08", "09-09", "09-10", "09-11"]));
eq("weekly until", run(NY, "1997-10-20", "1998-02-01", S("19970902T090000", "FREQ=WEEKLY;UNTIL=19971224T000000Z")).length, 10);
eq("every other week MO WE FR", run(NY, ...y97, S("19970901T090000", "FREQ=WEEKLY;INTERVAL=2;UNTIL=19971224T000000Z;WKST=SU;BYDAY=MO,WE,FR")).slice(0, 7), d9(["09-01", "09-03", "09-05", "09-15", "09-17", "09-19", "09-29"]));
eq("wkst MO", run(NY, ...y97, S("19970805T090000", "FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=MO")), d9(["08-05", "08-10", "08-19", "08-24"]));
eq("wkst SU", run(NY, ...y97, S("19970805T090000", "FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=SU")), d9(["08-05", "08-17", "08-19", "08-31"]));
eq("first Friday", run(NY, ...y97, S("19970905T090000", "FREQ=MONTHLY;COUNT=5;BYDAY=1FR")), [...d9(["09-05", "10-03", "11-07", "12-05"]), "1998-01-02 09:00"]);
eq("1st and last Sunday, every 2 months", run(NY, ...y97, S("19970907T090000", "FREQ=MONTHLY;INTERVAL=2;COUNT=6;BYDAY=1SU,-1SU")), [...d9(["09-07", "09-28", "11-02", "11-30"]), "1998-01-04 09:00", "1998-01-25 09:00"]);
eq("second to last Monday", run(NY, ...y97, S("19970922T090000", "FREQ=MONTHLY;COUNT=4;BYDAY=-2MO")), d9(["09-22", "10-20", "11-17", "12-22"]));
eq("third to last day", run(NY, ...y97, S("19970928T090000", "FREQ=MONTHLY;COUNT=4;BYMONTHDAY=-3")), d9(["09-28", "10-29", "11-28", "12-29"]));
eq("last day", run(NY, "2026-08-01", "2026-12-15", S("20260831T090000", "FREQ=MONTHLY;BYMONTHDAY=-1")), d9(["08-31", "09-30", "10-31", "11-30"], 2026));
eq("the 31st skips short months", run(NY, "2026-08-01", "2027-01-01", S("20260831T090000", "FREQ=MONTHLY")), d9(["08-31", "10-31", "12-31"], 2026));
eq("friday 13th", run(NY, "1997-09-01", "1999-12-31", S("19970902T090000", "FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13")), ["1998-02-13 09:00", "1998-03-13 09:00", "1998-11-13 09:00", "1999-08-13 09:00"]);
eq("bysetpos", run(NY, ...y97, S("19970904T090000", "FREQ=MONTHLY;COUNT=3;BYDAY=TU,WE,TH;BYSETPOS=3")), d9(["09-04", "10-07", "11-06"]));
eq("last work day", run(NY, "1997-09-01", "1998-01-01", S("19970929T090000", "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-2")), d9(["09-29", "10-30", "11-27", "12-30"]));
eq("yearly June July", run(NY, ...y97, S("19970610T090000", "FREQ=YEARLY;COUNT=4;BYMONTH=6,7")), [...d9(["06-10", "07-10"]), "1998-06-10 09:00", "1998-07-10 09:00"]);
eq("daily on work days", run(NY, "2026-12-17", "2026-12-23", S("20200106T090000", "FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR")), d9(["12-17", "12-18", "12-21", "12-22"], 2026));
eq("london across the clock change", run("Europe/London", "2026-10-20", "2026-11-11", S("20260901T150000", "FREQ=WEEKLY", "Europe/London")), ["2026-10-20 15:00", "2026-10-27 15:00", "2026-11-03 15:00", "2026-11-10 15:00"]);
eq("tokyo monday", run("Asia/Tokyo", "2026-12-01", "2026-12-15", S("20260907T080000", "FREQ=WEEKLY;BYDAY=MO", "Asia/Tokyo")), ["2026-12-07 08:00", "2026-12-14 08:00"]);
eq("utc rule", run("UTC", "2026-12-01", "2026-12-10", ["DTSTART:20261201T230000Z", "DTEND:20261202T000000Z", "RRULE:FREQ=WEEKLY"]), ["2026-12-01 23:00", "2026-12-08 23:00"]);
const wk = S("20261005T150000", "FREQ=WEEKLY", "Europe/London");
eq("moved, deleted and cancelled ones", run("Europe/London", "2026-10-19", "2026-11-17", [...wk, "EXDATE;TZID=Europe/London:20261026T150000", "BEGIN:VALARM", "UID:alarm", "DURATION:PT5M", "TRIGGER:-PT10M", "END:VALARM"],
  ["UID:u", "RECURRENCE-ID;TZID=Europe/London:20261102T150000", "DTSTART;TZID=Europe/London:20261103T110000", "DURATION:PT1H"], ["UID:u", "RECURRENCE-ID:20261109T150000Z", "DTSTART:20261109T150000Z", "STATUS:CANCELLED"]),
  ["2026-10-19 15:00", "2026-11-03 11:00", "2026-11-16 15:00"]);
eq("outlook and quoted zones", run(NY, "2026-12-22", "2026-12-24", ["DTSTART;TZID=Eastern Standard Time:20261222T100000", "DURATION:PT1H"], ["DTSTART;TZID=\"America/New_York\":20261223T100000", "DURATION:PT1H"]), ["2026-12-22 10:00", "2026-12-23 10:00"]);
eq("a bad event is skipped", run("UTC", "2026-12-22", "2026-12-24", ["SUMMARY:x", "DTSTART;TZID=Mars/Base:20261222T100000"], ["SUMMARY:y", "DTSTART:20261222T100000Z", "RRULE:FREQ=SECONDLY"], ["DTSTART:20261223T100000Z", "DTEND:20261223T110000Z"]), ["2026-12-23 10:00"]); eq("and named", skipped().length, 2);
eq("folded line", icsParse(cal(["DTSTART:20261223T100000Z", "DURATION:PT1H", "SUMMARY:Rev", " iew"]), Date.parse("2026-12-23"), Date.parse("2026-12-24")).map(e => e.title), ["Review"]);
const t0 = Date.now(), many = Array.from({length: 5000}, (_, i) => [`UID:m${i}`, `DTSTART;TZID=America/New_York:2026${String(1 + i % 12).padStart(2, "0")}${String(1 + i % 28).padStart(2, "0")}T100000`, "DURATION:PT1H", ...(i % 10 ? [] : ["RRULE:FREQ=WEEKLY"])]);
run(NY, "2026-12-22", "2026-12-24", ...many); console.log(process.env.TZ, n, "cases ok; 5000 events in", Date.now() - t0, "ms");
