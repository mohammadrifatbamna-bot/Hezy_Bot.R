#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
HEZY AI ULTRA - DUAL PERIOD
10 PERIOD + 1 MINUTE
100 Statistical Sensor Consensus
Signal only. No auto trading.
"""

import os
import json
import tempfile
from pathlib import Path
from threading import Lock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "10000"))
DATA_DIR = Path(os.environ.get("DATA_DIR", "."))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATA_FILE = DATA_DIR / "results.json"

lock = Lock()

results = []
wins = 0
losses = 0
pending = {}
settled = []

WINDOWS = [5, 10, 15, 20, 30, 40, 60, 80, 100, 150]


def side(digit):
    return "BIG" if digit >= 5 else "SMALL"


def load_data():
    global results, wins, losses, pending, settled

    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))

        clean = []
        for value in data.get("results", []):
            if isinstance(value, int) and not isinstance(value, bool):
                if 0 <= value <= 9:
                    clean.append(value)
            elif isinstance(value, str) and value.isdigit():
                if 0 <= int(value) <= 9:
                    clean.append(int(value))

        results = clean[-5000:]
        wins = max(0, int(data.get("wins", 0)))
        losses = max(0, int(data.get("losses", 0)))

        old_pending = data.get("pending")

        if isinstance(old_pending, dict):
            if old_pending.get("signal") in ("BIG", "SMALL"):
                pending = {
                    "10P": old_pending,
                    "1M": old_pending
                }
            else:
                pending = {
                    k: v for k, v in old_pending.items()
                    if k in ("10P", "1M")
                    and isinstance(v, dict)
                    and v.get("signal") in ("BIG", "SMALL")
                }
        else:
            pending = {}

        history = data.get("settled", [])
        settled = [
            x for x in history if isinstance(x, dict)
        ][-500:]

    except (FileNotFoundError, ValueError, TypeError, OSError):
        results = []
        wins = 0
        losses = 0
        pending = {}
        settled = []


def save_data():
    payload = {
        "results": results[-5000:],
        "wins": wins,
        "losses": losses,
        "pending": pending,
        "settled": settled[-500:]
    }

    fd, temp_path = tempfile.mkstemp(
        prefix="hezy_", suffix=".tmp", dir=str(DATA_DIR)
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)

        os.replace(temp_path, DATA_FILE)

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def frequency(data):
    if not data:
        return 50.0

    big = sum(n >= 5 for n in data)
    return (big + 1) * 100.0 / (len(data) + 2)


def recency(data):
    if not data:
        return 50.0

    weights = [
        0.93 ** (len(data) - 1 - i)
        for i in range(len(data))
    ]

    total = sum(weights)
    big = sum(
        w for w, n in zip(weights, data) if n >= 5
    )

    return 100.0 * big / total if total else 50.0


def momentum(data):
    if len(data) < 5:
        return 50.0

    short = data[-5:]
    long = data[-min(20, len(data)):]

    short_rate = sum(n >= 5 for n in short) / len(short)
    long_rate = sum(n >= 5 for n in long) / len(long)

    return max(
        30.0,
        min(70.0, 50.0 + (short_rate - long_rate) * 30)
    )


def transition(data):
    if len(data) < 3:
        return 50.0

    last = side(data[-1])
    matches = []

    for i in range(len(data) - 1):
        if side(data[i]) == last:
            matches.append(side(data[i + 1]) == "BIG")

    if not matches:
        return 50.0

    return (sum(matches) + 1) * 100.0 / (len(matches) + 2)


def pattern(data):
    if len(data) < 4:
        return 50.0

    labels = ["B" if n >= 5 else "S" for n in data]
    pair = tuple(labels[-2:])

    big = 0
    total = 0

    for i in range(len(labels) - 2):
        if tuple(labels[i:i + 2]) == pair:
            total += 1
            if labels[i + 2] == "B":
                big += 1

    return (big + 1) * 100.0 / (total + 2)


def streak(data):
    if not data:
        return 50.0

    last = side(data[-1])
    length = 0

    for n in reversed(data):
        if side(n) != last:
            break
        length += 1

    bias = min(4.0, length * 1.0)

    return 50.0 + bias if last == "BIG" else 50.0 - bias


def volatility(data):
    if len(data) < 2:
        return 0.0

    diffs = [
        abs(data[i] - data[i - 1])
        for i in range(1, len(data))
    ]

    return round(sum(diffs) / len(diffs), 2)


def sensor_analysis(data):
    """
    100 weighted statistical sensors.
    10 lookback windows x 10 indicator variations.
    These are statistical rules, not trained AI models.
    """

    sensors = []

    for window in WINDOWS:
        sample = data[-min(window, len(data)):]

        if len(sample) < 3:
            continue

        base = frequency(sample)
        recent = recency(sample)
        mom = momentum(sample)
        trans = transition(sample)
        pat = pattern(sample)
        strk = streak(sample)

        variations = [
            base,
            recent,
            mom,
            trans,
            pat,
            strk,
            (base + recent) / 2,
            (base + mom) / 2,
            (trans + pat) / 2,
            (base + recent + mom + trans + pat) / 5
        ]

        sensors.extend(variations)

    return sensors


def calculate_prediction(data, mode):
    if mode == "10P":
        sample = data[-10:]
        required = 10
        label = "10 PERIOD"

    else:
        sample = data[-30:]
        required = 10
        label = "1 MIN"

    if len(sample) < required:
        missing = required - len(sample)

        return {
            "mode": label,
            "signal": "WAIT",
            "direction": "WAIT",
            "confidence": 0,
            "big_percent": 50,
            "small_percent": 50,
            "sensor_count": 0,
            "votes_big": 0,
            "votes_small": 0,
            "reason": f"আরও {missing}টি ফলাফল যোগ করো।",
            "engines": {}
        }

    sensors = sensor_analysis(sample)

    if not sensors:
        sensors = [frequency(sample)] * 100

    big_score = sum(sensors) / len(sensors)
    small_score = 100 - big_score

    votes_big = sum(x > 52 for x in sensors)
    votes_small = sum(x < 48 for x in sensors)

    agreement = max(votes_big, votes_small) / len(sensors)
    margin = abs(big_score - small_score)

    direction = "BIG" if big_score >= 50 else "SMALL"

    confidence = min(
        95,
        50 + margin * 0.45 + agreement * 15
    )

    vol = volatility(sample)

    if margin < 5:
        signal = "WAIT"
        reason = "BIG/SMALL স্কোর কাছাকাছি।"

    elif agreement < 0.55:
        signal = "WAIT"
        reason = "সেন্সরগুলোর মধ্যে পর্যাপ্ত সম্মতি নেই।"

    elif vol >= 4.5:
        signal = "WAIT"
        reason = "বাজারের ফলাফলে অস্থিরতা বেশি।"

    else:
        signal = direction
        reason = "100 statistical sensor-এর সম্মিলিত বিশ্লেষণ।"

    return {
        "mode": label,
        "signal": signal,
        "direction": direction,
        "confidence": round(confidence, 1),
        "big_percent": round(big_score, 1),
        "small_percent": round(small_score, 1),
        "sensor_count": len(sensors),
        "votes_big": votes_big,
        "votes_small": votes_small,
        "reason": reason,
        "volatility": vol,
        "engines": {
            "Frequency": round(frequency(sample), 1),
            "Recency": round(recency(sample), 1),
            "Momentum": round(momentum(sample), 1),
            "Transition": round(transition(sample), 1),
            "Pattern": round(pattern(sample), 1),
            "Streak": round(streak(sample), 1)
        }
    }


def get_state():
    p10 = calculate_prediction(results, "10P")
    p1m = calculate_prediction(results, "1M")

    checked = wins + losses

    last5 = settled[-5:]

    return {
        "running": True,
        "engine": "HEZY 100 SENSOR DUAL PERIOD",
        "signal_10p": p10,
        "signal_1m": p1m,
        "count": len(results),
        "big": sum(n >= 5 for n in results[-20:]),
        "small": sum(n < 5 for n in results[-20:]),
        "wins": wins,
        "losses": losses,
        "checked": checked,
        "win_rate": round(
            wins * 100 / checked, 1
        ) if checked else 0,
        "history": results[-40:],
        "last5": last5,
        "last5_wins": sum(x.get("win") is True for x in last5),
        "last5_losses": sum(x.get("win") is False for x in last5)
    }


HTML = r"""<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HEZY AI ULTRA</title>

<style>
*{box-sizing:border-box}
body{
 margin:0;padding:12px;
 background:#070c17;color:#f4f7ff;
 font-family:Arial,sans-serif
}
.main{max-width:760px;margin:auto}
h1{text-align:center;color:#42e6b1;font-size:27px}
.sub{text-align:center;color:#9db3ce;font-size:12px}
.card{
 background:#121e33;border:1px solid #293c5b;
 border-radius:17px;padding:16px;margin:13px 0
}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.panel{
 background:#0a1528;border:1px solid #293c5b;
 padding:13px;border-radius:13px;text-align:center
}
.signal{
 font-size:clamp(45px,12vw,76px);
 font-weight:900;margin:12px 0
}
.green{color:#28e6a3}
.red{color:#ff617b}
.yellow{color:#ffd166}
.conf{font-size:25px;font-weight:bold}
.muted{color:#a9bad0;font-size:12px;line-height:1.6}
.bar{height:10px;background:#293a52;border-radius:20px;overflow:hidden;margin:12px 0}
.fill{height:100%;width:0;background:#24d6a0}
.stat{
 background:#0a1528;padding:12px;
 border-radius:10px;text-align:center;color:#a9bad0;font-size:12px
}
.stat b{display:block;font-size:23px;color:white;margin-top:6px}
input{
 width:100%;padding:15px;font-size:23px;
 text-align:center;background:#091426;color:white;
 border:1px solid #425b7a;border-radius:10px
}
button{
 width:100%;padding:15px;margin-top:10px;
 border:0;border-radius:10px;background:#17c99a;
 color:#001b15;font-weight:bold;font-size:17px
}
.history{display:flex;flex-wrap:wrap;gap:7px}
.num{background:#293a52;padding:9px 12px;border-radius:7px}
.engine{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.engine div{background:#0a1528;border-radius:9px;padding:10px;font-size:13px}
</style>
</head>

<body>
<div class="main">

<h1>⚡ HEZY AI ULTRA</h1>
<div class="sub">100 SENSOR • DUAL PERIOD • BIG / SMALL</div>

<div class="card">
 <b>10 PERIOD SIGNAL</b>
 <div class="panel">
  <div id="s10" class="signal yellow">WAIT</div>
  <div class="muted">10 PERIOD ANALYSIS</div>
  <div id="c10" class="conf">0%</div>
  <div class="bar"><div id="f10" class="fill"></div></div>
  <div class="grid">
   <div class="stat">BIG<b id="b10">50%</b></div>
   <div class="stat">SMALL<b id="sm10">50%</b></div>
  </div>
  <p id="r10" class="muted">১০টি ফলাফল যোগ করো।</p>
  <div class="muted" id="v10">Sensors: 0</div>
 </div>
</div>

<div class="card">
 <b>1 MIN SIGNAL</b>
 <div class="panel">
  <div id="s1" class="signal yellow">WAIT</div>
  <div class="muted">1 MIN ANALYSIS</div>
  <div id="c1" class="conf">0%</div>
  <div class="bar"><div id="f1" class="fill"></div></div>
  <div class="grid">
   <div class="stat">BIG<b id="b1">50%</b></div>
   <div class="stat">SMALL<b id="sm1">50%</b></div>
  </div>
  <p id="r1" class="muted">১০টি ফলাফল যোগ করো।</p>
  <div class="muted" id="v1">Sensors: 0</div>
 </div>
</div>

<div class="card">
 <b>নতুন ফলাফল যোগ করো (০–৯)</b>
 <input id="digit" type="number" min="0" max="9"
 inputmode="numeric" placeholder="0 - 9">
 <button onclick="addResult()">SAVE RESULT</button>
 <p id="status" class="muted"></p>
 <p class="muted">রাউন্ড শেষ হওয়ার পর প্রকৃত ফলাফল একবার যোগ করবে।</p>
</div>

<div class="card">
 <b>PERFORMANCE</b>
 <div class="grid">
  <div class="stat">মোট ফলাফল<b id="count">0</b></div>
  <div class="stat">মোট WIN<b id="wins">0</b></div>
  <div class="stat">মোট LOSS<b id="losses">0</b></div>
  <div class="stat">WIN RATE<b id="rate">0%</b></div>
  <div class="stat">BIG · শেষ ২০<b id="big">0</b></div>
  <div class="stat">SMALL · শেষ ২০<b id="small">0</b></div>
 </div>
</div>

<div class="card">
 <b>100 SENSOR ENGINE</b>
 <div class="engine" id="engines"></div>
 <p class="muted">এগুলো পরিসংখ্যানভিত্তিক সেন্সর, প্রশিক্ষিত স্বতন্ত্র AI মডেল নয়।</p>
</div>

<div class="card">
 <b>সর্বশেষ ৫টি যাচাই</b>
 <div class="grid">
  <div class="stat">WIN<b id="lastwin">0</b></div>
  <div class="stat">LOSS<b id="lastloss">0</b></div>
 </div>
</div>

<div class="card">
 <b>সাম্প্রতিক ফলাফল</b>
 <div class="history" id="history"></div>
</div>

<div class="card muted">
Wingo ফলাফল অনিশ্চিত। Confidence হলো ইঞ্জিনের সম্মতির স্কোর,
জয়ের সম্ভাবনার নিশ্চয়তা নয়। কোনো Auto Trading নেই।
</div>

</div>

<script>
function setText(id,value){
 document.getElementById(id).textContent=value;
}

function renderSignal(d,prefix){
 const signal=d.signal||'WAIT';
 const el=document.getElementById(prefix);

 el.textContent=signal;
 el.className='signal '+(
  signal==='BIG'?'green':
  signal==='SMALL'?'red':'yellow'
 );
}

async function refresh(){
 try{
  const response=await fetch('/api/state',{cache:'no-store'});
  if(!response.ok)throw new Error('Server error');

  const d=await response.json();
  const a=d.signal_10p;
  const b=d.signal_1m;

  renderSignal(a,'s10');
  renderSignal(b,'s1');

  setText('c10',a.confidence+'%');
  setText('c1',b.confidence+'%');

  setText('b10',a.big_percent+'%');
  setText('sm10',a.small_percent+'%');
  setText('b1',b.big_percent+'%');
  setText('sm1',b.small_percent+'%');

  setText('r10',a.reason);
  setText('r1',b.reason);

  setText('v10','Sensors: '+a.sensor_count);
  setText('v1','Sensors: '+b.sensor_count);

  document.getElementById('f10').style.width=
   a.confidence+'%';
  document.getElementById('f1').style.width=
   b.confidence+'%';

  ['count','wins','losses','big','small'].forEach(k=>{
   setText(k,d[k]??0);
  });

  setText('rate',d.win_rate+'%');
  setText('lastwin',d.last5_wins);
  setText('lastloss',d.last5_losses);

  document.getElementById('history').innerHTML=
   (d.history||[]).map(n=>
    '<span class="num">'+n+'</span>'
   ).join('');

  const engines=document.getElementById('engines');
  engines.innerHTML='';

  Object.entries(a.engines||{}).forEach(([name,value])=>{
   const item=document.createElement('div');
   item.textContent=name+': '+value+'% BIG';
   engines.appendChild(item);
  });

 }catch(e){
  setText('status','সার্ভারের সঙ্গে সংযোগ হচ্ছে না।');
 }
}

async function addResult(){
 const input=document.getElementById('digit');
 const status=document.getElementById('status');
 const value=input.value.trim();

 if(!/^[0-9]$/.test(value)){
  status.textContent='০ থেকে ৯-এর মধ্যে সংখ্যা দাও।';
  return;
 }

 try{
  const response=await fetch('/api/add',{
   method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({digit:Number(value)})
  });

  const data=await response.json();

  if(!response.ok){
   throw new Error(data.error||'Save failed');
  }

  input.value='';
  status.textContent='ফলাফল সফলভাবে সেভ হয়েছে।';
  await refresh();

 }catch(e){
  status.textContent=e.message;
 }
}

document.getElementById('digit').addEventListener(
 'keydown',e=>{
  if(e.key==='Enter')addResult();
 }
);

refresh();
setInterval(refresh,5000);
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):

    def send_text(self, status, body, content_type="application/json; charset=utf-8"):
        encoded = body.encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        self.wfile.write(encoded)

    def do_GET(self):

        if self.path in ("/", "/index.html"):
            self.send_text(200, HTML, "text/html; charset=utf-8")

        elif self.path == "/health":
            self.send_text(
                200,
                json.dumps({"status": "ok"})
            )

        elif self.path == "/api/state":
            with lock:
                state = get_state()

            self.send_text(
                200,
                json.dumps(state, ensure_ascii=False)
            )

        else:
            self.send_text(
                404,
                json.dumps({"error": "Not found"})
            )

    def do_POST(self):
        global results, wins, losses, pending, settled

        if self.path != "/api/add":
            self.send_text(404, json.dumps({"error": "Not found"}))
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))

            if length <= 0 or length > 10000:
                raise ValueError("Invalid request size")

            payload = json.loads(self.rfile.read(length))

            digit = payload.get("digit") if isinstance(payload, dict) else None

            if (
                isinstance(digit, bool)
                or not isinstance(digit, int)
                or not 0 <= digit <= 9
            ):
                raise ValueError("০ থেকে ৯-এর মধ্যে একটি পূর্ণসংখ্যা দাও")

            with lock:

                actual = side(digit)

                # Verify previous signals before generating new ones.
                for mode in ("10P", "1M"):
                    old = pending.get(mode)

                    if old and old.get("signal") in ("BIG", "SMALL"):
                        won = old["signal"] == actual

                        if won:
                            wins += 1
                        else:
                            losses += 1

                        settled.append({
                            "period": mode,
                            "signal": old["signal"],
                            "actual": actual,
                            "digit": digit,
                            "win": won
                        })

                settled = settled[-500:]

                results.append(digit)
                results = results[-5000:]

                p10 = calculate_prediction(results, "10P")
                p1m = calculate_prediction(results, "1M")

                pending = {}

                if p10["signal"] in ("BIG", "SMALL"):
                    pending["10P"] = {
                        "signal": p10["signal"],
                        "confidence": p10["confidence"]
                    }

                if p1m["signal"] in ("BIG", "SMALL"):
                    pending["1M"] = {
                        "signal": p1m["signal"],
                        "confidence": p1m["confidence"]
                    }

                save_data()
                state = get_state()

            self.send_text(
                200,
                json.dumps(state, ensure_ascii=False)
            )

        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self.send_text(
                400,
                json.dumps({"error": str(error)}, ensure_ascii=False)
            )

        except OSError as error:
            print("Save error:", repr(error), flush=True)

            self.send_text(
                500,
                json.dumps({"error": "ডেটা সেভ করা যায়নি"})
            )

    def log_message(self, fmt, *args):
        print(fmt % args, flush=True)


if __name__ == "__main__":

    load_data()

    server = ThreadingHTTPServer(
        ("0.0.0.0", PORT),
        Handler
    )

    print("HEZY AI ULTRA DUAL PERIOD STARTED", flush=True)
    print("10 PERIOD + 1 MINUTE", flush=True)
    print("PORT:", PORT, flush=True)

    server.serve_forever()