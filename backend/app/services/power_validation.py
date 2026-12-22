"""How accurately can a PC's power be estimated from its CPU usage?

The energy meter gives the measured power. The agent gives CPU usage. Both are
averaged over the same aggregation window (default 60 s) and compared:

    estimated power = idle power + watts per 1 % CPU x CPU %

The two constants are fitted to the meter by least squares, so testing on the
same minutes would flatter the result. Every minute is therefore estimated by
a model fitted WITHOUT the 5-minute block it belongs to (4-fold
cross-validation over blocks), and the errors come from those estimates only.

This validates the power estimate. It says nothing about the accuracy of the
CPU, RAM or temperature telemetry, or of the meter itself.
"""
import math
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import BigInteger, cast, func, select

from ..extensions import db
from ..models import EnergyReading, Telemetry
from ..utils import iso

MIN_READINGS = 3  # meter readings needed in a window (it is read every 10 s)
MIN_WINDOWS = 30
MIN_CPU_RANGE = 20.0  # percentage points; below this the slope is meaningless
BLOCK_S = 300
FOLDS = 4
MIN_POWER_FOR_PCT_W = 5.0  # percentage error explodes near 0 W
MAX_POINTS = 720
LOAD_LEVELS = (("idle", 0, 10), ("normal", 10, 40), ("medium", 40, 70), ("high", 70, 101))


def matched_windows(pc_pk, since, until) -> list[dict]:
    """Windows with both telemetry and enough valid meter readings."""
    w = current_app.config["AGGREGATION_WINDOW_S"]
    bucket = (cast(func.floor(func.extract("epoch", EnergyReading.timestamp) / w), BigInteger) * w).label("bucket")
    power = {
        int(b): float(p)
        for b, p in db.session.execute(
            select(bucket, func.avg(EnergyReading.active_power))
            .where(EnergyReading.computer_pk == pc_pk, EnergyReading.timestamp >= since,
                   EnergyReading.timestamp < until, EnergyReading.active_power.is_not(None),
                   EnergyReading.data_quality_status.is_(None) | (EnergyReading.data_quality_status == "ok"))
            .group_by(bucket).having(func.count() >= MIN_READINGS)
        )
    }
    rows = db.session.execute(
        select(Telemetry.timestamp, Telemetry.cpu_pct, Telemetry.ram_pct, Telemetry.cpu_temperature,
               Telemetry.disk_read_rate, Telemetry.disk_write_rate)
        .where(Telemetry.computer_pk == pc_pk, Telemetry.window_seconds == w, Telemetry.timestamp >= since,
               Telemetry.timestamp < until, Telemetry.cpu_pct.is_not(None))
        .order_by(Telemetry.timestamp)
    ).all()
    out = []
    for t, cpu, ram, temp, dr, dw in rows:
        epoch = int(t.timestamp())
        if epoch in power:
            io = None if dr is None and dw is None else round((dr or 0) + (dw or 0), 3)
            out.append({"epoch": epoch, "measured": power[epoch], "cpu_pct": cpu, "ram_pct": ram,
                        "cpu_temperature": temp, "disk_io_rate": io})
    return out


def fit(points) -> tuple[float, float] | None:
    """Least-squares (idle_w, w_per_cpu_pct), or None when CPU does not vary."""
    n = len(points)
    if n < 2:
        return None
    mx = sum(p["cpu_pct"] for p in points) / n
    my = sum(p["measured"] for p in points) / n
    sxx = sum((p["cpu_pct"] - mx) ** 2 for p in points)
    if sxx < 1e-9:
        return None
    slope = sum((p["cpu_pct"] - mx) * (p["measured"] - my) for p in points) / sxx
    return my - slope * mx, slope


def error_metrics(points) -> dict:
    """MAE, RMSE, bias in W; MAPE and accuracy (100 - MAPE) in %, null where not valid."""
    if not points:
        return {"windows": 0, "mae_w": None, "rmse_w": None, "bias_w": None, "mape_pct": None, "accuracy_pct": None}
    err = [p["estimated"] - p["measured"] for p in points]
    pct = [abs(p["estimated"] - p["measured"]) / p["measured"] * 100 for p in points
           if p["measured"] >= MIN_POWER_FOR_PCT_W]
    mape = sum(pct) / len(pct) if pct else None
    return {
        "windows": len(points),
        "mae_w": round(sum(abs(e) for e in err) / len(err), 2),
        "rmse_w": round(math.sqrt(sum(e * e for e in err) / len(err)), 2),
        "bias_w": round(sum(err) / len(err), 2),
        "mape_pct": round(mape, 2) if mape is not None else None,
        "accuracy_pct": round(max(0.0, 100 - mape), 2) if mape is not None else None,
    }


def cross_validate(points) -> bool:
    """Set p['estimated'] on every point from a model that never saw its block."""
    blocks = {b: i % FOLDS for i, b in enumerate(sorted({p["epoch"] // BLOCK_S for p in points}))}
    if len(blocks) < FOLDS:
        return False
    for k in range(FOLDS):
        model = fit([p for p in points if blocks[p["epoch"] // BLOCK_S] != k])
        if model is None:
            return False
        for p in points:
            if blocks[p["epoch"] // BLOCK_S] == k:
                p["estimated"] = model[0] + model[1] * p["cpu_pct"]
    return True


def _point_json(p):
    est = p.get("estimated")
    valid = est is not None and p["measured"] >= MIN_POWER_FOR_PCT_W
    return {
        "timestamp": iso(datetime.fromtimestamp(p["epoch"], tz=timezone.utc)),
        "measured_w": round(p["measured"], 2),
        "estimated_w": round(est, 2) if est is not None else None,
        "error_pct": round((est - p["measured"]) / p["measured"] * 100, 2) if valid else None,
        **{k: p[k] for k in ("cpu_pct", "ram_pct", "cpu_temperature", "disk_io_rate")},
    }


def validate_power(pc, since, until) -> dict:
    points = matched_windows(pc.id, since, until)
    cpus = [p["cpu_pct"] for p in points]
    cpu_range = max(cpus) - min(cpus) if cpus else 0.0
    problems = []
    if len(points) < MIN_WINDOWS:
        problems.append(f"Only {len(points)} minutes have both meter and PC data; at least {MIN_WINDOWS} are needed.")
    if points and cpu_range < MIN_CPU_RANGE:
        problems.append(f"CPU usage varied by only {cpu_range:.0f} points; run idle and heavy workloads so it varies "
                        f"by at least {MIN_CPU_RANGE:.0f}.")
    if not problems and not cross_validate(points):
        problems.append("The data covers too short a time to test the estimate on minutes it was not fitted to.")
    ok = not problems
    model = fit(points) if ok else None
    levels = []
    for name, lo, hi in LOAD_LEVELS:
        group = [p for p in points if lo <= p["cpu_pct"] < hi]
        levels.append({
            "level": name, "cpu_from_pct": lo, "cpu_to_pct": min(hi, 100),
            "measured_avg_w": round(sum(p["measured"] for p in group) / len(group), 2) if group else None,
            **error_metrics(group if ok else []), "windows": len(group),
        })
    step = max(1, math.ceil(len(points) / MAX_POINTS))
    return {
        "computer_id": pc.computer_id, "from": iso(since), "to": iso(until),
        "status": "ok" if ok else "insufficient_data", "problems": problems,
        "method": "Linear estimate from CPU usage, 4-fold cross-validated over 5-minute blocks",
        "model": {"idle_w": round(model[0], 2), "w_per_cpu_pct": round(model[1], 4)} if model else None,
        "metrics": {**error_metrics(points if ok else []), "windows": len(points)},
        "levels": levels,
        "points": [_point_json(p) for p in points[::step]],
    }
