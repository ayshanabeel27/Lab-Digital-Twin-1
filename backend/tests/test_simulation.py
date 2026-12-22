from datetime import timedelta

from app.extensions import db
from app.models import Computer, Prediction, SimulationRun, Telemetry
from app.utils import utcnow


def _load(pc_pk, minutes, end, cpu_of=lambda m: 5.0, temp_of=None, base_temp=40.0):
    for m in range(minutes):
        cpu = cpu_of(m)
        temp = temp_of(m) if temp_of else base_temp + 0.4 * cpu
        db.session.add(Telemetry(computer_pk=pc_pk, timestamp=end - timedelta(minutes=minutes - m), window_seconds=60,
                                 sample_count=6, cpu_pct=cpu, ram_pct=45.0, disk_pct=60.0, process_count=200,
                                 cpu_temperature=temp))


def _setup():
    pcs = {c.computer_id: c.id for c in db.session.query(Computer)}
    end = utcnow().replace(second=0, microsecond=0) - timedelta(hours=1)  # PCs are off "now"
    # PC01 varies its load, so its own temperature slope (0.4 °C per %) can be learnt.
    _load(pcs["PC01"], 120, end, cpu_of=lambda m: 5.0 + (m % 40))
    for cid in ("PC02", "PC03", "PC04"):
        _load(pcs[cid], 120, end)
    db.session.commit()
    return pcs


def test_full_load_raises_temperature_and_risk(app, admin):
    _setup()
    r = admin.post("/api/simulation/run", json={"computer_id": "PC01", "scenario_name": "full_load", "cpu_pct": 100})
    assert r.status_code == 201, r.json
    res = r.json["simulation_results"]
    assert r.json["simulated"] is True and res["simulated"] is True
    model = res["temperature_model"]
    assert model["source"] == "own_history" and model["coef"] > 0 and model["cpu_range_seen"] == [5.0, 44.0]
    base, sim = res["baseline"], res["scenario"]
    assert sim["values"]["cpu_pct"] == 100.0
    assert sim["values"]["cpu_temperature"] > base["values"]["cpu_temperature"] + 5
    assert sim["risk_score"] > base["risk_score"]
    assert any("never seen above" in w for w in res["warnings"])  # never above ~44 % CPU
    # Stored only as a simulation run; nothing written to telemetry or predictions.
    assert db.session.query(SimulationRun).count() == 1 and db.session.query(Prediction).count() == 0
    hist = admin.get("/api/simulation/history").json["runs"]
    assert hist[0]["computer_id"] == "PC01" and hist[0]["scenario_name"] == "full_load"
    assert admin.get(f"/api/simulation/{r.json['id']}").json["input_parameters"]["cpu_pct"] == 100.0


def test_flat_pc_uses_lab_pattern_and_room_assumption(app, admin):
    _setup()
    r = admin.post("/api/simulation/run", json={"computer_id": "PC02", "room_temp_delta_c": 5})
    res = r.json["simulation_results"]
    assert res["temperature_model"]["source"] == "lab_average"  # PC02's CPU never varied
    assert res["scenario"]["values"]["cpu_temperature"] == res["baseline"]["values"]["cpu_temperature"] + 5
    assert any("+1 °C in the room" in w for w in res["warnings"])


def test_simulation_input_errors(app, admin):
    _setup()
    assert admin.post("/api/simulation/run", json={"computer_id": "PC01"}).status_code == 400
    assert admin.post("/api/simulation/run", json={"computer_id": "PC01", "cpu_pct": 150}).status_code == 400
    assert admin.post("/api/simulation/run", json={"computer_id": "PC99", "cpu_pct": 50}).status_code == 404
    assert admin.post("/api/simulation/run", json={"computer_id": "PC10", "cpu_pct": 50}).status_code == 409
