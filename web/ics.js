// .ics parser from web/src/ical.js (icsParse); used by app.js setCalendarICS(text). Nothing here downloads anything.
const PAL=["#c8553d", "#3c8dad", "#6a994e", "#7b3f8c", "#d4a03a", "#5b6abf"];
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
