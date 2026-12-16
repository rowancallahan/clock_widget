// mech.js - the machine behind a cuckoo clock bird: 3D -> flat SVG polygon renderer (painter's sort, Lambert).
// API: const M=cuckooMech(svgGroup,{scale}); M.render({lift,slide,bellowsL,bellowsR,door,wings,beak}); M.labels; cuckooTimeline(t)
(function(root){
const PI=Math.PI,D=PI/180,sin=Math.sin,cos=Math.cos,NS='http://www.w3.org/2000/svg';
const clamp=(x,a,b)=>x<a?a:x>b?b:x, nrm=v=>{const l=Math.hypot(v[0],v[1],v[2])||1;return[v[0]/l,v[1]/l,v[2]/l]};
const C={brass:[201,166,64],brassD:[150,118,40],steel:[138,146,156],steelD:[92,100,112],walnut:[92,54,26],walnutD:[62,34,14],walnutL:[124,78,40],
 beech:[190,142,86],beechD:[150,104,58],paper:[233,220,192],pleat:[96,72,44],leather:[112,66,36],dark:[22,10,5],
 br:[140,58,26],mid:[192,124,70],cr:[228,198,142],oc:[216,156,34],mo:[118,30,20],bk:[20,12,10],wh:[252,250,242],wg:[152,70,32],cov:[226,184,120],gr:[52,18,8]};
// ---- matrices (3x4 row-major) ----
const I3=[1,0,0,0,0,1,0,0,0,0,1,0];
const mm=(a,b)=>{const r=new Array(12);for(let i=0;i<3;i++)for(let j=0;j<4;j++)r[i*4+j]=a[i*4]*b[j]+a[i*4+1]*b[4+j]+a[i*4+2]*b[8+j]+(j==3?a[i*4+3]:0);return r};
const Tr=(x,y,z)=>[1,0,0,x,0,1,0,y,0,0,1,z];
const Rz=(a,cx,cy)=>{const c=cos(a),s=sin(a);return[c,-s,0,cx-c*cx+s*cy,s,c,0,cy-s*cx-c*cy,0,0,1,0]};
const Ry=(a,cx,cz)=>{const c=cos(a),s=sin(a);return[c,0,s,cx-c*cx-s*cz,0,1,0,0,-s,0,c,cz+s*cx-c*cz]};
const Rx=(a,cy,cz)=>{const c=cos(a),s=sin(a);return[1,0,0,0,0,c,-s,cy-c*cy+s*cz,0,s,c,cz-s*cy-c*cz]};
const ap=(M,x,y,z)=>[M[0]*x+M[1]*y+M[2]*z+M[3],M[4]*x+M[5]*y+M[6]*z+M[7],M[8]*x+M[9]*y+M[10]*z+M[11]];

function cuckooMech(g,opt){
opt=opt||{};const S=opt.scale||1.6;
const el=(t,a,p)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e};
// ---- camera: three-quarter, orthographic ----
const psi=31*D,ph=20*D,cps=cos(psi),sps=sin(psi),cph=cos(ph),sph=sin(ph);
const RXv=cps,RZv=-sps,UX=-sph*sps,UY=cph,UZ=-sph*cps,CX=cph*sps,CY=sph,CZ=cph*cps,X0=138,Y0=62,Z0=0;
const LV=nrm([-.5,.85,.5]),HV=nrm([LV[0]+CX,LV[1]+CY,LV[2]+CZ]);
// ---- item lists ----
const mk=()=>({a:[],n:0});let cur;
const f1=v=>Math.round(v*10)/10;
function emit(k,d,fill,stroke,sw,cap){const L=cur;let it=L.a[L.n];if(!it)it=L.a[L.n]={};L.n++;it.k=k;it.d=d;it.f=fill;it.s=stroke;it.w=sw;it.c=cap||0}
const STK='rgba(28,12,4,.5)';
function shade(c,nx,ny,nz,sp,dk){let l=nx*LV[0]+ny*LV[1]+nz*LV[2];if(l<0)l=0;const I=.5+.62*l;let s=0;
 if(sp){const h=nx*HV[0]+ny*HV[1]+nz*HV[2];if(h>0)s=Math.pow(h,22)*sp*255}
 return'rgb('+(clamp(c[0]*I+s,0,255)|0)+','+(clamp(c[1]*I+s,0,255)|0)+','+(clamp(c[2]*I+s,0,255)|0)+')'}
// flat poly from world loops (arrays of x,y,z,...). two-sided unless o.n given
const E={};
function poly(loops,c,o){o=o||E;const a=loops[0],n=a.length/3;let nx=0,ny=0,nz=0,cx=0,cy=0,cz=0;
 for(let i=0;i<n;i++){const j=(i+1)%n,ax=a[i*3],ay=a[i*3+1],az=a[i*3+2],bx=a[j*3],by=a[j*3+1],bz=a[j*3+2];nx+=(ay-by)*(az+bz);ny+=(az-bz)*(ax+bx);nz+=(ax-bx)*(ay+by);cx+=ax;cy+=ay;cz+=az}
 const l=Math.hypot(nx,ny,nz)||1;nx/=l;ny/=l;nz/=l;
 if(o.n){nx=o.n[0];ny=o.n[1];nz=o.n[2];if(nx*CX+ny*CY+nz*CZ<=0)return}else if(nx*CX+ny*CY+nz*CZ<0){nx=-nx;ny=-ny;nz=-nz}
 let d='';for(const lp of loops){const m=lp.length/3;for(let i=0;i<m;i++)d+=(i?'L':'M')+f1(S*(RXv*(lp[i*3]-X0)+RZv*(lp[i*3+2]-Z0)))+' '+f1(-S*(UX*(lp[i*3]-X0)+UY*(lp[i*3+1]-Y0)+UZ*(lp[i*3+2]-Z0)));d+='Z'}
 emit((cx*CX+cy*CY+cz*CZ)/n+(o.b||0),d,o.fill||shade(c,nx,ny,nz,o.sp),o.st||STK,o.sw==null?.5:o.sw)}
// polyline / rod (world pts), stroke only
function pline(p,stroke,w,b,cap,fillnone){const n=p.length/3;let d='',k=0;
 for(let i=0;i<n;i++){d+=(i?'L':'M')+f1(S*(RXv*(p[i*3]-X0)+RZv*(p[i*3+2]-Z0)))+' '+f1(-S*(UX*(p[i*3]-X0)+UY*(p[i*3+1]-Y0)+UZ*(p[i*3+2]-Z0)));k+=p[i*3]*CX+p[i*3+1]*CY+p[i*3+2]*CZ}
 emit(k/n+(b||0),d,'none',stroke,w*S,cap||1)}
function rod(a,b,w,c,b0){pline(a.concat(b),'rgb(34,22,14)',w+.9,(b0||0)-.1);const sh=shade(c,.3,.8,.5,.6);pline(a.concat(b),sh,w,b0||0);
 pline([a[0]-w*.18,a[1]+w*.25,a[2],b[0]-w*.18,b[1]+w*.25,b[2]],'rgba(255,255,255,.35)',w*.28,(b0||0)+.05)}
// ---- meshes ----
const newMesh=()=>({v:[],f:[]});
const vv=(m,x,y,z)=>{m.v.push(x,y,z);return m.v.length/3-1};
function ff(m,ids,c,o){o=o||E;const v=m.v;let nx=0,ny=0,nz=0,cx=0,cy=0,cz=0;const n=ids.length;
 for(let i=0;i<n;i++){const a=ids[i]*3,b=ids[(i+1)%n]*3;nx+=(v[a+1]-v[b+1])*(v[a+2]+v[b+2]);ny+=(v[a+2]-v[b+2])*(v[a]+v[b]);nz+=(v[a]-v[b])*(v[a+1]+v[b+1]);cx+=v[a];cy+=v[a+1];cz+=v[a+2]}
 const l=Math.hypot(nx,ny,nz)||1;nx/=l;ny/=l;nz/=l;let out=o.out;if(!out){const q=o.cen||m.cen||[0,0,0];out=[cx/n-q[0],cy/n-q[1],cz/n-q[2]]}
 if(nx*out[0]+ny*out[1]+nz*out[2]<0){nx=-nx;ny=-ny;nz=-nz}
 m.f.push({i:ids,n:[nx,ny,nz],c,sp:o.sp==null?.12:o.sp,b:o.b||0,st:o.st,sw:o.sw,two:o.two,j:1+.07*(((m.f.length*37)%11)/11-.5)})}
function boxM(x0,x1,y0,y1,z0,z1,c,o){const m=newMesh();m.cen=[(x0+x1)/2,(y0+y1)/2,(z0+z1)/2];const V=[];
 for(let i=0;i<8;i++)V.push(vv(m,i&1?x1:x0,i&2?y1:y0,i&4?z1:z0));
 [[0,1,3,2],[4,5,7,6],[0,1,5,4],[2,3,7,6],[0,2,6,4],[1,3,7,5]].forEach(f=>ff(m,f.map(i=>V[i]),c,o));return m}
function extrude(pts,z0,z1,c,o){const m=newMesh(),n=pts.length/2,A=[],B=[];o=o||E;
 for(let i=0;i<n;i++){A.push(vv(m,pts[i*2],pts[i*2+1],z1));B.push(vv(m,pts[i*2],pts[i*2+1],z0))}
 for(let i=0;i<n;i++){const j=(i+1)%n,dx=pts[j*2]-pts[i*2],dy=pts[j*2+1]-pts[i*2+1];ff(m,[A[i],B[i],B[j],A[j]],c,Object.assign({},o,{out:[dy,-dx,0]}))}
 ff(m,A,c,Object.assign({},o,{out:[0,0,1]}));ff(m,B.slice().reverse(),c,Object.assign({},o,{out:[0,0,-1]}));return m}
function cylZ(cx,cy,z0,z1,r,n,c,o){const m=newMesh(),A=[],B=[];m.cen=[cx,cy,(z0+z1)/2];o=o||E;
 for(let i=0;i<n;i++){const q=i/n*2*PI;A.push(vv(m,cx+r*cos(q),cy+r*sin(q),z1));B.push(vv(m,cx+r*cos(q),cy+r*sin(q),z0))}
 for(let i=0;i<n;i++){const j=(i+1)%n;ff(m,[A[i],B[i],B[j],A[j]],c,o)}ff(m,A,c,o);ff(m,B.slice().reverse(),c,o);return m}
function ellip(c,r,nu,nv,cf,sp){const m=newMesh(),R=[];m.cen=c;
 for(let k=0;k<=nv;k++){const a=k/nv*PI,rr=sin(a),x=c[0]+r[0]*cos(a);R.push([]);
  if(k==0||k==nv)R[k].push(vv(m,x,c[1],c[2]));else for(let j=0;j<nu;j++){const t=j/nu*2*PI;R[k].push(vv(m,x,c[1]+r[1]*rr*cos(t),c[2]+r[2]*rr*sin(t)))}}
 for(let k=0;k<nv;k++)for(let j=0;j<nu;j++){const j2=(j+1)%nu;let ids;
  if(k==0)ids=[R[0][0],R[1][j],R[1][j2]];else if(k==nv-1)ids=[R[k][j],R[nv][0],R[k][j2]];else ids=[R[k][j],R[k+1][j],R[k+1][j2],R[k][j2]];
  let cy=0,cz=0;ids.forEach(i=>{cy+=m.v[i*3+1];cz+=m.v[i*3+2]});cy/=ids.length;cz/=ids.length;
  ff(m,ids,cf((cy-c[1])/r[1],(cz-c[2])/r[2]),{sp});}
 return m}
const tv=[],sx=[],sy=[],dp=[];
function drawMesh(m,M,o){M=M||I3;o=o||E;const v=m.v,n=v.length/3;
 for(let i=0;i<n;i++){const x=v[i*3],y=v[i*3+1],z=v[i*3+2],X=M[0]*x+M[1]*y+M[2]*z+M[3],Y=M[4]*x+M[5]*y+M[6]*z+M[7],Z=M[8]*x+M[9]*y+M[10]*z+M[11];
  sx[i]=f1(S*(RXv*(X-X0)+RZv*(Z-Z0)));sy[i]=f1(-S*(UX*(X-X0)+UY*(Y-Y0)+UZ*(Z-Z0)));dp[i]=X*CX+Y*CY+Z*CZ}
 for(const f of m.f){const nl=f.n;let nx=M[0]*nl[0]+M[1]*nl[1]+M[2]*nl[2],ny=M[4]*nl[0]+M[5]*nl[1]+M[6]*nl[2],nz=M[8]*nl[0]+M[9]*nl[1]+M[10]*nl[2];
  let d0=nx*CX+ny*CY+nz*CZ;if(d0<=0){if(!f.two)continue;nx=-nx;ny=-ny;nz=-nz}
  let d='',k=0;const ids=f.i,q=ids.length;for(let i=0;i<q;i++){const id=ids[i];d+=(i?'L':'M')+sx[id]+' '+sy[id];k+=dp[id]}
  const c=f.c,j=f.j;let fill=shade(o.tint?[c[0]*o.tint[0],c[1]*o.tint[1],c[2]*o.tint[2]]:[c[0]*j,c[1]*j,c[2]*j],nx,ny,nz,f.sp);
  emit(k/q+f.b+(o.b||0),d+'Z',fill,f.st||STK,f.sw==null?.5:f.sw)}}
// disc in xy plane (world), optional rotation
function ringPts(cx,cy,z,r,n,a0){const p=[];for(let i=0;i<n;i++){const q=a0+i/n*2*PI;p.push(cx+r*cos(q),cy+r*sin(q),z)}return p}
function gearPts(cx,cy,z,rt,rr,nt,a0,duty){const p=[];for(let i=0;i<nt;i++){const q=a0+i/nt*2*PI,w=2*PI/nt,d=duty||.28;
 [[0,rr],[d*.6,rt],[1-d*1.6,rt],[1-d,rr]].forEach(([t,r])=>{const a=q+t*w*(t==0?1:1);p.push(cx+r*cos(a),cy+r*sin(a),z)})}return p}
// ======================= build static geometry =======================
const BACK=mk(),FRONT=mk(),DYN=mk();
const meshes={};
// --- layout constants ---
const PIV=[2,5],QP=[232,14],YB=36.5,SH=34,ZL=11.5,BARZ=[10,13];
const WC=[30,52],WR=24,PINR=19.5,P2=[4,67];
const A_MAX=7*D;
const BEL=[{n:'R',x0:92,len:40,w:18,xa:126,hi:0},{n:'L',x0:140,len:48,w:22,xa:182,hi:1}];
function buildStatic(){
 // baseboard, back board
 drawMesh(boxM(-14,276,-8,0,-34,34,C.walnut,{sp:.05}));
 drawMesh(boxM(-14,276,0,112,-40,-34,[104,62,30],{sp:.04}));
 // grain on base top and back board
 for(let i=0;i<9;i++){const z=-30+i*7.3;pline([-12,.05,z,276*.3+ (i%3)*40,.05,z+ (i%2?.6:-.6),274,.05,z],'rgba(40,20,8,.28)',.4,.2)}
 for(let i=0;i<10;i++){const y=8+i*14;pline([-12,y,-33.9,100+(i%4)*30,y+(i%2?1.2:-1),-33.9,274,y,-33.9],'rgba(20,8,2,.35)',.5,.2)}
 // movement: back plate, pillars
 drawMesh(boxM(-6,68,12,126,-10,-8,C.brassD,{sp:.5}));
 [[-3.5,16],[64.5,16],[-3.5,122],[64.5,122]].forEach(p=>drawMesh(cylZ(p[0],p[1],-8,16,2.3,8,C.brass,{sp:.6})));
 // brass arbor shoulders + steel pivot bracket rear cheek
 drawMesh(boxM(-1,6,0,11,7,9,C.brassD,{sp:.4}));
 // shelf for bellows, hinge strips
 drawMesh(boxM(84,190,31,34,-34,14,C.walnutL,{sp:.06}));
 drawMesh(boxM(84,190,24,31,-34,-24,C.walnutD,{}));
 BEL.forEach(b=>{drawMesh(boxM(b.x0-1,b.x0+b.len+1,SH,YB,-b.w/2-1,b.w/2+1,C.beechD,{sp:.1}));drawMesh(boxM(b.x0-2.4,b.x0+.6,YB-1,YB+.2,-b.w/2+1,b.w/2-1,C.brass,{sp:.6}));
  const hp=cylZ(b.x0-.8,YB+.4,-b.w/2-1.6,b.w/2+1.6,.9,6,C.steel,{sp:.8});drawMesh(hp)});
 // whistle pipes (hang under shelf)
 const PIPES=[{x0:99,x1:125,y0:11,nm:'cu'},{x0:149,x1:179,y0:5.8,nm:'ckoo'}];
 PIPES.forEach(p=>{const z0=-8,z1=8;drawMesh(boxM(p.x0,p.x1,p.y0,31,z0,z1,C.beech,{sp:.1}));drawMesh(boxM(p.x0-.8,p.x1+.8,p.y0-2.2,p.y0+.4,z0-.8,z1+.8,C.beechD,{}));
  const my=p.y0+7,w=p.x1-p.x0,xa=p.x0+3.5,xb=p.x1-3.5;
  // mouth opening, lower lip (labium) wedge, flue slit
  poly([[xa,my,z1+.04,xb,my,z1+.04,xb,my+7.5,z1+.04,xa,my+7.5,z1+.04]][0]?[[xa,my,z1+.04,xb,my,z1+.04,xb,my+7.5,z1+.04,xa,my+7.5,z1+.04]]:null,C.dark,{n:[0,0,1],b:4,fill:'#160a04'});
  poly([[xa,my,z1+.05,xb,my,z1+.05,xb,my+2.6,z1+.05,xa,my+2.6,z1+.05]],C.beech,{n:[0,0,1],b:4.5,fill:'#a87a48'});
  poly([[xa,my+2.6,z1+.05,xb,my+2.6,z1+.05,xb-.5,my+4.2,z1-1.6,xa+.5,my+4.2,z1-1.6]],[230,186,120],{b:5,fill:'#c89658'});
  poly([[xa+1,my+8.6,z1+.05,xb-1,my+8.6,z1+.05,xb-1,my+9.6,z1+.05,xa+1,my+9.6,z1+.05]],C.dark,{n:[0,0,1],b:4,fill:'#2a1608'});
  // windway block + pipe grain
  for(let k=1;k<4;k++)pline([p.x0+k*w/4.2,p.y0+.5,z1+.03,p.x0+k*w/4.2+.4,29.5,z1+.03],'rgba(90,50,16,.35)',.35,.3)});
 // chamber: far side wall, rear wall, rails
 drawMesh(boxM(190,254,0,98,-16,-13.4,[112,68,34],{sp:.05}));
 drawMesh(boxM(190,193,0,98,-16,15,[100,60,30],{sp:.05}));
 [[-10,0],[10,0]].forEach(r=>drawMesh(boxM(193,252,43.2,45.4,r[0]-1.1,r[0]+1.1,C.brass,{sp:.7})));
 // rail posts on rear wall: brass pads
 // rocking-lever & wing-rocker brackets
 drawMesh(boxM(226,238,0,7,8,10,C.brassD,{sp:.4}));
 drawMesh(boxM(244,256,0,6,8,10,C.brassD,{sp:.4}));
 // door front-wall segments built dynamic (door) ; static jamb and sill
 // ---- front layer ----
 cur=FRONT;
 drawMesh(boxM(-6,-1,12,126,16,18,C.brass,{sp:.7}));drawMesh(boxM(64,68,12,126,16,18,C.brass,{sp:.7}));
 drawMesh(boxM(-6,68,12,21,16,18,C.brass,{sp:.7}));drawMesh(boxM(-6,68,117,126,16,18,C.brass,{sp:.7}));
 [[-3.5,16],[64.5,16],[-3.5,122],[64.5,122]].forEach(p=>{drawMesh(cylZ(p[0],p[1],18,18.8,2.6,8,C.brassD,{sp:.8}));pline([p[0]-1.8,p[1]+.3,18.9,p[0]+1.8,p[1]-.3,18.9],'#3a2a10',.5,1)});
 // engraved arch decoration on plate top bar
 for(let i=0;i<7;i++){const x=6+i*8;pline([x,121.5,18.05,x+3,121.5,18.05],'rgba(70,45,10,.6)',.5,.5)}
 // front pivot cheek and pin head
 drawMesh(boxM(-1,6,0,11,14,16,C.brassD,{sp:.4}));drawMesh(cylZ(PIV[0],PIV[1],16,17.4,1.9,8,C.steel,{sp:.8}));
 // arbor head for wheel
 drawMesh(cylZ(WC[0],WC[1],16,18.6,3,10,C.brassD,{sp:.9}));
 drawMesh(cylZ(P2[0],P2[1],16,18.2,2.2,8,C.brassD,{sp:.9}));
 // chamber front wall pieces w/ arch (upper), front sill
 cur=BACK;
}
// ======================= dynamic meshes =======================
const MB={};
function buildDyn(){
 // main lever (steel) : outline relative to pivot
 const lo=[-4,-2.4, 212,-1.4, 216,0, 212,1.4, 62,2.6, 62,42.7, 47.7,42.7, 46.3,42.0, 46.2,41.2, 46.5,40.4, 47.7,39.7, 58,39.7, 58,2.6, 8,2.8, -4,2.4, -6,0];
 MB.lever=extrude(lo,BARZ[0],BARZ[1],C.steel,{sp:.9});
 MB.leverBoss=cylZ(0,0,BARZ[1],BARZ[1]+.6,4.2,10,C.brass,{sp:.8});
 // rocking lever (L plate) relative to Q
 MB.rock=extrude([-20.4,-1.6, 1.6,-1.6, 1.6,28, -1.6,28, -1.6,1.6, -20.4,1.6],BARZ[0],BARZ[1],C.steel,{sp:.9});
 MB.rockBoss=cylZ(0,0,BARZ[1],BARZ[1]+.6,3.4,10,C.brass,{sp:.8});
 // slide platform & yoke
 MB.plat=boxM(0,34,0,2.6,-13,13,C.walnutL,{sp:.08});
 MB.yoke=extrude([0,0, 6,0, 6,-20, 0,-20],11.8,13.4,C.steel,{sp:.8});
 // top boards for bellows
 BEL.forEach((b,i)=>{MB['top'+b.n]=boxM(0,b.len,0,2.6,-b.w/2,b.w/2,C.beech,{sp:.12});
  MB['hp'+b.n]=boxM(1,5,2.6,3.1,-b.w/2+1.5,-b.w/2+5,C.brass,{sp:.7});
  MB['hq'+b.n]=boxM(1,5,2.6,3.1,b.w/2-5,b.w/2-1.5,C.brass,{sp:.7});
  MB['lug'+b.n]=boxM(b.xa-b.x0-2.5,b.xa-b.x0+2.5,-.2,1.1,b.w/2-.4,BARZ[1]+1.4,C.steel,{sp:.8})});
 // wheel parts
 MB.pin=cylZ(0,0,9,15.4,1.5,6,C.steel,{sp:.9});
 MB.hub=cylZ(0,0,9,10.4,5,12,C.brass,{sp:.8});
 // catches
 MB.pawl=extrude([0,-1, 9,-1, 10,.4, 7.4,1.6, 3,1.6, 0,1],11,13.6,C.steel,{sp:.8});
 // door leaf (arched) hinge at z=0 local, spans +z 0..18, built in xz: outline in (z,y): extrude along x
 {const pts=[];const w=18,y0=0,hh=22,r=9;pts.push(0,0,w,0,w,hh);for(let i=0;i<=8;i++){const q=i/8*PI;pts.push(w/2+ r*cos(q), hh+ r*sin(q)) }pts.push(0,hh);
  // pts are (z,y): build mesh with x thickness
  const m=newMesh(),n=pts.length/2,A=[],B=[];m.cen=[1,15,w/2];for(let i=0;i<n;i++){A.push(vv(m,2,pts[i*2+1],pts[i*2]));B.push(vv(m,0,pts[i*2+1],pts[i*2]))}
  for(let i=0;i<n;i++){const j=(i+1)%n;ff(m,[A[i],B[i],B[j],A[j]],C.walnutL,{out:[0,pts[j*2]-pts[i*2],-(pts[j*2+1]-pts[i*2+1])],sp:.12})}
  ff(m,A,C.walnutL,{out:[1,0,0],sp:.14});ff(m,B.slice().reverse(),C.walnutL,{out:[-1,0,0]});MB.door=m;MB.doorW=w;MB.doorH=hh}
 // bird
 buildBird();
}
function buildBird(){
 const col=(yy,zz)=>yy<-.3?C.cr:yy<.28?C.mid:C.br;
 MB.body=ellip([0,11,0],[12,8.4,7.4],9,6,col,.18);
 MB.head=ellip([12.6,19.2,0],[5.2,5,4.7],8,5,(yy)=>yy<-.2?C.cr:yy<.4?C.mid:C.br,.2);
 MB.beakU=(()=>{const m=newMesh(),c=[17.3,19.4,0];m.cen=[20,19.6,0];const a=vv(m,17.2,20.7,0),b=[vv(m,17.4,20.2,2.2),vv(m,17.4,18.8,1.9),vv(m,17.4,18.8,-1.9),vv(m,17.4,20.2,-2.2)],t=vv(m,26.2,19.2,0);
  for(let i=0;i<4;i++)ff(m,[b[i],b[(i+1)%4],t],i==0?[228,170,40]:C.oc,{sp:.5});ff(m,b,C.mo,{});return m})();
 MB.beakL=(()=>{const m=newMesh();m.cen=[21,18.2,0];const b=[vv(m,17.4,18.8,1.7),vv(m,17.4,17.6,1.4),vv(m,17.4,17.6,-1.4),vv(m,17.4,18.8,-1.7)],t=vv(m,24.2,18.6,0);
  for(let i=0;i<4;i++)ff(m,[b[i],b[(i+1)%4],t],i==2?C.mo:C.oc,{sp:.5});ff(m,b,C.mo,{});return m})();
 // eyes (decals)
 MB.eye=(()=>{const m=newMesh();[1,-1].forEach(s=>{const z=s*4.55,ring=[],pup=[];for(let i=0;i<8;i++){const q=i/8*2*PI;ring.push(vv(m,15.2+1.3*cos(q),20.4+1.3*sin(q),z));}
   ff(m,ring,C.wh,{out:[0,0,s],b:.5,sp:.8});const z2=s*4.6;for(let i=0;i<8;i++){const q=i/8*2*PI;pup.push(vv(m,15.4+.8*cos(q),20.3+.8*sin(q),z2))}ff(m,pup,C.bk,{out:[0,0,s],b:.7,sp:1})});return m})();
 // tail feathers
 MB.tail=(()=>{const m=newMesh();for(let k=-2;k<=2;k++){const a=k*7*D,z=k*.9,pts=[0,-1.6,10,-2.6,19,-1.5,22,0,19,1.7,10,2.5,0,1.6];const c=Math.cos(a),s=Math.sin(a);
  const A=[],B=[],n=pts.length/2;for(let i=0;i<n;i++){const x=-(pts[i*2]*c-pts[i*2+1]*s)-0,y=pts[i*2]*s*-1*0+pts[i*2+1]*c+(-pts[i*2])*Math.sin(a)*.0;
   const xx=-(pts[i*2]*c-pts[i*2+1]*s),yy=-(pts[i*2]*s+pts[i*2+1]*c)*-1*-1*0+(pts[i*2]*s+pts[i*2+1]*c)*0+ (pts[i*2+1]*c+pts[i*2]*s);
   A.push(vv(m,xx,yy,z+.5));B.push(vv(m,xx,yy,z-.5))}
  const col=k%2?C.wg:C.br;
  for(let i=0;i<n;i++){const j=(i+1)%n;ff(m,[A[i],B[i],B[j],A[j]],col,{out:[(m.v[A[i]*3]+m.v[A[j]*3])/2,(m.v[A[i]*3+1]+m.v[A[j]*3+1])/2,0],sp:.15})}
  ff(m,A,col,{out:[0,0,1],sp:.2});ff(m,B.slice().reverse(),col,{out:[0,0,-1],sp:.2});
  // shaft line
 }return m})();
 // wings
 const wp=[2,-1, -2,-4.5, -9,-6, -15,-5.2, -17,-2.4, -13,.6, -7,2.6, -2,4.4, 2,3];
 MB.wing=[1,-1].map(s=>{const m=extrude(wp,s*7.2-.5,s*7.2+.5,C.wg,{sp:.2});
  // covert patch + feather lines as decals on outer face
  const z=s*7.75;const dm=newMesh();ff(dm,[vv(dm,1,2.2,z),vv(dm,-6,3.4,z),vv(dm,-7,-.4,z),vv(dm,.5,-.4,z)],C.cov,{out:[0,0,s],b:.4,sp:.1});
  for(let k=0;k<5;k++){const t=k/4;const a=vv(dm,-3,-1,z),b=vv(dm,-8-6*t,-4.6+4.4*t-0.2,z),c=vv(dm,-8-6*t+.5,-4.6+4.4*t+.3,z);ff(dm,[a,b,c],C.gr,{out:[0,0,s],b:.5,two:1,sw:.3})}
  return[m,dm]});
 MB.leg=null;
}
// ======================= state & render =======================
let st={base:0,mode:1,last:0,phase:0};
const lg=[];let dynG,staticBack,staticFront,labG,pool=[];
function flushStatic(L,parent){const arr=L.a.slice(0,L.n).sort((a,b)=>a.k-b.k);const g2=el('g',{'stroke-linejoin':'round','stroke-linecap':'round'},parent);
 arr.forEach(it=>{const p=el('path',{d:it.d,fill:it.f,stroke:it.s,'stroke-width':it.w},g2);if(it.c==1)p.setAttribute('stroke-linecap','round')});return g2}
const labels=[
 {n:1,name:'Lifting wheel',desc:'Strike-train wheel (driven from the great wheel) carrying eight steel lifting pins; each pin raises the cuckoo lever once per call.',a:[30,76,12],o:[-46,-34]},
 {n:2,name:'Count wheel',desc:'Notched count wheel that stops the strike train after the right number of calls.',a:[36,112,10],o:[-40,-6]},
 {n:3,name:'Strike pinion',desc:'Pinion of the strike train meshing with the lifting wheel.',a:[-3,70,10],o:[-30,-22]},
 {n:4,name:'Cuckoo lever',desc:'Long steel bird lever pivoted on the frame; a pin lifts its hooked finger, its far arms carry the wires.',a:[100,6.5,11.5],o:[-6,34]},
 {n:5,name:'Lifting wire "cu"',desc:'Steel wire from the lever arm that pushes up the small bellows by its lug.',a:[126,22,11.5],o:[-18,26]},
 {n:6,name:'Lifting wire "ckoo"',desc:'Steel wire from the lever arm to the large bellows; passes the second pipe.',a:[182,20,11.5],o:[12,32]},
 {n:7,name:'Bellows "cu"',desc:'Small wooden bellows with pleated paper sides and leather hinge; falls under its own weight and blows the high pipe.',a:[116,42,9],o:[-18,-40]},
 {n:8,name:'Bellows "ckoo"',desc:'Larger bellows over the low pipe; released a moment later, a falling second.',a:[166,44,11],o:[8,-46]},
 {n:9,name:'Pipe "cu"',desc:'Short stopped wooden whistle pipe, high note, with mouth and lower lip.',a:[112,20,8],o:[-26,10]},
 {n:10,name:'Pipe "ckoo"',desc:'Longer stopped pipe a minor third lower.',a:[164,17,8],o:[16,18]},
 {n:11,name:'Rocking lever',desc:'L-shaped bell crank: one arm lifted by the lever, the other pushes the slide forward through a slotted yoke.',a:[232,28,11.5],o:[-20,22]},
 {n:12,name:'Bird slide',desc:'Walnut carriage running on two brass rails, carrying the bird out through the door.',a:[222,46,10],o:[-40,-6]},
 {n:13,name:'Door wire',desc:'Wire from the rocking lever to the door crank; lost motion opens the door before the bird moves.',a:[243,36,3],o:[30,26]},
 {n:14,name:'Wing and beak wire',desc:'Wire rising through the slide to the bird: lifts wings and tail and opens the beak.',a:[234,24,11],o:[30,12]}
];
// ---- label badges ----
function makeLabels(parent){labG=el('g',{'font-family':'Helvetica,Arial,sans-serif','font-weight':'700','font-size':'10','text-anchor':'middle'},parent);
 labels.forEach(l=>{l.g=el('g',{},labG);l.ln=el('line',{stroke:'#f3e4b8','stroke-width':'.9',opacity:.9},l.g);l.dot=el('circle',{r:'1.8',fill:'#f3e4b8',stroke:'#2a160a','stroke-width':'.6'},l.g);
  l.c=el('circle',{r:8,fill:'#1d1008',stroke:'#e8c868','stroke-width':'1.3'},l.g);const t=el('text',{fill:'#f6e6b4','dominant-baseline':'alphabetic'},l.g);t.textContent=l.n;l.t=t})}
function place(l){const w=l.a,px=S*(RXv*(w[0]-X0)+RZv*(w[2]-Z0)),py=-S*(UX*(w[0]-X0)+UY*(w[1]-Y0)+UZ*(w[2]-Z0));
 const cx=px+l.o[0],cy=py+l.o[1],dx=px-cx,dy=py-cy,d=Math.hypot(dx,dy)||1,e=8/d;
 l.ln.setAttribute('x1',f1(cx+dx*e));l.ln.setAttribute('y1',f1(cy+dy*e));l.ln.setAttribute('x2',f1(px));l.ln.setAttribute('y2',f1(py));
 l.dot.setAttribute('cx',f1(px));l.dot.setAttribute('cy',f1(py));l.c.setAttribute('cx',f1(cx));l.c.setAttribute('cy',f1(cy));
 l.t.setAttribute('x',f1(cx));l.t.setAttribute('y',f1(cy+.35*10))}
// ---- init ----
function init(){
 cur=BACK;buildStatic();cur=BACK;buildDyn();
 staticBack=flushStatic(BACK,g);
 dynG=el('g',{'stroke-linejoin':'round','stroke-linecap':'round'},g);
 staticFront=flushStatic(FRONT,g);
 makeLabels(g)}
let inited=false;
// helpers for geometry
const wire=(a,b,w,c,b0)=>rod(a,b,w,c||C.steel,b0);
function spring(a,b,n,r,b0){const p=[];for(let i=0;i<=n;i++){const t=i/n;p.push(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t+(i%2?r:-r)*(i>0&&i<n?1:0),a[2]+(b[2]-a[2])*t)}pline(p,'#3a342c',.55,b0||0)}
function render(p){
 if(!inited){inited=true;init()}
 p=p||{};
 const lift=clamp(p.lift||0,0,1.02),slide=clamp(p.slide||0,0,1.05),bR=clamp(p.bellowsR||0,0,1),bL=clamp(p.bellowsL||0,0,1),door=clamp(p.door||0,0,1.04),wings=clamp(p.wings||0,0,1),beak=clamp(p.beak||0,0,1);
 cur=DYN;cur.n=0;
 // ---- wheel phase (pin advances 45 deg per call: 38% while lifting, rest while lever falls) ----
 const FR=.38;
 if(lift>st.last+1e-4)st.mode=1;else if(lift<st.last-1e-4){if(st.mode==1&&lift<st.last)st.mode=0}
 st.phase=st.mode?lift*FR:FR+(1-lift)*(1-FR);
 if(!st.mode&&lift<=0.0005){st.base=(st.base+1)%8;st.mode=1;st.phase=0}
 st.last=lift;
 const wa=p.wheel!=null?p.wheel:(-24*D+ (st.base+st.phase)*PI/4);
 // gears (flat polygons with back copy for thickness)
 const wz=6,wzf=9;
 {const rot=wa,outerF=gearPts(WC[0],WC[1],wzf,WR,WR-2.2,40,rot,.3),outerB=gearPts(WC[0],WC[1],wz,WR,WR-2.2,40,rot,.3);
  poly([outerB],[110,86,30],{n:[0,0,-1],fill:'rgb(112,88,32)'});
  // rim edge strip approximated by offsetting
  const holes=[];for(let k=0;k<5;k++){const a0=rot+k*2*PI/5+.18,a1=rot+(k+1)*2*PI/5-.18,h=[],hf=[];const r0=7.5,r1=17;
   for(let i=0;i<=6;i++){const a=a0+(a1-a0)*i/6;hf.push(WC[0]+r1*cos(a),WC[1]+r1*sin(a),wzf)}for(let i=6;i>=0;i--){const a=a0+(a1-a0)*i/6;hf.push(WC[0]+r0*cos(a),WC[1]+r0*sin(a),wzf)}holes.push(hf)}
  // side wall of wheel: quads on visible half
  const nS=40;for(let i=0;i<nS;i++){const a=rot+i/nS*2*PI,b=rot+(i+1)/nS*2*PI,mx=cos((a+b)/2),my=sin((a+b)/2);
   if(mx*CX+my*CY<=-0.05&&0)continue;poly([[WC[0]+WR*cos(a),WC[1]+WR*sin(a),wz,WC[0]+WR*cos(b),WC[1]+WR*sin(b),wz,WC[0]+WR*cos(b),WC[1]+WR*sin(b),wzf,WC[0]+WR*cos(a),WC[1]+WR*sin(a),wzf]],C.brassD,{n:[mx,my,0],sp:.6,sw:.2})}
  poly([outerF].concat(holes),C.brass,{n:[0,0,1],sp:.7});
  // hub screw
  const hb=Tr(WC[0],WC[1],0);drawMesh(MB.hub,hb);
  pline([WC[0]+4*cos(wa*2),WC[1]+4*sin(wa*2),10.6,WC[0]-4*cos(wa*2),WC[1]-4*sin(wa*2),10.6],'#2a1c0a',.8,1)}
 // pins
 for(let k=0;k<8;k++){const a=wa+k*PI/4;drawMesh(MB.pin,Tr(WC[0]+PINR*cos(a),WC[1]+PINR*sin(a),0))}
 // count wheel (notched)
 {const cw=[30,100],a0=-wa*.12,pts=[],pf=[];const r=15;for(let i=0;i<14;i++){const q=a0+i/14*2*PI,w=2*PI/14;[[0,r],[.15,r-3],[.5,r-3],[.65,r]].forEach(([t,rr])=>{pts.push(cw[0]+rr*cos(q+t*w),cw[1]+rr*sin(q+t*w),wz+.6)})}
  poly([pts],[120,100,70],{n:[0,0,-1],fill:'rgb(82,66,32)',b:-3});
  const ptf=pts.slice();for(let i=2;i<ptf.length;i+=3)ptf[i]=wzf+.5;
  poly([ptf,ringPts(cw[0],cw[1],wzf+.5,3.2,8,0)],C.steel,{n:[0,0,1],sp:.8,b:.3});
  pline([cw[0],cw[1],wzf+.6,cw[0]+9*cos(a0+.5),cw[1]+9*sin(a0+.5),wzf+.6],'#555',.7,.5)}
 // pinion
 {const rot=-wa*4+.2,pf=gearPts(P2[0],P2[1],wzf,9,6.6,10,rot,.3),pb=gearPts(P2[0],P2[1],wz,9,6.6,10,rot,.3);
  poly([pb],[90,70,28],{n:[0,0,-1],fill:'rgb(92,72,28)'});
  for(let i=0;i<10;i++){const a=rot+i/10*2*PI,b=rot+(i+1)/10*2*PI;poly([[P2[0]+8*cos(a),P2[1]+8*sin(a),wz,P2[0]+8*cos(b),P2[1]+8*sin(b),wz,P2[0]+8*cos(b),P2[1]+8*sin(b),wzf,P2[0]+8*cos(a),P2[1]+8*sin(a),wzf]],C.brassD,{n:[cos(a),sin(a),0],sw:.2})}
  poly([pf,ringPts(P2[0],P2[1],wzf,2.2,8,0)],C.brass,{n:[0,0,1],sp:.7})}
 // ---- main lever ----
 const al=lift*A_MAX,ML=Rz(al,PIV[0],PIV[1]),MLw=mm(ML,Tr(PIV[0],PIV[1],0));
 drawMesh(MB.lever,MLw);
 const tipO=ap(MLw,0,0,0);drawMesh(MB.leverBoss,Tr(PIV[0],PIV[1],0));
 // stripe engraving on lever
 pline([].concat(ap(MLw,70,0,BARZ[1]+.05),ap(MLw,205,0,BARZ[1]+.05)),'rgba(40,40,50,.55)',.35,2);
 // lever arm attach points (top face)
 const aR=ap(MLw,BEL[0].xa-PIV[0],2.8,ZL),aL=ap(MLw,BEL[1].xa-PIV[0],2.8,ZL),aB=ap(MLw,210,2.8,ZL);
 // ---- bellows ----
 const bel=[bR,bL];
 const THMAX=[0,0];
 BEL.forEach((b,i)=>{
  // theta max solves lug contact at lift 1
  if(!b.th){const lugX=b.xa-b.x0;let lo=0,hi=70*D;const target=(()=>{const M1=Rz(A_MAX,PIV[0],PIV[1]);return ap(mm(M1,Tr(PIV[0],PIV[1],0)),b.xa-PIV[0],2.8,ZL)[1]+27.5})();
   for(let k=0;k<30;k++){const m=(lo+hi)/2,y=YB+lugX*Math.sin(m);if(y<target)lo=m;else hi=m}b.th=lo}
  const th=bel[i]*b.th,H=[b.x0,YB,0],Mb=Rz(th,b.x0,YB);
  drawMesh(MB['top'+b.n],mm(Mb,Tr(b.x0,YB,0)));
  drawMesh(MB['hp'+b.n],mm(Mb,Tr(b.x0,YB,0)));drawMesh(MB['hq'+b.n],mm(Mb,Tr(b.x0,YB,0)));
  const lugM=mm(Mb,Tr(b.x0,YB,0));drawMesh(MB['lug'+b.n],lugM);
  // gusset
  const hw=b.w/2,len=b.len,cs=cos(th),sn=sin(th);
  const Bf=[b.x0+len,YB],Tf=[b.x0+len*cs,YB+len*sn],Hh=[b.x0,YB];
  const fold=.58,mx=Hh[0]+((Bf[0]+Tf[0])/2-Hh[0])*fold,my=Hh[1]+((Bf[1]+Tf[1])/2-Hh[1])*fold,zi=hw-3;
  const zs=hw+.1;
  // side panel
  poly([[Hh[0],Hh[1],zs,Bf[0],Bf[1],zs,mx,my,zi,]],C.paper,{sw:.6,st:'rgb(96,72,44)',b:-.2});
  poly([[Hh[0],Hh[1],zs,mx,my,zi,Tf[0],Tf[1],zs]],C.paper,{sw:.6,st:'rgb(96,72,44)',b:-.2});
  for(const f of [.35,.7]){pline([Hh[0]+1,Hh[1]+.4,zs+.02,Bf[0]*f+mx*(1-f)+0,Bf[1]*f+my*(1-f),zi+(zs-zi)*f],'rgba(80,58,30,.45)',.4,.4);pline([Hh[0]+1,Hh[1]+.4,zs+.02,Tf[0]*f+mx*(1-f),Tf[1]*f+my*(1-f),zi+(zs-zi)*f],'rgba(80,58,30,.45)',.4,.4)}
  // pleat lines on side
  pline([Hh[0]+1,Hh[1]+.4,zs+.02,mx,my,zi],'rgba(80,58,30,.7)',.5,.4);
  // front panel pair (two quads)
  poly([[Bf[0],Bf[1],-hw,Bf[0],Bf[1],hw,mx,my,zi,mx,my,-zi]],[222,206,172],{sw:.6,st:'rgb(96,72,44)',b:.4});
  poly([[mx,my,-zi,mx,my,zi,Tf[0],Tf[1],hw,Tf[0],Tf[1],-hw]],[226,212,180],{sw:.6,st:'rgb(96,72,44)',b:.4});
  for(let k=-3;k<=3;k++){const zz=k*hw/3.6;pline([Bf[0],Bf[1],zz,mx,my,zz*(zi/hw)],'rgba(80,58,30,.5)',.4,.9);pline([mx,my,zz*(zi/hw),Tf[0],Tf[1],zz],'rgba(80,58,30,.5)',.4,.9)}
  // leather binding along hinge+front edges
  poly([[Tf[0],Tf[1],zs,Bf[0],Bf[1],zs,Bf[0],Bf[1]-.8,zs,Tf[0],Tf[1]-.8,zs]],C.leather,{b:.5,sw:.2});
  // rod
  const a=i?aL:aR,top=[a[0],a[1]+27.6,a[2]];
  // collar + rod
  wire([a[0],a[1]-.5,a[2]],top.slice(),1.0,C.steel,.8);
  drawMesh(MB['cup'+b.n]||(MB['cup'+b.n]=boxM(-2.4,2.4,0,1.3,-1.3,1.3,C.brass,{sp:.7})),Tr(top[0],top[1]-1.2,top[2]),{b:1})});
 // ---- catches ----
 {const hold=clamp((bL-lift)*8,0,1)*clamp(bR*12,0,1);const a=-hold*0+(1-hold)*-42*D; // closed over L lug when hold
  drawMesh(MB.pawl,mm(Rz(a,152,34.5),Tr(152,34.5,0)));rod([152,34.5,12.2],[152,31,12.2],2,C.brassD,.5);drawMesh(cylZ(152,34.5,13.6,14.6,1.4,6,C.brass,{sp:.8}))}
 // ---- rocking lever & slide ----
 const s=slide*24,th2=Math.asin(clamp(s/28,0,1));
 const MR=mm(Rz(-th2,QP[0],QP[1]),Tr(QP[0],QP[1],0));drawMesh(MB.rock,MR);drawMesh(MB.rockBoss,Tr(QP[0],QP[1],0));
 const Aend=ap(MR,-19,0,ZL),pin=ap(MR,0,28,ZL);
 // telescopic link from lever end to A arm
 {const d=[Aend[0]-aB[0],Aend[1]-aB[1]],L=Math.hypot(d[0],d[1]),u=[d[0]/L,d[1]/L];
  const mid=[aB[0]+u[0]*Math.min(9,L*.5),aB[1]+u[1]*Math.min(9,L*.5),ZL];
  wire(aB,Aend,1.1,C.steel,.8);pline(aB.concat(mid),'rgb(70,60,40)',2.4,.9);pline(aB.concat(mid),C.brass.map(v=>v|0).join(',').replace(/^/,'rgb(').concat(')'),1.6,1)}
 drawMesh(cylZ(Aend[0],Aend[1],BARZ[1],BARZ[1]+1,1.2,6,C.brass,{sp:.8}));
 // slide platform
 const px=204+s;drawMesh(MB.plat,Tr(px,45.4,0));
 // slot window in platform for wing wire
 poly([[231.5,48.1,-1.6,232.7,48.1,-1.6,232.7,48.1,1.6,231.5,48.1,1.6]],C.dark,{n:[0,1,0],fill:'#120804',b:.3});
 // yoke with slot, pin in slot
 drawMesh(MB.yoke,Tr(pin[0]-3,45.4,0));
 poly([[pin[0]-.9,28,13.5,pin[0]+.9,28,13.5,pin[0]+.9,44,13.5,pin[0]-.9,44,13.5]],C.dark,{n:[0,0,1],fill:'#1a1a1c',b:.2});
 drawMesh(cylZ(pin[0],pin[1],BARZ[0],BARZ[1]+1.6,1.1,6,C.brass,{sp:.8}));
 // return spring on rocking lever
 {const a=ap(MR,-14,0,ZL+1.6);spring([a[0],a[1],ZL+1.6],[a[0]+0,2,ZL+1.6],10,1.1,.7);drawMesh(cylZ(a[0],2,BARZ[1],BARZ[1]+1,1,6,C.steelD,{}))}
 // bird latch pawl
 {const lat=clamp((slide-.5)*3,0,1)*clamp((.7-lift)*6,0,1);const ang=-18*D+(1-lat)*-50*D;const lx=Aend[0]+14,ly=Aend[1]+9;drawMesh(MB.pawl,mm(Rz(ang,lx,ly),Tr(lx,ly,0)),{tint:[.85,.9,.95]});rod([lx,ly,12.2],[lx,0,12.2],2.2,C.brassD,.5);drawMesh(cylZ(lx,ly,13.6,14.6,1.4,6,C.brass,{sp:.8}))}
 // ---- door (front wall with arch, hinge z=-9.5) ----
 {const xw=250,zh=-9.5,dr=door*100*D;
  // fixed jamb/wall: left & right of arch, above, as polygons in front face (+x face)
  const wallx=xw+3;
  drawMesh(boxM(xw,xw+3,44,98,-16,zh-.2,[164,108,60],{sp:.1}));drawMesh(boxM(xw,xw+3,44,46,zh,10,[164,108,60],{sp:.1}));
  
  // arch top block
  {const pts=[];const zc=0.5,r=9.8;pts.push(-14,0);}
  drawMesh(boxM(xw,xw+3,78,98,-16,10,[164,108,60],{sp:.1}));
  // arch infill corners (dark cutout look): decal behind door = dark interior
  poly([[xw+3.05,46,zh,xw+3.05,46,zh+19,xw+3.05,68,zh+19,xw+3.05,68,zh]],C.dark,{n:[1,0,0],fill:'#140a05',b:-.5});
  {const tr=[];tr.push(xw+3.1,46,-9.6);tr.push(xw+3.1,68,-9.6);for(let i=1;i<=8;i++){const q=i/8*PI;tr.push(xw+3.1,68+9.6*sin(q),-9.6*cos(q))}tr.push(xw+3.1,46,9.6);pline(tr,'#c9a640',1.1,-2)}
  drawMesh(MB.door,mm(Ry(dr,xw+3,zh),Tr(xw+3,46,zh)),{b:.3});
  // door crank arm (below leaf, rotating with it)
  const Mg=mm(Ry(dr,xw+3,zh),Tr(xw+3,0,zh));const c0=ap(Mg,0,44.6,0),c1=ap(Mg,-12,44.6,0);
  wire(c0,c1,1.5,C.steel,.4);
  // door wire to rocking lever mid-arm
  const bm=ap(MR,0,22,ZL);const mid=[(c1[0]+bm[0])/2,(c1[1]+bm[1])/2-3,(c1[2]+bm[2])/2];
  pline(c1.concat(mid,bm),'rgb(150,120,40)',.9,.6);drawMesh(cylZ(bm[0],bm[1],BARZ[0],BARZ[1]+1.8,1,6,C.brass,{sp:.8}))}
 // ---- bird ----
 {const bx=222+s,by=48+.6;const Mbd=Tr(bx,by,0);
  // legs
  [[-1],[1]].forEach(([sg])=>{const z=sg*3.2;rod([bx+1,by+3.6,z],[bx+1.5,by,z],1.3,C.bk,.5);rod([bx+1.5,by+.4,z],[bx+5.5,by+.4,z],.9,C.bk,.5);rod([bx+1.5,by+.4,z],[bx-1.5,by+.4,z],.9,C.bk,.5)});
  // rocker / wing wire up into belly
  const wr=wings>beak?wings:beak;
  const wroc=Rz(wr*22*D,250,8.5);drawMesh(MB.pawl,mm(wroc,Tr(235,8.5,0)).map((v,i)=>v),{tint:[.9,.95,1]});
  const tip=ap(wroc,235+0,8.5,ZL);
  const wt=[234,48.4+wr*5.5,ZL];
  const ws=ap(mm(wroc,Tr(0,0,0)),234,8.5,ZL);
  wire([ws[0],ws[1]+.5,ZL],[234,by+9+wr*5.5,ZL-9],1.0,C.brass,.6);
  // bird parts
  drawMesh(MB.body,Mbd);
  const jawM=mm(Mbd,Rz(-beak*30*D,17.3,18.7)),tl=mm(Mbd,Rz(wings*20*D,-10,12));
  drawMesh(MB.head,Mbd);drawMesh(MB.eye,Mbd);drawMesh(MB.beakU,Mbd);drawMesh(MB.beakL,jawM);
  drawMesh(MB.tail,mm(tl,Tr(-10.5,12.5,0)),{});
  [0,1].forEach(k=>{const sg=k?-1:1,w=wings;const WM=mm(Mbd,mm(Rx(-sg*w*38*D,14,0),Rz(w*26*D,3,15)));
   drawMesh(MB.wing[k][0],mm(WM,Tr(3,15,0)));drawMesh(MB.wing[k][1],mm(WM,Tr(3,15,0)),{b:.2})})}
 // ---- sort & write ----
 const L=DYN,arr=L.a;const ord=arr.slice(0,L.n);ord.sort((a,b)=>a.k-b.k);
 for(let i=0;i<ord.length;i++){const it=ord[i];let pe=pool[i];if(!pe){pe=pool[i]=el('path',{},dynG);pe._d=pe._f=pe._s=pe._w=null;pe._v=1}
  if(pe._d!==it.d)pe.setAttribute('d',pe._d=it.d);if(pe._f!==it.f)pe.setAttribute('fill',pe._f=it.f);if(pe._s!==it.s)pe.setAttribute('stroke',pe._s=it.s);if(pe._w!==it.w)pe.setAttribute('stroke-width',pe._w=it.w);
  if(!pe._v){pe.removeAttribute('display');pe._v=1}}
 for(let i=ord.length;i<pool.length;i++)if(pool[i]._v){pool[i].setAttribute('display','none');pool[i]._v=0}
 labels.forEach(place);
}
return{render,labels:labels.map(l=>({n:l.n,name:l.name,desc:l.desc})),count:()=>DYN.n};
}
// ======================= timeline =======================
const ease=x=>x<=0?0:x>=1?1:x*x*(3-2*x),eio=x=>x<=0?0:x>=1?1:.5-.5*Math.cos(PI*x);
const seg=(t,a,b)=>eio((t-a)/(b-a));
function bounce(u,amp,w,k){return u<=0?0:amp*Math.exp(-k*u)*Math.sin(w*u)}
function cuckooTimeline(t){
 // door: cam opens 0.00-0.20, spring-closes 1.50-1.60 with a tiny rebound
 let door=seg(t,0,.2)*(1-seg(t,1.5,1.58));door+=Math.max(0,bounce(t-1.58,.05,38,22))*(t>1.58?1:0);
 // lever: cam rise 0.04-0.36, hold, drops (accelerating) 0.62-0.69
 let lift=seg(t,.04,.36);{const u=(t-.62)/.07;if(u>0)lift=u>=1?0:1-u*u}
 lift=Math.max(0,lift+(t>.69?Math.max(0,bounce(t-.69,.03,60,30)):0));
 // slide: cam out 0.20-0.52 (overshoot at stop), in 1.34-1.50 (settles with small rebound)
 let slide=seg(t,.2,.52)*(1-seg(t,1.34,1.5));if(t>.52&&t<1.3)slide=1+bounce(t-.52,.035,40,16);if(t>1.5)slide=Math.max(0,bounce(t-1.5,.04,45,24));
 // bellows: pushed up with the lever, then falling under own weight
 const rise=Math.min(1,seg(t,.04,.36));
 const fall=(t0,d)=>{const u=(t-t0)/d;return u<=0?1:u>=1?0:1-u*u};
 let bR=t<.62?rise:fall(.64,.30),bL=t<.96?rise:fall(.96,.42);
 bR=Math.max(0,bR+(t>.94?Math.max(0,bounce(t-.94,.04,50,28)):0));bL=Math.max(0,bL+(t>1.38?Math.max(0,bounce(t-1.38,.05,40,24)):0));
 // wings & beak: snap open at "cu", dip, again for "ckoo"
 const call1=seg(t,.64,.70)*(1-seg(t,.90,.95)),call2=seg(t,.98,1.03)*(1-seg(t,1.36,1.41));
 const beak=Math.max(call1,call2),wings=Math.max(call1,call2*.9);
 return{lift:clamp(lift,0,1),slide:clamp(slide,0,1.05),bellowsL:clamp(bL,0,1),bellowsR:clamp(bR,0,1),door:clamp(door,0,1.04),wings,beak};
}
root.cuckooMech=cuckooMech;root.cuckooTimeline=cuckooTimeline;
if(typeof module!=='undefined')module.exports={cuckooMech,cuckooTimeline};
})(typeof window!=='undefined'?window:globalThis);
