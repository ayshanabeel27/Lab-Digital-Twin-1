from datetime import datetime, timedelta, timezone

from conftest import sample, ts

from app.extensions import db
from app.models import ComputerStatusEvent, OccupancyStatus, Telemetry, TelemetrySample


def test_pc_registration_seeded(admin):
    pcs = admin.get("/api/computers").json["computers"]
    assert [p["computer_id"] for p in pcs] == [f"PC{n:02d}" for n in range(1, 12)]
    pc1 = next(p for p in pcs if p["computer_id"] == "PC01")
    assert pc1["assigned_meter_id"] == "METER01"
    assert pc1["status"]["connectivity_status"] == "unknown"
    assert pc1["health"]["level"] == "unknown"
    assert pc1["telemetry"] is None


def test_register_and_update_computer(admin):
    r = admin.post("/api/computers", json={"computer_id": "PC12", "room_id": "LAB01"})
    assert r.status_code == 201
    assert admin.post("/api/computers", json={"computer_id": "PC12"}).status_code == 409
    assert admin.post("/api/computers", json={"computer_id": "laptop"}).status_code == 422
    r = admin.put("/api/computers/PC12", json={"is_enabled": False})
    assert r.json["computer"]["is_enabled"] is False


def test_telemetry_receipt_and_latest(client, admin, agent_headers):
    r = client.post("/api/telemetry", json=sample(cpu_pct=33.0), headers=agent_headers)
    assert r.status_code == 201 and r.json == {"received": 1, "stored": 1}
    pc = admin.get("/api/computers/PC01").json["computer"]
    assert pc["telemetry"]["cpu_pct"] == 33.0
    assert pc["telemetry"]["cpu_temperature"] is None  # unavailable stays null


def test_buffered_batch_is_idempotent(client, agent_headers):
    batch = {"samples": [sample(seconds_ago=s) for s in (30, 20, 10)]}
    assert client.post("/api/telemetry", json=batch, headers=agent_headers).json["stored"] == 3
    # The agent re-sends the same buffer after a network failure: nothing is duplicated.
    assert client.post("/api/telemetry", json=batch, headers=agent_headers).json["stored"] == 0
    assert db.session.query(TelemetrySample).count() == 3


def test_agent_cannot_post_for_another_pc(client, agent_headers):
    r = client.post("/api/telemetry", json=sample(pc="PC02"), headers=agent_headers)
    assert r.status_code == 403


def test_telemetry_validation(client, agent_headers):
    r = client.post("/api/telemetry", json=sample(cpu_pct=140), headers=agent_headers)
    assert r.status_code == 422 and r.json["error"]["details"][0]["field"] == "cpu_pct"
    naive = sample()
    naive["timestamp"] = "2026-12-07T09:00:00"
    assert client.post("/api/telemetry", json=naive, headers=agent_headers).status_code == 422
    future = sample()
    future["timestamp"] = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    assert client.post("/api/telemetry", json=future, headers=agent_headers).status_code == 422


def test_heartbeat_marks_online_and_records_transitions(client, admin, agent_headers):
    hb = {"computer_id": "PC01", "timestamp": ts(), "session_status": "logged_in", "usage_status": "active"}
    r = client.post("/api/heartbeat", json=hb, headers=agent_headers)
    assert r.status_code == 200 and r.json["config"]["idle_threshold_s"] == 300
    # Same state again: no new event.
    client.post("/api/heartbeat", json=hb, headers=agent_headers)
    client.post("/api/heartbeat", json={**hb, "usage_status": "idle", "idle_seconds": 400}, headers=agent_headers)
    st = admin.get("/api/computers/PC01/status").json
    assert st["status"]["connectivity_status"] == "online"
    assert st["status"]["usage_status"] == "idle"
    assert db.session.query(ComputerStatusEvent).count() == 2
    occ = db.session.query(OccupancyStatus).order_by(OccupancyStatus.timestamp).all()
    assert [(o.session_status, o.usage_status) for o in occ] == [("logged_in", "active"), ("logged_in", "idle")]
    assert occ[-1].idle_seconds == 400


def test_lock_logoff_sleep_wake_shutdown_events(client, admin, agent_headers):
    def ev(kind):
        return client.post("/api/status", json={"computer_id": "PC01", "timestamp": ts(), "event_type": kind},
                           headers=agent_headers)

    client.post("/api/heartbeat", json={"computer_id": "PC01", "timestamp": ts(), "session_status": "logged_in"},
                headers=agent_headers)
    ev("lock")
    assert admin.get("/api/computers/PC01").json["computer"]["status"]["session_status"] == "locked"
    ev("unlock")
    ev("logoff")
    assert admin.get("/api/computers/PC01").json["computer"]["status"]["session_status"] == "logged_out"
    ev("sleep")
    assert admin.get("/api/computers/PC01").json["computer"]["status"]["power_state"] == "sleep"
    ev("wake")
    ev("shutdown")
    status = admin.get("/api/computers/PC01/status").json
    assert status["status"]["power_state"] == "shutdown"
    kinds = [e["event_type"] for e in status["recent_events"]]
    assert {"lock", "unlock", "logoff", "sleep", "wake", "shutdown"} <= set(kinds)
    assert ev("reboot-ish").status_code == 422


def test_occupancy_endpoint(client, admin, agent_headers):
    r = client.post("/api/occupancy", json={"computer_id": "PC01", "timestamp": ts(),
                                            "session_status": "logged_in", "usage_status": "active"},
                    headers=agent_headers)
    assert r.status_code == 201
    rows = admin.get("/api/occupancy?computer_id=PC01").json["occupancy"]
    assert rows[0]["usage_status"] == "active" and rows[0]["source"] == "windows_agent"


def test_disabled_pc_rejected(client, admin, agent_headers):
    admin.put("/api/computers/PC01", json={"is_enabled": False})
    assert client.post("/api/telemetry", json=sample(), headers=agent_headers).status_code == 403
