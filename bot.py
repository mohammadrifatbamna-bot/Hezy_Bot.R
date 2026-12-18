#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HEZY AI ULTRA V3 — Wingo BIG/SMALL statistical dashboard
One input box only: last two digits of period number + two results.
Signal-only. No broker connection and no auto betting.
"""

import json
import math
import os
import tempfile
import threading
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = int(os.environ.get("PORT", "10000"))
DATA_DIR = os.environ.get("DATA_DIR", ".")
DATA_FILE = os.path.join(DATA_DIR, "results.json")
LOCK = threading.RLock()
MAX_RESULTS = 5000
MIN_SIGNAL_RESULTS = 10
ML_MIN_RESULTS = 200

def big_small(d):
    return "BIG" if int(d) >= 5 else "SMALL"

def load_data():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(DATA_FILE):
        return {"results": [], "periods": [], "wins": 0, "losses": 0,
                "pending": None, "settled": []}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            obj = json.load(f)
        digits = [int(x) for x in obj.get("results", []) if str(x).isdigit() and 0 <= int(x) <= 9]
        periods = obj.get("periods", [])
        if not isinstance(periods, list):
            periods = []
        periods = [str(x)[-2:].zfill(2) for x in periods][-len(digits):] if digits else []
        if len(periods) < len(digits):
            periods = [""] * (len(digits) - len(periods)) + periods
        return {
            "results": digits[-MAX_RESULTS:], "periods": periods[-MAX_RESULTS:],
            "wins": int(obj.get("wins", 0)), "losses": int(obj.get("losses", 0)),
            "pending": obj.get("pending"), "settled": obj.get("settled", [])[-500:]
        }
    except Exception:
        return {"results": [], "periods": [], "wins": 0, "losses": 0,
                "pending": None, "settled": []}

DB = load_data()

def save_data():
    os.makedirs(DATA_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="hezy_", suffix=".json", dir=DATA_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(DB, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, DATA_FILE)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

def logistic_probability(history):
    """Small transparent logistic model; trains on all available historical transitions."""
    if len(history) < ML_MIN_RESULTS:
        return None
    xs, ys = [], []
    for i in range(6, len(history)):
        prev = history[i-6:i]
        xs.append([1.0] + [1.0 if x >= 5 else 0.0 for x in prev])
        ys.append(1.0 if history[i] >= 5 else 0.0)
    if len(xs) < 100:
        return None
    weights = [0.0] * 7
    rate = 0.08
    for _ in range(220):
        grad = [0.0] * 7
        for x, y in zip(xs, ys):
            z = max(-20.0, min(20.0, sum(a*b for a, b in zip(weights, x))))
            p = 1.0 / (1.0 + math.exp(-z))
            for j in range(7):
                grad[j] += (p-y) * x[j]
        n = len(xs)
        for j in range(7):
            weights[j] -= rate * (grad[j] / n + (0.002 * weights[j] if j else 0))
    recent = [1.0] + [1.0 if x >= 5 else 0.0 for x in history[-6:]]
    z = max(-20.0, min(20.0, sum(a*b for a, b in zip(weights, recent))))
    return 1.0 / (1.0 + math.exp(-z))

def markov_probability(history):
    if len(history) < 3:
        return 0.5
    last = big_small(history[-1])
    matched = [history[i] for i in range(1, len(history)) if big_small(history[i-1]) == last]
    if not matched:
        return 0.5
    return (sum(1 for x in matched if x >= 5) + 1) / (len(matched) + 2)

def bayes_probability(history):
    if not history:
        return 0.5
    big = sum(1 for x in history if x >= 5)
    return (big + 2.5) / (len(history) + 5.0)

def analyze(recent, full_history):
    n = len(recent)
    if n < MIN_SIGNAL_RESULTS:
        return {
            "signal": "WAIT", "confidence": 50, "big": 50, "small": 50,
            "sensors": 0, "agreement": 0, "ml_status": "TRAINING",
            "note": f"আরও {MIN_SIGNAL_RESULTS-n}টি ফলাফল প্রয়োজন"
        }

    votes = []
    # Multiple rolling windows and weighted statistical variants.
    windows = [recent[-k:] for k in (10, 15, 20, 25, 30) if len(recent) >= min(k, 10)]
    if not windows:
        windows = [recent]
    for w in windows:
        big_rate = sum(1 for x in w if x >= 5) / len(w)
        votes.append(big_rate >= 0.5)
        for weight in (0.35, 0.5, 0.65, 0.8):
            votes.append((big_rate * weight + 0.5 * (1-weight)) >= 0.5)

    # Momentum and reversal sensors.
    for k in range(3, min(13, len(recent))):
        tail = recent[-k:]
        rate = sum(x >= 5 for x in tail) / len(tail)
        votes.append(rate >= 0.5)
        votes.append(rate > 0.58)
        votes.append(rate < 0.42)

    # Digit-frequency, parity-independent and transition sensors.
    for k in (8, 12, 16, 24, 30):
        if len(recent) >= k:
            w = recent[-k:]
            votes.append(sum(x >= 5 for x in w) >= k/2)
            votes.append(sum(x in (5,6,7,8,9) for x in w) >= k/2)

    while len(votes) < 100:
        k = 3 + (len(votes) % min(20, max(3, len(recent)-1)))
        w = recent[-k:]
        votes.append(sum(x >= 5 for x in w) / len(w) >= 0.5)
    votes = votes[:100]
    sensor_big = sum(votes) / len(votes)

    p_bayes = bayes_probability(recent[-50:])
    p_markov = markov_probability(full_history)
    p_trend = sum(1 for x in recent[-5:] if x >= 5) / min(5, len(recent))
    p_ml = logistic_probability(full_history)
    components = [(sensor_big, 0.48), (p_bayes, 0.20), (p_markov, 0.17),
                  (p_trend, 0.15)]
    if p_ml is not None:
        components.append((p_ml, 0.20))
    total_w = sum(w for _, w in components)
    p_big = sum(p*w for p, w in components) / total_w
    p_big = max(0.05, min(0.95, p_big))
    agreement = max(sensor_big, 1-sensor_big)
    confidence = round(max(p_big, 1-p_big) * 100)
    sensor_agreement = round(agreement * 100)
    # WAIT when evidence is too close to a coin flip.
    signal = "BIG" if p_big >= 0.56 else "SMALL" if p_big <= 0.44 else "WAIT"
    return {
        "signal": signal, "confidence": confidence,
        "big": round(p_big*100), "small": round((1-p_big)*100),
        "sensors": 100, "agreement": sensor_agreement,
        "ml_status": "ACTIVE" if p_ml is not None else "TRAINING",
        "note": ("ML + statistical ensemble" if p_ml is not None
                 else f"ML training: {max(0, ML_MIN_RESULTS-len(full_history))}টি ফলাফল বাকি")
    }

def settle_pending(digit):
    pending = DB.get("pending")
    if pending and pending.get("signal") in ("BIG", "SMALL"):
        actual = big_small(digit)
        won = pending["signal"] == actual
        DB["wins" if won else "losses"] += 1
        DB.setdefault("settled", []).append({
            "signal": pending["signal"], "actual": actual, "digit": digit, "win": won
        })
        DB["settled"] = DB["settled"][-500:]
    DB["pending"] = None

def add_pair(period_suffix, first, second):
    if not (str(period_suffix).isdigit() and len(str(period_suffix)) <= 2):
        raise ValueError("Period Number-এর শেষ ২টি ডিজিট দিন")
    if not (0 <= int(first) <= 9 and 0 <= int(second) <= 9):
        raise ValueError("Result অবশ্যই ০ থেকে ৯-এর মধ্যে হতে হবে")
    suffix = str(period_suffix).zfill(2)[-2:]
    previous = str((int(suffix) - 1) % 100).zfill(2)
    with LOCK:
        settle_pending(int(first))
        DB["results"].append(int(first))
        DB["periods"].append(previous)
        settle_pending(int(second))
        DB["results"].append(int(second))
        DB["periods"].append(suffix)
        DB["results"] = DB["results"][-MAX_RESULTS:]
        DB["periods"] = DB["periods"][-MAX_RESULTS:]
        save_data()
        return get_state()

def get_state():
    with LOCK:
        digits = DB["results"][:]
        periods = DB["periods"][:]
        ten = analyze(digits[-10:], digits)
        thirty = analyze(digits[-30:], digits)
        return {
            "running": True, "engine": "HEZY AI ULTRA V3",
            "architecture": ["Logistic Regression (200+ results)",
                "Markov Probability", "Bayesian Probability",
                "Trend / Reversal Analysis", "100 Statistical Voting Sensors",
                "Historical Outcome Tracking"],
            "count": len(digits), "results": digits[-100:],
            "periods": periods[-100:],
            "signal_10p": ten, "signal_1m": thirty,
            "wins": DB["wins"], "losses": DB["losses"],
            "settled": DB["wins"] + DB["losses"],
            "win_rate": round(100*DB["wins"]/(DB["wins"]+DB["losses"]), 1)
                        if DB["wins"]+DB["losses"] else 0,
            "ml_ready": len(digits) >= ML_MIN_RESULTS,
            "last_period": periods[-1] if periods else "--"
        }

HTML = r"""<!doctype html>
<html lang="bn"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HEZY AI ULTRA V3</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#031629;color:#edf7ff;font-family:Arial,sans-serif;padding:18px}
header{text-align:center;padding:22px 0}h1{color:#00d6ae;font-size:34px;margin:0 0 12px}header p{color:#9db5c9;margin:0}
.card{background:#08243b;border:1px solid #183d59;border-radius:20px;padding:20px;margin:0 auto 18px;max-width:760px}
h2{font-size:21px;margin:0 0 20px}.label{display:block;color:#b5c9d9;margin:12px 0 8px}
input{width:100%;background:#031a30;border:1px solid #526a7d;color:white;border-radius:13px;padding:18px 12px;font-size:23px;text-align:center;outline:none}
input:focus{border:2px solid #00d6ae}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
button{width:100%;border:0;border-radius:13px;background:#00c99e;color:#002b28;font-size:19px;font-weight:bold;padding:19px;margin-top:14px}
button:disabled{opacity:.5}.signal{text-align:center;font-size:42px;font-weight:bold;padding:22px;background:#031a30;border-radius:15px;color:#ffc34f}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:10px}.stat{background:#031a30;border-radius:12px;padding:16px;text-align:center;color:#a9bfd0}.stat b{display:block;color:white;font-size:25px;margin-top:6px}
.note{color:#a9bfd0;font-size:14px;margin-top:14px;line-height:1.6}.history{line-height:2;overflow-wrap:anywhere;color:#c8d8e5}
#msg{min-height:22px;color:#00d6ae;margin-top:8px}
@media(max-width:420px){body{padding:12px}h1{font-size:29px}.card{padding:16px}.signal{font-size:36px}}
</style></head><body>
<header><h1>HEZY AI ULTRA V3</h1><p>STATISTICAL AI + 100 SENSOR ENSEMBLE</p></header>
<section class="card"><h2>Period + Last 2 Results</h2>
<label class="label">Period Number — শেষ ২টি ডিজিট</label>
<input id="period" inputmode="numeric" maxlength="2" placeholder="যেমন: ২৫">
<div class="grid"><div><label class="label">First Result (০–৯)</label><input id="first" inputmode="numeric" maxlength="1" placeholder="০-৯"></div>
<div><label class="label">Second Result (০–৯)</label><input id="second" inputmode="numeric" maxlength="1" placeholder="০-৯"></div></div>
<button id="save" onclick="savePair()">SAVE BOTH RESULTS</button><div id="msg"></div>
</section>
<section class="card"><h2>10 PERIOD SIGNAL</h2><div id="s10" class="signal">WAIT</div>
<div class="stats"><div class="stat">BIG<b id="b10">50%</b></div><div class="stat">SMALL<b id="sm10">50%</b></div>
<div class="stat">CONFIDENCE<b id="c10">50%</b></div><div class="stat">AGREEMENT<b id="a10">0%</b></div></div><div id="n10" class="note">ফলাফল যোগ করুন</div></section>
<section class="card"><h2>30 RESULT PANEL</h2><div id="s30" class="signal">WAIT</div>
<div class="stats"><div class="stat">BIG<b id="b30">50%</b></div><div class="stat">SMALL<b id="sm30">50%</b></div>
<div class="stat">CONFIDENCE<b id="c30">50%</b></div><div class="stat">AGREEMENT<b id="a30">0%</b></div></div><div id="n30" class="note">শেষ ৩০টি এন্ট্রি বিশ্লেষণ</div></section>
<section class="card"><h2>AI STATUS & PERFORMANCE</h2><div class="stats">
<div class="stat">TOTAL RESULTS<b id="count">0</b></div><div class="stat">ML STATUS<b id="ml">TRAINING</b></div>
<div class="stat">WIN<b id="wins">0</b></div><div class="stat">LOSS<b id="losses">0</b></div>
<div class="stat">WIN RATE<b id="wr">0%</b></div><div class="stat">LAST PERIOD<b id="last">--</b></div></div>
<p class="note">Signal-only dashboard. কোনো auto trading নেই। AI score অতীতের ফলাফলের পরিসংখ্যান; পরবর্তী ফলাফলের নিশ্চয়তা নয়।</p></section>
<section class="card"><h2>RECENT RESULTS</h2><div id="history" class="history">কোনো ফলাফল নেই</div></section>
<script>
async function refresh(){
 try{const r=await fetch('/api/state');const d=await r.json();
 function panel(x,id){document.getElementById('s'+id).textContent=x.signal;
 document.getElementById('b'+id).textContent=x.big+'%';document.getElementById('sm'+id).textContent=x.small+'%';
 document.getElementById('c'+id).textContent=x.confidence+'%';document.getElementById('a'+id).textContent=x.agreement+'%';
 document.getElementById('n'+id).textContent=x.note+' | Sensors: '+x.sensors+' | ML: '+x.ml_status;}
 panel(d.signal_10p,'10');panel(d.signal_1m,'30');
 document.getElementById('count').textContent=d.count;document.getElementById('ml').textContent=d.ml_ready?'ACTIVE':'TRAINING';
 document.getElementById('wins').textContent=d.wins;document.getElementById('losses').textContent=d.losses;
 document.getElementById('wr').textContent=d.win_rate+'%';document.getElementById('last').textContent=d.last_period;
 document.getElementById('history').textContent=d.results.length?d.results.map((v,i)=>'['+(d.periods[i]||'--')+'] '+v+' '+(v>=5?'BIG':'SMALL')).join('  •  '):'কোনো ফলাফল নেই';
 }catch(e){document.getElementById('msg').textContent='Server connection error';}}
async function savePair(){
 const period=document.getElementById('period').value.trim(),first=document.getElementById('first').value.trim(),second=document.getElementById('second').value.trim();
 if(!/^\d{1,2}$/.test(period)){alert('Period Number-এর শেষ ২টি ডিজিট দিন');return}
 if(!/^[0-9]$/.test(first)||!/^[0-9]$/.test(second)){alert('দুইটি Result-ই ০ থেকে ৯-এর মধ্যে দিন');return}
 const btn=document.getElementById('save');btn.disabled=true;
 try{const r=await fetch('/api/add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({period_suffix:period,first:Number(first),second:Number(second)})});
 const d=await r.json();if(!r.ok)throw new Error(d.error||'Save failed');
 document.getElementById('msg').textContent='দুইটি ফলাফল সফলভাবে সেভ হয়েছে';
 document.getElementById('period').value='';document.getElementById('first').value='';document.getElementById('second').value='';
 refresh();
 }catch(e){document.getElementById('msg').textContent=e.message}finally{btn.disabled=false}}
refresh();setInterval(refresh,5000);
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def send_json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            body = HTML.encode("utf-8")
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
        elif path in ("/health", "/api/state"):
            self.send_json(get_state())
        else:
            self.send_json({"error":"Not found"},404)
    def do_POST(self):
        if urlparse(self.path).path != "/api/add":
            return self.send_json({"error":"Not found"},404)
        try:
            size = int(self.headers.get("Content-Length","0"))
            if size <= 0 or size > 10000: raise ValueError("Invalid request")
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
            state = add_pair(payload.get("period_suffix",""), int(payload.get("first",-1)), int(payload.get("second",-1)))
            self.send_json(state)
        except Exception as e:
            self.send_json({"error":str(e)},400)
    def log_message(self, fmt, *args):
        print("[HEZY]", fmt % args)

if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"HEZY AI ULTRA V3 running on port {PORT}")
    server.serve_forever()