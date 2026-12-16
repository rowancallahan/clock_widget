/* ================= desktop copy: calendar from an iCal (.ics) link =================
   The link comes from ?ical=<encoded link> in this file's address, or from #setup (saved in this browser).
   With no link, nothing loads. If the browser blocks the download (cross-site), events.js beside this file is read
   instead: a script on the Mac writes  window.ICS="<the .ics text>"  into it. */
const ICAL=new URLSearchParams(location.search).get('ical')||localStorage.getItem('ical')||'';
function icsParse(text,from,to){
  const lines=text.replace(/\r?\n[ \t]/g,'').split(/\r?\n/),evs=[],over={};let cur=null;
  for(const ln of lines){
    if(ln==='BEGIN:VEVENT'){cur={ex:[]};continue}
    if(ln==='END:VEVENT'){evs.push(cur);cur=null;continue}
    if(!cur)continue;
    const m=ln.match(/^([A-Z-]+)((?:;[^:]*)?):(.*)$/);if(!m)continue;
    const[,k,ps,v]=m,tz=(ps.match(/TZID=([^;:]+)/)||[])[1],isDate=/VALUE=DATE(?!-)/.test(ps)||/^\d{8}$/.test(v);
    if(k==='DTSTART'){cur.s=icsTime(v,tz);cur.allDay=isDate}
    else if(k==='DTEND')cur.e=icsTime(v,tz);
    else if(k==='DURATION')cur.dur=v;
    else if(k==='SUMMARY')cur.title=icsText(v);
    else if(k==='LOCATION')cur.loc=icsText(v);
    else if(k==='STATUS')cur.status=v;
    else if(k==='UID')cur.uid=v;
    else if(k==='RRULE')cur.rr=Object.fromEntries(v.split(';').map(x=>x.split('=')));
    else if(k==='EXDATE')v.split(',').forEach(x=>cur.ex.push(icsTime(x,tz)));
    else if(k==='RECURRENCE-ID')cur.rid=icsTime(v,tz)}
  evs.filter(e=>e.rid!==undefined).forEach(e=>over[e.uid+'@'+e.rid]=1);
  const out=[];
  for(const e of evs){
    console.assert(Number.isFinite(e.s),'ics event without a start',e);
    if(e.status==='CANCELLED')continue;
    const len=(e.e??(e.dur?e.s+icsDur(e.dur):e.s+(e.allDay?864e5:0)))-e.s;
    const starts=e.rr&&e.rid===undefined?icsExpand(e,from,to):[e.s];
    for(const s of starts){if(s+len<=from||s>=to||e.ex.includes(s)||(e.rr&&over[e.uid+'@'+s]))continue;
      out.push({title:e.title||'(no title)',loc:e.loc||'',allDay:!!e.allDay,start:s,end:s+len})}}
  return out.sort((a,b)=>a.start-b.start).map((e,i)=>({...e,color:PAL[i%PAL.length]}))}
const icsText=v=>v.replace(/\\n/gi,' ').replace(/\\([,;\\])/g,'$1');
function icsDur(v){const m=v.match(/P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?/);console.assert(m,'bad DURATION '+v);
  return (((+(m[1]||0)*7+ +(m[2]||0))*24+ +(m[3]||0))*60+ +(m[4]||0))*6e4+ +(m[5]||0)*1e3}
function icsTime(v,tz){const m=v.match(/^(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?$/);console.assert(m,'bad ics time '+v);
  const[,Y,Mo,D,h='0',mi='0',s='0',z]=m,wall=Date.UTC(+Y,+Mo-1,+D,+h,+mi,+s);
  if(z)return wall;
  if(!m[4]||!tz)return new Date(+Y,+Mo-1,+D,+h,+mi,+s).getTime();   /* dates and floating times: this Mac's time zone */
  let t=wall;for(let i=0;i<2;i++)t=wall-tzOff(t,tz);return t}
function tzOff(t,tz){const p=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone:tz,hourCycle:'h23',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}).formatToParts(t).map(x=>[x.type,x.value]));
  return Date.UTC(+p.year,+p.month-1,+p.day,+p.hour,+p.minute,+p.second)-t}
/* repeating events: daily, weekly (with days), monthly on the same date, yearly; stepped in the start's own wall-clock time */
function icsExpand(e,from,to){const r=e.rr,f=r.FREQ,iv=+(r.INTERVAL||1),until=r.UNTIL?icsTime(r.UNTIL,'UTC'):Infinity,count=r.COUNT?+r.COUNT:Infinity;
  console.assert(['DAILY','WEEKLY','MONTHLY','YEARLY'].includes(f),'unsupported RRULE '+f);
  const DAYS=['SU','MO','TU','WE','TH','FR','SA'],by=r.BYDAY?r.BYDAY.split(',').map(d=>DAYS.indexOf(d.slice(-2))):null;
  const d0=new Date(e.s),out=[];let n=0;
  for(let i=0;i<20000;i++){const d=new Date(d0);
    if(f==='DAILY')d.setDate(d0.getDate()+i*iv);
    else if(f==='WEEKLY'){d.setDate(d0.getDate()+i);const wk=Math.floor((i+d0.getDay())/7);if(wk%iv||!(by||[d0.getDay()]).includes(d.getDay()))continue}
    else if(f==='MONTHLY'){d.setMonth(d0.getMonth()+i*iv);if(d.getDate()!==d0.getDate())continue}
    else{d.setFullYear(d0.getFullYear()+i*iv);if(d.getMonth()!==d0.getMonth())continue}
    const s=d.getTime();if(s>until||n>=count||s>=to)break;n++;if(s>=from-864e5*2)out.push(s)}
  return out}
let icalTimer=null;
/* the native Mac app downloads the .ics itself (no browser blocking) and hands the text in here */
function icsUse(text,how){const a=new Date();a.setHours(0,0,0,0);const from=a.getTime(),to=from+36*36e5;
  console.assert(text.includes('BEGIN:VCALENDAR'),'that is not an iCal file');
  events=icsParse(text,from,to);calLoaded=true;document.body.classList.add('hascal');
  txt('calnote',how+' · updated '+hm(Date.now()));const now=Date.now();band(now);renderSched();nextUp(now)}
function icalLoad(){if(window.NATIVE_CLOCK)return;
  const use=icsUse;
  const viaFile=why=>{const s=document.createElement('script');s.src='events.js?t='+Date.now();
    s.onload=()=>{console.assert(typeof window.ICS==='string','events.js must set window.ICS');use(window.ICS,'From events.js');s.remove()};
    s.onerror=()=>{s.remove();if(ICAL)txt('calnote','Calendar not loaded: '+why+'. Use the events.js script (see the note at the top of this file).');document.body.classList.toggle('hascal',calLoaded)};
    document.head.appendChild(s)};
  if(!ICAL){viaFile('');return}
  fetch(ICAL,{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('the link answered '+r.status);return r.text()})
    .then(t=>{console.assert(t.includes('BEGIN:VCALENDAR'),'that link is not an iCal file');use(t,'From your iCal link')})
    .catch(e=>viaFile(e.message==='Failed to fetch'?'the browser blocked the download':e.message))}
function icalStart(){if(icalTimer)return;icalLoad();icalTimer=setInterval(icalLoad,5*6e4)}
/* #setup: paste the link once; it is saved in this browser and the address to give Plash or the screensaver is shown */
if(location.hash==='#setup')addEventListener('DOMContentLoaded',()=>{const b=document.createElement('div');b.className='setup';
  b.innerHTML=`<h2>Calendar link</h2><p>Paste your calendar's secret address in iCal format (Google Calendar → Settings → your calendar → Integrate calendar). Leave it empty for no calendar.</p>
  <input type="url" spellcheck="false" placeholder="https://calendar.google.com/calendar/ical/…/basic.ics"><button type="button">Save</button><p class="out"></p>`;
  document.body.appendChild(b);const i=b.querySelector('input');i.value=ICAL;
  b.querySelector('button').onclick=()=>{const v=i.value.trim();v?localStorage.setItem('ical',v):localStorage.removeItem('ical');
    const u=location.href.split(/[?#]/)[0]+(v?'?ical='+encodeURIComponent(v):'')+'#clock';
    b.querySelector('.out').innerHTML=`Saved in this browser. For Plash or the screensaver use this address (it contains the secret link; keep it private):<br><code>${u.replace(/&/g,'&amp;').replace(/</g,'&lt;')}</code>`}});
