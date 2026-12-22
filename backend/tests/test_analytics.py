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
