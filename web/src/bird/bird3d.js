// bird3d: carved/painted mechanical cuckoo in true 3D -> flat SVG polygons (painter's algorithm).
function bird3d(root){
const NS='http://www.w3.org/2000/svg',D=Math.PI/180,sin=Math.sin,cos=Math.cos,PI=Math.PI;
const el=(t,a,p)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e};
const mul=(a,b)=>{const r=[];for(let i=0;i<3;i++)for(let j=0;j<4;j++)r.push(a[i*4]*b[j]+a[i*4+1]*b[4+j]+a[i*4+2]*b[8+j]+(j==3?a[i*4+3]:0));return r};
const T=(x,y,z)=>[1,0,0,x,0,1,0,y,0,0,1,z];
const RZ=a=>{const c=cos(a),s=sin(a);return[c,-s,0,0,s,c,0,0,0,0,1,0]};
const RY=a=>{const c=cos(a),s=sin(a);return[c,0,-s,0,0,1,0,0,s,0,c,0]};
const RX=a=>{const c=cos(a),s=sin(a);return[1,0,0,0,0,c,-s,0,0,s,c,0]};
const about=(R,p)=>mul(T(p[0],p[1],p[2]),mul(R,T(-p[0],-p[1],-p[2])));
const BAS=(a,b,c,t)=>[a[0],b[0],c[0],t[0],a[1],b[1],c[1],t[1],a[2],b[2],c[2],t[2]];
const add=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]], nrm=v=>{const l=Math.hypot(v[0],v[1],v[2])||1;return[v[0]/l,v[1]/l,v[2]/l]};
const C={br:[140,58,26],brd:[104,42,18],mid:[192,124,70],cr:[240,196,128],crd:[222,160,92],crs:[188,122,66],oc:[216,156,34],mo:[118,30,20],bk:[20,12,10],wh:[252,250,242],
 st:[190,196,206],bzd:[150,112,36],am:[200,122,26],wd:[118,66,32],wdd:[66,32,14],gr:[52,18,8],bz:[206,166,62],wg:[152,70,32],cov:[226,184,120]};
const meshes=[],FS=[];
const newM=(f,cen,L)=>{const m={f,v:[],cen,L:L||0,w:[],p:[]};meshes.push(m);return m};
const vtx=(m,p)=>m.v.push(p)-1;
function face(m,ids,col,o){o=o||{};let nx=0,ny=0,nz=0,cx=0,cy=0,cz=0;const n=ids.length;
 for(let i=0;i<n;i++){const a=m.v[ids[i]],b=m.v[ids[(i+1)%n]];nx+=(a[1]-b[1])*(a[2]+b[2]);ny+=(a[2]-b[2])*(a[0]+b[0]);nz+=(a[0]-b[0])*(a[1]+b[1]);cx+=a[0];cy+=a[1];cz+=a[2]}
 const q=o.cen||m.cen,out=o.out||[cx/n-q[0],cy/n-q[1],cz/n-q[2]];
 const j=o.dec?1:1+.045*(((FS.length*37)%13)/13-.5);
 FS.push({m,i:ids,c:col.map(x=>x*j),s:(nx*out[0]+ny*out[1]+nz*out[2])>=0?1:-1,sp:o.sp==null?.1:o.sp,dec:!!o.dec,L:m.L+(o.dec?.6+(o.lx||0):0)+(o.L||0),it:{}})}
function prism(m,poly,z0,th,col,o){const n=poly.length,a=poly.map(p=>vtx(m,[p[0],p[1],z0+th/2])),b=poly.map(p=>vtx(m,[p[0],p[1],z0-th/2]));
 for(let i=0;i<n;i++){const j=(i+1)%n;face(m,[a[i],b[i],b[j],a[j]],col,o)}face(m,a,col,o);face(m,b.slice().reverse(),col,o)}
function cyl(m,c,ax,r,h,n,col,o){const mp=ax=='x'?(a,b,t)=>[t,a,b]:ax=='y'?(a,b,t)=>[a,t,b]:(a,b,t)=>[a,b,t];const A=[],B=[];o=Object.assign({cen:c},o);
 for(let i=0;i<n;i++){const q=i/n*2*PI,a=r*cos(q),b=r*sin(q);A.push(vtx(m,add(c,mp(a,b,h))));B.push(vtx(m,add(c,mp(a,b,-h))))}
 for(let i=0;i<n;i++){const j=(i+1)%n;face(m,[A[i],B[i],B[j],A[j]],col,o)}face(m,A,col,o);face(m,B.slice().reverse(),col,o)}
function box(m,c,h,col,o){o=Object.assign({cen:c},o);const V=[];for(let i=0;i<8;i++)V.push(vtx(m,[c[0]+(i&1?h[0]:-h[0]),c[1]+(i&2?h[1]:-h[1]),c[2]+(i&4?h[2]:-h[2])]));
 [[0,1,3,2],[4,5,7,6],[0,1,5,4],[2,3,7,6],[0,2,6,4],[1,3,7,5]].forEach(f=>face(m,f.map(i=>V[i]),col,o))}
function pyr(m,c0,ry,rz,tip,cf,cen,sp){const n=6,R=[];for(let i=0;i<n;i++){const q=(i+.5)/n*2*PI;R.push(vtx(m,[c0[0],c0[1]+ry*sin(q),c0[2]+rz*cos(q)]))}const t=vtx(m,tip),o={cen,sp};
 for(let i=0;i<n;i++){const j=(i+1)%n,a=m.v[R[i]],b=m.v[R[j]];face(m,[R[i],R[j],t],cf((a[1]+b[1]+tip[1])/3-c0[1]),o)}face(m,R,C.oc,o)}
function ell(m,c,r,nu,nv,tl,cf,sp){const R=RZ(tl*D),rt=p=>[c[0]+R[0]*p[0]+R[1]*p[1],c[1]+R[4]*p[0]+R[5]*p[1],c[2]+p[2]],U=[],G=[];
 for(let k=0;k<=nv;k++){U.push([]);G.push([]);const ph=k/nv*PI;for(let j=0;j<(k%nv?nu:1);j++){const th=j/nu*2*PI,q=[r[0]*cos(ph),r[1]*sin(ph)*sin(th),r[2]*sin(ph)*cos(th)];U[k][j]=q;G[k][j]=vtx(m,rt(q))}}
 const g=(k,j)=>{const jj=k%nv?j%nu:0;return[G[k][jj],U[k][jj]]};
 for(let k=0;k<nv;k++)for(let j=0;j<nu;j++){const P=[g(k,j),g(k,j+1),g(k+1,j+1),g(k+1,j)],ids=P.map(p=>p[0]).filter((v,i,A)=>v!==A[(i+1)%4]);
  const q=[0,1,2].map(a=>P.reduce((s,p)=>s+p[1][a],0)/4);face(m,ids,cf(q),{sp})}}
function decal(m,c,n,pts,col,o,off){let t1=[n[2],0,-n[0]];if(Math.hypot(t1[0],t1[2])<1e-3)t1=[1,0,0];t1=nrm(t1);
 let t2=[n[1]*t1[2]-n[2]*t1[1],n[2]*t1[0]-n[0]*t1[2],n[0]*t1[1]-n[1]*t1[0]];if(t2[1]>0)t2=t2.map(x=>-x);const f=off||.05;
 face(m,pts.map(p=>vtx(m,[c[0]+t1[0]*p[0]+t2[0]*p[1]+n[0]*f,c[1]+t1[1]*p[0]+t2[1]*p[1]+n[1]*f,c[2]+t1[2]*p[0]+t2[2]*p[1]+n[2]*f])),col,Object.assign({dec:1,out:n},o))}
const disc=(r,n)=>Array.from({length:n},(_,i)=>[r*cos(i/n*2*PI),r*sin(i/n*2*PI)]);
function sq(m,pts,z,col,sg,o){face(m,pts.map(p=>vtx(m,[p[0],p[1],z])),col,Object.assign({dec:1,out:[0,0,sg]},o))}
function line(m,o,t,w,z,col,sg){const dx=t[0]-o[0],dy=t[1]-o[1],l=Math.hypot(dx,dy),px=-dy/l*w,py=dx/l*w;sq(m,[[o[0]+px,o[1]+py],[o[0]-px,o[1]-py],[t[0]-px,t[1]-py],[t[0]+px,t[1]+py]],z,col,sg,{sp:.1})}
// ---------- build geometry ----------
const BP=[1.2,-2.6,0],H=[8.4,-17.2,0],HJ=[H[0]+2.8,H[1]+1.3,0],TH=[-8,-11,0],NECK=[8,-15,0],SN=[3,-12.5,5.9],SF=[3,-12.5,-5.9];
const BC=[0,-10.3,0],BL=9.6,BRY=6.3,BRZ=5.8,TLT=-16*D,bodyR=RZ(TLT),HR=[4.5,4.2,4.0];
const prof=u=>{const f=Math.pow(Math.max(0,1-u*u),.55)*(1+.18*u);return[BRY*f,BRZ*f]};
function zbody(x,y){const dx=x-BC[0],dy=y-BC[1],c=cos(TLT),s=sin(TLT),u=(c*dx+s*dy)/BL;if(Math.abs(u)>=1)return 0;const p=prof(u),q=1-((-s*dx+c*dy)/p[0])**2;return q>0?p[1]*Math.sqrt(q):0}
function surf(c,r,d){const t=1/Math.hypot(d[0]/r[0],d[1]/r[1],d[2]/r[2]),p=[c[0]+d[0]*t,c[1]+d[1]*t,c[2]+d[2]*t];return{p,n:nrm([(p[0]-c[0])/(r[0]*r[0]),(p[1]-c[1])/(r[1]*r[1]),(p[2]-c[2])/(r[2]*r[2])])}}
// lathe along local x, st(k)->{x,y,ry,rz}; poles have ry=0
function lathe(m,N,nu,st,tilt,cen,cf,sp){const R=RZ(tilt),rt=(x,y)=>[cen[0]+R[0]*x+R[1]*y,cen[1]+R[4]*x+R[5]*y],G=[],S=[];
 for(let k=0;k<N;k++){const s=st(k),r=[];S.push(s);if(s.ry<1e-6){const p=rt(s.x,s.y);r.push(vtx(m,[p[0],p[1],0]))}else for(let j=0;j<nu;j++){const th=j/nu*2*PI,p=rt(s.x,s.y+s.ry*sin(th));r.push(vtx(m,[p[0],p[1],s.rz*cos(th)]))}G.push(r)}
 for(let k=0;k<N-1;k++){const a=S[k],b=S[k+1],pc=rt((a.x+b.x)/2,(a.y+b.y)/2),u=(a.x+b.x)/2;for(let j=0;j<nu;j++){const j2=(j+1)%nu,g=(r,i)=>r.length==1?r[0]:r[i],ids=[g(G[k],j),g(G[k],j2),g(G[k+1],j2),g(G[k+1],j)].filter((v,i,A)=>v!==A[(i+1)%4]);
  const tm=(j+.5)/nu*2*PI;face(m,ids,cf(u,sin(tm),cos(tm),(a.k0||0)),{cen:[pc[0],pc[1],0],sp})}}}
function ring(m,c,r,n,ax){return Array.from({length:n},(_,i)=>{const q=i/n*2*PI;return vtx(m,ax=='y'?[c[0]+r*cos(q),c[1],c[2]+r*sin(q)]:[c[0],c[1]+r*cos(q),c[2]+r*sin(q)])})}
function band(m,c,r,h,n,col,o){const A=ring(m,[c[0],c[1]-h,c[2]],r,n,'y'),B=ring(m,[c[0],c[1]+h,c[2]],r,n,'y');o=Object.assign({cen:c},o);for(let i=0;i<n;i++){const j=(i+1)%n;face(m,[A[i],B[i],B[j],A[j]],col,o)}}
// carved feather slat: two ridged halves visible from +z. zf(x,y,h)->z
function feather(m,R,ang,len,wid,zf,h,col,o){const dx=-cos(ang),dy=sin(ang),px=-dy,py=dx,V=(t,s,r)=>{const x=R[0]+dx*len*t+px*wid*s,y=R[1]+dy*len*t+py*wid*s;return vtx(m,[x,y,zf(x,y,h)+(r||0)])};
 const r0=V(0,0,.3),tp=V(1,0,.25),A=[V(0,.42),V(.45,.5,.05),V(.85,.42),V(.97,.2,.1)],B=[V(0,-.42),V(.45,-.5,.05),V(.85,-.42),V(.97,-.2,.1)];
 o=Object.assign({out:[0,0,1]},o);face(m,[r0,A[0],A[1],A[2],A[3],tp],col,o);face(m,[r0,tp,B[3],B[2],B[1],B[0]],col.map(x=>x*.93),o)}
function scal(m,u,th,w,d,col){const p=prof(u),x=BL*u,y=p[0]*sin(th),z=p[1]*cos(th),P=[BC[0]+bodyR[0]*x+bodyR[1]*y,BC[1]+bodyR[4]*x+bodyR[5]*y,z],n0=[u*.35,sin(th),cos(th)],
 n=nrm([bodyR[0]*n0[0]+bodyR[1]*n0[1],bodyR[4]*n0[0]+bodyR[5]*n0[1],n0[2]]),pts=[];
 for(let i=0;i<=4;i++){const xx=-w+i*w/2;pts.push([xx,-d*(1-(xx/w)**2)])}for(let i=4;i>=0;i--){const xx=-w+i*w/2;pts.push([xx,-d*(1-(xx/w)**2)+.45])}
 decal(m,P,n,pts,col,{sp:.05},.05)}
const dyn=[];let WA=[SN[0]-1.8,SN[1]+3.8,SN[2]+1.6];const CP=[-1.4,-3.3],CRL=2.5,WLN=4.6;
function build(){let m,i,k;
 // perch + arm (unchanged geometry)
 m=newM('perch',[0,1.8,0],-20); box(m,[0,1.8,-.9],[15,1.8,4.1],C.wd); cyl(m,[0,1.8,3.2],'x',1.8,15.5,10,C.wd);
 [-11,11].forEach(x=>cyl(m,[x,-.05,-2],'y',.6,.2,6,C.bz,{sp:.9}));
 [[-3.6,-14,-4],[-1.6,-13,3],[.8,-14.5,5],[2.2,-12,-2]].forEach(g=>{for(let s=0;s<2;s++){const x0=g[1]+s*14,x1=x0+(s?g[2]:g[2]-1)+8;line(m,[x0,-.04],[Math.min(14.8,x1),-.04],.12,g[0],C.wdd,1)}});
 m=newM('arm',[.5,0,0],-40);box(m,[.5,0,0],[.5,1.25,1.1],C.wd);
 m=newM('sleeve',[.5,0,0],-39);box(m,[.5,0,0],[.5,1.75,1.6],C.bz,{sp:.8});
 m=newM('pivot',[0,0,0],-38);cyl(m,[0,0,0],'z',2.5,2.2,10,C.bz,{sp:.9});cyl(m,[0,0,2.2],'z',.8,.4,6,C.brd,{sp:.5});
 m=newM('pin',[0,0,0],-38);cyl(m,[0,0,0],'z',.9,2.3,8,C.bz,{sp:.9});
 // legs + toes fixed to the perch
 m=newM('perch',[1.5,-2,0],-1);
 [-1,1].forEach(sg=>{const z=sg*2.6,T=ring(m,[1,-5,z],.75,6,'y'),Bm=ring(m,[1.7,-.5,z],.95,6,'y');
  for(i=0;i<6;i++){const j=(i+1)%6;face(m,[T[i],Bm[i],Bm[j],T[j]],C.wdd,{cen:[1.4,-2.7,z],sp:.15})}
  band(m,[1.35,-2.1,z],1.05,.28,6,C.bz,{sp:.9,cen:[1.35,-2.1,z]});
  [[-30,3.1],[0,3.5],[30,3.1],[180,1.9]].forEach(([a,l])=>{const q=a*D,d=[cos(q),sin(q)],p=[-d[1],d[0]],bx=1.7+d[0]*.5,bz=z+d[1]*.5,
   b0=vtx(m,[bx+p[0]*.6,-1.05,bz+p[1]*.6]),b1=vtx(m,[bx-p[0]*.6,-1.05,bz-p[1]*.6]),c0=vtx(m,[bx+p[0]*.6,-.1,bz+p[1]*.6]),c1=vtx(m,[bx-p[0]*.6,-.1,bz-p[1]*.6]),
   tp=vtx(m,[1.7+d[0]*l,-.12,z+d[1]*l]),o={cen:[1.7,-1,z],sp:.1};
   face(m,[b0,b1,tp],C.wdd,o);face(m,[b0,c0,tp],C.wdd,o);face(m,[b1,c1,tp],C.wdd,o)})});
 // body
 m=newM('bird',BC,0);
 lathe(m,10,16,k=>{const u=-cos(k/9*PI),p=prof(u);return{x:BL*u,y:0,ry:k%9?p[0]:0,rz:p[1]}},TLT,BC,(u,sn,cs)=>sn<-.3?C.br:sn<.1?C.mid:u<-.6?C.mid:u>.35&&sn>.3?C.cr:sn>.55?C.cr:C.mid,.08);
 for(k=0;k<5;k++)for(i=0;i<7;i++){const th=-.15+i*.27+(k&1?.13:0),u=.05+k*.16;scal(m,u+(th>1?-.0:0),th,1.35,.85,[252,222,168])}
 for(k=0;k<3;k++)for(i=0;i<4;i++){const th=-1.35+i*.3+(k&1?.15:0);scal(m,-.15-k*.2+.1,th,1.2,.6,C.brd)}
 [-2.6,2.6].forEach(z=>{box(m,[1.9,-.25,z],[1.7,.25,.9],C.wdd)});
 cyl(m,[BP[0],BP[1],0],'z',.55,4.1,8,C.bz,{sp:.9});
 sq(m,disc(1.05,8).map(p=>[BP[0]+p[0],BP[1]+p[1]]),4.35,C.bz,1,{sp:.9,lx:2});sq(m,disc(.5,6).map(p=>[BP[0]+p[0],BP[1]+p[1]]),4.4,C.bzd,1,{sp:.9,lx:2.5});
 cyl(m,[CP[0],CP[1],0],'z',.45,6.9,6,C.st,{sp:.8,cen:[CP[0],CP[1],0]});
 [SN].forEach(S=>{const pp=p=>[S[0]+p[0],S[1]+p[1]];sq(m,disc(1.5,10).map(pp),S[2]+2.35,C.bz,1,{sp:.9,lx:8});sq(m,disc(.8,8).map(pp),S[2]+2.4,C.bzd,1,{sp:.9,lx:8.5});sq(m,[[-.15,-.7],[.15,-.7],[.15,.7],[-.15,.7]].map(pp),S[2]+2.45,C.bk,1,{sp:.1,lx:9})});
 // dynamic brass crank + steel wire (positions rewritten per frame)
 const dm=newM('bird',BC,0),mk=(n,col,sp,lx)=>{const ids=Array.from({length:n},()=>vtx(dm,[Math.random(),Math.random(),7]));face(dm,ids,col,{dec:1,out:[0,0,1],sp,lx});return ids};
 dyn.m=dm;dyn.arm=mk(4,C.bz,.9,9);dyn.wire=mk(4,C.st,.8,9.5);dyn.h0=mk(8,C.bz,.9,10);dyn.h1=mk(8,C.bz,.9,10);dyn.h2=mk(8,C.bzd,.9,10.5);
 // neck + head
 m=newM('head',[H[0],H[1]+3,0],2);
 {const T=ring(m,[H[0]-.3,H[1]+1.4,0],2.9,10,'y'),B=ring(m,[H[0]-2.2,H[1]+6.0,0],3.0,10,'y');for(i=0;i<10;i++){const j=(i+1)%10;const q=(i+.5)/10*2*PI;face(m,[T[i],B[i],B[j],T[j]],cos(q)>.2?C.crd:cos(q)<-.4?C.br:C.mid,{cen:[H[0]-.6,H[1]+4,0],sp:.08})}}
 m=newM('head',H,3);
 lathe(m,9,14,k=>{const u=-cos(k/8*PI),f=Math.sqrt(Math.max(0,1-u*u));return{x:HR[0]*u,y:0,ry:k%8?HR[1]*f:0,rz:HR[2]*f}},0,H,(u,sn,cs)=>sn<-.35?C.br:sn<.1?(u>.2?C.mid:C.br):u>.35?C.crd:C.mid,.08);
 {const e=surf(H,HR,[.52,-.2,.82]),n=e.n,c=e.p;decal(m,c,n,disc(1.62,12),C.bzd,{sp:.5},.04);decal(m,c,n,disc(1.38,12),C.bk,{sp:.2,lx:.1},.07);decal(m,c,n,disc(1.1,12),C.am,{sp:.7,lx:.2},.1);decal(m,c,n,disc(.62,8),C.bk,{sp:.4,lx:.3},.13);
  decal(m,[c[0],c[1],c[2]],n,disc(.27,6).map(p=>[p[0]-.38,p[1]+.4]),C.wh,{sp:1,lx:.5},.17);decal(m,c,n,disc(.12,5).map(p=>[p[0]+.34,p[1]-.3]),C.wh,{sp:1,lx:.5},.17);
  const h=surf(H,HR,[HJ[0]-H[0],HJ[1]-H[1],3]);decal(m,h.p,h.n,disc(.85,10),C.bzd,{sp:.6,lx:1},.05);decal(m,h.p,h.n,disc(.4,6),C.bzd,{sp:.9,lx:1.5},.09)}
 // beak (upper) and jaw (lower): 3 rings
 const beak=(x0,y0,ry,rz,len,dr,n,cf,cenY)=>{const rs=[[x0,y0,1],[x0+len*.5,y0+dr*.15,.62]],R=rs.map(r=>Array.from({length:n},(_,i)=>{const q=i/n*2*PI;return vtx(m,[r[0],r[1]+ry*r[2]*sin(q),rz*r[2]*cos(q)])})),t=vtx(m,[x0+len,y0+dr,0]),o={cen:[x0+len*.4,cenY,0],sp:.25};
  for(i=0;i<n;i++){const j=(i+1)%n,sn=sin((i+.5)/n*2*PI);face(m,[R[0][i],R[0][j],R[1][j],R[1][i]],cf(sn),o);face(m,[R[1][i],R[1][j],t],cf(sn),o)}};
 m=newM('head',[H[0]+5,H[1]-.3,0],3.6);beak(H[0]+3.3,H[1]-.7,1.2,1.7,5.4,1.1,6,s=>s>.3?C.mo:s<-.3?C.am:C.oc,H[1]-.5);
 {const n=nrm([.1,-.3,.95]);decal(m,[H[0]+5.3,H[1]-.95,1.15],n,disc(.28,6).map(p=>[p[0]*1.4,p[1]]),C.gr,{sp:.1,lx:1},.03)}
 m=newM('jaw',[H[0]+5,H[1]+1.4,0],3.5);beak(H[0]+3.2,H[1]+1.35,.8,1.35,4.4,.3,6,s=>s<-.25?C.mo:C.oc,H[1]+1.4);
 // tail: 7 layered slats fanning from the rivet
 for(k=0;k<7;k++){const c=3-Math.abs(k-3);m=newM('t'+k,[-11.5,-10.5,0],c*.9);
  feather(m,[TH[0]+.2,TH[1],0],(-26+k*7.2)*D,8.6-Math.abs(k-3)*.45,2.7,(x,y,h)=>.2+h*.35,c,k&1?C.brd:C.br,{sp:.08})}
 m=newM('t3',[-11.5,-10.5,0],6);sq(m,disc(.85,8).map(p=>[TH[0]+p[0],TH[1]+p[1]]),1.4,C.bz,1,{sp:.9,lx:1});sq(m,disc(.4,6).map(p=>[TH[0]+p[0],TH[1]+p[1]]),1.45,C.bzd,1,{sp:.9,lx:1.5});
 // wings: 7 separate primaries, secondaries, two covert rows, shoulder cap
 [[SN,1,'n'],[SF,-1,'f']].forEach(([S,sd,id])=>{
  const zf=sd>0?(x,y,h)=>Math.max(zbody(x,y)+.5,2.2)+h*.14:(x,y,h)=>-Math.max(zbody(x,y)+2.2,3.4)+h*.1,LB=sd>0?2:-3,Rt=(dx,dy)=>[S[0]+dx,S[1]+dy,0];
  for(k=0;k<7;k++){m=newM('p'+id+k,[S[0]-6,S[1]+2,S[2]],LB+k*.7);PF.push({n:'p'+id+k,id,k,r:[S[0]-3-.3*k,S[1]+.2+.55*k,S[2]]});
   feather(m,Rt(-3-.3*k,.2+.55*k),(4+8*k)*D,13.6-.7*k,2.6,zf,k,k&1?C.wg:C.brd.map(x=>x*1.2),{sp:.06})}
  m=newM('w'+id,[S[0]-6.5,S[1]+1.5,S[2]],LB);
  for(k=0;k<5;k++)feather(m,Rt(2-k*1.1,1.2),(52+k*6)*D,5.2-k*.3,2.5,zf,8+k,k&1?C.wg:C.mid.map(x=>x*.82),{sp:.06,L:4+k*.6});
  for(k=0;k<6;k++)feather(m,Rt(-.4-k*1.5,-1.3+k*.12),(36+k*4)*D,4.9,2.4,zf,14+k,C.cov,{sp:.06,L:8+k*.6});
  if(sd>0){for(k=0;k<5;k++)feather(m,Rt(-.2-k*1.4,-1.9+k*.1),(42+k*4)*D,3.1,2.1,zf,20+k,C.cov.map(x=>x*.9),{sp:.06,L:12+k*.6});}})
}
const PF=[];
build();
if(FS.length>650)console.warn('bird3d faces',FS.length);
// ---------- render ----------
let G,dark=[16,5,2],LX=-.49,LY=-.686,LZ=.539,HX=-.279,HY=-.391,HZ=.877;
function init(){const defs=el('defs',{},root);el('path',{d:'M138 57 V36 A12 12 0 0 1 162 36 V57 Z'},el('clipPath',{id:'b3clip'},defs));
 const sa={fill:'none',stroke:'rgb(40,15,6)','stroke-opacity':.55,'stroke-width':.25,'stroke-linejoin':'round'};
 G=[el('g',Object.assign({class:'b3back','clip-path':'url(#b3clip)'},sa),root),el('g',Object.assign({class:'b3front'},sa),root)];
 G.pool=G.map(g=>FS.map(()=>{const p=el('path',{fill:'#000',display:'none'},g);p._v=0;return p}));G.used=[0,0];
 FS.forEach(f=>f.it.f=f)}
const vis=[],fr={};
function render(q){if(!G)init();
 const sl=q.slide||0,bow=q.bow||0,bk=q.beak||0,w=q.wings||0,tl=q.tail||0,hd=q.head||0;
 const zc=-31+40*sl,P=[150,70,-30],E=[150,62.5,zc],dy=E[1]-P[1],dz=zc-P[2],len=Math.hypot(dy,dz),u=[0,dy/len,dz/len],nn=[0,-u[2],u[1]],X=[1,0,0];
 const base=mul(T(150,57,zc),RY(25*D)),bird=mul(base,about(RZ(bow*20*D),BP)),head=mul(bird,about(RY(hd*24*D),NECK));
 fr.arm=BAS(u.map(x=>x*len),nn,X,P);fr.sleeve=BAS(u.map(x=>x*Math.min(11,len*.8)),nn,X,P);fr.pivot=BAS(u,nn,X,P);fr.pin=BAS(u,nn,X,E);
 fr.perch=base;fr.bird=bird;fr.head=head;fr.jaw=mul(head,about(RZ(bk*30*D),HJ));
 const wLn=about(mul(RZ(w*45*D),RX(w*22*D)),SN),wLf=about(mul(RZ(w*45*D),RX(-w*22*D)),SF);
 fr.wn=mul(bird,wLn);fr.wf=mul(bird,wLf);const tb=mul(bird,about(RZ(tl*25*D),TH));
 for(const f of PF)fr[f.n]=mul(f.id=='n'?fr.wn:fr.wf,about(RZ(w*(3-f.k)*3.6*D),f.r));
 for(let k=0;k<7;k++)fr['t'+k]=mul(tb,about(RZ(tl*(k-3)*4.5*D),TH));
 {const M=wLn,a=WA,Ax=M[0]*a[0]+M[1]*a[1]+M[2]*a[2]+M[3],Ay=M[4]*a[0]+M[5]*a[1]+M[6]*a[2]+M[7],Az=M[8]*a[0]+M[9]*a[1]+M[10]*a[2]+M[11];
  let ddx=Ax-CP[0],ddy=Ay-CP[1];const dd=Math.hypot(ddx,ddy),d=Math.min(WLN+CRL-.05,Math.max(Math.abs(WLN-CRL)+.05,dd)),ux=ddx/dd,uy=ddy/dd,aa=(CRL*CRL-WLN*WLN+d*d)/(2*d),hh=Math.sqrt(Math.max(0,CRL*CRL-aa*aa)),Qx=CP[0]+aa*ux-uy*hh,Qy=CP[1]+aa*uy+ux*hh,zq=7.5,V=dyn.m.v;
  const rib=(ids,x0,y0,z0,x1,y1,z1,w)=>{const l=Math.hypot(x1-x0,y1-y0)||1,px=-(y1-y0)/l*w,py=(x1-x0)/l*w;V[ids[0]]=[x0+px,y0+py,z0];V[ids[1]]=[x0-px,y0-py,z0];V[ids[2]]=[x1-px,y1-py,z1];V[ids[3]]=[x1+px,y1+py,z1]},
  dsc=(ids,x,y,z,r)=>{for(let i=0;i<8;i++)V[ids[i]]=[x+r*cos(i/8*2*PI),y+r*sin(i/8*2*PI),z]},za=Math.max(zq,Az+.4);
  rib(dyn.arm,CP[0],CP[1],zq-.05,Qx,Qy,zq-.05,.3);rib(dyn.wire,Qx,Qy,zq,Ax,Ay,za,.13);dsc(dyn.h0,CP[0],CP[1],zq+.02,.7);dsc(dyn.h1,Qx,Qy,zq+.04,.45);dsc(dyn.h2,Ax,Ay,za+.04,.5)}
 if(!dyn.ok){dyn.ok=1;for(const f of FS)if(f.m===dyn.m){let n=0,V=dyn.m.v;const I=f.i;for(let i=0;i<I.length;i++){const a=V[I[i]],b=V[I[(i+1)%I.length]];n+=(a[0]-b[0])*(a[1]+b[1])}f.s=n>=0?1:-1}}
 for(const m of meshes){const M=fr[m.f],v=m.v,W=m.w,Pp=m.p;for(let i=0;i<v.length;i++){const a=v[i],x=M[0]*a[0]+M[1]*a[1]+M[2]*a[2]+M[3],y=M[4]*a[0]+M[5]*a[1]+M[6]*a[2]+M[7],z=M[8]*a[0]+M[9]*a[1]+M[10]*a[2]+M[11],s=400/(400-(z-zc));
  W[i*3]=x;W[i*3+1]=y;W[i*3+2]=z;Pp[i*2]=150+(x-150)*s;Pp[i*2+1]=46+(y-46)*s}}
 vis.length=0;
 for(const f of FS){const W=f.m.w,ids=f.i,n=ids.length;let nx=0,ny=0,nz=0,cx=0,cy=0,cz=0;
  for(let i=0;i<n;i++){const a=ids[i]*3,b=ids[(i+1)%n]*3;nx+=(W[a+1]-W[b+1])*(W[a+2]+W[b+2]);ny+=(W[a+2]-W[b+2])*(W[a]+W[b]);nz+=(W[a]-W[b])*(W[a+1]+W[b+1]);cx+=W[a];cy+=W[a+1];cz+=W[a+2]}
  cx/=n;cy/=n;cz/=n;const l=f.s/(Math.hypot(nx,ny,nz)||1);nx*=l;ny*=l;nz*=l;
  if(nx*(150-cx)+ny*(46-cy)+nz*(400-cz)<=0)continue;
  const lam=Math.max(0,nx*LX+ny*LY+nz*LZ),I=.5+.66*lam-.05*ny,hh=nx*HX+ny*HY+nz*HZ,sp=(hh>0?Math.pow(hh,26):0)*f.sp,rim=Math.pow(1-Math.max(0,nz),3)*.1,t=cz<0?Math.min(1,-cz/45)*.75:0,c=f.c;
  const it=f.it;it.col='rgb('+[0,1,2].map(k=>Math.min(255,Math.max(0,((c[k]*I+255*sp+[130,80,40][k]*rim)*(1-t)+dark[k]*t)))|0)+')';it.key=cz+f.L;it.g=cz<0?0:1;vis.push(it)}
 vis.sort((a,b)=>a.key-b.key);const cnt=[0,0];
 for(const it of vis){const f=it.f,p=G.pool[it.g][cnt[it.g]++],Pp=f.m.p,ids=f.i;let d='';
  for(let i=0;i<ids.length;i++)d+=(i?'L':'M')+(Pp[ids[i]*2]*100|0)/100+' '+(Pp[ids[i]*2+1]*100|0)/100;
  p.setAttribute('d',d+'Z');if(p._c!==it.col)p.setAttribute('fill',p._c=it.col);if(p._v!==1){p.removeAttribute('display');p._v=1}
  if(p._n!==f.dec){p.setAttribute('stroke',f.dec?'none':'rgb(40,15,6)');p._n=f.dec}}
 for(let g=0;g<2;g++){for(let i=cnt[g];i<G.used[g];i++){const p=G.pool[g][i];p.setAttribute('display','none');p._v=0}G.used[g]=cnt[g]}
}
return{render,faces:FS.length};
}
