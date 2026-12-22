"""Alerts, predictions, explanations, analytics, telemetry listing, settings."""
from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import func, select

from ..auth import admin_required, require_json
from ..errors import ApiError, not_implemented
from ..extensions import db
from ..models import Alert, BackupHistory, Computer, Prediction, SimulationRun, Telemetry
from ..services.computers import get_computer, serialize_computer
from ..services.settings import get_alert_recipients, get_thresholds, update_alert_recipients, update_thresholds
from ..utils import iso, utcnow
from .params import parse_limit, parse_range

bp = Blueprint("dashboard", __name__, url_prefix="/api")


def _alert_json(a):
    return {"id": a.id, "computer_id": a.computer.computer_id if a.computer else None,
            "timestamp": iso(a.timestamp), "alert_type": a.alert_type, "severity": a.severity,
            "message": a.message, "recommended_action": a.recommended_action, "details": a.details,
            "acknowledged": a.acknowledged, "acknowledged_by": a.acknowledged_by,
            "acknowledged_at": iso(a.acknowledged_at), "resolved_at": iso(a.resolved_at), "source": "live"}


@bp.get("/alerts")
@admin_required
def alerts():
    """?status=open|all (default open), ?computer_id=, ?severity=, ?limit="""
    q = select(Alert).outerjoin(Computer, Computer.id == Alert.computer_pk)
    if request.args.get("status", "open") == "open":
        q = q.where(Alert.acknowledged.is_(False), Alert.resolved_at.is_(None))
    if "computer_id" in request.args:
        q = q.where(Computer.computer_id == request.args["computer_id"])
    if "severity" in request.args:
        q = q.where(Alert.severity == request.args["severity"])
    rows = db.session.execute(q.order_by(Alert.timestamp.desc()).limit(parse_limit(request.args, 200))).scalars().all()
    return jsonify({"alerts": [_alert_json(a) for a in rows]})


@bp.post("/alerts/<int:alert_id>/acknowledge")
@admin_required
def acknowledge(alert_id):
    a = db.session.get(Alert, alert_id)
    if a is None:
        raise ApiError(404, "not_found", "Alert not found.")
    if not a.acknowledged:
        a.acknowledged = True
        a.acknowledged_by = g.admin.id
        a.acknowledged_at = utcnow()
        db.session.commit()
    return jsonify({"alert": _alert_json(a)})


def _pred_json(p, computer_id):
    return {"computer_id": computer_id, "timestamp": iso(p.timestamp), "model_version": p.model_version,
            "risk_score": p.risk_score, "risk_level": p.risk_level, "prediction_type": p.prediction_type,
            "prediction_horizon": p.prediction_horizon, "features_used": p.features_used,
            "explanation_summary": p.explanation_summary, "recommended_action": p.recommended_action,
            "data_quality": p.data_quality, "explanation": p.explanation}


@bp.get("/predictions")
@admin_required
def predictions():
    """Latest health-risk assessment per computer (empty until the jobs worker has run)."""
    latest = (select(Prediction.computer_pk, func.max(Prediction.timestamp).label("ts"))
              .group_by(Prediction.computer_pk).subquery())
    rows = db.session.execute(
        select(Prediction, Computer.computer_id)
        .join(latest, (latest.c.computer_pk == Prediction.computer_pk) & (latest.c.ts == Prediction.timestamp))
        .join(Computer, Computer.id == Prediction.computer_pk).order_by(Computer.computer_id)
    ).all()
    return jsonify({"predictions": [_pred_json(p, cid) for p, cid in rows]})


@bp.get("/predictions/<computer_id>")
@admin_required
def predictions_for(computer_id):
    pc = get_computer(computer_id)
    rows = db.session.execute(
        select(Prediction).where(Prediction.computer_pk == pc.id).order_by(Prediction.timestamp.desc())
        .limit(parse_limit(request.args, 50))
    ).scalars().all()
    return jsonify({"computer_id": pc.computer_id, "predictions": [_pred_json(p, pc.computer_id) for p in rows]})


@bp.post("/predictions/run")
@admin_required
def run_predictions():
    from ..services.predictions import run_predictions as run

    return jsonify({"assessed": run()})


@bp.get("/explanations/<computer_id>")
@admin_required
def explanation(computer_id):
    pc = get_computer(computer_id)
    p = db.session.execute(
        select(Prediction).where(Prediction.computer_pk == pc.id).order_by(Prediction.timestamp.desc()).limit(1)
    ).scalar_one_or_none()
    if p is None:
        raise ApiError(404, "not_found", f"No prediction exists yet for {pc.computer_id}, so there is nothing to explain.")
    return jsonify({**_pred_json(p, pc.computer_id), "explanation": p.explanation})


@bp.post("/simulation/run")
@admin_required
def run_simulation():
    """Body: {"computer_id": "PC09", "scenario_name": "full_load", "cpu_pct": 100,
    "ram_pct": null, "disk_pct": null, "room_temp_delta_c": 0}. Results are
    stored only in simulation_runs and always marked simulated."""
    from ..services.simulation import run_simulation as simulate

    body = require_json()
    if not isinstance(body.get("computer_id"), str):
        raise ApiError(400, "bad_request", "'computer_id' is required.")
    params = {}
    for key, lo, hi in (("cpu_pct", 0, 100), ("ram_pct", 0, 100), ("disk_pct", 0, 100), ("room_temp_delta_c", -15, 15)):
        v = body.get(key)
        if v is None:
            continue
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi:
            raise ApiError(400, "bad_request", f"'{key}' must be a number from {lo} to {hi}.")
        params[key] = float(v)
    if not params:
        raise ApiError(400, "bad_request", "Change at least one of cpu_pct, ram_pct, disk_pct or room_temp_delta_c.")
    run = simulate(body["computer_id"], params, admin_id=g.admin.id, scenario_name=str(body.get("scenario_name") or "custom"))
    return jsonify(_sim_json(run)), 201


@bp.get("/simulation/history")
@admin_required
def simulation_history():
    rows = db.session.execute(select(SimulationRun).order_by(SimulationRun.created_at.desc()).limit(100)).scalars().all()
    return jsonify({"runs": [{"id": r.id, "created_at": iso(r.created_at), "scenario_name": r.scenario_name,
                              "computer_id": (r.input_parameters or {}).get("computer_id"),
                              "model_version": r.model_version} for r in rows]})


@bp.get("/simulation/<int:run_id>")
@admin_required
def simulation_get(run_id):
    r = db.session.get(SimulationRun, run_id)
    if r is None:
        raise ApiError(404, "not_found", "Simulation run not found.")
    return jsonify(_sim_json(r))


def _sim_json(r):
    return {"id": r.id, "created_at": iso(r.created_at), "scenario_name": r.scenario_name,
            "input_parameters": r.input_parameters, "simulation_results": r.simulation_results,
            "model_version": r.model_version, "simulated": True}


def _backup_json(b):
    return {"id": b.id, "backup_timestamp": iso(b.backup_timestamp), "backup_location": b.backup_location,
            "backup_status": b.backup_status, "file_size": b.file_size,
            "verification_status": b.verification_status, "triggered_by": b.triggered_by}


@bp.get("/backups")
@bp.get("/backups/history")
@admin_required
def backups():
    rows = db.session.execute(select(BackupHistory).order_by(BackupHistory.backup_timestamp.desc()).limit(100)).scalars().all()
    return jsonify({"backups": [_backup_json(b) for b in rows]})


@bp.post("/backups/run")
@admin_required
def run_backup():
    return not_implemented(9, "Manual backup")


@bp.get("/telemetry")
@admin_required
def telemetry_list():
    """Aggregated telemetry for all computers in a range (?from, ?to, default 1 h)."""
    since, until = parse_range(request.args, default_hours=1)
    rows = db.session.execute(
        select(Telemetry, Computer.computer_id).join(Computer, Computer.id == Telemetry.computer_pk)
        .where(Telemetry.timestamp >= since, Telemetry.timestamp < until)
        .order_by(Telemetry.timestamp).limit(parse_limit(request.args, 5000, 20000))
    ).all()
    return jsonify({"from": iso(since), "to": iso(until), "telemetry": [
        {"computer_id": cid, "timestamp": iso(t.timestamp), "cpu_pct": t.cpu_pct, "ram_pct": t.ram_pct,
         "disk_pct": t.disk_pct, "cpu_temperature": t.cpu_temperature, "sample_count": t.sample_count}
        for t, cid in rows
    ]})


@bp.get("/analytics/overview")
@admin_required
def analytics_overview():
    now = utcnow()
    pcs = [serialize_computer(pc, now) for pc in db.session.execute(select(Computer)).scalars().all()]
    counts = {k: 0 for k in ("active", "idle", "locked", "logged_out", "sleep", "unreachable",
                             "healthy", "warning", "critical", "unknown")}
    for pc in pcs:
        st = pc["status"]
        if st["power_state"] == "sleep" and st["connectivity_status"] != "online":
            counts["sleep"] += 1
        elif st["connectivity_status"] != "online":
            counts["unreachable"] += 1
        elif st["session_status"] == "logged_out":
            counts["logged_out"] += 1
        elif st["session_status"] == "locked":
            counts["locked"] += 1
        elif st["usage_status"] in ("active", "idle"):
            counts[st["usage_status"]] += 1
        counts[pc["health"]["level"]] = counts.get(pc["health"]["level"], 0) + 1
    open_alerts = db.session.scalar(select(func.count()).select_from(Alert).where(
        Alert.acknowledged.is_(False), Alert.resolved_at.is_(None)))
    return jsonify({"generated_at": iso(now), "total_computers": len(pcs), "counts": counts,
                    "open_alerts": open_alerts})


@bp.get("/analytics/computers")
@admin_required
def analytics_computers():
    """Per-PC averages and maxima of the aggregates in a range (default 24 h)."""
    since, until = parse_range(request.args, default_hours=24)
    rows = db.session.execute(
        select(Computer.computer_id, func.count(Telemetry.id), func.avg(Telemetry.cpu_pct), func.max(Telemetry.cpu_pct_max),
               func.avg(Telemetry.ram_pct), func.max(Telemetry.ram_pct_max), func.avg(Telemetry.cpu_temperature),
               func.max(Telemetry.cpu_temperature_max))
        .join(Telemetry, Telemetry.computer_pk == Computer.id)
        .where(Telemetry.timestamp >= since, Telemetry.timestamp < until)
        .group_by(Computer.computer_id).order_by(Computer.computer_id)
    ).all()
    r2 = lambda v: round(float(v), 2) if v is not None else None  # noqa: E731
    return jsonify({"from": iso(since), "to": iso(until), "computers": [
        {"computer_id": cid, "windows": n, "cpu_pct_avg": r2(ca), "cpu_pct_max": r2(cm), "ram_pct_avg": r2(ra),
         "ram_pct_max": r2(rm), "cpu_temperature_avg": r2(ta), "cpu_temperature_max": r2(tm)}
        for cid, n, ca, cm, ra, rm, ta, tm in rows
    ]})


@bp.get("/analytics/environment")
@admin_required
def analytics_environment():
    return not_implemented(9, "Environmental analysis (ambient vs CPU temperature)")


@bp.get("/analytics/energy")
@admin_required
def analytics_energy():
    return not_implemented(9, "Energy analysis")


@bp.get("/analytics/telemetry-validation")
@admin_required
def analytics_validation():
    return not_implemented(9, "Telemetry and energy-meter validation (MAE, RMSE, MAPE)")


@bp.get("/settings/thresholds")
@admin_required
def get_settings():
    return jsonify({"thresholds": get_thresholds()})


@bp.put("/settings/thresholds")
@admin_required
def put_settings():
    data = require_json()
    if not isinstance(data, dict):
        raise ApiError(422, "validation_error", "Body must be an object of threshold values.")
    return jsonify({"thresholds": update_thresholds(data, g.admin.id)})


def _email_settings_json():
    from ..services.notify import smtp_configured

    cfg = current_app.config
    return {"recipients": get_alert_recipients(), "smtp_configured": smtp_configured(),
            "sender": (cfg.get("SMTP_FROM") or cfg.get("SMTP_USER") or None) if smtp_configured() else None,
            "min_severity": cfg.get("ALERT_EMAIL_MIN_SEVERITY", "warning")}


@bp.get("/settings/alert-emails")
@admin_required
def get_alert_emails():
    return jsonify(_email_settings_json())


@bp.put("/settings/alert-emails")
@admin_required
def put_alert_emails():
    data = require_json()
    if not isinstance(data, dict):
        raise ApiError(422, "validation_error", "Body must be an object with a recipients list.")
    update_alert_recipients(data.get("recipients"), g.admin.id)
    return jsonify(_email_settings_json())


@bp.post("/settings/alert-emails/test")
@admin_required
def test_alert_email():
    from ..services.notify import build_test_message, email_configured, send_email

    if not email_configured():
        raise ApiError(409, "not_configured",
                       "E-mail is not set up: add SMTP settings to backend/.env and at least one address.")
    try:
        send_email(build_test_message())
    except Exception as e:
        current_app.logger.warning("Test e-mail failed: %s", e)
        raise ApiError(502, "send_failed", f"Could not send the test e-mail: {e}")
    return jsonify({"sent_to": get_alert_recipients()})
