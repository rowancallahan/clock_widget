/* ---- the movement: a real eight-day longcase going train, drawn from tooth counts and driven by the time ----
   great wheel 96 -> centre pinion 8: the centre arbor turns once an hour and carries the minute hand
   centre wheel 64 -> third pinion 8; third wheel 60 -> escape pinion 8: the escape wheel turns 64/8*60/8 = 60x the centre, once a minute
   escape wheel 30 teeth with a seconds pendulum: half a tooth (6 deg) a beat, moved as the pendulum crosses the middle
   motion work: cannon pinion 12 -> minute wheel 36; minute pinion 10 -> hour wheel 40: 36/12*40/10 = 12, the hour wheel turns once in 12 h
   meshed gears sit m*(z1+z2)/2 apart; the driven angle is a2 = th+pi-pi/z2+(th-a1)*z1/z2, so a tooth always meets a gap */
const M1=.75,M2=.72,C0=[150,218];
const at=(p,d,dg)=>[p[0]+d*Math.cos(dg*Math.PI/180),p[1]+d*Math.sin(dg*Math.PI/180)];
const AR={c:C0};AR.t=at(AR.c,M1*(64+8)/2,-60);AR.e=at(AR.t,M1*(60+8)/2,-150);AR.g=at(AR.c,M1*(96+8)/2,50);AR.m=at(AR.c,M1*(12+36)/2,150);
console.assert(Math.abs(M1*(12+36)/2-M2*(10+40)/2)<.01,'motion work must share one centre distance');
console.assert(64/8*60/8===60&&36/12*40/10===12&&96/8===12,'train ratios');
/* id: [arbor, teeth, module, look] */
const G={great:['g',96,M1,'back'],cpin:['c',8,M1],centre:['c',64,M1,'wheel'],tpin:['t',8,M1],third:['t',60,M1,'wheel'],epin:['e',8,M1],
  cannon:['c',12,M1],minute:['m',36,M1,'front'],mpin:['m',10,M2],hour:['c',40,M2,'front']};
/* gears on one arbor share an angle (the hour wheel rides loose on the centre arbor, so it has its own) */
const SAME={great:'g',cpin:'c',centre:'c',cannon:'c',tpin:'t',third:'t',epin:'e',minute:'m',mpin:'m',hour:'h'};
const MESH=[['cpin','great'],['centre','tpin'],['third','epin'],['cannon','minute'],['mpin','hour']];
for(const[a,b]of MESH){const d=Math.hypot(AR[G[a][0]][0]-AR[G[b][0]][0],AR[G[a][0]][1]-AR[G[b][0]][1]);console.assert(Math.abs(d-G[a][2]*(G[a][1]+G[b][1])/2)<.01,'centre distance '+a+'-'+b)}
const toothPath=(cx,cy,z,m)=>{const r=m*z/2,ra=r+m,rr=r-1.25*m,pa=2*Math.PI/z,pin=z<=12,wr=(pin?.27:.3)*pa,wt=(pin?.2:.15)*pa,P=[];
  for(let i=0;i<z;i++){const a=i*pa;[[-wr,rr],[-wt,ra],[wt,ra],[wr,rr]].forEach(([d,R])=>P.push(f2(cx+R*Math.cos(a+d))+' '+f2(cy+R*Math.sin(a+d))))}
  return 'M'+P.join(' L')+' Z'};
const spokes=(cx,cy,ri,rh,n)=>Array.from({length:n},(_,i)=>{const a0=i/n*2*Math.PI+.2,a1=(i+1)/n*2*Math.PI-.2,P=(R,a)=>`${f2(cx+R*Math.cos(a))} ${f2(cy+R*Math.sin(a))}`;
  return `M${P(rh,a0)} L${P(ri,a0)} A${f2(ri)} ${f2(ri)} 0 0 1 ${P(ri,a1)} L${P(rh,a1)} A${f2(rh)} ${f2(rh)} 0 0 0 ${P(rh,a0)} Z`}).join('');
const wheelSvg=(id,[cx,cy],z,m,look)=>{const r=m*z/2,pin=z<=12,fill=pin?'url(#steelG)':look==='back'?'url(#gearD)':'url(#gearG)',hub=Math.max(2.4,r*.22);
  return `<g data-k="w_${id}"><path d="${toothPath(cx,cy,z,m)} ${pin?'':spokes(cx,cy,r-2.2*m,hub*1.5,z>=60?5:4)}" fill="${fill}" fill-rule="evenodd" stroke="#3a2606" stroke-width=".3"/>
  ${pin?'':`<circle cx="${f2(cx)}" cy="${f2(cy)}" r="${f2(r-1.6*m)}" fill="none" stroke="rgba(255,244,200,.45)" stroke-width=".35"/><circle cx="${f2(cx)}" cy="${f2(cy)}" r="${f2(hub)}" fill="url(#gearG)" stroke="#3a2606" stroke-width=".3"/>`}</g>`};
const ESC_R=10.5;
const escapeSvg=([cx,cy])=>{const P=[];for(let i=0;i<30;i++){const a=i/30*2*Math.PI,b=a+2*Math.PI/30;P.push([cx+ESC_R*.8*Math.cos(a),cy+ESC_R*.8*Math.sin(a)],[cx+ESC_R*Math.cos(a+.06),cy+ESC_R*Math.sin(a+.06)],[cx+ESC_R*.8*Math.cos(b-.035),cy+ESC_R*.8*Math.sin(b-.035)])}
  return `<g data-k="w_esc"><path d="M${P.map(([x,y])=>f2(x)+' '+f2(y)).join(' L')} Z ${spokes(cx,cy,ESC_R*.7,2.6,4)}" fill="url(#gearG)" fill-rule="evenodd" stroke="#3a2606" stroke-width=".25"/><circle cx="${f2(cx)}" cy="${f2(cy)}" r="2" fill="url(#gearG)" stroke="#3a2606" stroke-width=".3"/></g>`};
/* deadbeat anchor: pivot above the escape wheel, its pallets span 7.5 teeth */
const AP=[AR.e[0],AR.e[1]-17];
const anchorSvg=()=>{const[x,y]=AP,ex=AR.e[0],ey=AR.e[1],q=ESC_R*Math.SQRT1_2;
  return `<g data-k="anchor"><path d="M${f2(x)} ${f2(y)} L${f2(ex-q-1.2)} ${f2(ey-q+1.4)} L${f2(ex-q+.6)} ${f2(ey-q+.4)} L${f2(x)} ${f2(y+4)} L${f2(ex+q-.6)} ${f2(ey-q+.4)} L${f2(ex+q+1.2)} ${f2(ey-q+1.4)} Z" fill="url(#steelG)" stroke="#2c3138" stroke-width=".35"/>
  <path d="M${f2(ex-q-1.2)} ${f2(ey-q+1.4)} l1.6 1.4 M${f2(ex+q+1.2)} ${f2(ey-q+1.4)} l-1.6 1.4" stroke="#b0102a" stroke-width="1.3"/><circle cx="${f2(x)}" cy="${f2(y)}" r="1.7" fill="#c21a3a" stroke="#2c3138" stroke-width=".3"/></g>`};
const GDEFS=`<defs><radialGradient id="gearG" cx=".4" cy=".35" r=".85"><stop offset="0" stop-color="#ffe7a0"/><stop offset=".5" stop-color="#d3a23c"/><stop offset="1" stop-color="#7d5612"/></radialGradient>
<radialGradient id="gearD" cx=".4" cy=".35" r=".85"><stop offset="0" stop-color="#e0bf74"/><stop offset=".55" stop-color="#a77d2c"/><stop offset="1" stop-color="#5b3d0b"/></radialGradient>
<linearGradient id="steelG" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f2f5f8"/><stop offset=".5" stop-color="#a9b0b9"/><stop offset="1" stop-color="#5d646d"/></linearGradient>
<radialGradient id="plateG" cx=".45" cy=".4" r=".75"><stop offset="0" stop-color="#efe0b4"/><stop offset=".7" stop-color="#d2b678"/><stop offset="1" stop-color="#a58640"/></radialGradient>
<clipPath id="openClip"><circle cx="150" cy="218" r="64.5"/></clipPath></defs>`;
/* back plate with perlage and pillars, the going train, the motion work in front, then a faint glass */
const MOVEMENT=`<g clip-path="url(#openClip)"><circle cx="150" cy="218" r="65" fill="url(#plateG)"/>
<g fill="none" stroke="rgba(120,86,30,.2)" stroke-width=".4">${Array.from({length:8},(_,j)=>Array.from({length:8},(_,i)=>`<circle cx="${88+i*18+(j%2)*9}" cy="${156+j*17}" r="10"/>`).join('')).join('')}</g>
${[[104,180],[196,180],[104,258],[196,258]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="4.4" fill="url(#gearG)" stroke="#5b3d0b" stroke-width=".5"/><circle cx="${x}" cy="${y}" r="1.6" fill="#6b4a12"/>`).join('')}
${wheelSvg('great',AR.g,96,M1,'back')}${wheelSvg('cpin',AR.c,8,M1)}${wheelSvg('centre',AR.c,64,M1,'wheel')}${wheelSvg('tpin',AR.t,8,M1)}${wheelSvg('third',AR.t,60,M1,'wheel')}
${wheelSvg('epin',AR.e,8,M1)}${escapeSvg(AR.e)}<path d="M${f2(AP[0]-5)} ${f2(AP[1]-6)} h10 v3.4 h-10 Z" fill="url(#brass)" stroke="#5b3d0b" stroke-width=".3"/>${anchorSvg()}
${wheelSvg('cannon',AR.c,12,M1)}${wheelSvg('minute',AR.m,36,M1,'front')}${wheelSvg('mpin',AR.m,10,M2)}${wheelSvg('hour',AR.c,40,M2,'front')}
${[AR.t,AR.e,AR.m,AR.g].map(([x,y])=>`<circle cx="${f2(x)}" cy="${f2(y)}" r="1.1" fill="#ff3b5c" stroke="#5a0b18" stroke-width=".3"/>`).join('')}
<circle cx="150" cy="218" r="65" fill="rgba(250,244,228,.14)"/></g>
<circle cx="150" cy="218" r="64.5" fill="none" stroke="url(#brass)" stroke-width="1.4"/>`;
/* chime train in the trunk: still between chimes, it runs while the clock chimes, and its fly (air brake) spins fastest */
const CM=1.1,CA={a:[112,486]};CA.b=at(CA.a,CM*(60+8)/2,20);CA.c=at(CA.b,CM*(48+8)/2,-40);CA.f=at(CA.c,CM*(40+6)/2,-110);
const CG={ca:['a',60,CM],cbp:['b',8,CM],cb:['b',48,CM],ccp:['c',8,CM],cc:['c',40,CM],cfp:['f',6,CM]};
const CSAME={ca:'a',cbp:'b',cb:'b',ccp:'c',cc:'c',cfp:'f'},CMESH=[['ca','cbp'],['cb','ccp'],['cc','cfp']];
const CHIME=`${Object.entries(CG).map(([id,[a,z,m]])=>wheelSvg(id,CA[a],z,m,'back')).join('')}
<g data-k="w_fly"><rect x="${f2(CA.f[0]-1)}" y="${f2(CA.f[1]-14)}" width="2" height="28" fill="url(#steelG)"/><rect x="${f2(CA.f[0]-6)}" y="${f2(CA.f[1]-14)}" width="12" height="6" fill="url(#steelG)" stroke="#2c3138" stroke-width=".3"/><rect x="${f2(CA.f[0]-6)}" y="${f2(CA.f[1]+8)}" width="12" height="6" fill="url(#steelG)" stroke="#2c3138" stroke-width=".3"/></g>`;
const meshA=(p1,p2,z1,z2,a1)=>{const th=Math.atan2(p2[1]-p1[1],p2[0]-p1[0]);return th+Math.PI-Math.PI/z2+(th-a1)*z1/z2};
function solve(gs,arb,meshes,same,driver,a0){const A={[same[driver]]:a0};
  for(const[d,n]of meshes){console.assert(A[same[d]]!==undefined,'driver not solved: '+d);A[same[n]]=meshA(arb[gs[d][0]],arb[gs[n][0]],gs[d][1],gs[n][1],A[same[d]])}
  return A}
let chimeA=0,chimeUntil=0,lastF=Date.now();
const dg=a=>f2(a*180/Math.PI);
function movement(){
  const nowMs=Date.now(),d=new Date(nowMs),secs=(d.getHours()%12)*3600+d.getMinutes()*60+d.getSeconds()+d.getMilliseconds()/1000;
  /* the train is locked between beats and moves only for the 0.14 s of impulse around each whole second */
  const n=Math.floor(secs),f=secs-n,w=.07,ease=x=>x*x*(3-2*x),q=n+(f<w?ease(.5+f/(2*w))-1:f>1-w?ease((f-(1-w))/(2*w)):0);
  const A=solve(G,AR,MESH,SAME,'centre',q/3600*2*Math.PI-Math.PI/2);
  const pend=Math.sin(Math.PI*secs);   /* crosses the middle on each whole second, one swing a second */
  const dt=Math.min(.1,(nowMs-lastF)/1000);lastF=nowMs;if(nowMs<chimeUntil)chimeA+=dt*.9;
  const C=solve(CG,CA,CMESH,CSAME,'ca',chimeA);
  for(const c of clocks){const k=c.k;
    for(const[id,[a]]of Object.entries(G))k['w_'+id].setAttribute('transform',`rotate(${dg(A[SAME[id]])} ${f2(AR[a][0])} ${f2(AR[a][1])})`);
    k.w_esc.setAttribute('transform',`rotate(${dg(A.e)} ${f2(AR.e[0])} ${f2(AR.e[1])})`);
    k.anchor.setAttribute('transform',`rotate(${f2(pend*6)} ${f2(AP[0])} ${f2(AP[1])})`);
    c.pend.style.transform=`rotate(${f2(pend*c.amp)}deg)`;
    if(k.w_ca){for(const[id,[a]]of Object.entries(CG))k['w_'+id].setAttribute('transform',`rotate(${dg(C[CSAME[id]])} ${f2(CA[a][0])} ${f2(CA[a][1])})`);
      k.w_fly.setAttribute('transform',`rotate(${dg(C.f)} ${f2(CA.f[0])} ${f2(CA.f[1])})`)}}
  requestAnimationFrame(movement)}
