"""Computer lookup, current state and the JSON shape used by the dashboard."""
from datetime import timedelta

from flask import current_app

from ..errors import ApiError
from ..extensions import db
from ..models import (
    Alert,
    Computer,
    ComputerState,
    ComputerStatusEvent,
    OccupancyStatus,
    Prediction,
    TelemetrySample,
)
from ..utils import iso, utcnow


def get_computer(computer_id: str, *, enabled_only=False) -> Computer:
    pc = db.session.execute(db.select(Computer).where(Computer.computer_id == computer_id)).scalar_one_or_none()
    if pc is None:
        raise ApiError(404, "not_found", f"Computer {computer_id} is not registered.")
    if enabled_only and not pc.is_enabled:
        raise ApiError(403, "computer_disabled", f"Computer {computer_id} is disabled.")
    return pc


def ensure_state(pc: Computer) -> ComputerState:
    if pc.state is None:
        pc.state = ComputerState(computer_pk=pc.id, connectivity_status="unknown")
        db.session.add(pc.state)
        db.session.flush()
    return pc.state


def effective_connectivity(state: ComputerState | None, now=None) -> str:
    """'online' only with a heartbeat inside the timeout; never infers shutdown."""
    if state is None or state.last_heartbeat is None:
        return "unknown"
    now = now or utcnow()
    timeout = current_app.config["HEARTBEAT_TIMEOUT_S"]
    if now - state.last_heartbeat > timedelta(seconds=timeout):
        return "unreachable"
    return state.connectivity_status


def record_state_change(pc, state, when, *, session_status=None, usage_status=None,
                        power_state=None, connectivity=None, event_type="state_change",
                        source="agent", details=None):
    """Apply new values; log an event and an occupancy row only when something changed."""
    changes = {}
    for field, value in (
        ("session_status", session_status),
        ("usage_status", usage_status),
        ("power_state", power_state),
        ("connectivity_status", connectivity),
    ):
        if value is not None and getattr(state, field) != value:
            changes[field] = value
            setattr(state, field, value)
    if changes or event_type != "state_change":
        db.session.add(ComputerStatusEvent(
            computer_pk=pc.id,
            timestamp=when,
            session_status=state.session_status,
            usage_status=state.usage_status,
            power_state=state.power_state,
            connectivity_status=state.connectivity_status,
            event_type=event_type,
            source=source,
            event_details={"changed": changes, **(details or {})} if (changes or details) else None,
        ))
    if "session_status" in changes or "usage_status" in changes:
        db.session.add(OccupancyStatus(
            computer_pk=pc.id,
            timestamp=when,
            session_status=state.session_status,
            usage_status=state.usage_status,
            idle_seconds=(details or {}).get("idle_seconds"),
        ))
    return changes


TELEMETRY_FIELDS = (
    "cpu_pct", "cpu_per_core", "ram_pct", "ram_used_gb", "ram_available_gb", "disk_pct",
    "disk_read_rate", "disk_write_rate", "net_sent_rate", "net_recv_rate", "process_count",
    "cpu_temperature", "fan_rpm", "uptime_s",
)


def latest_sample(pc_pk):
    return db.session.execute(
        db.select(TelemetrySample)
        .where(TelemetrySample.computer_pk == pc_pk)
        .order_by(TelemetrySample.timestamp.desc())
        .limit(1)
    ).scalar_one_or_none()


def latest_prediction(pc_pk):
    return db.session.execute(
        db.select(Prediction).where(Prediction.computer_pk == pc_pk).order_by(Prediction.timestamp.desc()).limit(1)
    ).scalar_one_or_none()


def open_alerts_for(pc_pk):
    return db.session.execute(
        db.select(Alert).where(
            Alert.computer_pk == pc_pk, Alert.resolved_at.is_(None), Alert.acknowledged.is_(False)
        )
    ).scalars().all()


def health_for(pc, conn):
    """Health shown on the dashboard.

    Uses the latest stored prediction when one exists (phase 7). Until then it
    is derived transparently from open threshold alerts, and the response says
    so. An unreachable or unknown PC gets 'unknown', never 'critical'.
    """
    pred = latest_prediction(pc.id)
    if pred is not None:
        return {
            "level": pred.risk_level,
            "risk_score": pred.risk_score,
            "model_version": pred.model_version,
            "explanation_summary": pred.explanation_summary,
            "timestamp": iso(pred.timestamp),
            "source": "prediction",
        }
    if conn not in ("online", "sleep"):
        level, summary = "unknown", "No recent heartbeat, so health cannot be assessed."
    else:
        alerts = [a for a in open_alerts_for(pc.id) if a.alert_type != "missing_heartbeat"]
        if any(a.severity == "critical" for a in alerts):
            level = "critical"
        elif any(a.severity == "warning" for a in alerts):
            level = "warning"
        else:
            level = "healthy"
        summary = (
            "From open threshold alerts: " + "; ".join(a.message for a in alerts)
            if alerts else "No threshold alerts are open. No prediction model has run yet."
        )
    return {
        "level": level,
        "risk_score": None,
        "model_version": None,
        "explanation_summary": summary,
        "timestamp": None,
        "source": "threshold_alerts",
    }


def serialize_computer(pc: Computer, now=None, *, include_live=True) -> dict:
    now = now or utcnow()
    state = pc.state
    conn = effective_connectivity(state, now)
    if state is not None and state.power_state == "sleep" and conn != "online":
        conn_view = "sleep"
    else:
        conn_view = conn
    meter = next((m for m in pc.meters if m.is_enabled), None)
    out = {
        "source": "live",
        "computer_id": pc.computer_id,
        "room_id": pc.room_id,
        "computer_name": pc.computer_name,
        "model": pc.model,
        "operating_system": pc.operating_system,
        "hardware_details": pc.hardware_details,
        "is_enabled": pc.is_enabled,
        "created_at": iso(pc.created_at),
        "assigned_meter_id": meter.meter_id if meter else None,
        "status": {
            "session_status": state.session_status if state else None,
            "usage_status": state.usage_status if state else None,
            "power_state": state.power_state if state else None,
            "connectivity_status": "online" if conn == "online" else ("unknown" if conn == "unknown" else "unreachable"),
            "last_heartbeat": iso(state.last_heartbeat) if state else None,
            "agent_version": state.agent_version if state else None,
        },
    }
    if include_live:
        out["health"] = health_for(pc, conn_view)
        sample = latest_sample(pc.id)
        out["telemetry"] = (
            {"timestamp": iso(sample.timestamp), **{f: getattr(sample, f) for f in TELEMETRY_FIELDS},
             "data_quality_status": "cpu_temperature unavailable" if sample.cpu_temperature is None else "ok"}
            if sample else None
        )
    return out
