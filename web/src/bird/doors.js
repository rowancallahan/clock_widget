// cuckooDoors(root) -> {render(L,R)}  L,R in 0 (closed) .. 1 (open ~112deg). Perspective matches bird3d (eye 150,46,400).
function cuckooDoors(root){
 const NS='http://www.w3.org/2000/svg',D=Math.PI/180,Z0=3,WT=1.6,WD=12.5,TH=112*D,LD=[-.49,-.686,.539];
 const g=document.createElementNS(NS,'g');g.setAttribute('class','cuckoo-doors');root.appendChild(g);
 const f2=v=>(v*100|0)/100,topAt=x=>{const dx=x-150;return Math.abs(dx)<12?36-Math.sqrt(144-dx*dx)-.25:35.75},BOT=57;
 const col=(c,n,k)=>{const l=Math.max(0,n[0]*LD[0]+n[1]*LD[1]+n[2]*LD[2]),I=(.42+.7*l)*(k||1);return 'rgb('+c.map(v=>Math.min(255,v*I)|0)+')'};
 const poly=pts=>'M'+pts.map(p=>f2(p[0])+' '+f2(p[1])).join('L')+'Z';
 const path=(pts,fill,stroke,sw,op)=>'<path d="'+poly(pts)+'" fill="'+fill+'" stroke="'+(stroke||'none')+'" stroke-width="'+(sw||.2)+'" stroke-linejoin="round"'+(op?' opacity="'+op+'"':'')+'/>';
 const line=(pts,stroke,sw,op)=>'<path d="M'+pts.map(p=>f2(p[0])+' '+f2(p[1])).join('L')+'" fill="none" stroke="'+stroke+'" stroke-width="'+sw+'" stroke-linecap="round"'+(op?' stroke-opacity="'+op+'"':'')+'/>';
 // outline in leaf-local (u from hinge toward centre, v down)
 function outline(dir){const hx=dir>0?150-WD:150+WD,o=[[0,BOT],[WD,BOT]];
  for(let u=WD;u>=-1e-6;u-=u>1?1:u){o.push([u,topAt(hx+dir*u)]);if(u<=0)break}
  if(o[o.length-1][0]>0)o.push([0,topAt(hx)]);return o}
 const OL=[outline(1),outline(-1)];
 function leaf(dir,open){
  const hx=dir>0?150-WD:150+WD,th=Math.max(0,open)*TH,c=Math.cos(th),s=Math.sin(th),ol=OL[dir>0?0:1];
  const ua=[dir*c,0,s],wa=[-dir*s,0,c];
  const W=(u,v,w)=>{const ww=w-WT/2;return[hx+dir*(u*c-ww*s),v,Z0+WT/2+u*s+ww*c]};
  const Pj=(u,v,w)=>{const q=W(u,v,w),k=400/(400-q[2]);return[150+(q[0]-150)*k,46+(q[1]-46)*k,q[2]]};
  const vis=(n,cu,cv,cw)=>{const q=W(cu,cv,cw);return n[0]*(150-q[0])+n[1]*(46-q[1])+n[2]*(400-q[2])>0};
  const nF=wa,nB=wa.map(x=>-x),out=[];
  const pr=(arr,w)=>arr.map(p=>Pj(p[0],p[1],w));
  const wood=[176,112,60],edge=[120,72,38],back=[112,66,34];
  // edges
  for(let i=0;i<ol.length;i++){const a=ol[i],b=ol[(i+1)%ol.length];if(a[1]===BOT&&b[1]===BOT)continue;
   let tu=b[0]-a[0],tv=b[1]-a[1],l=Math.hypot(tu,tv)||1,nu=tv/l,nv=-tu/l;
   const mx=(a[0]+b[0])/2,my=(a[1]+b[1])/2;if(nu*(WD/2-mx)+nv*(46-my)>0){nu=-nu;nv=-nv}
   const n=[nu*ua[0],nv,nu*ua[2]];if(!vis(n,mx,my,WT/2))continue;
   out.push(path([Pj(a[0],a[1],0),Pj(b[0],b[1],0),Pj(b[0],b[1],WT),Pj(a[0],a[1],WT)],col(edge,n),'rgb(50,25,10)',.12))}
  const grain=(w,op)=>{let s='';for(const u of[1.6,3.4,5.1,7.2,9.4,11.3])s+=line([Pj(u,BOT-.4,w),Pj(u+.25,topAt(hx+dir*u)+.5,w)],'rgb(70,36,14)',.12,op);return s};
  if(vis(nB,WD/2,46,0)){out.push(path(pr(ol,0),col(back,nB),'rgb(50,25,10)',.18)+grain(0,.35));
   out.push(path(pr([[1.4,BOT-1.8],[WD-1,BOT-1.8],[WD-1,41],[1.4,41]],0),'none','rgb(60,30,12)',.18,.5))}
  if(vis(nF,WD/2,46,WT)){const w=WT+.02,P=(u,v,z)=>Pj(u,v,z===undefined?w:z);
   out.push(path(pr(ol,WT),col(wood,nF),'rgb(50,25,10)',.2)+grain(WT,.3));
   // carved panel
   const pan=[];for(let u=1.5;u<=WD-1.1;u+=.5){pan.push([u,topAt(hx+dir*u)+2.3])}
   const pp=[[1.5,BOT-2],[WD-1.1,BOT-2]].concat(pan.slice().reverse());
   out.push(path(pp.map(p=>P(p[0],p[1])),col([146,90,48],nF),'rgb(55,28,10)',.28));
   out.push(line(pp.concat([pp[0]]).map(p=>P(p[0]+.3,p[1]+.3)),'rgb(235,190,130)',.14,.55));
   // rosette
   const cu=WD*.5,cv=34.4,r=3.3,dr=a=>[Math.cos(a),Math.sin(a)];
   const circ=(u,v,r,n,z)=>{const a=[];for(let i=0;i<n;i++){const d=dr(i/n*6.2832);a.push(P(u+d[0]*r,v+d[1]*r,z))}return a};
   out.push(path(circ(cu,cv,r*1.2,16),'rgb(128,76,38)','rgb(55,28,10)',.2));
   for(let k=0;k<8;k++){const a=k*Math.PI/4,pt=(rr,da)=>{const d=dr(a+da);return P(cu+d[0]*rr,cv+d[1]*rr)};
    out.push(path([pt(.25*r,0),pt(.6*r,-.45),pt(r,0),pt(.6*r,.45)],col(k&1?[150,92,48]:[112,66,32],nF),'rgb(50,25,10)',.15))}
   out.push(path(circ(cu,cv,r*.36,10),col([200,150,60],nF,1.05),'rgb(60,35,10)',.12));
   // carved leaf
   const lc=cu,l0=38.8,l1=52,L=[],R=[];for(let i=0;i<=8;i++){const t=i/8,y=l0+(l1-l0)*t,wd=2.5*Math.pow(Math.sin(Math.PI*Math.min(1,t*.85+.08)),.9)*(1.05-.2*t);L.push([lc-wd,y]);R.push([lc+wd,y])}
   const lf=L.concat(R.slice().reverse());
   out.push(path(lf.map(p=>P(p[0],p[1])),col([134,80,40],nF),'rgb(50,25,10)',.2));
   out.push(line([[lc,l0+.6],[lc,l1+1.6]].map(p=>P(p[0],p[1])),'rgb(50,25,10)',.22));
   for(let i=1;i<=4;i++){const y=l0+i*2.6,wd=L[Math.min(8,Math.round(i*1.9))][0];[-1,1].forEach(sg=>out.push(line([P(lc,y+1),P(lc+sg*(lc-wd)*.85,y-1)],'rgb(50,25,10)',.15,.8)))}
   // hinge straps (brass) + nails
   [41,52.5].forEach(v=>{out.push(path([[0,v-1.1],[4.2,v-.7],[4.2,v+.7],[0,v+1.1]].map(p=>P(p[0],p[1])),col([190,150,50],nF,1.05),'rgb(70,45,10)',.14));
    [1.1,3.3].forEach(u=>out.push(path(circ(u,v,.25,5),'rgb(90,60,15)')))});
   // knob
   out.push(path(circ(WD-1.8,46,1.55,12),col([120,85,25],nF),'rgb(50,30,8)',.12));
   const kp=Pj(WD-1.8,46,WT+.9);out.push(path(circ(0,0,1,1).length?[...Array(12)].map((_,i)=>[kp[0]+Math.cos(i/12*6.2832)*.95*(400/(400-kp[2])),kp[1]+Math.sin(i/12*6.2832)*.95*(400/(400-kp[2]))]):[],col([215,170,60],nF,1.1),'rgb(70,45,10)',.12));
   out.push('<circle cx="'+f2(kp[0]-.3)+'" cy="'+f2(kp[1]-.3)+'" r=".3" fill="#fff4c0" opacity=".85"/>')}
  const z=W(WD/2,46,WT/2)[2];return{z,s:out.join('')}}
 function pins(){let s='';[-1,1].forEach(dir=>{const hx=dir>0?150-WD:150+WD,z=Z0+WT/2+.2,k=400/(400-z),X=150+(hx-150)*k,Y=v=>46+(v-46)*k,w=.6*k;
  s+='<rect x="'+f2(X-.28*k)+'" y="'+f2(Y(37))+'" width="'+f2(.56*k)+'" height="'+f2(19*k)+'" fill="rgb(70,48,14)"/>';
  [[38.6,41.6],[51,54]].forEach(([a,b])=>{s+='<rect x="'+f2(X-w)+'" y="'+f2(Y(a))+'" width="'+f2(2*w)+'" height="'+f2((b-a)*k)+'" fill="rgb(150,110,34)" stroke="rgb(60,40,10)" stroke-width=".12"/>'+
   '<rect x="'+f2(X-w*.55)+'" y="'+f2(Y(a))+'" width="'+f2(w*.5)+'" height="'+f2((b-a)*k)+'" fill="rgb(238,200,100)" opacity=".8"/>'+
   '<ellipse cx="'+f2(X)+'" cy="'+f2(Y(a))+'" rx="'+f2(w)+'" ry=".35" fill="rgb(205,165,60)" stroke="rgb(60,40,10)" stroke-width=".1"/>'});
  s+='<ellipse cx="'+f2(X)+'" cy="'+f2(Y(37))+'" rx="'+f2(.5*k)+'" ry=".3" fill="rgb(200,160,60)"/>'});return s}
 function render(Lo,Ro){const a=[leaf(1,Lo||0),leaf(-1,Ro||0)].sort((p,q)=>p.z-q.z);g.innerHTML=a[0].s+a[1].s+pins()}
 render(0,0);return{render};
}
