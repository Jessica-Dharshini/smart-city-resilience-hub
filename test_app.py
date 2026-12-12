from app import app

c = app.test_client()

def test_leak_detected():
    for _ in range(6):
        c.post("/api/telemetry", json={"sensor_id": "T1", "pressure": 50})
    r = c.post("/api/telemetry", json={"sensor_id": "T1", "pressure": 25}).get_json()
    assert r["alert"]["severity"] == "CRITICAL"

def test_waste_contamination():
    r = c.post("/api/waste/verify", json={"user": "u", "item": "battery", "bin": "recycling"}).get_json()
    assert r["correct"] is False

def test_route_skips_full_shelter_and_blocked_road():
    c.post("/api/mesh/unblock")
    assert c.get("/api/route?start=A").get_json()["shelter"] == "School Shelter"
    c.post("/api/mesh/block", json={"a": "C", "b": "E"})
    r = c.get("/api/route?start=A").get_json()
    assert "Hospital" not in r["path"] or r["path"][-1] == "School Shelter"
    c.post("/api/mesh/unblock")

def test_message_dedupe():
    m = {"id": "x1", "sender": "a", "text": "help", "priority": "HIGH"}
    c.post("/api/mesh/sync", json={"messages": [m]})
    assert c.post("/api/mesh/sync", json={"messages": [m]}).get_json()["accepted"] == 0