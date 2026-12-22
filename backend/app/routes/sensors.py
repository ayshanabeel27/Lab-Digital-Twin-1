"""DHT22 and PZEM readings posted by the Raspberry Pi collectors (sensor key)."""
from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import func, literal_column, select
from sqlalchemy.dialects.postgresql import insert

from ..auth import admin_required, device_required, require_json
from ..errors import ApiError
from ..extensions import db
from ..models import Computer, EnergyMeter, EnergyReading, EnvironmentalReading
from ..schemas import EnergyIn, EnvironmentIn
from ..services import alerts as alert_svc
from ..services.computers import get_computer
from ..services.settings import get_thresholds
from ..utils import iso, utcnow
from .params import parse_limit, parse_range

bp = Blueprint("sensors", __name__, url_prefix="/api")


def _check_future(ts):
    from datetime import timedelta

    if ts > utcnow() + timedelta(seconds=current_app.config["MAX_CLOCK_SKEW_S"]):
        raise ApiError(422, "validation_error", "Reading timestamp is in the future; check the Pi clock.")


def _env_json(r):
    return {"sensor_id": r.sensor_id, "timestamp": iso(r.timestamp), "ambient_temperature": r.ambient_temperature,
            "humidity": r.humidity, "data_quality_status": r.data_quality_status, "source": "measured"}


@bp.post("/environment")
@device_required("sensor")
def post_environment():
    body = EnvironmentIn.model_validate(require_json())
    _check_future(body.timestamp)
    stmt = insert(EnvironmentalReading).values(**body.model_dump()).on_conflict_do_nothing(
        constraint="uq_env_sensor_ts")
    db.session.execute(stmt)
    limit = get_thresholds()["ambient_temp_warning_c"]
    if body.ambient_temperature is not None:
        if body.ambient_temperature >= limit:
            alert_svc.raise_alert(None, "ambient_temperature_high", "warning",
                                  f"Lab ambient temperature {body.ambient_temperature:.1f} °C ({body.sensor_id}).",
                                  "Check room cooling and ventilation.", when=body.timestamp)
        else:
            alert_svc.resolve_alert(None, "ambient_temperature_high", body.timestamp)
    db.session.commit()
    return jsonify({"ok": True}), 201


@bp.get("/environment")
@admin_required
def latest_environment():
    r = db.session.execute(
        select(EnvironmentalReading).order_by(EnvironmentalReading.timestamp.desc()).limit(1)
    ).scalar_one_or_none()
    if r is None:
        return jsonify({"reading": None})
    return jsonify({"reading": _env_json(r), **_env_json(r)})


@bp.get("/environment/history")
@admin_required
def environment_history():
    """Raw readings, or with ?bucket_minutes=N (1-1440) averages per N-minute
    bucket with each bucket's min and max, for longer ranges. Buckets with no
    readings are absent, so gaps (Pi switched off) stay visible."""
    since, until = parse_range(request.args, default_hours=24)
    t = get_thresholds()
    meta = {"from": iso(since), "to": iso(until), "ambient_temp_warning_c": t["ambient_temp_warning_c"]}
    if "bucket_minutes" not in request.args:
        rows = db.session.execute(
            select(EnvironmentalReading)
            .where(EnvironmentalReading.timestamp >= since, EnvironmentalReading.timestamp < until)
            .order_by(EnvironmentalReading.timestamp).limit(5000)
        ).scalars().all()
        return jsonify({**meta, "bucket_minutes": None, "readings": [_env_json(r) for r in rows]})
    try:
        minutes = int(request.args["bucket_minutes"])
    except ValueError:
        raise ApiError(400, "bad_request", "'bucket_minutes' must be an integer.") from None
    if not 1 <= minutes <= 1440:
        raise ApiError(400, "bad_request", "'bucket_minutes' must be between 1 and 1440.")
    R = EnvironmentalReading
    bucket = func.date_bin(literal_column(f"interval '{minutes} minutes'"), R.timestamp,
                           literal_column("timestamp with time zone '2000-01-01 00:00:00+00'")).label("bucket")
    rows = db.session.execute(
        select(bucket, func.avg(R.ambient_temperature), func.min(R.ambient_temperature),
               func.max(R.ambient_temperature), func.avg(R.humidity), func.min(R.humidity),
               func.max(R.humidity), func.count())
        .where(R.timestamp >= since, R.timestamp < until)
        .group_by(bucket).order_by(bucket)
    ).all()

    def r1(v):
        return None if v is None else round(float(v), 2)

    readings = [{"timestamp": iso(b), "ambient_temperature": r1(ta), "temperature_min": r1(tmin),
                 "temperature_max": r1(tmax), "humidity": r1(ha), "humidity_min": r1(hmin),
                 "humidity_max": r1(hmax), "count": n, "source": "measured"}
                for b, ta, tmin, tmax, ha, hmin, hmax, n in rows]
    return jsonify({**meta, "bucket_minutes": minutes, "readings": readings})


ENERGY_FIELDS = ("voltage", "current", "active_power", "energy_kwh", "frequency", "power_factor", "data_quality_status")


def _energy_json(r, meter_id, computer_id):
    return {"meter_id": meter_id, "computer_id": computer_id, "timestamp": iso(r.timestamp),
            **{f: getattr(r, f) for f in ENERGY_FIELDS}, "source": "measured"}


@bp.post("/energy")
@device_required("sensor")
def post_energy():
    body = EnergyIn.model_validate(require_json())
    _check_future(body.timestamp)
    meter = db.session.execute(select(EnergyMeter).where(EnergyMeter.meter_id == body.meter_id)).scalar_one_or_none()
    if meter is None or not meter.is_enabled:
        raise ApiError(404, "not_found", f"Energy meter {body.meter_id} is not registered or is disabled.")
    values = body.model_dump(exclude={"meter_id"})
    stmt = insert(EnergyReading).values(meter_pk=meter.id, computer_pk=meter.assigned_computer_pk, **values)
    db.session.execute(stmt.on_conflict_do_nothing(constraint="uq_energy_meter_ts"))
    db.session.commit()
    return jsonify({"ok": True}), 201


def _latest_per_meter():
    meters = db.session.execute(select(EnergyMeter).order_by(EnergyMeter.meter_id)).scalars().all()
    out = []
    for m in meters:
        r = db.session.execute(
            select(EnergyReading).where(EnergyReading.meter_pk == m.id).order_by(EnergyReading.timestamp.desc()).limit(1)
        ).scalar_one_or_none()
        pc = db.session.get(Computer, r.computer_pk) if r and r.computer_pk else None
        out.append((m, r, pc))
    return out


@bp.get("/energy")
@admin_required
def latest_energy():
    """Latest reading per meter. Power is measured only for metered PCs."""
    rows = _latest_per_meter()
    readings = [_energy_json(r, m.meter_id, pc.computer_id if pc else None) for m, r, pc in rows if r]
    powers = [x["active_power"] for x in readings if x["active_power"] is not None]
    return jsonify({
        "readings": readings,
        "total_active_power": round(sum(powers), 2) if powers else None,
        "timestamp": max((x["timestamp"] for x in readings), default=None),
    })


@bp.get("/energy/meters")
@admin_required
def meters():
    rows = db.session.execute(select(EnergyMeter).order_by(EnergyMeter.meter_id)).scalars().all()
    return jsonify({"meters": [
        {"meter_id": m.meter_id, "assigned_computer_id": m.assigned_computer.computer_id if m.assigned_computer else None,
         "model": m.model, "hardware_revision": m.hardware_revision,
         "communication_protocol": m.communication_protocol, "is_enabled": m.is_enabled}
        for m in rows
    ]})


@bp.get("/energy/computers/<computer_id>")
@admin_required
def energy_for_computer(computer_id):
    pc = get_computer(computer_id)
    since, until = parse_range(request.args, default_hours=24)
    rows = db.session.execute(
        select(EnergyReading, EnergyMeter.meter_id).join(EnergyMeter, EnergyMeter.id == EnergyReading.meter_pk)
        .where(EnergyReading.computer_pk == pc.id, EnergyReading.timestamp >= since, EnergyReading.timestamp < until)
        .order_by(EnergyReading.timestamp).limit(parse_limit(request.args, 5000, 20000))
    ).all()
    return jsonify({"computer_id": pc.computer_id, "measured": bool(rows),
                    "readings": [_energy_json(r, mid, pc.computer_id) for r, mid in rows]})
