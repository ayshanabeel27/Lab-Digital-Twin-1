"""Endpoints used by the Windows monitoring agents (per-PC API key)."""
from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

from ..auth import admin_required, device_required, require_json
from ..errors import ApiError
from ..extensions import db
from ..models import Computer, OccupancyStatus
from ..schemas import HeartbeatIn, OccupancyIn, StatusEventIn, TelemetryBatchIn, TelemetryIn
from ..services import alerts as alert_svc
from ..services import telemetry as telemetry_svc
from ..services.computers import ensure_state, get_computer, record_state_change
from ..services.settings import get_thresholds
from ..utils import iso, utcnow
from .params import parse_limit

bp = Blueprint("agents", __name__, url_prefix="/api")


def _own_pc(computer_id):
    if computer_id != g.device.name:
        raise ApiError(403, "forbidden", f"This agent key belongs to {g.device.name}, not {computer_id}.")
    return get_computer(computer_id, enabled_only=True)


@bp.post("/telemetry")
@device_required("agent")
def post_telemetry():
    """One sample, or {"samples": [...]} for buffered uploads (idempotent)."""
    data = require_json()
    if isinstance(data, dict) and "samples" in data:
        batch = TelemetryBatchIn.model_validate(data)
        if len(batch.samples) > _max_batch():
            raise ApiError(413, "batch_too_large", f"At most {_max_batch()} samples per request.")
        samples = batch.samples
    else:
        samples = [TelemetryIn.model_validate(data)]
    return jsonify(telemetry_svc.ingest_samples(g.device.name, samples)), 201


def _max_batch():
    from flask import current_app

    return current_app.config["MAX_BATCH_SIZE"]


@bp.post("/heartbeat")
@device_required("agent")
def heartbeat():
    body = HeartbeatIn.model_validate(require_json())
    pc = _own_pc(body.computer_id)
    state = ensure_state(pc)
    now = utcnow()
    was = state.connectivity_status
    # Use the server's receive time for liveness, so PC clock drift cannot
    # make a PC look online or offline.
    state.last_heartbeat = now
    state.agent_version = body.agent_version or state.agent_version
    changes = record_state_change(
        pc, state, body.timestamp,
        session_status=body.session_status, usage_status=body.usage_status,
        power_state=body.power_state, connectivity="online",
        details={"idle_seconds": body.idle_seconds} if body.idle_seconds is not None else None,
    )
    if was != "online":
        alert_svc.resolve_alert(pc.id, "missing_heartbeat", now)
    db.session.commit()
    return jsonify({
        "ok": True,
        "server_time": iso(now),
        "changed": sorted(changes),
        # Agents read their idle threshold from the server so it is configured in one place.
        "config": {"idle_threshold_s": get_thresholds()["idle_threshold_s"]},
    })


EVENT_EFFECTS = {
    "sleep": {"power_state": "sleep"},
    "wake": {"power_state": "awake", "connectivity": "online"},
    "shutdown": {"power_state": "shutdown"},
    "lock": {"session_status": "locked"},
    "unlock": {"session_status": "logged_in"},
    "logon": {"session_status": "logged_in"},
    "logoff": {"session_status": "logged_out", "usage_status": "unknown"},
    "agent_start": {"power_state": "awake", "connectivity": "online"},
    "agent_stop": {},
}


@bp.post("/status")
@device_required("agent")
def status_event():
    """Explicit OS events (sleep, wake, orderly shutdown, lock, logon...)."""
    body = StatusEventIn.model_validate(require_json())
    pc = _own_pc(body.computer_id)
    state = ensure_state(pc)
    if body.event_type in ("wake", "agent_start"):
        state.last_heartbeat = utcnow()
    record_state_change(pc, state, body.timestamp, event_type=body.event_type,
                        details=body.details, **EVENT_EFFECTS[body.event_type])
    db.session.commit()
    return jsonify({"ok": True}), 201


@bp.post("/occupancy")
@device_required("agent")
def post_occupancy():
    body = OccupancyIn.model_validate(require_json())
    pc = _own_pc(body.computer_id)
    state = ensure_state(pc)
    changes = record_state_change(
        pc, state, body.timestamp, session_status=body.session_status, usage_status=body.usage_status,
        details={"idle_seconds": body.idle_seconds} if body.idle_seconds is not None else None,
    )
    db.session.commit()
    return jsonify({"ok": True, "changed": sorted(changes)}), 201


@bp.get("/occupancy")
@admin_required
def get_occupancy():
    """Session/usage change history; ?computer_id= filters, ?limit= (max 1000)."""
    q = select(OccupancyStatus, Computer.computer_id).join(Computer, Computer.id == OccupancyStatus.computer_pk)
    if "computer_id" in request.args:
        q = q.where(Computer.computer_id == request.args["computer_id"])
    rows = db.session.execute(q.order_by(OccupancyStatus.timestamp.desc()).limit(parse_limit(request.args))).all()
    return jsonify({"occupancy": [
        {"computer_id": cid, "timestamp": iso(o.timestamp), "session_status": o.session_status,
         "usage_status": o.usage_status, "idle_seconds": o.idle_seconds, "source": o.source}
        for o, cid in rows
    ]})
