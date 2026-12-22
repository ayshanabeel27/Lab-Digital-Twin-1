"""Alert creation with de-duplication: one open alert per (computer, type).
Simulated alerts (details.simulated, made by `flask simulate-alerts` for
demonstrations) are kept apart: real readings never merge into or resolve them."""
from sqlalchemy import or_

from ..extensions import db
from ..models import Alert
from ..utils import utcnow


def open_alert(computer_pk, alert_type):
    return db.session.execute(
        db.select(Alert).where(
            Alert.computer_pk == computer_pk,
            Alert.alert_type == alert_type,
            Alert.resolved_at.is_(None),
            Alert.acknowledged.is_(False),
            or_(Alert.details.is_(None), Alert.details["simulated"].astext.is_distinct_from("true")),
        )
    ).scalars().first()


def raise_alert(computer_pk, alert_type, severity, message, recommended_action=None, details=None, when=None):
    """Create the alert unless the same one is already open. A warning that
    escalates to critical updates the open alert's severity."""
    existing = open_alert(computer_pk, alert_type)
    if existing:
        if severity == "critical" and existing.severity != "critical":
            existing.severity = "critical"
            existing.message = message
            existing.details = details
            existing.emailed_at = None  # e-mail again: it is now critical
        return existing
    alert = Alert(
        computer_pk=computer_pk,
        timestamp=when or utcnow(),
        alert_type=alert_type,
        severity=severity,
        message=message,
        recommended_action=recommended_action,
        details=details,
    )
    db.session.add(alert)
    return alert


def resolve_alert(computer_pk, alert_type, when=None):
    """Mark the open alert as resolved (the condition cleared). It stays in history."""
    existing = open_alert(computer_pk, alert_type)
    if existing:
        existing.resolved_at = when or utcnow()
    return existing
