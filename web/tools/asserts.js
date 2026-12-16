const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:390,height:844}});
let n=0;p.on('pageerror',e=>{n++;console.log('ERR',e.message)});p.on('console',m=>{if(m.type()==='assert'||m.type()==='error'){n++;console.log('CONSOLE',m.text().slice(0,160))}});
await p.addInitScript(()=>{window.claude={use:async()=>({watchTool(){return ()=>{}},collection:()=>({onSnapshot(){}}),doc:()=>({onSnapshot(){}})})}});
for(const h of ['tower','clock','movement','schedule','both']){await p.goto('file://'+process.argv[2]+'#'+h);await p.waitForTimeout(900)}
const el=await p.$('.dialbox');await el.scrollIntoViewIfNeeded();await p.waitForTimeout(300);await el.screenshot({path:'dial.png'});
console.log('asserts/errors:',n);await b.close()})();
