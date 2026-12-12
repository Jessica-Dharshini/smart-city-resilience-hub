from flask import Flask, request, jsonify, send_from_directory
import statistics, heapq, time
from collections import deque, defaultdict

app = Flask(__name__, static_folder="static")

@app.route("/")
def home():
    return send_from_directory("static", "index.html")

@app.route("/sw.js")
def sw():
    return send_from_directory("static", "sw.js")

# ============ MODULE 1: LEAK / OUTAGE DETECTION ============
readings = defaultdict(lambda: deque(maxlen=20))
alerts = []

@app.route("/api/telemetry", methods=["POST"])
def telemetry():
    d = request.get_json()
    sid, p = d["sensor_id"], float(d["pressure"])
    hist = readings[sid]
    alert = None
    if len(hist) >= 5:
        mean = statistics.mean(hist)
        sd = statistics.pstdev(hist) or 0.5
        z = (p - mean) / sd
        drop = (mean - p) / mean * 100
        if drop > 15 or z < -3:
            sev = "CRITICAL" if drop > 30 else "WARNING"
            alert = {"sensor": sid, "severity": sev,
                     "msg": f"Pressure {p} vs normal {mean:.1f} ({drop:.0f}% drop). Possible leak/fault.",
                     "time": time.strftime("%H:%M:%S")}
            alerts.insert(0, alert)
    if alert is None:
        hist.append(p)  # only normal data builds the baseline
    return jsonify({"alert": alert})

@app.route("/api/alerts")
def get_alerts():
    return jsonify(alerts[:20])

# ============ MODULE 2: WASTE VERIFICATION ============
RULES = {  # local sorting rules (edit for your city)
    "plastic bottle": "recycling", "newspaper": "recycling",
    "glass jar": "recycling", "banana peel": "compost",
    "food scraps": "compost", "chip packet": "landfill",
    "diaper": "landfill", "battery": "hazardous"}
scores = defaultdict(int)
stats = {"total": 0, "wrong": 0}

@app.route("/api/waste/rules")
def rules():
    return jsonify({"items": list(RULES), "bins": sorted(set(RULES.values()))})

@app.route("/api/waste/verify", methods=["POST"])
def verify():
    d = request.get_json()
    user, item, bin_ = d["user"], d["item"], d["bin"]
    correct_bin = RULES.get(item)
    stats["total"] += 1
    ok = correct_bin == bin_
    if ok:
        scores[user] += 10
        msg = "Correct! +10 points"
    else:
        stats["wrong"] += 1
        scores[user] -= 2
        msg = f"Contamination! '{item}' belongs in {correct_bin}."
    return jsonify({"correct": ok, "message": msg, "score": scores[user]})

@app.route("/api/waste/stats")
def waste_stats():
    board = sorted(scores.items(), key=lambda x: -x[1])[:5]
    rate = round(stats["wrong"] / stats["total"] * 100, 1) if stats["total"] else 0
    return jsonify({"contamination_rate": rate, "leaderboard": board})

# ============ MODULE 3: OFFLINE ALERT MESH + SHELTER ROUTING ============
NODES = {"A": "Market", "B": "Bridge", "C": "Hospital",
         "D": "Riverside", "E": "School Shelter", "F": "Stadium Shelter"}
EDGES = [("A","B",2),("A","C",4),("B","D",3),("B","E",6),("C","E",2),("D","F",4),("E","F",3)]
SHELTERS = {"E": {"capacity": 200, "occupied": 120}, "F": {"capacity": 300, "occupied": 300}}
blocked = set()
messages, seen_ids = [], set()

@app.route("/api/mesh/map")
def mesh_map():
    sh = {k: {"name": NODES[k], **v} for k, v in SHELTERS.items()}
    return jsonify({"nodes": NODES, "shelters": sh,
                    "blocked": [sorted(b) for b in blocked]})

@app.route("/api/mesh/sync", methods=["POST"])
def sync():
    """Store-and-forward: devices push queued messages when they get signal."""
    new = 0
    for m in request.get_json()["messages"]:
        if m["id"] not in seen_ids:  # de-duplicate
            seen_ids.add(m["id"]); messages.append(m); new += 1
    return jsonify({"accepted": new, "messages": messages[-30:]})

@app.route("/api/mesh/messages")
def get_msgs():
    return jsonify(messages[-30:])

@app.route("/api/mesh/block", methods=["POST"])
def block():
    d = request.get_json()
    blocked.add(frozenset((d["a"], d["b"])))
    return jsonify({"ok": True})

@app.route("/api/mesh/unblock", methods=["POST"])
def unblock():
    blocked.clear()
    return jsonify({"ok": True})

@app.route("/api/route")
def route():
    start = request.args.get("start", "A")
    dist = {n: float("inf") for n in NODES}; prev = {}
    dist[start] = 0; pq = [(0, start)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]: continue
        for a, b, w in EDGES:
            if u not in (a, b): continue
            v = b if u == a else a
            if frozenset((u, v)) in blocked: continue
            if d + w < dist[v]:
                dist[v] = d + w; prev[v] = u; heapq.heappush(pq, (d + w, v))
    best = None
    for s, info in SHELTERS.items():
        if info["occupied"] < info["capacity"] and dist[s] < float("inf"):
            if best is None or dist[s] < dist[best]: best = s
    if best is None:
        return jsonify({"error": "No reachable shelter with space"}), 404
    path = [best]
    while path[-1] != start: path.append(prev[path[-1]])
    path.reverse()
    return jsonify({"shelter": NODES[best], "distance_km": dist[best],
                    "path": [NODES[p] for p in path]})

if __name__ == "__main__":
    import os
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=False)