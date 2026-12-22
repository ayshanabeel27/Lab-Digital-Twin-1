"""Lab-wide telemetry analytics for the Telemetry Analytics page.

Both endpoints read the persisted 1-minute aggregates (the `telemetry` table)
and never invent data: a PC that was off simply has no rows, and that shows up
as a gap in the charts and as fewer hours "on" in the usage summary.
"""
import csv
import io

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy import func, literal_column, select

from ..auth import admin_required
from ..errors import ApiError
from ..extensions import db
from ..models import Alert, Computer, ComputerStatusEvent, EnvironmentalReading, Prediction, Telemetry
from ..services.settings import get_thresholds
from ..utils import iso
from .params import parse_limit, parse_range

bp = Blueprint("analytics", __name__, url_prefix="/api/analytics")

# metric -> (average column, peak column, unit, warning-threshold key)
METRICS = {
    "cpu_pct": ("cpu_pct", "cpu_pct_max", "%", "cpu_warning_pct"),
    "ram_pct": ("ram_pct", "ram_pct_max", "%", "ram_warning_pct"),
    "cpu_temperature": ("cpu_temperature", "cpu_temperature_max", "°C", "cpu_temp_warning_c"),
    "disk_pct": ("disk_pct", "disk_pct", "%", "disk_warning_pct"),
}


def _r(v, digits=2):
    return None if v is None else round(float(v), digits)


def _bucket_minutes(args, default):
    try:
        minutes = int(args.get("bucket_minutes", default))
    except ValueError:
        raise ApiError(400, "bad_request", "'bucket_minutes' must be an integer.") from None
    if not 1 <= minutes <= 1440:
        raise ApiError(400, "bad_request", "'bucket_minutes' must be between 1 and 1440.")
    return minutes


@bp.get("/telemetry")
@admin_required
def telemetry_series():
    """One metric for every PC, averaged per N-minute bucket.

    ?metric=cpu_pct|ram_pct|cpu_temperature|disk_pct, ?from, ?to, ?bucket_minutes (default 15).
    Each point has the bucket's average, the lowest 1-minute average (lo) and
    the highest 1-minute peak (hi). Buckets without data are left out.
    """
    metric = request.args.get("metric", "cpu_pct")
    if metric not in METRICS:
        raise ApiError(400, "bad_request", f"'metric' must be one of {', '.join(METRICS)}.")
    avg_col, max_col, unit, limit_key = METRICS[metric]
    since, until = parse_range(request.args, default_hours=24)
    minutes = _bucket_minutes(request.args, 15)
    T = Telemetry
    col, peak = getattr(T, avg_col), getattr(T, max_col)
    bucket = func.date_bin(literal_column(f"interval '{minutes} minutes'"), T.timestamp,
                           literal_column("timestamp with time zone '2000-01-01 00:00:00+00'")).label("bucket")
    rows = db.session.execute(
        select(Computer.computer_id, bucket, func.avg(col), func.min(col), func.max(func.coalesce(peak, col)))
        .join(Computer, Computer.id == T.computer_pk)
        .where(T.timestamp >= since, T.timestamp < until, col.is_not(None))
        .group_by(Computer.computer_id, bucket)
        .order_by(Computer.computer_id, bucket)
    ).all()
    series = {}
    for cid, b, avg, lo, hi in rows:
        series.setdefault(cid, []).append({"timestamp": iso(b), "avg": _r(avg), "lo": _r(lo), "hi": _r(hi)})
    return jsonify({
        "metric": metric, "unit": unit, "warning": get_thresholds().get(limit_key),
        "from": iso(since), "to": iso(until), "bucket_minutes": minutes,
        "series": [{"computer_id": cid, "points": pts} for cid, pts in series.items()],
    })


@bp.get("/usage")
@admin_required
def usage_summary():
    """Per-PC summary and an hour-of-day usage grid for ?from / ?to (default 7 days).

    "Hours on" counts the minutes the Windows agent reported, so time spent in
    Ubuntu or switched off is not counted. The grid gives, for each PC and each
    hour of the day (lab time zone), the average minutes on per day.
    """
    since, until = parse_range(request.args, default_hours=24 * 7)
    tz = current_app.config["LAB_TIMEZONE"]
    T = Telemetry
    days = max((until - since).total_seconds() / 86400, 1 / 24)

    summary_rows = db.session.execute(
        select(Computer.computer_id, func.sum(T.window_seconds), func.avg(T.cpu_pct), func.max(T.cpu_pct_max),
               func.avg(T.ram_pct), func.avg(T.cpu_temperature), func.max(T.cpu_temperature_max),
               func.min(T.timestamp), func.max(T.timestamp))
        .join(Computer, Computer.id == T.computer_pk)
        .where(T.timestamp >= since, T.timestamp < until)
        .group_by(Computer.computer_id)
    ).all()
    by_pc = {r[0]: r for r in summary_rows}

    local_hour = func.extract("hour", func.timezone(tz, T.timestamp)).label("hour")
    grid_rows = db.session.execute(
        select(Computer.computer_id, local_hour, func.sum(T.window_seconds))
        .join(Computer, Computer.id == T.computer_pk)
        .where(T.timestamp >= since, T.timestamp < until)
        .group_by(Computer.computer_id, local_hour)
    ).all()
    grid = {}
    for cid, hour, secs in grid_rows:
        grid.setdefault(cid, [0.0] * 24)[int(hour)] = round(float(secs) / 60 / days, 1)

    pcs = db.session.execute(
        select(Computer.computer_id).where(Computer.is_enabled.is_(True)).order_by(Computer.computer_id)
    ).scalars().all()
    computers = []
    for cid in pcs:
        r = by_pc.get(cid)
        computers.append({
            "computer_id": cid,
            "hours_on": round(float(r[1]) / 3600, 2) if r else 0.0,
            "cpu_pct_avg": _r(r[2], 1) if r else None,
            "cpu_pct_peak": _r(r[3], 1) if r else None,
            "ram_pct_avg": _r(r[4], 1) if r else None,
            "cpu_temperature_avg": _r(r[5], 1) if r else None,
            "cpu_temperature_peak": _r(r[6], 1) if r else None,
            "first_seen": iso(r[7]) if r else None,
            "last_seen": iso(r[8]) if r else None,
            "minutes_by_hour": grid.get(cid, [0.0] * 24),
        })
    return jsonify({"from": iso(since), "to": iso(until), "days": round(days, 2), "timezone": tz,
                    "computers": computers})


# ---------------------------------------------------------------- reports

REPORT_COLUMNS = [
    ("period_start", "Period start"), ("pcs_used", "PCs used"), ("pc_hours_on", "PC hours on"),
    ("cpu_pct_avg", "Avg CPU %"), ("cpu_temperature_peak", "Peak CPU temp °C"),
    ("room_temp_avg", "Avg room temp °C"), ("room_temp_min", "Min room temp °C"),
    ("room_temp_max", "Max room temp °C"), ("humidity_avg", "Avg humidity %"),
    ("sensor_readings", "Sensor readings"), ("sensor_failed", "Sensor read failures"),
    ("alerts_critical", "Critical alerts"), ("alerts_warning", "Warning alerts"),
    ("alerts_info", "Info alerts"), ("alerts_simulated", "Of which simulated"),
]
EVENT_TYPES = ("logon", "logoff", "lock", "unlock", "sleep", "wake", "shutdown",
               "agent_start", "agent_stop", "heartbeat_timeout")


def _report(args):
    """Rows per day or week (lab time zone) for ?from / ?to (default 7 days)."""
    since, until = parse_range(args, default_hours=24 * 7)
    period = args.get("period", "day")
    if period not in ("day", "week"):
        raise ApiError(400, "bad_request", "'period' must be 'day' or 'week'.")
    tz = current_app.config["LAB_TIMEZONE"]

    def start_of(col):
        # Local calendar day / ISO week (Monday) of a UTC timestamp, as a date.
        return func.date_trunc(period, func.timezone(tz, col)).label("p")

    T, R, A = Telemetry, EnvironmentalReading, Alert
    rows = {}

    def row(p):
        key = p.date().isoformat()
        return rows.setdefault(key, {"period_start": key, **{k: None for k, _ in REPORT_COLUMNS[1:]}})

    for p, pcs, secs, cpu, tmax in db.session.execute(
        select(start_of(T.timestamp), func.count(func.distinct(T.computer_pk)), func.sum(T.window_seconds),
               func.avg(T.cpu_pct), func.max(T.cpu_temperature_max))
        .where(T.timestamp >= since, T.timestamp < until).group_by("p")
    ):
        r = row(p)
        r.update(pcs_used=pcs, pc_hours_on=round(float(secs) / 3600, 2), cpu_pct_avg=_r(cpu, 1),
                 cpu_temperature_peak=_r(tmax, 1))

    ok = R.data_quality_status == "ok"
    for p, tavg, tmin, tmax, havg, n, failed in db.session.execute(
        select(start_of(R.timestamp), func.avg(R.ambient_temperature).filter(ok),
               func.min(R.ambient_temperature).filter(ok), func.max(R.ambient_temperature).filter(ok),
               func.avg(R.humidity).filter(ok), func.count(), func.count().filter(~ok | R.data_quality_status.is_(None)))
        .where(R.timestamp >= since, R.timestamp < until).group_by("p")
    ):
        row(p).update(room_temp_avg=_r(tavg, 1), room_temp_min=_r(tmin, 1), room_temp_max=_r(tmax, 1),
                      humidity_avg=_r(havg, 1), sensor_readings=n, sensor_failed=failed)

    simulated = A.details["simulated"].astext == "true"
    for p, crit, warn, info, sim in db.session.execute(
        select(start_of(A.timestamp), func.count().filter(A.severity == "critical"),
               func.count().filter(A.severity == "warning"), func.count().filter(A.severity == "info"),
               func.count().filter(simulated))
        .where(A.timestamp >= since, A.timestamp < until).group_by("p")
    ):
        row(p).update(alerts_critical=crit, alerts_warning=warn, alerts_info=info, alerts_simulated=sim)

    for r in rows.values():
        for k in ("pcs_used", "pc_hours_on", "sensor_readings", "sensor_failed",
                  "alerts_critical", "alerts_warning", "alerts_info", "alerts_simulated"):
            r[k] = r[k] or 0
    return since, until, period, tz, [rows[k] for k in sorted(rows)]


@bp.get("/report")
@admin_required
def report():
    """Lab summary per day or week: PC use, room conditions, sensor health, alerts.

    ?period=day|week (default day), ?from, ?to (default the last 7 days).
    Periods with no data at all are left out.
    """
    since, until, period, tz, rows = _report(request.args)
    return jsonify({"from": iso(since), "to": iso(until), "period": period, "timezone": tz,
                    "columns": [{"key": k, "label": label} for k, label in REPORT_COLUMNS], "rows": rows})


@bp.get("/report.csv")
@admin_required
def report_csv():
    """The same report as a CSV download (opens in Excel)."""
    since, until, period, tz, rows = _report(request.args)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow([label for _, label in REPORT_COLUMNS])
    for r in rows:
        w.writerow(["" if r[k] is None else r[k] for k, _ in REPORT_COLUMNS])
    name = f"lab-report-{period}-{since.date().isoformat()}-to-{until.date().isoformat()}.csv"
    # BOM so Excel reads the °C signs correctly.
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.get("/events")
@admin_required
def events():
    """Logon, logoff, lock, sleep, wake, shutdown and agent events, newest first.

    ?from, ?to (default 7 days), ?computer_id=, ?limit= (default 300). Plain
    state-change bookkeeping rows are left out.
    """
    since, until = parse_range(request.args, default_hours=24 * 7)
    E = ComputerStatusEvent
    q = (select(E, Computer.computer_id).join(Computer, Computer.id == E.computer_pk)
         .where(E.timestamp >= since, E.timestamp < until, E.event_type.in_(EVENT_TYPES)))
    if "computer_id" in request.args:
        q = q.where(Computer.computer_id == request.args["computer_id"])
    rows = db.session.execute(q.order_by(E.timestamp.desc()).limit(parse_limit(request.args, 300, 2000))).all()
    return jsonify({"from": iso(since), "to": iso(until), "events": [
        {"computer_id": cid, "timestamp": iso(e.timestamp), "event_type": e.event_type, "source": e.source,
         "session_status": e.session_status, "power_state": e.power_state}
        for e, cid in rows]})


@bp.get("/risk-history")
@admin_required
def risk_history():
    """One PC's AI health-risk scores over time, oldest first, with the main
    reason for each. ?computer_id= (required), ?from, ?to (default 7 days)."""
    cid = request.args.get("computer_id")
    if not cid:
        raise ApiError(400, "bad_request", "'computer_id' is required.")
    pc = db.session.execute(select(Computer).where(Computer.computer_id == cid)).scalar_one_or_none()
    if pc is None:
        raise ApiError(404, "not_found", f"Computer {cid} is not registered.")
    since, until = parse_range(request.args, default_hours=24 * 7)
    rows = db.session.execute(
        select(Prediction).where(Prediction.computer_pk == pc.id, Prediction.timestamp >= since,
                                 Prediction.timestamp < until, Prediction.prediction_type == "health_risk")
        .order_by(Prediction.timestamp).limit(5000)
    ).scalars().all()

    def top(p):
        factors = (p.explanation or {}).get("factors") or []
        return max(factors, key=lambda f: f.get("points", 0)) if factors else None

    return jsonify({"computer_id": cid, "from": iso(since), "to": iso(until), "points": [
        {"timestamp": iso(p.timestamp), "risk_score": p.risk_score, "risk_level": p.risk_level,
         "summary": p.explanation_summary, "top_factor": top(p),
         "factors": (p.explanation or {}).get("factors") or []}
        for p in rows]})


@bp.get("/risk-drivers")
@admin_required
def risk_drivers():
    """What drove the AI health-risk scores across the lab in a window
    (?from, ?to, default 7 days): points per (kind, feature) summed over every
    assessment, the share of all points, and a per-PC summary."""
    since, until = parse_range(request.args, default_hours=24 * 7)
    rows = db.session.execute(
        select(Prediction, Computer.computer_id).join(Computer, Computer.id == Prediction.computer_pk)
        .where(Prediction.timestamp >= since, Prediction.timestamp < until, Prediction.prediction_type == "health_risk")
    ).all()
    levels = {"healthy": 0, "warning": 0, "critical": 0, "unknown": 0}
    drivers, pcs = {}, {}
    rank = {"unknown": 0, "healthy": 1, "warning": 2, "critical": 3}
    for p, cid in rows:
        levels[p.risk_level] = levels.get(p.risk_level, 0) + 1
        pc = pcs.setdefault(cid, {"computer_id": cid, "assessed": 0, "scores": [], "worst_level": "unknown", "drivers": {}})
        if p.risk_score is None:
            continue
        pc["assessed"] += 1
        pc["scores"].append(p.risk_score)
        if rank.get(p.risk_level, 0) > rank[pc["worst_level"]]:
            pc["worst_level"] = p.risk_level
        for f in (p.explanation or {}).get("factors") or []:
            key = (f.get("kind"), f.get("feature"))
            d = drivers.setdefault(key, {"kind": key[0], "feature": key[1], "points": 0.0, "count": 0})
            d["points"] += f.get("points", 0)
            d["count"] += 1
            pc["drivers"][key] = pc["drivers"].get(key, 0) + f.get("points", 0)
    total = sum(d["points"] for d in drivers.values()) or 1
    out = sorted(drivers.values(), key=lambda d: -d["points"])
    for d in out:
        d["points"] = round(d["points"], 1)
        d["share"] = round(d["points"] / total, 3)

    def pc_json(pc):
        top = max(pc["drivers"].items(), key=lambda kv: kv[1])[0] if pc["drivers"] else None
        s = pc["scores"]
        return {"computer_id": pc["computer_id"], "assessed": pc["assessed"], "worst_level": pc["worst_level"],
                "avg_score": round(sum(s) / len(s), 1) if s else None, "max_score": max(s) if s else None,
                "top_driver": {"kind": top[0], "feature": top[1]} if top else None}

    return jsonify({"from": iso(since), "to": iso(until), "assessed": sum(levels[k] for k in levels if k != "unknown"),
                    "levels": levels, "drivers": out,
                    "by_pc": [pc_json(pcs[k]) for k in sorted(pcs)]})
