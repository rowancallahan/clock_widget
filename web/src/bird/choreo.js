// Mechanical cuckoo choreography. cuckooPose(t,count) -> {slide,bow,beak,wings,tail,head,doorL,doorR,note}
(function(G){
const CALL=1.1, LATCH=.10, DOOR0=.30, DOORT=[.50,.56], SLIDE0=.95, SLIDET=.60, CALL0=SLIDE0+SLIDET+.35,
 HOLD=.25, RETRT=.55, CLOSE0=.30, CLOSET=[.42,.46];
const cl=(x,a,b)=>x<a?a:x>b?b:x;
// damped single-overshoot spring step (zeta<1), 0->1
function spring(s,wn,z){if(s<=0)return 0;const wd=wn*Math.sqrt(1-z*z);return 1-Math.exp(-z*wn*s)*(Math.cos(wd*s)+z/Math.sqrt(1-z*z)*Math.sin(wd*s))}
// bouncing off a hard stop: displacement away from the stop, arriving with speed vin; restitution e; first rebound height amp (sets g)
function rebound(s,vin,e,amp){if(s<=0)return 0;let v=vin*e;const g=v*v/(2*amp);while(v>1e-3){const T=2*v/g;if(s<T)return v*s-.5*g*s*s;s-=T;v*=e}return 0}
// cam rise: fast ease-out
const camUp=(s,T)=>{const x=cl(s/T,0,1);return 1-(1-x)*(1-x)*(1-x)};
// gravity fall 1->0 over Tf then bounces (e), g=2/Tf^2
function fall(s,Tf,e){if(s<=0)return 1;if(s<Tf){const x=s/Tf;return 1-x*x}return rebound(s-Tf,2/Tf,e,e*e)}
// piecewise spring keyframes [[time,target],...]
function keys(t,k,wn,z,lo,hi,v0){let prev=v0||0,cur=v0||0;for(let i=0;i<k.length;i++){if(t<k[i][0])break;prev=cur;cur=k[i][1];var tk=k[i][0]}
 if(cur===prev&&tk===undefined)return cur;return cl(prev+(cur-prev)*spring(t-tk,wn,z),lo,hi)}
function duration(n){return CALL0+n*CALL-(CALL-.85)+HOLD+RETRT+CLOSE0+CLOSET[1]+.35}
function slideAt(t,n){
 const tr=CALL0+n*CALL-(CALL-.85)+HOLD; // retract start
 if(t<SLIDE0)return 0;
 if(t<tr){const s=t-SLIDE0;if(s<SLIDET){const x=s/SLIDET;return Math.pow(x,1.7)}return 1-rebound(s-SLIDET,1.7/SLIDET,.3,.035)}
 const s=t-tr;if(s<0)return 1;
 // lever pulled back: slow start (spring pulls), then accelerates and slams against the back stop
 if(s<RETRT){const x=s/RETRT;return 1-Math.pow(x,1.6)}
 return rebound(s-RETRT,1.6/RETRT,.25,.02)}
function doorAt(t,i,n){
 const o0=DOOR0+i*.04,T=DOORT[i],tr=CALL0+n*CALL-(CALL-.85)+HOLD+RETRT-.12,c0=tr+i*.05,CT=CLOSET[i];
 if(t<LATCH)return 0;
 if(t<LATCH+.05)return .018; // latch tick
 if(t<o0)return 0;
 if(t<o0+T)return Math.pow((t-o0)/T,1.7)*.985+.0*0; // spring-driven swing
 if(t<c0){const s=t-o0-T;return cl(.985+.015*Math.min(1,s*30),0,1)-rebound(s,1.7/T,.33,.045)}
 const s=t-c0;if(s<CT){return 1-Math.pow(Math.max(0,s)/CT,1.9)*1}
 return rebound(s-CT,1.9/CT,.2,.03)}
function cuckooPose(t,count){
 const n=Math.max(1,Math.min(12,count|0)),P={slide:0,bow:0,beak:0,wings:0,tail:0,head:0,doorL:0,doorR:0,note:null};
 P.doorL=doorAt(t,0,n);P.doorR=doorAt(t,1,n);P.slide=cl(slideAt(t,n),0,1);
 // inertia of the lever on body & tail (finite-difference acceleration, smoothed)
 const h=.05,acc=(slideAt(t+h,n)-2*slideAt(t,n)+slideAt(t-h,n))/(h*h);
 let bow=cl(-acc*.012,-.12,.12),tail=cl(acc*.004,0,.15);
 const rel=t-CALL0,tEnd=CALL0+n*CALL-(CALL-.85);
 let i=Math.floor(rel/CALL),s=rel-i*CALL,headT=[];
 if(rel>=0&&t<tEnd+.02&&i<n){
  // cu: cam rise at s=0; koo: release at .38
  const up=camUp(s,.11),dn=s<.38?1:fall(s-.38,.17,.3),dnT=s<.38?1:fall(s-.41,.22,.22);
  const cam=s<.38?up:dn,tcam=s<.41?camUp(s-.03,.12):dnT;
  P.wings=cl(cam*(1-.04),0,1);P.tail=Math.max(tail,cl(tcam*.9,0,1));
  bow=bow+cam*.55+(s<.38?0:0);
  P.beak=keys(s,[[0,1],[.30,0],[.42,.62],[.80,0]],65,.55,0,1.12,0);
  P.note=s>=0&&s<.30?'cu':(s>=.42&&s<.80?'koo':null);
 }else{P.tail=tail}
 // head: steps to alternating sides at each cu, back to centre when retracting
 const hk=[];for(let k=0;k<n;k++)hk.push([CALL0+k*CALL,(k&1?-1:1)*.22]);hk.push([tEnd+HOLD*.5,0]);
 P.head=keys(t,hk,45,.6,-1,1,0);
 P.bow=bow;return P}
G.cuckooPose=cuckooPose;G.cuckooDuration=duration;
})(typeof window!=='undefined'?window:globalThis);
