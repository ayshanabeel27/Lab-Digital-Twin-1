"""Health-risk engine (pure functions) and the prediction run over stored telemetry."""
from datetime import timedelta

from app.ai.engine import assess
from app.extensions import db
from app.models import Computer, Prediction, Telemetry
from app.services.predictions import run_predictions
from app.services.settings import DEFAULT_THRESHOLDS as T
from app.utils import utcnow


def rows(n, **vals):
    base = {"cpu_temperature": 40.0, "cpu_pct": 5.0, "ram_pct": 45.0, "disk_pct": 60.0, "process_count": 200}
    base.update(vals)
    return [dict(base) for _ in range(n)]


def peers(**vals):
    return {f"PC{i:02d}": rows(10, **vals) for i in range(2, 8)}


def test_normal_pc_is_healthy():
    a = assess("PC01", rows(10), rows(200), peers(), T)
    assert a.risk_level == "healthy" and a.risk_score == 0 and not a.factors
    assert a.data_quality == "ok"


def test_always_hot_pc_is_caught_by_peer_comparison():
    # Its own history is just as hot, so only the comparison with other PCs flags it.
    a = assess("PC09", rows(10, cpu_temperature=78.0), rows(200, cpu_temperature=78.0), peers(), T)
    kinds = {f.kind for f in a.factors}
    assert "peers" in kinds and "own_history" not in kinds
    assert a.risk_level == "warning"
    assert "other lab PCs" in a.summary and a.recommended_action.startswith("Check the PC's cooling")


def test_sudden_change_is_caught_by_own_history():
    a = assess("PC03", rows(10, ram_pct=85.0), rows(200, ram_pct=40.0), peers(ram_pct=85.0), T)
    assert [f.kind for f in a.factors] == ["own_history"]
    assert "unusually high for this PC" in a.factors[0].text


def test_critical_temperature_and_disk_limits():
    a = assess("PC07", rows(10, cpu_temperature=93.0, disk_pct=98.0), rows(200), peers(), T)
    assert a.risk_level == "critical" and a.risk_score == 100
    assert {f.kind for f in a.factors} >= {"limit"}


def test_too_little_data():
    assert assess("PC01", rows(2), rows(200), peers(), T).risk_level == "unknown"
    a = assess("PC01", rows(10), rows(5), peers(), T)
    assert a.data_quality == "limited_history" and a.risk_level == "healthy"
    a = assess("PC01", rows(10, cpu_temperature=None), rows(200, cpu_temperature=None), peers(), T)
    assert "no_cpu_temperature" in a.data_quality


def _telemetry(pc_pk, minutes, **vals):
    now = utcnow().replace(second=0, microsecond=0)
    for m in range(minutes):
        db.session.add(Telemetry(computer_pk=pc_pk, timestamp=now - timedelta(minutes=m + 1), window_seconds=60,
                                 sample_count=6, cpu_pct=vals.get("cpu_pct", 5.0), ram_pct=45.0, disk_pct=60.0,
                                 process_count=200, cpu_temperature=vals.get("cpu_temperature", 40.0)))


def test_run_predictions_and_api(app, admin):
    pcs = {c.computer_id: c.id for c in db.session.query(Computer)}
    for cid in ("PC01", "PC02", "PC03", "PC04"):
        _telemetry(pcs[cid], 60)
    _telemetry(pcs["PC09"], 60, cpu_temperature=79.0)
    db.session.commit()
    assert run_predictions() == 5  # PCs without recent data are skipped
    preds = {p["computer_id"]: p for p in admin.get("/api/predictions").get_json()["predictions"]}
    assert set(preds) == {"PC01", "PC02", "PC03", "PC04", "PC09"}
    assert preds["PC09"]["risk_level"] == "warning" and preds["PC01"]["risk_level"] == "healthy"
    assert preds["PC09"]["explanation"]["factors"][0]["kind"] == "peers"
    exp = admin.get("/api/explanations/PC09").get_json()
    assert exp["model_version"] == "health-risk-1.0" and exp["explanation"]["recent"]["cpu_temperature"] == 79.0
    assert admin.post("/api/predictions/run").get_json() == {"assessed": 5}
    assert db.session.query(Prediction).count() == 10
