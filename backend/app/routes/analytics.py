"""Lab-wide telemetry analytics for the Telemetry Analytics page.

Both endpoints read the persisted 1-minute aggregates (the `telemetry` table)
and never invent data: a PC that was off simply has no rows, and that shows up
as a gap in the charts and as fewer hours "on" in the usage summary.
"""
from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import func, literal_column, select

from ..auth import admin_required
from ..errors import ApiError
from ..extensions import db
from ..models import Computer, Telemetry
from ..services.settings import get_thresholds
from ..utils import iso
from .params import parse_range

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
