from datetime import timedelta

from flask import Blueprint, jsonify, request

from ..auth import admin_required, require_json
from ..errors import ApiError
from ..extensions import db
from ..models import Computer, ComputerStatusEvent
from ..schemas import ComputerCreate, ComputerUpdate
from ..services import telemetry as telemetry_svc
from ..services.computers import get_computer, serialize_computer
from ..utils import iso, utcnow
from .params import parse_range

bp = Blueprint("computers", __name__, url_prefix="/api/computers")


@bp.get("")
@admin_required
def list_computers():
    pcs = db.session.execute(db.select(Computer).order_by(Computer.computer_id)).scalars().all()
    now = utcnow()
    return jsonify({"computers": [serialize_computer(pc, now) for pc in pcs], "generated_at": iso(now)})


@bp.post("")
@admin_required
def create_computer():
    body = ComputerCreate.model_validate(require_json())
    if db.session.execute(db.select(Computer).where(Computer.computer_id == body.computer_id)).scalar_one_or_none():
        raise ApiError(409, "conflict", f"{body.computer_id} is already registered.")
    pc = Computer(**body.model_dump())
    db.session.add(pc)
    db.session.commit()
    return jsonify({"computer": serialize_computer(pc)}), 201


@bp.get("/<computer_id>")
@admin_required
def get_one(computer_id):
    return jsonify({"computer": serialize_computer(get_computer(computer_id))})


@bp.put("/<computer_id>")
@admin_required
def update_one(computer_id):
    pc = get_computer(computer_id)
    body = ComputerUpdate.model_validate(require_json())
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(pc, k, v)
    db.session.commit()
    return jsonify({"computer": serialize_computer(pc)})


@bp.get("/<computer_id>/status")
@admin_required
def status(computer_id):
    pc = get_computer(computer_id)
    data = serialize_computer(pc, include_live=False)
    events = db.session.execute(
        db.select(ComputerStatusEvent).where(ComputerStatusEvent.computer_pk == pc.id)
        .order_by(ComputerStatusEvent.timestamp.desc()).limit(50)
    ).scalars().all()
    data["recent_events"] = [
        {"timestamp": iso(e.timestamp), "event_type": e.event_type, "source": e.source,
         "session_status": e.session_status, "usage_status": e.usage_status,
         "power_state": e.power_state, "connectivity_status": e.connectivity_status,
         "details": e.event_details}
        for e in events
    ]
    return jsonify(data)


@bp.get("/<computer_id>/telemetry")
@admin_required
def telemetry(computer_id):
    """Latest raw sample plus the last hour of 1-minute aggregates."""
    pc = get_computer(computer_id)
    now = utcnow()
    rows = telemetry_svc.history(pc, now - timedelta(hours=1), now)
    return jsonify({
        "computer_id": pc.computer_id,
        "latest": serialize_computer(pc, now)["telemetry"],
        "aggregates": [_agg(r) for r in rows],
    })


@bp.get("/<computer_id>/history")
@admin_required
def history(computer_id):
    """Aggregated telemetry between ?from= and ?to= (ISO 8601, default last 24 h)."""
    pc = get_computer(computer_id)
    since, until = parse_range(request.args, default_hours=24)
    rows = telemetry_svc.history(pc, since, until)
    return jsonify({"computer_id": pc.computer_id, "from": iso(since), "to": iso(until),
                    "aggregates": [_agg(r) for r in rows]})


def _agg(r):
    return {c: (iso(getattr(r, c)) if c == "timestamp" else getattr(r, c)) for c in (
        "timestamp", "window_seconds", "sample_count", "cpu_pct", "cpu_pct_max", "cpu_per_core",
        "ram_pct", "ram_pct_max", "ram_used_gb", "ram_available_gb", "disk_pct", "disk_read_rate",
        "disk_write_rate", "disk_io_rate_max", "net_sent_rate", "net_recv_rate", "process_count",
        "cpu_temperature", "cpu_temperature_max", "fan_rpm", "fan_rpm_min", "data_quality_status")}
