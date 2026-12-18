#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HEZY AI ULTRA V5: separate two-result entry for 1m and 30s."""
import json, os, time, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import Counter

PORT = int(os.getenv("PORT", "10000"))
DATA = Path(os.getenv("DATA_DIR", "."))
DATA.mkdir(parents=True, exist_ok=True)
FILES = {"1m": DATA / "results_1m.json", "30s": DATA / "results_30s.json"}
LEGACY = DATA / "results.json"
lock = threading.RLock()
H = {"1m": [], "30s": []}
P = {"1m": [], "30s": []}
S = {}

def load(path):
    if not path.exists(): return [], []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        rows = raw.get("results", []) if isinstance(raw, dict) else raw
        ds, ps = [], []
        for x in rows:
            v = x.get("result", x.get("digit")) if isinstance(x, dict) else x
            p = str(x.get("period", "")) if isinstance(x, dict) else ""
            try:
                v = int(v)
                if 0 <= v <= 9: ds.append(v); ps.append(p)
            except (ValueError, TypeError): pass
        return ds[-5000:], ps[-5000:]
    except Exception: return [], []

def save(tf):
    rows = [{"period": p, "result": d} for d, p in zip(H[tf], P[tf])]
    tmp = FILES[tf].with_suffix(".tmp")
    tmp.write_text(json.dumps({"results": rows}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(FILES[tf])

def analyze(a):
    n = len(a)
    if n < 5:
        return {"signal":"WAIT","confidence":50,"big":50,"small":50,"sensors":0,
                "agreement":0,"note":f"আরও {5-n}টি ফলাফল প্রয়োজন"}
    z = a[-30:]
    freq = (sum(x >= 5 for x in z) + 2) / (len(z) + 4) * 100
    recent = a[-min(10,n):]
    w = list(range(1,len(recent)+1))
    weighted = (sum(k for x,k in zip(recent,w) if x >= 5)+1)/(sum(w)+2)*100
    trans = {"BIG":Counter(),"SMALL":Counter()}
    for x,y in zip(a[:-1],a[1:]):
        trans["BIG" if x>=5 else "SMALL"]["BIG" if y>=5 else "SMALL"] += 1
    last = "BIG" if a[-1]>=5 else "SMALL"
    t = trans[last]
    markov = (t["BIG"]+1)/(t["BIG"]+t["SMALL"]+2)*100
    score = .4*freq + .35*weighted + .25*markov
    votes=[]
    for i in range(100):
        q=a[-min(n,4+i%25):]
        votes.append(1 if sum(x>=5 for x in q)*2>=len(q) else -1)
    agreement=max(votes.count(1),votes.count(-1))
    signal="BIG" if score>=50 else "SMALL"
    if abs(score-50)<3 or agreement<55: signal="WAIT"
    return {"signal":signal,"confidence":round(min(85,50+abs(score-50)*.65)),
            "big":round(score,1),"small":round(100-score,1),"sensors":100,
            "agreement":agreement,"note":"পরিসংখ্যানভিত্তিক বিশ্লেষণ; নিশ্চয়তা নয়"}

def refresh():
    S.update({"running":True,"engine":"HEZY AI ULTRA V5","auto_scan":True,
      "auto_analysis":True,"count_1m":len(H["1m"]),"count_30s":len(H["30s"]),
      "results_1m":H["1m"][-100:],"results_30s":H["30s"][-100:],
      "signal_1m":analyze(H["1m"]),"signal_30s":analyze(H["30s"]),
      "last_period_1m":P["1m"][-1] if P["1m"] else "--",
      "last_period_30s":P["30s"][-1] if P["30s"] else "--",
      "last_scan":int(time.time()),"last_error":None})

def loop():
    while True:
        with lock: refresh()
        time.sleep(5)

PAGE = r"""<!doctype html><html lang="bn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>HEZY AI ULTRA V5</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#08111f;color:#edf4ff;font-family:Arial}
main{max-width:850px;margin:auto;padding:15px}.head,.card{background:#101e32;border:1px solid #263c59;border-radius:16px;padding:15px}
h1{font-size:23px;margin:0 0 8px}.muted{color:#9eb2cc;font-size:13px;line-height:1.5}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}
.pill{display:inline-block;background:#123b32;color:#7ff0bd;padding:8px 10px;border-radius:20px;font-size:12px;font-weight:bold;margin:3px}
.timer{font-size:34px;font-weight:bold;margin:8px 0}.label{font-size:12px;color:#9eb2cc}
.inputs{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:9px 0}
input{width:100%;padding:12px;border-radius:9px;border:1px solid #45617f;background:#091626;color:white;font-size:20px;text-align:center}
button{width:100%;padding:12px;border:0;border-radius:9px;background:#2767c7;color:white;font-weight:bold}
.signal{font-size:38px;font-weight:900;margin:8px 0}.big{color:#55e6a5}.small{color:#ff879b}.wait{color:#ffd479}
.bar{height:8px;background:#293b53;border-radius:20px;overflow:hidden;margin:9px 0}.fill{height:100%;background:#55e6a5;width:50%}
.results{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.digit{background:#1b2d45;padding:7px 10px;border-radius:8px}
@media(max-width:560px){.grid{grid-template-columns:1fr}}
</style></head><body><main>
<header class="head"><h1>HEZY AI ULTRA V5</h1><div class="muted">Separate 1 MIN + 30 SECOND results</div>
<span class="pill">AUTO SCAN ON</span><span class="pill">AUTO ANALYSIS ON</span></header>
<div class="grid">
<section class="card"><div class="label">1 MIN TIMER</div><div class="timer" id="t1">01:00</div>
<div class="label">Period-এর শেষ ২ ডিজিট (ঐচ্ছিক)</div><input id="p1" maxlength="2" inputmode="numeric" placeholder="যেমন ২৫">
<div class="label">শেষ দুইটি 1 মিনিট ফলাফল</div><div class="inputs"><input id="a1" type="number" min="0" max="9" placeholder="১ম" inputmode="numeric"><input id="b1" type="number" min="0" max="9" placeholder="২য়" inputmode="numeric"></div>
<button onclick="savePair('1m')">SAVE 1 MIN RESULTS</button><div class="muted" id="m1"></div></section>
<section class="card"><div class="label">30 SECOND TIMER</div><div class="timer" id="t30">00:30</div>
<div class="label">Period-এর শেষ ২ ডিজিট (ঐচ্ছিক)</div><input id="p30" maxlength="2" inputmode="numeric" placeholder="যেমন ২৫">
<div class="label">শেষ দুইটি 30 সেকেন্ড ফলাফল</div><div class="inputs"><input id="a30" type="number" min="0" max="9" placeholder="১ম" inputmode="numeric"><input id="b30" type="number" min="0" max="9" placeholder="২য়" inputmode="numeric"></div>
<button onclick="savePair('30s')">SAVE 30 SECOND RESULTS</button><div class="muted" id="m30"></div></section>
<section class="card"><div class="label">1 MIN AI ANALYSIS</div><div id="s1" class="signal wait">WAIT</div><div id="c1" class="muted">Confidence 50%</div><div class="bar"><div id="bar1" class="fill"></div></div><div id="ag1" class="muted"></div><div class="muted">Saved: <b id="n1">0</b></div></section>
<section class="card"><div class="label">30 SECOND AI ANALYSIS</div><div id="s30" class="signal wait">WAIT</div><div id="c30" class="muted">Confidence 50%</div><div class="bar"><div id="bar30" class="fill"></div></div><div id="ag30" class="muted"></div><div class="muted">Saved: <b id="n30">0</b></div></section>
<section class="card" style="grid-column:1/-1"><div class="label">LATEST RESULTS — 1 MIN</div><div class="results" id="r1">—</div><div class="label" style="margin-top:12px">LATEST RESULTS — 30 SECOND</div><div class="results" id="r30">—</div></section>
<section class="card" style="grid-column:1/-1"><div class="muted">Timer countdown দেখায়। দুইটি সম্পন্ন ফলাফল প্রতিটি timeframe-এ আলাদাভাবে Save করতে হবে। Signal নিশ্চিত নয়।</div><div id="err" class="muted"></div></section>
</div></main><script>
let x=60,y=30;function show(id,v){document.getElementById(id).textContent='00:'+String(v).padStart(2,'0')}
setInterval(()=>{x=x<=1?60:x-1;y=y<=1?30:y-1;show('t1',x);show('t30',y)},1000);
function paint(id,d){let e=document.getElementById('s'+id);e.textContent=d.signal||'WAIT';e.className='signal '+(d.signal==='BIG'?'big':d.signal==='SMALL'?'small':'wait');document.getElementById('c'+id).textContent='Confidence '+(d.confidence||50)+'%';document.getElementById('bar'+id).style.width=(d.big||50)+'%';document.getElementById('ag'+id).textContent='100 sensor agreement: '+(d.agreement||0)+'%'}
function list(id,a){let e=document.getElementById(id);e.innerHTML='';(a||[]).slice(-25).reverse().forEach(v=>{let s=document.createElement('span');s.className='digit';s.textContent=v;e.appendChild(s)});if(!a||!a.length)e.textContent='—'}
async function refresh(){try{let d=await(await fetch('/api/state',{cache:'no-store'})).json();paint('1',d.signal_1m);paint('30',d.signal_30s);document.getElementById('n1').textContent=d.count_1m;document.getElementById('n30').textContent=d.count_30s;list('r1',d.results_1m);list('r30',d.results_30s);document.getElementById('err').textContent=d.last_error||''}catch(e){document.getElementById('err').textContent='Server connection error'}}
async function savePair(tf){let suffix=tf==='1m'?'1':'30',a=document.getElementById('a'+suffix).value,b=document.getElementById('b'+suffix).value,p=document.getElementById('p'+suffix).value,m=document.getElementById('m'+suffix);if(a===''||b===''||+a<0||+a>9||+b<0||+b>9){m.textContent='দুইটি ঘরেই ০–৯ ফলাফল দাও';return}try{let r=await fetch('/api/add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({timeframe:tf,first:+a,second:+b,period:p})});let d=await r.json();if(!r.ok)throw Error(d.error);m.textContent='দুইটি ফলাফল সেভ হয়েছে';document.getElementById('a'+suffix).value='';document.getElementById('b'+suffix).value='';refresh()}catch(e){m.textContent=String(e)}}
refresh();setInterval(refresh,5000);
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def reply(self, obj, status=200):
        b=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Cache-Control","no-store"); self.send_header("Content-Length",str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path in ("/","/index.html"):
            b=PAGE.encode(); self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
        elif self.path=="/api/state":
            with lock: self.reply(dict(S))
        elif self.path=="/health": self.reply({"ok":True,"engine":"HEZY AI ULTRA V5"})
        else: self.reply({"error":"Not found"},404)
    def do_POST(self):
        if self.path!="/api/add": return self.reply({"error":"Not found"},404)
        try:
            data=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))))
            tf=data.get("timeframe")
            if tf not in ("1m","30s"): return self.reply({"error":"timeframe must be 1m or 30s"},400)
            a,b=int(data["first"]),int(data["second"])
            if a not in range(10) or b not in range(10): return self.reply({"error":"digits must be 0-9"},400)
            p=str(data.get("period","")).strip()
            if p and (not p.isdigit() or len(p)>2): return self.reply({"error":"period must be at most 2 digits"},400)
            with lock:
                if p:
                    end=int(p); p1=str((end-1)%100).zfill(2); p2=p.zfill(2)
                else: p1=p2=""
                H[tf].extend([a,b]); P[tf].extend([p1,p2])
                H[tf]=H[tf][-5000:]; P[tf]=P[tf][-5000:]
                save(tf); refresh()
            return self.reply({"ok":True,"saved":[a,b],"timeframe":tf})
        except Exception as e: return self.reply({"error":str(e)},400)
    def log_message(self,*args): pass

if __name__=="__main__":
    H["1m"],P["1m"]=load(FILES["1m"]); H["30s"],P["30s"]=load(FILES["30s"])
    if not H["1m"] and LEGACY.exists(): H["1m"],P["1m"]=load(LEGACY)
    with lock: refresh()
    threading.Thread(target=loop,daemon=True).start()
    print(f"HEZY AI ULTRA V5 running on {PORT}",flush=True)
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()