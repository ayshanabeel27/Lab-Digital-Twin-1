"""What-if simulation for one PC, built on the health-risk engine.

A scenario overrides some of a PC's readings (CPU, RAM or disk use) and/or
warms the room. CPU temperature is not set directly: it is estimated from how
that PC's temperature has followed its CPU load in the stored telemetry, plus
the room change. The simulated readings are scored by the same engine as the
live AI page, against the PC's real history and the other PCs, and the run is
stored only in simulation_runs. Nothing is written to telemetry or predictions.
"""
from datetime import timedelta
from statistics import median

from sqlalchemy import func, select

from ..ai.engine import FEATURES, MODEL_VERSION, assess
from ..errors import ApiError
from ..extensions import db
from ..models import Computer, SimulationRun, Telemetry
from .predictions import HISTORY_DAYS, RECENT_MIN, _rows
from .settings import get_thresholds

MIN_FIT_ROWS = 30
MIN_CPU_STDEV = 4.0  # CPU % must vary at least this much (standard deviation) to trust a slope
ROOM_TO_CPU = 1.0  # assumption: +1 °C in the room ≈ +1 °C at the CPU
# Beyond the CPU load a PC was ever seen at, the fitted slope is not trusted
# (at low load temperatures jump quickly, then level off as the fans speed up),
# so a typical desktop value is used for the rest of the way.
TYPICAL_SLOPE = 0.3  # °C per % CPU
THROTTLE_C = 100.0  # desktop CPUs throttle at roughly 95-105 °C


def _fit(rows, min_stdev=MIN_CPU_STDEV):
    """Least-squares slope of CPU temperature on CPU %. Returns (slope, intercept, r2, n, cpu_lo, cpu_hi) or None."""
    pts = [(r["cpu_pct"], r["cpu_temperature"]) for r in rows
           if r.get("cpu_pct") is not None and r.get("cpu_temperature") is not None]
    if len(pts) < MIN_FIT_ROWS:
        return None
    xs = sorted(p[0] for p in pts)
    n = len(pts)
    mx = sum(xs) / n
    my = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    if (sxx / n) ** 0.5 < min_stdev:
        return None
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts)
    slope = sxy / sxx
    ss_tot = sum((p[1] - my) ** 2 for p in pts)
    ss_res = sum((p[1] - (my + slope * (p[0] - mx))) ** 2 for p in pts)
    return slope, my - slope * mx, (1 - ss_res / ss_tot) if ss_tot else 0.0, n, xs[0], xs[-1]


def _lab_fit(since, until):
    """Pooled slope across all PCs, each centred on its own means (so a hot PC doesn't skew it)."""
    pcs = db.session.execute(select(Computer.id)).scalars().all()
    centred, raw = [], []
    for pk in pcs:
        rows = [r for r in _rows(pk, since, until) if r["cpu_pct"] is not None and r["cpu_temperature"] is not None]
        if len(rows) < 10:
            continue
        mx = sum(r["cpu_pct"] for r in rows) / len(rows)
        my = sum(r["cpu_temperature"] for r in rows) / len(rows)
        centred += [{"cpu_pct": r["cpu_pct"] - mx + 50, "cpu_temperature": r["cpu_temperature"] - my + 50} for r in rows]
        raw += [r["cpu_pct"] for r in rows]
    fit = _fit(centred, min_stdev=MIN_CPU_STDEV / 2)
    return (*fit[:4], min(raw), max(raw)) if fit else None


def temperature_model(pc, since, until, history):
    own = _fit(history)
    if own and own[0] > 0:
        slope, _, r2, n, lo, hi = own
        return {"source": "own_history", "slope_c_per_pct": round(slope, 3), "r2": round(r2, 2), "rows": n,
                "cpu_range_seen": [round(lo, 1), round(hi, 1)],
                "text": f"Fitted on {n} minutes of {pc.computer_id}'s own data: between {lo:.0f} % and {hi:.0f} % CPU it ran "
                        f"about {slope * 10:.1f} °C hotter for every 10 % more CPU."}
    lab = _lab_fit(since, until)
    if lab and lab[0] > 0:
        slope, _, r2, n, lo, hi = lab
        return {"source": "lab_average", "slope_c_per_pct": round(slope, 3), "r2": round(r2, 2), "rows": n,
                "cpu_range_seen": [round(lo, 1), round(hi, 1)],
                "text": f"{pc.computer_id} has too little varied data, so the lab-wide pattern is used ({n} minutes, all PCs): "
                        f"between {lo:.0f} % and {hi:.0f} % CPU the PCs ran about {slope * 10:.1f} °C hotter for every 10 % more CPU."}
    return {"source": "assumed", "slope_c_per_pct": 0.3, "r2": None, "rows": 0, "cpu_range_seen": None,
            "text": "Not enough temperature data to learn from, so a typical desktop value is assumed: about 3 °C more for every 10 % more CPU."}


def _median(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return median(vals) if vals else None


def _result(a):
    return {"risk_score": a.risk_score, "risk_level": a.risk_level, "summary": a.summary,
            "recommended_action": a.recommended_action, "factors": [f.as_dict() for f in a.factors],
            "values": {k: (round(v, 1) if v is not None else None) for k, v in a.recent.items()}}


def run_simulation(computer_id, params, admin_id=None, scenario_name="custom"):
    pc = db.session.execute(select(Computer).where(Computer.computer_id == computer_id)).scalar_one_or_none()
    if pc is None:
        raise ApiError(404, "not_found", f"Computer {computer_id} is not registered.")
    last = db.session.execute(select(func.max(Telemetry.timestamp)).where(Telemetry.computer_pk == pc.id)).scalar()
    if last is None:
        raise ApiError(409, "no_data", f"{computer_id} has never sent telemetry, so there is no baseline to simulate from.")

    # Baseline: the PC's last 10 recorded minutes (it may be switched off now).
    ref = last + timedelta(minutes=1)
    recent_from = ref - timedelta(minutes=RECENT_MIN)
    history_from = ref - timedelta(days=HISTORY_DAYS)
    recent = _rows(pc.id, recent_from, ref)
    history = _rows(pc.id, history_from, recent_from)
    others = db.session.execute(select(Computer).where(Computer.id != pc.id, Computer.is_enabled.is_(True))).scalars().all()
    peers = {o.computer_id: rows for o in others if (rows := _rows(o.id, recent_from, ref))}
    thresholds = get_thresholds()
    baseline = assess(pc.computer_id, recent, history, peers, thresholds)

    model = temperature_model(pc, history_from, ref, history + recent)
    base_cpu, base_temp = _median(recent, "cpu_pct"), _median(recent, "cpu_temperature")
    target_cpu = params.get("cpu_pct")
    room = float(params.get("room_temp_delta_c") or 0.0)
    warnings = []
    sim_temp = None
    if base_temp is not None:
        seen = model.get("cpu_range_seen")
        delta = 0.0
        if target_cpu is not None and base_cpu is not None:
            top = seen[1] if seen else 100.0
            inside = min(target_cpu, max(top, base_cpu)) - base_cpu
            beyond = max(0.0, target_cpu - max(top, base_cpu))
            delta = model["slope_c_per_pct"] * inside + TYPICAL_SLOPE * beyond
            if beyond > 5:
                who = f"{computer_id} was never" if model["source"] == "own_history" else "No lab PC was ever"
                warnings.append(f"{who} seen above {top:.0f} % CPU. Up to there the temperature follows the "
                                f"measured pattern; above it a typical desktop rate ({TYPICAL_SLOPE * 10:.0f} °C per 10 %) "
                                "is assumed, so treat the result as a rough estimate.")
        raw_temp = base_temp + delta + ROOM_TO_CPU * room
        sim_temp = max(0.0, min(THROTTLE_C, raw_temp))
        if raw_temp > THROTTLE_C:
            warnings.append(f"The estimate goes past {THROTTLE_C:.0f} °C. Real CPUs slow themselves down there to protect "
                            "themselves (thermal throttling), so the PC would get slower rather than hotter.")
    else:
        warnings.append(f"{computer_id} does not report CPU temperature (LibreHardwareMonitor not running), "
                        "so only CPU, RAM and disk are simulated.")
    if room:
        warnings.append(f"The room effect assumes +1 °C in the room gives +1 °C at the CPU; "
                        "there is not yet enough room-temperature data to measure it.")

    overrides = {k: float(params[k]) for k in ("cpu_pct", "ram_pct", "disk_pct") if params.get(k) is not None}
    if sim_temp is not None:
        overrides["cpu_temperature"] = round(sim_temp, 1)
    simulated_rows = [{**r, **overrides} for r in recent]
    simulated = assess(pc.computer_id, simulated_rows, history, peers, thresholds)

    results = {
        "simulated": True,
        "baseline_time": recent[-1]["timestamp"].isoformat() if recent else None,
        "baseline": _result(baseline),
        "scenario": _result(simulated),
        "temperature_model": model,
        "warnings": warnings,
        "features": list(FEATURES),
    }
    run = SimulationRun(admin_id=admin_id, computer_pk=pc.id, scenario_name=scenario_name[:64],
                        input_parameters={"computer_id": computer_id, **params},
                        simulation_results=results, model_version=f"{MODEL_VERSION}+sim-1")
    db.session.add(run)
    db.session.commit()
    return run
