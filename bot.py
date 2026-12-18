#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, time, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT=int(os.environ.get("PORT","10000"))
ROOT=Path(os.environ.get("DATA_DIR","."))
ROOT.mkdir(parents=True,exist_ok=True)
FILES={"1m":ROOT/"results_1m.json","30s":ROOT/"results_30s.json"}
DATA={"1m":[],"30s":[]}
LOCK=threading.RLock()

def save(tf):
    FILES[tf].write_text(json.dumps({"results":DATA[tf]},ensure_ascii=False),encoding="utf-8")

def load():
    for tf,p in FILES.items():
        try:
            raw=json.loads(p.read_text(encoding="utf-8"))
            for x in (raw.get("results",[]) if isinstance(raw,dict) else raw):
                v=x.get("digit",x.get("result")) if isinstance(x,dict) else x
                if str(v).isdigit() and 0<=int(v)<=9:
                    DATA[tf].append({"digit":int(v),"period":str(x.get("period","")) if isinstance(x,dict) else ""})
        except (OSError,ValueError,TypeError): pass
    old=ROOT/"results.json"
    if not DATA["1m"] and old.exists():
        try:
            raw=json.loads(old.read_text(encoding="utf-8"))
            for x in (raw.get("results",[]) if isinstance(raw,dict) else raw):
                v=x.get("digit",x.get("result")) if isinstance(x,dict) else x
                if str(v).isdigit() and 0<=int(v)<=9: DATA["1m"].append({"digit":int(v),"period":""})
            save("1m")
        except (OSError,ValueError,TypeError): pass

def analyze(tf):
    ds=[x["digit"] for x in DATA[tf]]; n=len(ds)
    if n<5: return {"signal":"WAIT","confidence":50,"big":50,"small":50,"agreement":0,"sensors":0,"count":n,"note":f"আরও {5-n}টি ফলাফল প্রয়োজন"}
    hist=(sum(v>=5 for v in ds)+2)/(n+4)
    recent=ds[-20:]; rec=(sum(v>=5 for v in recent)+1)/(len(recent)+2)
    last="BIG" if ds[-1]>=5 else "SMALL"
    seq=[b for a,b in zip(ds[:-1],ds[1:]) if ("BIG" if a>=5 else "SMALL")==last]
    markov=(sum(v>=5 for v in seq)+1)/(len(seq)+2)
    votes=[]
    for i in range(100):
        wr=.25+(i%10)*.05; wm=.15+((i//10)%5)*.04
        votes.append((1-wr-wm)*hist+wr*rec+wm*markov>=.5)
    big=.42*hist+.38*rec+.20*markov
    bp,sp=round(big*100,1),round((1-big)*100,1)
    agree=max(sum(votes),100-sum(votes))
    sig="BIG" if sum(votes)>50 else "SMALL" if sum(votes)<50 else "WAIT"
    if abs(bp-sp)<6 or agree<58: sig="WAIT"
    return {"signal":sig,"confidence":round(max(bp,sp)),"big":bp,"small":sp,"agreement":agree,"sensors":100,"count":n,"note":"পরিসংখ্যানভিত্তিক অনুমান; নিশ্চিত ফল নয়"}

def state():
    with LOCK:
        return {"running":True,"engine":"HEZY AI ULTRA V5.1","count_1m":len(DATA["1m"]),"count_30s":len(DATA["30s"]),
          "results_1m":DATA["1m"][-30:],"results_30s":DATA["30s"][-30:],
          "signal_1m":analyze("1m"),"signal_30s":analyze("30s"),
          "auto_scan":True,"auto_analysis":True,"note":"ফলাফল হাতে যোগ করতে হবে; লাইভ Wingo feed নেই।"}

HTML = """<!doctype html><html lang="bn"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HEZY AI ULTRA V5.1</title>
<style>
*{box-sizing:border-box}body{margin:0;padding:16px;background:#07111f;color:#eef5ff;font-family:Arial}.wrap{max-width:850px;margin:auto}header{text-align:center;padding:15px}h1{color:#54d6ff;margin:0}.sub,.info{color:#9bb0c8}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}.card{background:#101f32;border:1px solid #263b55;border-radius:16px;padding:16px}h2{margin:0 0 12px}.timer{text-align:center;font-size:38px;color:#ffcf5a;font-weight:bold;margin:10px}input{width:100%;padding:14px;margin:8px 0;border-radius:10px;border:1px solid #45617f;background:#071525;color:white;font-size:22px;text-align:center}button{width:100%;padding:13px;border:0;border-radius:10px;background:#16a5d7;font-size:17px;font-weight:bold}.signal{text-align:center;font-size:34px;font-weight:900;padding:12px;background:#0a1727;border-radius:12px;margin:10px 0}.info{font-size:14px;line-height:1.7}.history{font-size:13px;color:#c3d2e2;margin-top:8px}.foot{text-align:center;color:#8ea4bc;font-size:12px;margin:18px}
</style></head><body><div class="wrap"><header><h1>HEZY AI ULTRA V5.1</h1><div class="sub">BIG / SMALL • Statistical Signal Dashboard</div></header><div class="grid">
<section class="card"><h2>⏱ ১ মিনিট</h2><div class="timer" id="t1">01:00</div><div class="info">একটি ফলাফল (০–৯)</div><input id="d1" inputmode="numeric" maxlength="1" placeholder="ফলাফল লিখুন"><div class="info">Period-এর শেষ ২ সংখ্যা (ঐচ্ছিক)</div><input id="p1" inputmode="numeric" maxlength="2" placeholder="যেমন ২৫"><button onclick="add('1m')">ফলাফল সংরক্ষণ</button><div class="signal" id="s1">WAIT</div><div class="info" id="i1">ফলাফল যোগ করুন</div><div class="history" id="h1"></div></section>
<section class="card"><h2>⏱ ৩০ সেকেন্ড</h2><div class="timer" id="t30">00:30</div><div class="info">একটি ফলাফল (০–৯)</div><input id="d30" inputmode="numeric" maxlength="1" placeholder="ফলাফল লিখুন"><div class="info">Period-এর শেষ ২ সংখ্যা (ঐচ্ছিক)</div><input id="p30" inputmode="numeric" maxlength="2" placeholder="যেমন ২৫"><button onclick="add('30s')">ফলাফল সংরক্ষণ</button><div class="signal" id="s30">WAIT</div><div class="info" id="i30">ফলাফল যোগ করুন</div><div class="history" id="h30"></div></section></div>
<section class="card" style="margin-top:14px"><h2>সিস্টেম স্ট্যাটাস</h2><div class="info" id="status">Connecting...</div></section><div class="foot">Signal only • No auto trading • Confidence is not a guarantee • ফলাফল হাতে যোগ করতে হবে</div></div>
<script>
function clock(id,total){let n=total;setInterval(()=>{n--;if(n<0)n=total;document.getElementById(id).textContent=String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')},1000)}clock('t1',60);clock('t30',30);
async function add(tf){let z=tf==='1m'?'1':'30',v=document.getElementById('d'+z).value,p=document.getElementById('p'+z).value;if(!/^[0-9]$/.test(v)){alert('০ থেকে ৯-এর মধ্যে একটি ফলাফল দিন');return}try{let r=await fetch('/api/add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({timeframe:tf,digit:Number(v),period:p})});let j=await r.json();if(!r.ok)throw Error(j.error);document.getElementById('d'+z).value='';document.getElementById('p'+z).value='';refresh()}catch(e){alert(e.message||'Save failed')}}
function draw(z,x,rows){let e=document.getElementById('s'+z);e.textContent=x.signal;e.style.color=x.signal==='BIG'?'#4be0a0':x.signal==='SMALL'?'#ff8b8b':'#ffcf5a';document.getElementById('i'+z).innerHTML='Confidence: '+x.confidence+'% | BIG: '+x.big+'% | SMALL: '+x.small+'%<br>Agreement: '+x.agreement+'% | Results: '+x.count+'<br>'+x.note;document.getElementById('h'+z).textContent='সর্বশেষ ফলাফল: '+rows.slice(-15).map(q=>q.digit).join(' • ')}
async function refresh(){try{let r=await fetch('/api/state');let d=await r.json();draw('1',d.signal_1m,d.results_1m);draw('30',d.signal_30s,d.results_30s);document.getElementById('status').textContent=d.engine+' | Auto Scan: ON | Auto Analysis: ON | '+d.note}catch(e){document.getElementById('status').textContent='Connection error'}}refresh();setInterval(refresh,5000);
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def reply(self,code,obj,typ="application/json; charset=utf-8"):
        body=obj if isinstance(obj,bytes) else (json.dumps(obj,ensure_ascii=False).encode() if isinstance(obj,(dict,list)) else str(obj).encode())
        self.send_response(code);self.send_header("Content-Type",typ);self.send_header("Content-Length",str(len(body)));self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(body)
    def do_GET(self):
        p=urlparse(self.path).path
        if p=="/": return self.reply(200,HTML,"text/html; charset=utf-8")
        if p=="/api/state": return self.reply(200,state())
        if p=="/health": return self.reply(200,{"ok":True,"engine":"HEZY AI ULTRA V5.1"})
        return self.reply(404,{"error":"Not found"})
    def do_POST(self):
        if urlparse(self.path).path!="/api/add": return self.reply(404,{"error":"Not found"})
        try:
            obj=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))) or b"{}")
            tf=obj.get("timeframe"); digit=obj.get("digit",obj.get("result")); period=str(obj.get("period","")).strip()
            if tf not in DATA: raise ValueError("timeframe must be 1m or 30s")
            if isinstance(digit,bool) or not str(digit).isdigit() or not 0<=int(digit)<=9: raise ValueError("digit must be 0 through 9")
            if period and (not period.isdigit() or len(period)>2): raise ValueError("period must be up to two digits")
            with LOCK:
                DATA[tf].append({"digit":int(digit),"period":period});DATA[tf]=DATA[tf][-5000:];save(tf)
            return self.reply(200,{"ok":True,"state":state()})
        except (ValueError,TypeError,json.JSONDecodeError) as e: return self.reply(400,{"error":str(e)})
    def log_message(self,*args): pass

if __name__=="__main__":
    load()
    print("HEZY AI ULTRA V5.1 STARTED",PORT,flush=True)
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()