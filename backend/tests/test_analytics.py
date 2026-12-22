from datetime import timedelta

from app.extensions import db
from app.models import Computer, Telemetry
from app.utils import utcnow


def _rows(pc_pk, start, minutes, cpu=10.0, temp=40.0):
    for m in range(minutes):
        db.session.add(Telemetry(computer_pk=pc_pk, timestamp=start + timedelta(minutes=m), window_seconds=60,
                                 sample_count=6, cpu_pct=cpu, cpu_pct_max=cpu + 20, ram_pct=50.0,
                                 disk_pct=60.0, cpu_temperature=temp, cpu_temperature_max=temp + 5))


def test_telemetry_series_is_bucketed_per_pc(app, admin):
    pcs = {c.computer_id: c.id for c in db.session.query(Computer)}
    start = utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
    _rows(pcs["PC01"], start, 30, cpu=10.0)
    _rows(pcs["PC09"], start, 30, temp=78.0)
    db.session.commit()
    r = admin.get("/api/analytics/telemetry", query_string={
        "metric": "cpu_temperature", "bucket_minutes": 15,
        "from": (start - timedelta(minutes=1)).isoformat(), "to": (start + timedelta(hours=1)).isoformat()})
    assert r.status_code == 200
    body = r.get_json()
    assert body["unit"] == "°C" and body["warning"] == 80.0
    series = {s["computer_id"]: s["points"] for s in body["series"]}
    assert set(series) == {"PC01", "PC09"}  # PCs without data are not invented
    assert len(series["PC09"]) == 2
    assert series["PC09"][0] == {"timestamp": series["PC09"][0]["timestamp"], "avg": 78.0, "lo": 78.0, "hi": 83.0}


def test_telemetry_series_rejects_bad_metric(admin):
    assert admin.get("/api/analytics/telemetry?metric=fan_rpm").status_code == 400
    assert admin.get("/api/analytics/telemetry?bucket_minutes=0").status_code == 400


def test_usage_summary(app, admin):
    pcs = {c.computer_id: c.id for c in db.session.query(Computer)}
    start = utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=3)
    _rows(pcs["PC02"], start, 90, cpu=30.0)
    db.session.commit()
    r = admin.get("/api/analytics/usage", query_string={
        "from": start.isoformat(), "to": (start + timedelta(days=1)).isoformat()})
    body = r.get_json()
    pcs_out = {c["computer_id"]: c for c in body["computers"]}
    assert len(pcs_out) == 11
    assert pcs_out["PC02"]["hours_on"] == 1.5 and pcs_out["PC02"]["cpu_pct_avg"] == 30.0
    assert pcs_out["PC02"]["cpu_pct_peak"] == 50.0
    assert sum(pcs_out["PC02"]["minutes_by_hour"]) == 90.0  # one day, 90 minutes on
    assert pcs_out["PC05"]["hours_on"] == 0.0 and pcs_out["PC05"]["cpu_pct_avg"] is None


def test_analytics_needs_login(client):
    assert client.get("/api/analytics/usage").status_code == 401


def _report_data(pcs, start):
    from app.models import Alert, ComputerStatusEvent, EnvironmentalReading

    _rows(pcs["PC01"], start, 60, cpu=20.0, temp=50.0)
    _rows(pcs["PC02"], start, 30, cpu=10.0, temp=40.0)
    for m in range(0, 60, 10):
        db.session.add(EnvironmentalReading(sensor_id="DHT22_01", timestamp=start + timedelta(minutes=m),
                                            ambient_temperature=24.0 + m / 10, humidity=55.0, data_quality_status="ok"))
    db.session.add(EnvironmentalReading(sensor_id="DHT22_01", timestamp=start + timedelta(minutes=5),
                                        data_quality_status="read_failed"))
    db.session.add(Alert(computer_pk=pcs["PC09"], timestamp=start, alert_type="high_cpu_temperature",
                         severity="critical", message="[Simulated] hot", details={"simulated": True}))
    db.session.add(Alert(computer_pk=pcs["PC03"], timestamp=start, alert_type="high_ram", severity="warning",
                         message="RAM"))
    for i, kind in enumerate(("logon", "state_change", "lock")):
        db.session.add(ComputerStatusEvent(computer_pk=pcs["PC01"], timestamp=start + timedelta(minutes=i),
                                           event_type=kind, source="agent", session_status="logged_in"))
    db.session.commit()


def test_daily_report_and_csv(app, admin):
    pcs = {c.computer_id: c.id for c in db.session.query(Computer)}
    # 05:00 UTC = 10:30 in the lab, so everything falls on one local day.
    start = (utcnow() - timedelta(days=1)).replace(hour=5, minute=0, second=0, microsecond=0)
    _report_data(pcs, start)
    rng = {"from": (start - timedelta(hours=1)).isoformat(), "to": (start + timedelta(hours=2)).isoformat()}
    body = admin.get("/api/analytics/report", query_string=rng).get_json()
    assert body["period"] == "day" and len(body["rows"]) == 1
    r = body["rows"][0]
    assert r["period_start"] == start.date().isoformat()
    assert r["pcs_used"] == 2 and r["pc_hours_on"] == 1.5 and r["cpu_temperature_peak"] == 55.0
    assert r["room_temp_min"] == 24.0 and r["room_temp_max"] == 29.0 and r["humidity_avg"] == 55.0
    assert r["sensor_readings"] == 7 and r["sensor_failed"] == 1
    assert (r["alerts_critical"], r["alerts_warning"], r["alerts_simulated"]) == (1, 1, 1)

    csv_r = admin.get("/api/analytics/report.csv", query_string=rng)
    assert csv_r.status_code == 200 and csv_r.mimetype == "text/csv"
    assert "attachment" in csv_r.headers["Content-Disposition"]
    lines = csv_r.get_data(as_text=True).lstrip("\ufeff").strip().splitlines()
    assert lines[0].startswith("Period start,PCs used,PC hours on") and len(lines) == 2

    assert admin.get("/api/analytics/report?period=month").status_code == 400


def test_events_history(app, admin):
    pcs = {c.computer_id: c.id for c in db.session.query(Computer)}
    start = utcnow().replace(second=0, microsecond=0) - timedelta(hours=1)
    _report_data(pcs, start)
    events = admin.get("/api/analytics/events?computer_id=PC01").get_json()["events"]
    assert [e["event_type"] for e in events] == ["lock", "logon"]  # newest first, state_change left out
    assert admin.get("/api/analytics/events?computer_id=PC02").get_json()["events"] == []


def test_risk_history(app, admin):
    from app.models import Prediction

    pcs = {c.computer_id: c.id for c in db.session.query(Computer)}
    now = utcnow()
    for i, (score, level) in enumerate(((0.0, "healthy"), (32.3, "warning"))):
        factors = [] if not score else [{"feature": "cpu_temperature", "kind": "peers", "points": 22.3, "text": "hot"},
                                        {"feature": "cpu_temperature", "kind": "limit", "points": 10, "text": "near"}]
        db.session.add(Prediction(computer_pk=pcs["PC09"], timestamp=now - timedelta(minutes=10 - 5 * i),
                                  model_version="health-risk-1.0", risk_score=score, risk_level=level,
                                  prediction_type="health_risk", prediction_horizon="current",
                                  explanation={"factors": factors}, explanation_summary="s"))
    db.session.commit()
    pts = admin.get("/api/analytics/risk-history?computer_id=PC09").get_json()["points"]
    assert [p["risk_level"] for p in pts] == ["healthy", "warning"]
    assert pts[0]["top_factor"] is None and pts[1]["top_factor"]["kind"] == "peers"
    assert admin.get("/api/analytics/risk-history").status_code == 400
    assert admin.get("/api/analytics/risk-history?computer_id=PC99").status_code == 404


def test_risk_drivers(app, admin):
    from app.models import Prediction

    pcs = {c.computer_id: c.id for c in db.session.query(Computer)}
    now = utcnow()
    for cid, score, level, factors in (
            ("PC09", 32.0, "warning", [{"feature": "cpu_temperature", "kind": "peers", "points": 25.0},
                                       {"feature": "cpu_temperature", "kind": "limit", "points": 7.0}]),
            ("PC01", 0.0, "healthy", []), ("PC01", None, "unknown", [])):
        db.session.add(Prediction(computer_pk=pcs[cid], timestamp=now - timedelta(minutes=5), model_version="v",
                                  risk_score=score, risk_level=level, prediction_type="health_risk",
                                  prediction_horizon="current", explanation={"factors": factors}))
    db.session.commit()
    d = admin.get("/api/analytics/risk-drivers").get_json()
    assert d["assessed"] == 2 and d["levels"]["unknown"] == 1
    assert [(x["kind"], x["share"]) for x in d["drivers"]] == [("peers", 0.781), ("limit", 0.219)]
    by = {p["computer_id"]: p for p in d["by_pc"]}
    assert by["PC09"]["top_driver"] == {"kind": "peers", "feature": "cpu_temperature"}
    assert by["PC01"]["assessed"] == 1 and by["PC01"]["top_driver"] is None
