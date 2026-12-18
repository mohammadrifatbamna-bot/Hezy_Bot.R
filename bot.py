#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
HEZY AI ULTRA V2
Machine Learning + Markov + Bayesian + 100 Statistical Sensors
Period Number + Last 2 Results
Signal only. No guaranteed prediction. No auto trading.
"""

import os
import json
import math
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = int(os.environ.get("PORT", "10000"))
DATA_DIR = os.environ.get("DATA_DIR", ".")
os.makedirs(DATA_DIR, exist_ok=True)
DB_FILE = os.path.join(DATA_DIR, "results.json")

LOCK = threading.RLock()

DEFAULT_DB = {
    "results": [],
    "pending": {"10P": None, "1M": None},
    "wins": 0,
    "losses": 0,
    "settled": 0
}


def load_db():
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for key, value in DEFAULT_DB.items():
            if key not in data:
                data[key] = value.copy() if isinstance(value, dict) else value
        return data
    except Exception:
        return json.loads(json.dumps(DEFAULT_DB))


DB = load_db()


def save_db():
    tmp = DB_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(DB, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DB_FILE)


def side_of(n):
    return "BIG" if int(n) >= 5 else "SMALL"


def sigmoid(x):
    x = max(-30, min(30, x))
    return 1.0 / (1.0 + math.exp(-x))


def features(values, index):
    """Features available before observing result[index]."""
    past = values[:index]
    last = past[-10:]

    if not last:
        return [0.0] * 16

    big = sum(1 for x in last if x >= 5)
    small = len(last) - big

    streak = 1
    for j in range(len(past) - 2, -1, -1):
        if side_of(past[j]) == side_of(past[-1]):
            streak += 1
        else:
            break

    f = [
        (big - small) / max(1, len(last)),
        (last[-1] >= 5) * 1.0,
        (last[-2] >= 5) * 1.0 if len(last) >= 2 else 0.5,
        (last[-3] >= 5) * 1.0 if len(last) >= 3 else 0.5,
        min(streak, 8) / 8.0,
        len(last) / 10.0,
    ]

    for window in (3, 5, 8, 10):
        s = past[-window:]
        rate = sum(1 for x in s if x >= 5) / max(1, len(s))
        f.append(rate)

    # Alternation ratio
    changes = sum(
        1 for a, b in zip(last[:-1], last[1:])
        if side_of(a) != side_of(b)
    )
    f.append(changes / max(1, len(last) - 1))

    # Last digit normalized
    f.append((last[-1] - 4.5) / 4.5)

    # Previous two outcomes
    f.append(1.0 if len(last) >= 2 and last[-1] >= 5 and last[-2] >= 5 else 0.0)
    f.append(1.0 if len(last) >= 2 and last[-1] < 5 and last[-2] < 5 else 0.0)

    return f


def train_ml(values):
    """
    Small pure-Python logistic regression.
    Trains only on historical information available before each target.
    """
    if len(values) < 200:
        return None

    samples = []
    labels = []

    start = max(10, len(values) - 1500)

    for i in range(start, len(values)):
        samples.append(features(values, i))
        labels.append(1.0 if values[i] >= 5 else 0.0)

    if len(samples) < 100:
        return None

    weights = [0.0] * len(samples[0])
    bias = 0.0
    learning_rate = 0.12
    epochs = 180

    for _ in range(epochs):
        grad = [0.0] * len(weights)
        grad_b = 0.0

        for x, y in zip(samples, labels):
            prediction = sigmoid(
                sum(a * b for a, b in zip(weights, x)) + bias
            )
            error = prediction - y

            for j in range(len(weights)):
                grad[j] += error * x[j]

            grad_b += error

        count = len(samples)

        for j in range(len(weights)):
            grad_value = grad[j] / count
            weights[j] -= learning_rate * (
                grad_value + 0.002 * weights[j]
            )

        bias -= learning_rate * grad_b / count

    return weights, bias, len(samples)


def ml_predict(values):
    model = train_ml(values)
    if model is None:
        return {
            "available": False,
            "probability_big": 50.0,
            "training_samples": 0
        }

    weights, bias, count = model
    x = features(values, len(values))
    probability = sigmoid(
        sum(a * b for a, b in zip(weights, x)) + bias
    )

    return {
        "available": True,
        "probability_big": round(probability * 100, 2),
        "training_samples": count
    }


def markov_predict(values):
    if len(values) < 10:
        return 50.0

    # Use last outcome as the Markov state.
    previous = side_of(values[-1])
    matches = []

    for i in range(1, len(values)):
        if side_of(values[i - 1]) == previous:
            matches.append(values[i] >= 5)

    if len(matches) < 5:
        return 50.0

    return (
        (sum(matches) + 2) / (len(matches) + 4)
    ) * 100


def bayesian_predict(values):
    sample = values[-30:]
    big = sum(1 for x in sample if x >= 5)
    small = len(sample) - big

    # Beta prior: equal starting probability.
    return ((big + 2) / (big + small + 4)) * 100


def trend_predict(values):
    sample = values[-10:]
    if not sample:
        return 50.0

    score = 0.0
    total = 0.0

    for i, value in enumerate(sample):
        weight = i + 1
        score += (1 if value >= 5 else -1) * weight
        total += weight

    return 50 + (score / max(1, total)) * 50


def reversal_predict(values):
    sample = values[-8:]
    if len(sample) < 3:
        return 50.0

    changes = sum(
        1 for a, b in zip(sample[:-1], sample[1:])
        if side_of(a) != side_of(b)
    )

    ratio = changes / (len(sample) - 1)

    if ratio > 0.65:
        return 50.0 + (0.5 - (sum(x >= 5 for x in sample) / len(sample))) * 30

    return 50.0


def sensor_votes(values):
    votes = []

    windows = [3, 4, 5, 6, 7, 8, 10, 12, 15, 20]

    for window in windows:
        sample = values[-window:]
        if not sample:
            continue

        for variant in range(10):
            recent = sample[-min(len(sample), variant + 2):]

            overall = sum(1 for x in sample if x >= 5)
            recent_big = sum(1 for x in recent if x >= 5)

            overall_rate = overall / len(sample)
            recent_rate = recent_big / len(recent)

            score = (
                (overall_rate - 0.5) * (1 + variant * 0.08)
                + (recent_rate - 0.5) * 0.7
            )

            if score > 0.025:
                votes.append(1)
            elif score < -0.025:
                votes.append(0)
            else:
                votes.append(-1)

    return votes


def backtest(values):
    if len(values) < 30:
        return {
            "tested": 0,
            "accuracy": None,
            "message": "Backtest-এর জন্য আরও ফলাফল প্রয়োজন"
        }

    correct = 0
    tested = 0

    # Simple rolling statistical backtest.
    start = max(20, len(values) - 100)

    for i in range(start, len(values)):
        past = values[:i]
        sample = past[-10:]

        big = sum(1 for x in sample if x >= 5)
        small = len(sample) - big

        if big == small:
            continue

        prediction = "BIG" if big > small else "SMALL"

        tested += 1
        if prediction == side_of(values[i]):
            correct += 1

    return {
        "tested": tested,
        "accuracy": round(correct / tested * 100, 2) if tested else None,
        "message": "Historical rolling test; future accuracy is not guaranteed"
    }


def analyze(values):
    if len(values) < 10:
        return {
            "signal": "WAIT",
            "confidence": 50,
            "big": 50,
            "small": 50,
            "sensors": 0,
            "agreement": 0,
            "ml_status": "TRAINING",
            "note": f"আরও {10 - len(values)}টি ফলাফল প্রয়োজন"
        }

    votes = sensor_votes(values)
    valid = [v for v in votes if v != -1]

    sensor_big = valid.count(1)
    sensor_small = valid.count(0)
    sensor_probability = (
        sensor_big / max(1, len(valid)) * 100
        if valid else 50
    )

    bayes = bayesian_predict(values)
    markov = markov_predict(values)
    trend = trend_predict(values)
    reversal = reversal_predict(values)
    ml = ml_predict(values)

    # ML gets included only after 200 historical results.
    components = [
        (sensor_probability, 0.25),
        (bayes, 0.20),
        (markov, 0.15),
        (trend, 0.15),
        (reversal, 0.05)
    ]

    if ml["available"]:
        components.append((ml["probability_big"], 0.20))

    total_weight = sum(weight for _, weight in components)
    probability = sum(
        value * weight for value, weight in components
    ) / total_weight

    big_pct = round(probability)
    small_pct = 100 - big_pct

    direction = "BIG" if probability >= 50 else "SMALL"
    confidence = max(big_pct, small_pct)

    component_votes = [
        "BIG" if value >= 50 else "SMALL"
        for value, _ in components
    ]

    agreement = round(
        component_votes.count(direction) /
        len(component_votes) * 100
    )

    # Conservative signal filter.
    signal = direction
    if confidence < 60 or agreement < 60:
        signal = "WAIT"

    if len(values) < 200:
        ml_status = "TRAINING - 200 RESULTS NEEDED"
    else:
        ml_status = "TRAINED" if ml["available"] else "TRAINING"

    return {
        "signal": signal,
        "raw_direction": direction,
        "confidence": confidence,
        "big": big_pct,
        "small": small_pct,
        "sensors": len(votes),
        "active_sensors": len(valid),
        "agreement": agreement,
        "ml_status": ml_status,
        "ml_probability_big": ml["probability_big"],
        "ml_samples": ml["training_samples"],
        "markov_big": round(markov, 1),
        "bayesian_big": round(bayes, 1),
        "trend_big": round(trend, 1),
        "backtest": backtest(values),
        "note": "Statistical ensemble; not a guaranteed prediction"
    }


def get_state():
    results = DB["results"]
    digits = [int(x["digit"]) for x in results]

    ten = analyze(digits[-10:])
    one = analyze(digits[-30:])

    return {
        "running": True,
        "engine": "HEZY AI ULTRA V2",
        "architecture": [
            "Machine Learning Logistic Regression",
            "Markov Probability",
            "Bayesian Probability",
            "Trend Analysis",
            "Reversal Analysis",
            "100 Statistical Sensors",
            "Rolling Backtest"
        ],
        "count": len(results),
        "results": results[-100:],
        "signal_10p": ten,
        "signal_1m": one,
        "wins": DB["wins"],
        "losses": DB["losses"],
        "settled": DB["settled"],
        "win_rate": round(
            DB["wins"] / max(1, DB["wins"] + DB["losses"]) * 100
        ),
        "ml_ready": len(digits) >= 200
    }


def add_result(digit, period=None):
    digit = int(digit)

    if digit < 0 or digit > 9:
        raise ValueError("Result অবশ্যই ০ থেকে ৯ হতে হবে")

    for key in ("10P", "1M"):
        pending = DB["pending"].get(key)

        if pending:
            if pending == side_of(digit):
                DB["wins"] += 1
            else:
                DB["losses"] += 1

            DB["settled"] += 1
            DB["pending"][key] = None

    DB["results"].append({
        "period": str(period) if period is not None else "",
        "digit": digit,
        "side": side_of(digit)
    })

    DB["results"] = DB["results"][-2000:]

    digits = [int(x["digit"]) for x in DB["results"]]

    ten = analyze(digits[-10:])
    one = analyze(digits[-30:])

    if ten["signal"] in ("BIG", "SMALL"):
        DB["pending"]["10P"] = ten["signal"]

    if one["signal"] in ("BIG", "SMALL"):
        DB["pending"]["1M"] = one["signal"]

    save_db()
    return get_state()


def add_last_two(period, first, second):
    if period is None:
        raise ValueError("Period Number দিতে হবে")

    period_num = int(period)
    first = int(first)
    second = int(second)

    if period_num < 2:
        raise ValueError("Period Number কমপক্ষে 2 হতে হবে")

    if not (0 <= first <= 9 and 0 <= second <= 9):
        raise ValueError("দুটি Result ০ থেকে ৯-এর মধ্যে হতে হবে")

    add_result(first, period_num - 1)
    return add_result(second, period_num)


HTML = r"""
<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HEZY AI ULTRA V2</title>
<style>
*{box-sizing:border-box}
body{margin:0;padding:14px;background:#061326;color:white;font-family:Arial}
.wrap{max-width:760px;margin:auto}
h1{text-align:center;color:#00e5ae}
.sub{text-align:center;color:#9db2c9;margin-bottom:18px}
.card{background:#10233c;border:1px solid #29415e;border-radius:16px;padding:16px;margin:13px 0}
h3{margin-top:0}
label{display:block;margin:10px 0 7px;color:#b9c9d9}
input{width:100%;padding:16px;border-radius:10px;border:1px solid #8194a9;background:#06172d;color:white;font-size:21px;text-align:center}
button{width:100%;padding:16px;margin-top:12px;border:0;border-radius:10px;background:#00c99c;color:#002a25;font-size:17px;font-weight:bold}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.signal{font-size:39px;text-align:center;font-weight:bold;padding:17px;background:#06172d;border-radius:12px}
.big{color:#00e5a8}.small{color:#ff637a}.wait{color:#ffc65c}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:9px}
.stat{background:#06172d;padding:12px;text-align:center;border-radius:10px;color:#a9bfd3}
.stat strong{display:block;font-size:23px;color:white;margin-top:5px}
.muted{color:#9db2c9;font-size:12px;line-height:1.6}
table{width:100%;border-collapse:collapse}
td,th{padding:9px;border-bottom:1px solid #29415e;text-align:center}
.engine{padding:8px;background:#07182c;border-radius:8px;margin:6px 0;color:#b5d3e8;font-size:13px}
</style>
</head>
<body>
<div class="wrap">
<h1>HEZY AI ULTRA V2</h1>
<div class="sub">MACHINE LEARNING + 100 SENSOR ENSEMBLE</div>

<div class="card">
<h3>Period + Last 2 Results</h3>
<label>Period Number</label>
<input id="period" type="number" inputmode="numeric" placeholder="Period Number">
<div class="grid">
<div><label>First Result</label><input id="first" type="number" min="0" max="9" placeholder="0-9"></div>
<div><label>Second Result</label><input id="second" type="number" min="0" max="9" placeholder="0-9"></div>
</div>
<button onclick="saveBoth()">SAVE BOTH RESULTS</button>
<div id="message" class="muted"></div>
</div>

<div class="card">
<h3>Single Result</h3>
<input id="single" type="number" min="0" max="9" placeholder="0-9">
<button onclick="saveSingle()">SAVE RESULT</button>
</div>

<div class="card">
<h3>10 PERIOD SIGNAL</h3>
<div id="signal10" class="signal wait">WAIT</div>
<div class="stats">
<div class="stat">BIG<strong id="big10">50%</strong></div>
<div class="stat">SMALL<strong id="small10">50%</strong></div>
<div class="stat">CONFIDENCE<strong id="conf10">50%</strong></div>
<div class="stat">AGREEMENT<strong id="agree10">0%</strong></div>
</div>
<p id="note10" class="muted">Waiting for results</p>
</div>

<div class="card">
<h3>1 MIN PANEL</h3>
<div id="signal1" class="signal wait">WAIT</div>
<div class="stats">
<div class="stat">BIG<strong id="big1">50%</strong></div>
<div class="stat">SMALL<strong id="small1">50%</strong></div>
<div class="stat">CONFIDENCE<strong id="conf1">50%</strong></div>
<div class="stat">AGREEMENT<strong id="agree1">0%</strong></div>
</div>
<p id="note1" class="muted">Waiting for results</p>
</div>

<div class="card">
<h3>AI ENGINE STATUS</h3>
<div class="engine" id="ml">Machine Learning: TRAINING</div>
<div class="engine" id="markov">Markov: --</div>
<div class="engine" id="bayes">Bayesian: --</div>
<div class="engine" id="trend">Trend: --</div>
<div class="engine" id="backtest">Backtest: --</div>
<div class="engine" id="sensor">Sensors: --</div>
</div>

<div class="card">
<h3>PERFORMANCE</h3>
<div class="stats">
<div class="stat">TOTAL RESULTS<strong id="count">0</strong></div>
<div class="stat">WIN<strong id="wins">0</strong></div>
<div class="stat">LOSS<strong id="losses">0</strong></div>
<div class="stat">WIN RATE<strong id="rate">0%</strong></div>
</div>
</div>

<div class="card">
<h3>RESULT HISTORY</h3>
<div style="overflow-x:auto">
<table>
<thead><tr><th>Period</th><th>Result</th><th>Side</th></tr></thead>
<tbody id="history"></tbody>
</table>
</div>
</div>

<p class="muted">
Signal-only system. No auto trading. Wingo results may be random.
Machine learning and statistical analysis cannot guarantee future outcomes.
The 1 MIN panel currently analyzes the last 30 entered results, not a live timer.
</p>
</div>

<script>
async function refresh(){
 try{
  const response=await fetch('/api/state');
  const s=await response.json();

  function panel(prefix,obj){
   const el=document.getElementById('signal'+prefix);
   el.textContent=obj.signal;
   el.className='signal '+(obj.signal==='BIG'?'big':obj.signal==='SMALL'?'small':'wait');

   document.getElementById('big'+prefix).textContent=obj.big+'%';
   document.getElementById('small'+prefix).textContent=obj.small+'%';
   document.getElementById('conf'+prefix).textContent=obj.confidence+'%';
   document.getElementById('agree'+prefix).textContent=obj.agreement+'%';

   document.getElementById('note'+prefix).textContent=
    obj.note+' | Sensors: '+obj.sensors+' | ML: '+obj.ml_status;
  }

  panel('10',s.signal_10p);
  panel('1',s.signal_1m);

  const a=s.signal_10p;
  document.getElementById('ml').textContent=
   'Machine Learning: '+a.ml_status+' | Samples: '+a.ml_samples;
  document.getElementById('markov').textContent=
   'Markov BIG probability: '+a.markov_big+'%';
  document.getElementById('bayes').textContent=
   'Bayesian BIG probability: '+a.bayesian_big+'%';
  document.getElementById('trend').textContent=
   'Trend BIG probability: '+a.trend_big+'%';
  document.getElementById('backtest').textContent=
   'Backtest: '+(a.backtest.accuracy===null?'Not enough data':a.backtest.accuracy+'%')+
   ' | Tested: '+a.backtest.tested;
  document.getElementById('sensor').textContent=
   'Sensors: '+a.sensors+' | Active: '+a.active_sensors;

  document.getElementById('count').textContent=s.count;
  document.getElementById('wins').textContent=s.wins;
  document.getElementById('losses').textContent=s.losses;
  document.getElementById('rate').textContent=s.win_rate+'%';

  document.getElementById('history').innerHTML=
   s.results.slice().reverse().slice(0,40).map(x=>
    '<tr><td>'+safe(x.period)+'</td><td>'+x.digit+'</td><td>'+x.side+'</td></tr>'
   ).join('');
 }catch(e){}
}

function safe(value){
 return String(value??'').replace(/[&<>"']/g,c=>({
 '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
 }[c]));
}

async function postData(data){
 const r=await fetch('/api/add',{
  method:'POST',
  headers:{'Content-Type':'application/json'},
  body:JSON.stringify(data)
 });
 const result=await r.json();
 if(!r.ok) throw new Error(result.error||'Save failed');
 return result;
}

async function saveBoth(){
 const period=document.getElementById('period').value.trim();
 const first=document.getElementById('first').value;
 const second=document.getElementById('second').value;

 if(!period||first===''||second===''){
  alert('Period Number এবং দুটি Result পূরণ করো');return;
 }
 if(+first<0||+first>9||+second<0||+second>9){
  alert('Result ০ থেকে ৯-এর মধ্যে হতে হবে');return;
 }

 try{
  await postData({
   period:period,
   last_two:[Number(first),Number(second)]
  });
  document.getElementById('message').textContent='দুটি ফলাফল সেভ হয়েছে';
  document.getElementById('first').value='';
  document.getElementById('second').value='';
  refresh();
 }catch(e){alert(e.message);}
}

async function saveSingle(){
 const v=document.getElementById('single').value;
 if(v===''||+v<0||+v>9){alert('০ থেকে ৯-এর মধ্যে ফলাফল দাও');return;}

 try{
  await postData({digit:Number(v)});
  document.getElementById('single').value='';
  refresh();
 }catch(e){alert(e.message);}
}

refresh();
setInterval(refresh,5000);
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):

    def send_json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path

        if path in ("/", "/index.html"):
            raw = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if path == "/health":
            return self.send_json({"status": "ok"})

        if path == "/api/state":
            with LOCK:
                return self.send_json(get_state())

        return self.send_json({"error": "Not Found"}, 404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/add":
            return self.send_json({"error": "Not Found"}, 404)

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 10000:
                raise ValueError("Invalid request")

            data = json.loads(self.rfile.read(length).decode("utf-8"))

            with LOCK:
                if "last_two" in data:
                    values = data["last_two"]
                    if not isinstance(values, list) or len(values) != 2:
                        raise ValueError("last_two must contain two digits")

                    state = add_last_two(
                        data.get("period"),
                        values[0],
                        values[1]
                    )
                elif "digit" in data:
                    state = add_result(
                        data["digit"],
                        data.get("period")
                    )
                else:
                    raise ValueError("digit or last_two required")

            return self.send_json({"success": True, "state": state})

        except Exception as e:
            return self.send_json({"error": str(e)}, 400)

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("HEZY AI ULTRA V2 STARTED ON PORT", PORT, flush=True)
    server.serve_forever()