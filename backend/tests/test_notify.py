"""Alert e-mails and simulated alerts."""
from datetime import timedelta

from app.extensions import db
from app.models import Alert, Computer
from app.services import alerts as alert_svc
from app.services.notify import build_message, send_pending_alert_emails
from app.services.simulate import SCENARIOS, clear_simulated_alerts, create_simulated_alerts
from app.utils import utcnow


def _mail_on(app):
    app.config.update(SMTP_HOST="smtp.example.test", SMTP_USER="lab@example.test",
                      SMTP_FROM="lab@example.test", ALERT_EMAIL_TO=["admin@example.test"],
                      DASHBOARD_URL="http://192.168.11.76")


def _pc(cid="PC01"):
    return db.session.query(Computer).filter_by(computer_id=cid).one()


def test_no_email_without_settings(app):
    alert_svc.raise_alert(_pc().id, "disk_nearly_full", "critical", "Disk 98% full.")
    db.session.commit()
    assert send_pending_alert_emails(sender=lambda m: None) == 0
    assert db.session.query(Alert).one().emailed_at is None


def test_new_alert_is_emailed_once(app):
    _mail_on(app)
    alert_svc.raise_alert(_pc().id, "disk_nearly_full", "critical", "Disk 98% full.", "Free disk space.")
    db.session.commit()
    sent = []
    assert send_pending_alert_emails(sender=sent.append) == 1
    msg = sent[0]
    assert msg["To"] == "admin@example.test"
    assert "CRITICAL" in msg["Subject"] and "PC01" in msg["Subject"]
    assert "Free disk space." in msg.get_content() and "192.168.11.76/alerts" in msg.get_content()
    assert send_pending_alert_emails(sender=sent.append) == 0
    assert len(sent) == 1


def test_escalation_is_emailed_again(app):
    _mail_on(app)
    pc = _pc().id
    alert_svc.raise_alert(pc, "high_ram", "warning", "RAM 92%.")
    db.session.commit()
    sent = []
    send_pending_alert_emails(sender=sent.append)
    alert_svc.raise_alert(pc, "high_ram", "critical", "RAM 98%.")
    db.session.commit()
    send_pending_alert_emails(sender=sent.append)
    assert [("CRITICAL" in m["Subject"]) for m in sent] == [False, True]


def test_resolved_low_severity_and_stale_alerts_are_skipped(app):
    _mail_on(app)
    app.config["ALERT_EMAIL_MIN_SEVERITY"] = "critical"
    pc = _pc().id
    alert_svc.raise_alert(pc, "high_ram", "warning", "RAM 92%.")
    alert_svc.raise_alert(pc, "disk_nearly_full", "critical", "Disk full.", when=utcnow() - timedelta(hours=30))
    alert_svc.raise_alert(pc, "high_cpu_temperature", "critical", "CPU 91 °C.")
    alert_svc.resolve_alert(pc, "high_cpu_temperature")
    db.session.commit()
    sent = []
    assert send_pending_alert_emails(sender=sent.append) == 0
    assert all(a.emailed_at is not None for a in db.session.query(Alert))


def test_send_failure_keeps_alert_pending(app):
    _mail_on(app)
    alert_svc.raise_alert(_pc().id, "disk_nearly_full", "critical", "Disk 98% full.")
    db.session.commit()

    def broken(_msg):
        raise OSError("Network is unreachable")

    assert send_pending_alert_emails(sender=broken) == 0
    assert db.session.query(Alert).one().emailed_at is None


def test_simulated_alerts_are_marked_and_kept_apart(app):
    _mail_on(app)
    created = create_simulated_alerts()
    assert len(created) == len(SCENARIOS)
    pc09 = _pc("PC09").id
    # Real readings neither merge into nor resolve the simulated alert.
    alert_svc.resolve_alert(pc09, "high_cpu_temperature")
    real = alert_svc.raise_alert(pc09, "high_cpu_temperature", "warning", "CPU temperature 82 °C.")
    db.session.commit()
    sim = [a for a in created if a.alert_type == "high_cpu_temperature"][0]
    assert sim.resolved_at is None and real.id != sim.id
    msg = build_message(sim)
    assert msg["Subject"].startswith("[SIMULATED]") and "No real fault" in msg.get_content()
    assert clear_simulated_alerts() == len(SCENARIOS)
    assert db.session.query(Alert).one().id == real.id


def test_simulated_alerts_show_in_api(admin):
    create_simulated_alerts(only_pc="PC09")
    alerts = admin.get("/api/alerts").get_json()["alerts"]
    assert len(alerts) == 1 and alerts[0]["details"] == {"simulated": True}
    assert alerts[0]["message"].startswith("[Simulated]")


def test_cli_commands(app):
    runner = app.test_cli_runner()
    r = runner.invoke(args=["simulate-alerts", "--pc", "PC05"])
    assert "Created 1 simulated alert" in r.output
    r = runner.invoke(args=["send-test-email"])
    assert r.exit_code != 0 and "SMTP_HOST" in r.output
    r = runner.invoke(args=["clear-simulated-alerts"])
    assert "Deleted 1" in r.output


def test_recipients_from_dashboard_override_env(app, admin):
    _mail_on(app)
    r = admin.get("/api/settings/alert-emails").get_json()
    assert r["recipients"] == ["admin@example.test"] and r["smtp_configured"] is True
    r = admin.put("/api/settings/alert-emails",
                  json={"recipients": [" a@x.org ", "b@y.org", "A@x.org", ""]})
    assert r.status_code == 200 and r.get_json()["recipients"] == ["a@x.org", "b@y.org"]
    alert_svc.raise_alert(_pc().id, "disk_nearly_full", "critical", "Disk 98% full.")
    db.session.commit()
    sent = []
    send_pending_alert_emails(sender=sent.append)
    assert sent[0]["To"] == "a@x.org, b@y.org"
    # An empty list turns e-mails off.
    admin.put("/api/settings/alert-emails", json={"recipients": []})
    alert_svc.raise_alert(_pc().id, "high_ram", "critical", "RAM 98%.")
    db.session.commit()
    assert send_pending_alert_emails(sender=sent.append) == 0


def test_recipients_validation_and_auth(app, client, admin):
    r = admin.put("/api/settings/alert-emails", json={"recipients": ["not-an-email"]})
    assert r.status_code == 422
    r = admin.put("/api/settings/alert-emails", json={"recipients": "a@x.org"})
    assert r.status_code == 422
    r = admin.post("/api/settings/alert-emails/test")
    assert r.status_code == 409
    anon = app.test_client()
    assert anon.get("/api/settings/alert-emails").status_code == 401
