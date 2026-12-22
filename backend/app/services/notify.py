"""E-mails new alerts to the recipient list (set on the dashboard, or
ALERT_EMAIL_TO in .env until then), from the jobs worker. Each alert is sent
once; one that escalates to critical is sent again. When the mail server cannot
be reached the alerts stay pending and are tried on the next run. Nothing is
sent unless SMTP_HOST is set and the list is not empty."""
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy import select

from ..extensions import db
from ..models import Alert
from ..utils import utcnow
from .settings import get_alert_recipients

SEVERITY_RANK = {"info": 0, "warning": 1, "critical": 2}
MAX_PER_RUN = 20


def smtp_configured() -> bool:
    return bool(current_app.config.get("SMTP_HOST"))


def email_configured() -> bool:
    return smtp_configured() and bool(get_alert_recipients())


def _local(ts):
    try:
        tz = ZoneInfo(current_app.config.get("LAB_TIMEZONE") or "UTC")
    except Exception:
        tz = ZoneInfo("UTC")
    return ts.astimezone(tz).strftime("%d %b %Y, %I:%M %p %Z")


def _new_message(subject: str, body: str, recipients=None) -> EmailMessage:
    cfg = current_app.config
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["SMTP_FROM"] or cfg["SMTP_USER"]
    msg["To"] = ", ".join(recipients if recipients is not None else get_alert_recipients())
    msg.set_content(body)
    return msg


def build_test_message() -> EmailMessage:
    return _new_message("[Lab Twin] Test e-mail",
                        "Alert e-mails from the Lab Digital Twin are working.\n\n-- Lab Digital Twin")


def build_message(alert: Alert) -> EmailMessage:
    cfg = current_app.config
    where = alert.computer.computer_id if alert.computer else "Lab room"
    simulated = isinstance(alert.details, dict) and alert.details.get("simulated") is True
    kind = alert.alert_type.replace("_", " ")
    subject = f"[Lab Twin] {alert.severity.upper()}: {kind} on {where}"
    if simulated:
        subject = "[SIMULATED] " + subject
    lines = [
        f"{alert.severity.capitalize()} alert on {where}",
        "",
        alert.message,
        "",
        f"Time: {_local(alert.timestamp)}",
    ]
    if alert.recommended_action:
        lines.append(f"Recommended action: {alert.recommended_action}")
    if simulated:
        lines += ["", "This is a simulated alert created to demonstrate the alerting system. "
                      "No real fault was detected."]
    if cfg.get("DASHBOARD_URL"):
        lines += ["", f"Dashboard: {cfg['DASHBOARD_URL'].rstrip('/')}/alerts"]
    lines += ["", "-- Lab Digital Twin"]
    return _new_message(subject, "\n".join(lines))


def _connect():
    cfg = current_app.config
    host, port = cfg["SMTP_HOST"], int(cfg["SMTP_PORT"])
    context = ssl.create_default_context()
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=15, context=context)
    else:
        server = smtplib.SMTP(host, port, timeout=15)
        server.starttls(context=context)
    if cfg.get("SMTP_USER"):
        server.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
    return server


def send_email(msg: EmailMessage) -> None:
    with _connect() as server:
        server.send_message(msg)


def send_pending_alert_emails(now=None, sender=None) -> int:
    """Send e-mails for alerts not yet e-mailed. Returns how many were sent."""
    if not email_configured():
        return 0
    cfg = current_app.config
    now = now or utcnow()
    min_rank = SEVERITY_RANK.get(cfg.get("ALERT_EMAIL_MIN_SEVERITY", "warning"), 1)
    max_age = timedelta(hours=int(cfg.get("ALERT_EMAIL_MAX_AGE_H", 24)))
    pending = db.session.execute(
        select(Alert).where(Alert.emailed_at.is_(None)).order_by(Alert.timestamp).limit(MAX_PER_RUN * 5)
    ).scalars().all()
    to_send = []
    for a in pending:
        if (a.resolved_at is not None or a.acknowledged or SEVERITY_RANK.get(a.severity, 0) < min_rank
                or a.timestamp < now - max_age):
            a.emailed_at = now  # nothing to send for it; do not look at it again
        elif len(to_send) < MAX_PER_RUN:
            to_send.append(a)
    db.session.commit()
    sent = 0
    if not to_send:
        return 0
    try:
        if sender is None:
            with _connect() as server:
                for a in to_send:
                    server.send_message(build_message(a))
                    a.emailed_at = utcnow()
                    db.session.commit()
                    sent += 1
        else:
            for a in to_send:
                sender(build_message(a))
                a.emailed_at = utcnow()
                db.session.commit()
                sent += 1
    except (OSError, smtplib.SMTPException) as e:
        db.session.rollback()
        current_app.logger.warning("Alert e-mail not sent (will retry): %s", e)
    return sent
