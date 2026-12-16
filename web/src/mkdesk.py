import sys
s=open(sys.argv[1]).read();ical=open(sys.argv[2]).read()
def R(a,b):
    global s; assert s.count(a)==1,a; s=s.replace(a,b)
head='''<!-- Standalone desktop clock (no Claude). Views: #tower, #clock, #movement. Calendar: open with #setup once, or add ?ical=<encoded iCal link>.
     If the browser blocks the iCal download, put events.js beside this file, refreshed by a scheduled job on the Mac, e.g. every 10 min:
       curl -s "$ICAL" | python3 -c 'import json,sys;print("window.ICS="+json.dumps(sys.stdin.read())+";")' > events.js -->
<script>window.claude={use:async()=>null};document.documentElement.dataset.part=new URLSearchParams(location.search).get('part')||'train';</script>
<style>.tabs,#prev,#next{display:none!important}.next{display:none!important}body.hascal .next{display:block!important}.pager{overflow:hidden!important}
/* wallpaper: calm tan room, the clock kept clear of the menu bar (--top) and Dock (--bot), which the Mac app sets */
:root{--wall:#bfa685!important}
body{background:radial-gradient(ellipse 70% 85% at 50% 45%,#d3bf9f,#bfa685 60%,#a58c6b)!important}
body::before{content:"";position:fixed;inset:0;pointer-events:none;background:repeating-linear-gradient(90deg,rgb(255 255 255/.05) 0 2px,transparent 2px 34px)}
.view{padding:calc(var(--top,0px) + 3vh) 12px calc(var(--bot,0px) + 3vh)!important}
.solo{min-height:0!important;height:100%}
.solo .clock.tower{height:calc(100dvh - var(--top,0px) - var(--bot,0px) - 6vh)!important}
.solo .clock:not(.tower){height:calc(100dvh - var(--top,0px) - var(--bot,0px) - 6vh)!important}
/* movement screen as wallpaper: no text or number badges, one drawing at a time (?part=train|dial|cal|cuckoo), centred and fitted */
.mvinfo,.badge,.cap,.mvwrap text[font-style=italic],.mvwrap text[data-c=clock],.cukbox g[font-family*=Helvetica]{display:none!important}
[data-name=movement] .mvwrap{max-width:none!important;height:100%;display:flex;align-items:center;justify-content:center}
[data-name=movement] .mvcol{display:contents!important}
.mvbox,.dialbox,.calbox,.cukbox{display:none;--h:calc(100dvh - var(--top,0px) - var(--bot,0px) - 6vh)}
html[data-part=train] .mvbox{display:block;width:min(94vw,calc(var(--h)*300/704))!important;max-width:none!important}
html[data-part=dial] .dialbox{display:block;width:min(94vw,calc(var(--h)*300/312))}
html[data-part=cal] .calbox{display:block;width:min(94vw,calc(var(--h)*240/216))}
html[data-part=cuckoo] .cukbox{display:block;width:min(94vw,calc(var(--h)*564/366))}
.setup{position:fixed;inset:auto 20px 20px 20px;max-width:680px;margin:auto;background:#f6eedd;color:#2a1d10;border-radius:14px;padding:16px 18px;font:15px Georgia,serif;box-shadow:0 10px 30px rgba(0,0,0,.4);z-index:9}
.setup input{width:100%;box-sizing:border-box;font:14px ui-monospace,monospace;padding:8px;margin:6px 0}.setup button{font:700 15px Georgia,serif;padding:8px 16px;border-radius:999px;border:0;background:#3a1709;color:#f6eedd}.setup code{word-break:break-all;font-size:12px}</style>
'''
i=s.index('<script>');s=s[:i]+head+s[i:]
R("if(!mcpNs){txt('calnote','Calendar connector unavailable in this view.');return}","if(!mcpNs){icalStart();return}")
R("/* ================= calendar: refreshed every 2 minutes and on return ================= */",ical+"\n/* ================= calendar: refreshed every 2 minutes and on return ================= */")
open(sys.argv[3],'w').write(s)
