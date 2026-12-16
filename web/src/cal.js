/* ---- calendar work, behind the dial ----
   the hour pipe carries a 24-tooth pinion that drives a 48-tooth 24-hour wheel: one turn a day.
   two pins on the 24-hour wheel reach the day star (7) and the date star (31) together at midnight.
   from 23:30 a pin pushes a star half a tooth; the jumper's tip rides up the tooth, then at 00:00 it drops into the next gap and snaps the star the rest of the way.
   a finger on the date star turns the month star (12) when the date goes from the last day to the 1st (short months are set by hand on a real clock).
   the AM/PM disc is fixed to the 24-hour wheel: half a turn in 12 hours. */
const CM_=1.6,CC=[150,96],C24=[150,96+CM_*(24+48)/2],PINR=30;
const DST=[C24[0]-(PINR+42-3),C24[1]],DYS=[C24[0]+(PINR+18-3),C24[1]],MST=[DST[0],DST[1]+(42+14-4)];
const star=(cx,cy,n,R,depth)=>{const P=[];for(let i=0;i<n;i++){const a=i/n*2*Math.PI-Math.PI/2,h=Math.PI/n;P.push([cx+R*Math.cos(a),cy+R*Math.sin(a)],[cx+(R-depth)*Math.cos(a+h),cy+(R-depth)*Math.sin(a+h)])}
  return 'M'+P.map(([x,y])=>f2(x)+' '+f2(y)).join(' L')+' Z'};
const ring=(cx,cy,r,labels,fs,dir=1,col='#2a1d10')=>labels.map((t,i)=>{const a=dir*i/labels.length*360;
  return `<text x="${cx}" y="${f2(cy-r)}" transform="rotate(${f2(a)} ${cx} ${cy})" text-anchor="middle" dominant-baseline="central" font-family="Playfair Display,Georgia,serif" font-weight="800" font-size="${fs}" fill="${col}" style="font-variant-numeric:lining-nums">${t}</text>`}).join('');
/* jumper: a pivoted steel lever whose tip rests in a gap at the top of a star, held by a spring */
const jumper=(id,[cx,cy],R,side)=>{const tip=[cx,cy-R+2],piv=[cx+side*26,cy-R-10];
  return `<g data-c="j_${id}"><path d="M${f2(piv[0])} ${f2(piv[1])} L${f2(tip[0]+side*2)} ${f2(tip[1]-4)} L${f2(tip[0])} ${f2(tip[1])} L${f2(tip[0]+side*4)} ${f2(tip[1]-5)} L${f2(piv[0]+side*1)} ${f2(piv[1]+4)} Z" fill="url(#steelG)" stroke="#2c3138" stroke-width=".5"/></g>
  <path d="M${f2(piv[0])} ${f2(piv[1])} q${side*14} -6 ${side*22} 4" fill="none" stroke="#9aa3ad" stroke-width="1.2"/><circle cx="${f2(piv[0])}" cy="${f2(piv[1])}" r="2.6" fill="#c21a3a" stroke="#2c3138" stroke-width=".5"/>`};
const JP={date:[DST,42,1],day:[DYS,18,-1],mon:[MST,14,-1]};
const CAL_SVG=`<svg viewBox="0 0 300 300" class="mvsvg" aria-hidden="true"><defs><clipPath id="calClip"><rect width="300" height="300" rx="14"/></clipPath></defs><g clip-path="url(#calClip)">
<rect width="300" height="300" fill="url(#board)"/><rect x="12" y="40" width="276" height="250" rx="8" fill="url(#plateG)" stroke="#3a2606"/>
<text x="150" y="24" text-anchor="middle" fill="rgba(255,236,190,.75)" font-size="13" font-family="Georgia,serif" font-style="italic">behind the dial: calendar work</text>
${wheelSvg('C_hp',CC,24,CM_,'front')}<circle cx="${CC[0]}" cy="${CC[1]}" r="5" fill="url(#gearG)" stroke="#3a2606"/>
<g data-c="w24">${toothPath(C24[0],C24[1],48,CM_)?`<path d="${toothPath(C24[0],C24[1],48,CM_)} ${spokes(C24[0],C24[1],CM_*24-4,9,4)}" fill="url(#gearG)" fill-rule="evenodd" stroke="#3a2606" stroke-width=".4"/>`:''}
  <circle cx="${C24[0]}" cy="${C24[1]}" r="22" fill="#f6eedd" stroke="#8a6a24"/><path d="M${C24[0]} ${C24[1]-22} A22 22 0 0 0 ${C24[0]} ${C24[1]+22} Z" fill="#1b2d60"/>
  <text x="${C24[0]+11}" y="${C24[1]}" text-anchor="middle" dominant-baseline="central" font-family="Playfair Display,Georgia,serif" font-weight="800" font-size="10" fill="#2a1d10" transform="rotate(90 ${C24[0]+11} ${C24[1]})">AM</text>
  <text x="${C24[0]-11}" y="${C24[1]}" text-anchor="middle" dominant-baseline="central" font-family="Playfair Display,Georgia,serif" font-weight="800" font-size="10" fill="#f6eedd" transform="rotate(-90 ${C24[0]-11} ${C24[1]})">PM</text>
  ${[[-1,0],[1,0]].map(([dx])=>`<circle cx="${f2(C24[0]+dx*PINR)}" cy="${C24[1]}" r="2.8" fill="url(#steelG)" stroke="#2c3138" stroke-width=".5"/>`).join('')}</g>
<circle cx="${C24[0]}" cy="${C24[1]}" r="4" fill="url(#gearG)" stroke="#3a2606"/>
<g data-c="sdate"><path d="${star(DST[0],DST[1],31,42,5)}" fill="url(#gearD)" stroke="#3a2606" stroke-width=".4"/><circle cx="${DST[0]}" cy="${DST[1]}" r="35" fill="#f6eedd" stroke="#8a6a24" stroke-width=".6"/>
  ${ring(DST[0],DST[1],29,Array.from({length:31},(_,i)=>i+1),6.4,-1)}<circle cx="${DST[0]}" cy="${DST[1]}" r="21" fill="url(#gearD)" stroke="#3a2606" stroke-width=".4"/>
  <path d="M${DST[0]-2} ${DST[1]} L${DST[0]-1} ${DST[1]+44} L${DST[0]+1} ${DST[1]+44} L${DST[0]+2} ${DST[1]} Z" fill="url(#steelG)" stroke="#2c3138" stroke-width=".4" transform="rotate(${f2(0.5*360/31)} ${DST[0]} ${DST[1]})"/></g>
<g data-c="sday"><path d="${star(DYS[0],DYS[1],7,18,6)}" fill="url(#gearD)" stroke="#3a2606" stroke-width=".4"/><circle cx="${DYS[0]}" cy="${DYS[1]}" r="12" fill="#f6eedd" stroke="#8a6a24" stroke-width=".5"/>
  ${ring(DYS[0],DYS[1],8,['SU','MO','TU','WE','TH','FR','SA'],4.4,-1)}</g>
<g data-c="smon"><path d="${star(MST[0],MST[1],12,14,4)}" fill="url(#gearD)" stroke="#3a2606" stroke-width=".4"/><circle cx="${MST[0]}" cy="${MST[1]}" r="9.5" fill="#f6eedd" stroke="#8a6a24" stroke-width=".5"/>
  ${ring(MST[0],MST[1],6,['J','F','M','A','M','J','J','A','S','O','N','D'],3.8)}</g>
${Object.entries(JP).map(([id,[c,R,side]])=>jumper(id,c,R,side)).join('')}
${[[CC,'hour pipe · 24'],[[C24[0],C24[1]+48],'24-hour wheel · 48'],[[DST[0],DST[1]+68],''],[[DYS[0],DYS[1]+30],'day star · 7'],[[DST[0],DST[1]-54],'date star · 31'],[[MST[0]+46,MST[1]+6],'month star · 12']].filter(([,t])=>t).map(([[x,y],t])=>`<text x="${f2(x)}" y="${f2(y)}" text-anchor="middle" font-family="Georgia,serif" font-size="8.5" fill="#2a1d10" font-style="italic">${t}</text>`).join('')}
${[[C24,22],[DST,35],[DYS,12],[MST,9.5]].map(([[x,y],r])=>`<path d="M${f2(x-6)} ${f2(y-r-4)} h12 l-6 6 Z" fill="#c21a3a" stroke="#5a0b18" stroke-width=".4"/>`).join('')}
<text data-c="clock" x="282" y="282" text-anchor="end" font-family="Georgia,serif" font-size="10" fill="rgba(255,236,190,.85)"></text></g></svg>`;
let KC=null,demo=0;
/* t: ms timestamp to show. demo: the five seconds after a tap run from 23:30 to 00:01 */
function calendar(nowMs){
  if(!KC){const el=document.querySelector('.calbox');if(!el)return;el.innerHTML=CAL_SVG;KC={};el.querySelectorAll('[data-c],[data-k]').forEach(e=>KC[e.dataset.c||e.dataset.k]=e)}
  let t=nowMs,label='';
  if(nowMs<demo){const k=1-(demo-nowMs)/6000,d=new Date(nowMs);d.setHours(23,30,0,0);t=d.getTime()+Math.min(1,k*1.03)*31*60000;label='showing midnight · '}
  const d=new Date(t),mins=d.getHours()*60+d.getMinutes()+d.getSeconds()/60,frac=mins/1440;
  const push=mins>=1410?(mins-1410)/30*.5:0;   /* the last 30 minutes before midnight: half a tooth */
  const tomorrow=new Date(t+86400000-mins*60000+60000);
  const dateIdx=d.getDate()-1,dayIdx=d.getDay(),monIdx=d.getMonth(),monPush=tomorrow.getDate()===1?push:0;
  KC.w24.setAttribute('transform',`rotate(${f2(-frac*360)} ${C24[0]} ${C24[1]})`);
  KC.w_C_hp.setAttribute('transform',`rotate(${f2(frac*720)} ${CC[0]} ${CC[1]})`);
  KC.sdate.setAttribute('transform',`rotate(${f2((dateIdx+push)*360/31)} ${DST[0]} ${DST[1]})`);
  KC.sday.setAttribute('transform',`rotate(${f2((dayIdx+push)*360/7)} ${DYS[0]} ${DYS[1]})`);
  KC.smon.setAttribute('transform',`rotate(${f2(-(monIdx+monPush)*360/12)} ${MST[0]} ${MST[1]})`);
  for(const[id,[c,R,side]]of Object.entries(JP)){const p=id==='mon'?monPush:push,lift=Math.sin(p*Math.PI)*0+p*2*9;   /* the tip rides up as the tooth turns */
    KC['j_'+id].setAttribute('transform',`rotate(${f2(-side*lift)} ${f2(c[0]+side*26)} ${f2(c[1]-R-10)})`)}
  KC.clock.textContent=label+d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}
