"""Telemetry storage policy.

1. Agents send a sample every 5-10 s. Samples land in `telemetry_samples`
   (raw staging) so every Gunicorn worker sees the same data.
2. The worker rolls complete windows (default 60 s) up into `telemetry`,
   evaluates threshold alerts on those aggregates, and marks samples done.
3. Raw samples older than RAW_TELEMETRY_RETENTION_H are deleted. Aggregates,
   events, alerts and predictions are kept; nothing else is ever purged.
"""
from datetime import timedelta, timezone

from flask import current_app
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from ..errors import ApiError
from ..extensions import db
from ..models import Computer, Telemetry, TelemetrySample
from ..utils import utcnow
from . import alerts as alert_svc
from .computers import ensure_state, get_computer
from .settings import get_thresholds

SAMPLE_COLUMNS = (
    "cpu_pct", "cpu_per_core", "ram_pct", "ram_used_gb", "ram_available_gb", "disk_pct",
    "disk_read_rate", "disk_write_rate", "net_sent_rate", "net_recv_rate", "process_count",
    "cpu_temperature", "fan_rpm", "uptime_s",
)


def ingest_samples(device_name: str, samples) -> dict:
    """Store validated samples for the agent's own computer. Duplicate
    timestamps (re-sent from the agent's buffer) are ignored."""
    now = utcnow()
    skew = timedelta(seconds=current_app.config["MAX_CLOCK_SKEW_S"])
    pcs = {}
    rows = []
    for s in samples:
        if s.computer_id != device_name:
            raise ApiError(403, "forbidden", f"This agent key belongs to {device_name}, not {s.computer_id}.")
        if s.timestamp > now + skew:
            raise ApiError(422, "validation_error", "Sample timestamp is in the future; check the PC clock.")
        pc = pcs.get(s.computer_id) or get_computer(s.computer_id, enabled_only=True)
        pcs[s.computer_id] = pc
        rows.append({"computer_pk": pc.id, "timestamp": s.timestamp, "received_at": now,
                     **{c: getattr(s, c) for c in SAMPLE_COLUMNS}})
    stored = db.session.execute(
        insert(TelemetrySample).values(rows).on_conflict_do_nothing(constraint="uq_sample_pc_ts")
        .returning(TelemetrySample.id)
    ).scalars().all()
    for pc in pcs.values():
        state = ensure_state(pc)
        latest = max(r["timestamp"] for r in rows if r["computer_pk"] == pc.id)
        if state.last_telemetry_at is None or latest > state.last_telemetry_at:
            state.last_telemetry_at = latest
    db.session.commit()
    return {"received": len(rows), "stored": len(stored)}


def _window_start(ts, window_s):
    epoch = int(ts.timestamp())
    from datetime import datetime

    return datetime.fromtimestamp(epoch - epoch % window_s, tz=timezone.utc)


def _mean(values):
    vals = [v for v in values if v is not None]
    return round(sum(vals) / len(vals), 3) if vals else None


def _max(values):
    vals = [v for v in values if v is not None]
    return max(vals) if vals else None


def _min(values):
    vals = [v for v in values if v is not None]
    return min(vals) if vals else None


def aggregate_pending(now=None) -> int:
    """Roll complete windows of raw samples into `telemetry`. Returns rows written."""
    now = now or utcnow()
    window_s = current_app.config["AGGREGATION_WINDOW_S"]
    # A window is complete once it ended; allow 2 windows for late samples.
    cutoff = _window_start(now, window_s) - timedelta(seconds=window_s)
    samples = db.session.execute(
        select(TelemetrySample)
        .where(TelemetrySample.aggregated.is_(False), TelemetrySample.timestamp < cutoff)
        .order_by(TelemetrySample.computer_pk, TelemetrySample.timestamp)
    ).scalars().all()
    groups = {}
    for s in samples:
        groups.setdefault((s.computer_pk, _window_start(s.timestamp, window_s)), []).append(s)

    written = 0
    for (pc_pk, start), items in groups.items():
        # Late samples for a window that was already aggregated are merged in
        # by recomputing that window from every raw sample still kept.
        items = db.session.execute(
            select(TelemetrySample).where(
                TelemetrySample.computer_pk == pc_pk,
                TelemetrySample.timestamp >= start,
                TelemetrySample.timestamp < start + timedelta(seconds=window_s),
            )
        ).scalars().all()
        col = lambda name: [getattr(i, name) for i in items]  # noqa: E731
        cores = [i.cpu_per_core for i in items if i.cpu_per_core]
        n_cores = min((len(c) for c in cores), default=0)
        per_core = [round(sum(c[k] for c in cores) / len(cores), 2) for k in range(n_cores)] if cores else None
        io = [(i.disk_read_rate or 0) + (i.disk_write_rate or 0) for i in items
              if i.disk_read_rate is not None or i.disk_write_rate is not None]
        missing = [name for name in ("cpu_temperature", "fan_rpm") if all(v is None for v in col(name))]
        values = dict(
            computer_pk=pc_pk, timestamp=start, window_seconds=window_s, sample_count=len(items),
            cpu_pct=_mean(col("cpu_pct")), cpu_pct_max=_max(col("cpu_pct")), cpu_per_core=per_core,
            ram_pct=_mean(col("ram_pct")), ram_pct_max=_max(col("ram_pct")),
            ram_used_gb=_mean(col("ram_used_gb")), ram_available_gb=_mean(col("ram_available_gb")),
            disk_pct=_mean(col("disk_pct")),
            disk_read_rate=_mean(col("disk_read_rate")), disk_write_rate=_mean(col("disk_write_rate")),
            disk_io_rate_max=max(io) if io else None,
            net_sent_rate=_mean(col("net_sent_rate")), net_recv_rate=_mean(col("net_recv_rate")),
            process_count=_mean(col("process_count")),
            cpu_temperature=_mean(col("cpu_temperature")), cpu_temperature_max=_max(col("cpu_temperature")),
            fan_rpm=_mean(col("fan_rpm")), fan_rpm_min=_min(col("fan_rpm")),
            data_quality_status=("unavailable: " + ", ".join(missing)) if missing else "ok",
        )
        stmt = insert(Telemetry).values(**values)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_telemetry_window",
            set_={k: stmt.excluded[k] for k in values if k not in ("computer_pk", "timestamp", "window_seconds")},
        )
        db.session.execute(stmt)
        db.session.execute(
            update(TelemetrySample).where(TelemetrySample.id.in_([i.id for i in items])).values(aggregated=True)
        )
        written += 1

    for pc_pk in {k[0] for k in groups}:
        evaluate_threshold_alerts(pc_pk)
    db.session.commit()
    return written


def evaluate_threshold_alerts(pc_pk):
    """Raise or resolve alerts from the most recent aggregates. High usage alone
    is reported as a performance condition, not as a failure."""
    t = get_thresholds()
    n = int(t["sustained_windows"])
    recent = db.session.execute(
        select(Telemetry).where(Telemetry.computer_pk == pc_pk).order_by(Telemetry.timestamp.desc()).limit(n)
    ).scalars().all()
    if not recent:
        return
    latest = recent[0]
    when = latest.timestamp

    def sustained(field, limit):
        vals = [getattr(r, field) for r in recent]
        return len(vals) >= n and all(v is not None and v >= limit for v in vals)

    mins = n * recent[0].window_seconds // 60

    for field, kind, label, action in (
        ("cpu_pct", "sustained_high_cpu", "CPU usage", "Check which processes are using the CPU. High usage alone is not a fault."),
        ("ram_pct", "high_ram", "RAM usage", "Check for processes with growing memory use."),
    ):
        if sustained(field, t[f"{field[:3]}_critical_pct"]):
            alert_svc.raise_alert(pc_pk, kind, "critical",
                                  f"{label} at or above {t[f'{field[:3]}_critical_pct']:.0f}% for {mins} minutes.",
                                  action, {"window_values": [getattr(r, field) for r in recent]}, when)
        elif sustained(field, t[f"{field[:3]}_warning_pct"]):
            alert_svc.raise_alert(pc_pk, kind, "warning",
                                  f"{label} at or above {t[f'{field[:3]}_warning_pct']:.0f}% for {mins} minutes.",
                                  action, {"window_values": [getattr(r, field) for r in recent]}, when)
        elif getattr(latest, field) is not None and getattr(latest, field) < t[f"{field[:3]}_warning_pct"]:
            alert_svc.resolve_alert(pc_pk, kind, when)

    if latest.disk_pct is not None:
        if latest.disk_pct >= t["disk_critical_pct"]:
            alert_svc.raise_alert(pc_pk, "disk_nearly_full", "critical",
                                  f"Disk {latest.disk_pct:.0f}% full.", "Free disk space.", None, when)
        elif latest.disk_pct >= t["disk_warning_pct"]:
            alert_svc.raise_alert(pc_pk, "disk_nearly_full", "warning",
                                  f"Disk {latest.disk_pct:.0f}% full.", "Free disk space.", None, when)
        else:
            alert_svc.resolve_alert(pc_pk, "disk_nearly_full", when)

    temp = latest.cpu_temperature
    if temp is not None:  # only when the PC can report it; never estimated
        if temp >= t["cpu_temp_critical_c"]:
            alert_svc.raise_alert(pc_pk, "high_cpu_temperature", "critical",
                                  f"CPU temperature {temp:.0f} °C.", "Check cooling and airflow.", None, when)
        elif temp >= t["cpu_temp_warning_c"]:
            alert_svc.raise_alert(pc_pk, "high_cpu_temperature", "warning",
                                  f"CPU temperature {temp:.0f} °C.", "Check cooling and airflow.", None, when)
        else:
            alert_svc.resolve_alert(pc_pk, "high_cpu_temperature", when)


def purge_raw_samples(now=None) -> int:
    """Delete aggregated raw samples older than the retention period."""
    now = now or utcnow()
    hours = current_app.config["RAW_TELEMETRY_RETENTION_H"]
    result = db.session.execute(
        delete(TelemetrySample).where(
            TelemetrySample.aggregated.is_(True),
            TelemetrySample.timestamp < now - timedelta(hours=hours),
        )
    )
    db.session.commit()
    return result.rowcount


def history(pc: Computer, since, until, limit=2000):
    rows = db.session.execute(
        select(Telemetry)
        .where(Telemetry.computer_pk == pc.id, Telemetry.timestamp >= since, Telemetry.timestamp < until)
        .order_by(Telemetry.timestamp)
        .limit(limit)
    ).scalars().all()
    return rows


def count_samples():
    return db.session.scalar(select(func.count()).select_from(TelemetrySample))
