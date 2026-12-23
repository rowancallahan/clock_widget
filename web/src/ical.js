/* ================= desktop copy: calendar from an iCal (.ics) link =================
   The link comes from ?ical=<encoded link> in this file's address, or from #setup (saved in this browser).
   With no link, nothing loads. If the browser blocks the download (cross-site), events.js beside this file is read
   instead: a script on the Mac writes  window.ICS="<the .ics text>"  into it. */
const ICAL=new URLSearchParams(location.search).get('ical')||localStorage.getItem('ical')||'';
let ICS_SKIPPED=[];   /* events that could not be read, "title: why" */
function icsParse(text,from,to){
  const lines=text.replace(/\r?\n[ \t]/g,'').split(/\r?\n/),evs=[],over={},out=[];let cur=null,inner=0;ICS_SKIPPED=[];
  for(const ln of lines){
    if(ln==='BEGIN:VEVENT'){cur={ex:[]};inner=0;continue}
    if(ln==='END:VEVENT'){evs.push(cur);cur=null;continue}
    if(!cur)continue;
    if(ln.startsWith('BEGIN:')){inner++;continue}if(ln.startsWith('END:')){inner--;continue}if(inner)continue;   /* an alarm has its own UID, DURATION … */
    const m=ln.match(/^([A-Z-]+)((?:;(?:[^:"]|"[^"]*")*)?):(.*)$/);if(!m)continue;
    const[,k,ps,v]=m,tz=(ps.match(/TZID=("[^"]*"|[^;:]+)/)||[])[1]?.replace(/"/g,''),isDate=/VALUE=DATE(?!-)/.test(ps)||/^\d{8}$/.test(v),t={v,tz};
    if(k==='DTSTART'){cur.s=t;cur.allDay=isDate}
    else if(k==='DTEND')cur.e=t;
    else if(k==='DURATION')cur.dur=v;
    else if(k==='SUMMARY')cur.title=icsText(v);
    else if(k==='LOCATION')cur.loc=icsText(v);
    else if(k==='STATUS')cur.status=v;
    else if(k==='UID')cur.uid=v;
    else if(k==='RRULE')cur.rr=Object.fromEntries(v.split(';').map(x=>x.split('=')));
    else if(k==='EXDATE')v.split(',').forEach(x=>cur.ex.push({v:x,tz}));
    else if(k==='RECURRENCE-ID')cur.rid=t}
  const at=t=>icsAt(icsWall(t.v),icsZone(t));
  for(const e of evs)if(e.rid)over[e.uid+'@'+at(e.rid)]=1;
  for(const e of evs)try{   /* one bad event must not take the others with it */
    if(!e.s)throw Error('no start');
    if(e.status==='CANCELLED')continue;
    const s0=at(e.s),len=(e.e?at(e.e):e.dur?s0+icsDur(e.dur):s0+(e.allDay?864e5:0))-s0,ex=e.ex.map(at);
    for(const s of e.rr&&!e.rid?icsExpand(e,from-len,to):[s0]){if(s+len<=from||s>=to||ex.includes(s)||(e.rr&&!e.rid&&over[e.uid+'@'+s]))continue;
      out.push({title:e.title||'(no title)',loc:e.loc||'',allDay:!!e.allDay,start:s,end:s+len})}
  }catch(x){ICS_SKIPPED.push((e.title||'(no title)')+': '+x.message)}
  return out.sort((a,b)=>a.start-b.start).map((e,i)=>({...e,color:PAL[i%PAL.length]}))}
const icsText=v=>v.replace(/\\n/gi,' ').replace(/\\([,;\\])/g,'$1');
function icsDur(v){const m=v.match(/P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?/);console.assert(m,'bad DURATION '+v);
  return (((+(m[1]||0)*7+ +(m[2]||0))*24+ +(m[3]||0))*60+ +(m[4]||0))*6e4+ +(m[5]||0)*1e3}
/* a time is its wall clock (kept as if it were UTC) and a zone: a name, 'UTC', or '' for this Mac's own */
function icsWall(v){const m=v.match(/^(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)Z?)?$/);if(!m)throw Error('bad time '+v);return Date.UTC(+m[1],+m[2]-1,+m[3],+(m[4]||0),+(m[5]||0),+(m[6]||0))}
const WINZONE={'Eastern Standard Time':'America/New_York','Central Standard Time':'America/Chicago','Mountain Standard Time':'America/Denver','US Mountain Standard Time':'America/Phoenix','Pacific Standard Time':'America/Los_Angeles','Alaskan Standard Time':'America/Anchorage','Hawaiian Standard Time':'Pacific/Honolulu','GMT Standard Time':'Europe/London','Greenwich Standard Time':'UTC','W. Europe Standard Time':'Europe/Berlin','Romance Standard Time':'Europe/Paris','Central Europe Standard Time':'Europe/Budapest','Central European Standard Time':'Europe/Warsaw','E. Europe Standard Time':'Europe/Bucharest','FLE Standard Time':'Europe/Kiev','Israel Standard Time':'Asia/Jerusalem','India Standard Time':'Asia/Kolkata','China Standard Time':'Asia/Shanghai','Singapore Standard Time':'Asia/Singapore','Tokyo Standard Time':'Asia/Tokyo','Korea Standard Time':'Asia/Seoul','AUS Eastern Standard Time':'Australia/Sydney','New Zealand Standard Time':'Pacific/Auckland','E. South America Standard Time':'America/Sao_Paulo'};
const ZONES={};
function icsZone({v,tz}){if(v.endsWith('Z'))return'UTC';if(!v.includes('T')||!tz)return'';const n=WINZONE[tz]||tz;
  if(!(n in ZONES)){try{ZONES[n]=new Intl.DateTimeFormat('en-US',{timeZone:n,hourCycle:'h23',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})}catch{ZONES[n]=null}}
  if(!ZONES[n])throw Error('unknown time zone '+tz);return n}
function icsAt(w,zone){   /* wall clock in a zone -> instant */
  if(zone==='UTC')return w;
  if(!zone){const d=new Date(w);return new Date(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate(),d.getUTCHours(),d.getUTCMinutes(),d.getUTCSeconds()).getTime()}
  let t=w;for(let i=0;i<2;i++)t=w-tzOff(t,zone);return t}
function tzOff(t,zone){const p=Object.fromEntries(ZONES[zone].formatToParts(t).map(x=>[x.type,x.value]));
  return Date.UTC(+p.year,+p.month-1,+p.day,+p.hour,+p.minute,+p.second)-t}
/* repeating events (RFC 5545): FREQ day, week, month, year with INTERVAL, COUNT, UNTIL, BYDAY (also 2TU, -1FR), BYMONTHDAY, BYMONTH, BYSETPOS, WKST;
   stepped on the wall clock of the event's own zone, then turned into instants. Anything else: skipped, and named in ICS_SKIPPED */
function icsExpand(e,from,to){const r=e.rr,f=r.FREQ,iv=+(r.INTERVAL||1),count=r.COUNT?+r.COUNT:Infinity,zone=icsZone(e.s),w0=icsWall(e.s.v),D=864e5,out=[];
  const odd=Object.keys(r).filter(k=>!['FREQ','INTERVAL','COUNT','UNTIL','BYDAY','BYMONTHDAY','BYMONTH','BYSETPOS','WKST'].includes(k));
  if(!['DAILY','WEEKLY','MONTHLY','YEARLY'].includes(f)||odd.length||!(iv>0)||(f==='YEARLY'&&r.BYDAY&&!r.BYMONTH))throw Error('repeat rule not supported: '+JSON.stringify(r));
  const DAYS=['SU','MO','TU','WE','TH','FR','SA'],nums=k=>r[k]?r[k].split(',').map(Number):null,by=r.BYDAY?r.BYDAY.split(',').map(d=>({d:DAYS.indexOf(d.slice(-2)),n:+(d.slice(0,-2)||0)})):null;
  const mon=nums('BYMONTH'),md=nums('BYMONTHDAY'),pos=nums('BYSETPOS'),s0=new Date(w0),Y=s0.getUTCFullYear(),M=s0.getUTCMonth(),dd=s0.getUTCDate(),day0=Date.UTC(Y,M,dd),tod=w0-day0;
  const until=!r.UNTIL?Infinity:r.UNTIL.endsWith('Z')?icsWall(r.UNTIL):icsAt(icsWall(r.UNTIL)+(r.UNTIL.includes('T')?0:D-1e3),zone),wk=DAYS.indexOf(r.WKST||'MO'),week0=day0-(s0.getUTCDay()-wk+7)%7*D;
  const okM=t=>!mon||mon.includes(new Date(t).getUTCMonth()+1),okD=t=>!by||by.some(b=>b.d===new Date(t).getUTCDay());
  const month=(y,m)=>{const a=Date.UTC(y,m,1),n=new Date(Date.UTC(y,m+1,0)).getUTCDate(),o=[];   /* the matching days of one month */
    for(let k=1;k<=n;k++){const t=a+(k-1)*D,w=new Date(t).getUTCDay();
      if(md&&!md.some(x=>x===k||x===k-n-1))continue;
      if(by&&!by.some(b=>b.d===w&&(!b.n||b.n===Math.ceil(k/7)||b.n===-Math.ceil((n-k+1)/7))))continue;
      if(!md&&!by&&k!==dd)continue;o.push(t)}
    return o};
  const set=p=>f==='DAILY'?[day0+p*iv*D].filter(t=>okM(t)&&okD(t)&&(!md||month(new Date(t).getUTCFullYear(),new Date(t).getUTCMonth()).includes(t)))
    :f==='WEEKLY'?[0,1,2,3,4,5,6].map(k=>week0+(p*iv*7+k)*D).filter(t=>okM(t)&&(by?okD(t):new Date(t).getUTCDay()===s0.getUTCDay()))
    :f==='MONTHLY'?(okM(Date.UTC(Y,M+p*iv,1))?month(Y,M+p*iv):[])
    :(mon?[...mon].sort((a,b)=>a-b).map(m=>m-1):[M]).flatMap(m=>month(Y+p*iv,m));
  let n=0,p=count<Infinity?0:Math.max(0,Math.floor((from-w0)/({DAILY:1,WEEKLY:7,MONTHLY:31,YEARLY:366}[f]*D*iv))-2);
  for(let k=0;k<20000;k++,p++){let c=set(p);if(pos)c=c.filter((_,i)=>pos.includes(i+1)||pos.includes(i-c.length));
    if((f==='DAILY'?day0+p*iv*D:f==='WEEKLY'?week0+p*iv*7*D:f==='MONTHLY'?Date.UTC(Y,M+p*iv,1):Date.UTC(Y+p*iv,0,1))>to+2*D)break;
    for(const t of c){if(t<day0)continue;const s=icsAt(t+tod,zone);if(s>until||n>=count)return out;n++;if(s>=from&&s<to)out.push(s)}}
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
