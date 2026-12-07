"""Aggregation, heartbeat watchdog and threshold alerts."""
from datetime import datetime, timedelta, timezone

from conftest import sample, ts

from app.extensions import db
from app.models import ComputerState, Telemetry, TelemetrySample
from app.services.telemetry import aggregate_pending, purge_raw_samples
from app.services.watchdog import check_heartbeats


def _minute_start(minutes_ago):
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    return now - timedelta(minutes=minutes_ago)


def test_aggregation_rolls_up_complete_windows(client, agent_headers):
    start = _minute_start(5)
    samples = [sample(base=start, seconds_ago=-s, cpu_pct=c, cpu_per_core=[c, c + 10])
               for s, c in ((5, 10.0), (15, 20.0), (25, 30.0))]
    samples.append(sample(seconds_ago=0, cpu_pct=99.0))  # current window: not aggregated yet
    client.post("/api/telemetry", json={"samples": samples}, headers=agent_headers)
    assert aggregate_pending() == 1
    row = db.session.query(Telemetry).one()
    assert row.sample_count == 3 and row.window_seconds == 60
    assert row.cpu_pct == 20.0 and row.cpu_pct_max == 30.0
    assert row.cpu_per_core == [20.0, 30.0]
    assert row.disk_read_rate == 0.5  # stored as a rate (MB/s), not a cumulative counter
    assert row.data_quality_status == "unavailable: cpu_temperature, fan_rpm"
    assert db.session.query(TelemetrySample).filter_by(aggregated=False).count() == 1
    assert aggregate_pending() == 0  # idempotent


def test_raw_samples_purged_after_retention(client, agent_headers, app):
    old = sample(seconds_ago=3600 * 30)
    client.post("/api/telemetry", json=old, headers=agent_headers)
    aggregate_pending()
    assert purge_raw_samples() == 1
    assert db.session.query(Telemetry).count() == 1  # the aggregate is kept


def test_sustained_high_cpu_raises_and_resolves_alert(client, admin, agent_headers):
    samples = [sample(base=_minute_start(m), seconds_ago=-10, cpu_pct=97.0) for m in range(7, 2, -1)]
    client.post("/api/telemetry", json={"samples": samples}, headers=agent_headers)
    client.post("/api/heartbeat", json={"computer_id": "PC01", "timestamp": ts()}, headers=agent_headers)
    aggregate_pending()
    alerts = admin.get("/api/alerts").json["alerts"]
    assert [(a["alert_type"], a["severity"]) for a in alerts] == [("sustained_high_cpu", "critical")]
    assert admin.get("/api/computers/PC01").json["computer"]["health"]["level"] == "critical"
    # Load drops: the alert resolves but stays in history.
    client.post("/api/telemetry", json=sample(base=_minute_start(2), seconds_ago=-10, cpu_pct=15.0),
                headers=agent_headers)
    aggregate_pending()
    assert admin.get("/api/alerts").json["alerts"] == []
    assert admin.get("/api/alerts?status=all").json["alerts"][0]["resolved_at"] is not None


def test_single_high_cpu_reading_is_not_an_alert(client, admin, agent_headers):
    client.post("/api/telemetry", json=sample(base=_minute_start(3), seconds_ago=-5, cpu_pct=100.0),
                headers=agent_headers)
    aggregate_pending()
    assert admin.get("/api/alerts").json["alerts"] == []


def test_missing_heartbeat_marks_unreachable_not_failed(client, admin, agent_headers):
    client.post("/api/heartbeat", json={"computer_id": "PC01", "timestamp": ts()}, headers=agent_headers)
    state = db.session.query(ComputerState).one()
    state.last_heartbeat = datetime.now(timezone.utc) - timedelta(minutes=5)
    db.session.commit()
    pc = admin.get("/api/computers/PC01").json["computer"]
    assert pc["status"]["connectivity_status"] == "unreachable"
    assert pc["health"]["level"] == "unknown"
    assert check_heartbeats() == 1
    alerts = admin.get("/api/alerts").json["alerts"]
    assert alerts[0]["alert_type"] == "missing_heartbeat" and alerts[0]["severity"] == "warning"
    assert "does not mean it has failed" in alerts[0]["message"]
    assert db.session.query(ComputerState).one().power_state == "awake"  # never inferred shutdown
    # Heartbeat returns: online again, alert resolved.
    client.post("/api/heartbeat", json={"computer_id": "PC01", "timestamp": ts()}, headers=agent_headers)
    assert admin.get("/api/alerts").json["alerts"] == []


def test_sleeping_pc_going_quiet_raises_no_alert(client, admin, agent_headers):
    client.post("/api/heartbeat", json={"computer_id": "PC01", "timestamp": ts()}, headers=agent_headers)
    client.post("/api/status", json={"computer_id": "PC01", "timestamp": ts(), "event_type": "sleep"},
                headers=agent_headers)
    state = db.session.query(ComputerState).one()
    state.last_heartbeat = datetime.now(timezone.utc) - timedelta(minutes=30)
    db.session.commit()
    check_heartbeats()
    assert admin.get("/api/alerts").json["alerts"] == []
    pc = admin.get("/api/computers/PC01").json["computer"]
    assert pc["status"]["power_state"] == "sleep"
    assert pc["health"]["level"] != "critical"
