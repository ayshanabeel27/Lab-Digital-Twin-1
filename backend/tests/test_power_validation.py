"""Meter vs estimated power. All readings are synthetic test data."""
import random
from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import db
from app.models import Computer, EnergyMeter, EnergyReading, Telemetry

URL = "/api/analytics/telemetry-validation"


def fill(cpus, watts, quality="ok", pc_id="PC01", per_minute=6):
    """One telemetry aggregate and `per_minute` meter readings per CPU value."""
    pc = db.session.execute(db.select(Computer).where(Computer.computer_id == pc_id)).scalar_one()
    meter = db.session.execute(db.select(EnergyMeter).where(EnergyMeter.meter_id == "METER01")).scalar_one()
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=len(cpus) + 5)
    for i, cpu in enumerate(cpus):
        t = start + timedelta(minutes=i)
        db.session.add(Telemetry(computer_pk=pc.id, timestamp=t, window_seconds=60, sample_count=6, cpu_pct=cpu))
        for k in range(per_minute):
            db.session.add(EnergyReading(meter_pk=meter.id, computer_pk=pc.id, timestamp=t + timedelta(seconds=10 * k),
                                         active_power=watts(cpu) if quality == "ok" else None,
                                         data_quality_status=quality))
    db.session.commit()


WORKLOADS = [3] * 15 + [25] * 15 + [55] * 15 + [90] * 15


def test_exact_linear_power_gives_no_error(admin):
    fill(WORKLOADS, lambda c: 40 + 0.8 * c)
    r = admin.get(URL).json
    assert r["status"] == "ok" and r["computer_id"] == "PC01"
    assert r["model"] == {"idle_w": pytest.approx(40, abs=0.01), "w_per_cpu_pct": pytest.approx(0.8, abs=0.001)}
    assert r["metrics"] == {"windows": 60, "mae_w": 0, "rmse_w": 0, "bias_w": pytest.approx(0), "mape_pct": 0,
                            "accuracy_pct": 100}
    assert [(x["level"], x["windows"]) for x in r["levels"]] == [("idle", 15), ("normal", 15), ("medium", 15), ("high", 15)]
    assert len(r["points"]) == 60 and r["points"][0]["error_pct"] == 0


def test_metrics_match_their_definitions(admin):
    rng = random.Random(1)
    fill(WORKLOADS, lambda c: 40 + 0.8 * c + rng.uniform(-8, 8))
    r = admin.get(URL).json
    pts = r["points"]
    errors = [p["estimated_w"] - p["measured_w"] for p in pts]
    assert r["metrics"]["mae_w"] == pytest.approx(sum(map(abs, errors)) / 60, abs=0.02) and r["metrics"]["mae_w"] > 0
    assert r["metrics"]["rmse_w"] == pytest.approx((sum(e * e for e in errors) / 60) ** 0.5, abs=0.02)
    assert r["metrics"]["mape_pct"] == pytest.approx(sum(abs(p["error_pct"]) for p in pts) / 60, abs=0.02)
    # Estimates are held out, so they are not simply the final model's own fit.
    fitted = [r["model"]["idle_w"] + r["model"]["w_per_cpu_pct"] * p["cpu_pct"] for p in pts]
    assert any(abs(f - p["estimated_w"]) > 0.05 for f, p in zip(fitted, pts))


@pytest.mark.parametrize("cpus, text", [(WORKLOADS[:10], "Only 10 minutes"), ([5, 8] * 30, "varied by only 3")])
def test_too_little_data_gives_reasons_not_numbers(admin, cpus, text):
    fill(cpus, lambda c: 40 + 0.8 * c)
    r = admin.get(URL).json
    assert r["status"] == "insufficient_data" and text in r["problems"][0]
    assert r["metrics"]["accuracy_pct"] is None and r["model"] is None


def test_failed_or_sparse_meter_readings_are_not_used(admin):
    fill(WORKLOADS, lambda c: None, quality="no_response")
    assert admin.get(URL).json["metrics"]["windows"] == 0


def test_sparse_minutes_are_skipped(admin):
    fill(WORKLOADS, lambda c: 40 + c, per_minute=2)
    assert admin.get(URL).json["metrics"]["windows"] == 0


def test_unmetered_pc_and_auth(client, admin):
    fill(WORKLOADS, lambda c: 40 + c)
    assert admin.get(URL + "?computer_id=PC03").json["metrics"]["windows"] == 0
    assert admin.get(URL + "?computer_id=PC99").status_code == 404
    admin.post("/api/auth/logout")
    assert client.get(URL).status_code == 401
