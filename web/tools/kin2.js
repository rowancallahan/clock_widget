const f2=x=>+x.toFixed(2);const clocks=[];
eval(require('fs').readFileSync(__dirname+'/../src/sim.js','utf8')+';globalThis.S={solve,G,AR,MESH,SAME}');
const T=2*Math.PI,sv=a=>S.solve(S.G,S.AR,S.MESH,S.SAME,'centre',a);
const A0=sv(0),A1=sv(T/60),H=sv(T);
console.log('escape turns per minute',((A1.e-A0.e)/T).toFixed(4),'| hour wheel per centre turn',((H.h-A0.h)/T).toFixed(5),'| great wheel per centre turn',((H.g-A0.g)/T).toFixed(5));
let worst=0;for(const a of [0,.37,1.9,4.2]){const A=sv(a);for(const[d,n]of S.MESH){const p1=S.AR[S.G[d][0]],p2=S.AR[S.G[n][0]],th=Math.atan2(p2[1]-p1[1],p2[0]-p1[0]);
const f=x=>((x%1)+1)%1,u=f((th-A[S.SAME[d]])*S.G[d][1]/T),v=f((th+Math.PI-A[S.SAME[n]])*S.G[n][1]/T);worst=Math.max(worst,Math.abs(f(u+v)-.5))}}
console.log('worst mesh phase error (teeth)',worst.toExponential(2));
