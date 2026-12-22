"""Management commands:  flask --app wsgi <command>"""
import getpass
import time

import click
from werkzeug.security import generate_password_hash

from .auth import generate_device_key
from .extensions import db
from .models import AdminUser, Computer, DeviceCredential, EnergyMeter
from .utils import utcnow

DEFAULT_PCS = [f"PC{n:02d}" for n in range(1, 12)]
INITIAL_DEMO = {"PC01", "PC02", "PC03", "PC04", "PC05"}


def register_cli(app):
    @app.cli.command("seed")
    def seed():
        """Register PC01-PC11 and the two energy meters (METER01->PC01, METER02->PC02).
        Safe to run again: existing rows are left alone."""
        created = 0
        for cid in DEFAULT_PCS:
            if not db.session.execute(db.select(Computer).where(Computer.computer_id == cid)).scalar_one_or_none():
                db.session.add(Computer(computer_id=cid, room_id="LAB01", computer_name=f"Lab PC {cid[2:]}",
                                        is_enabled=True,
                                        hardware_details={"initial_demo": cid in INITIAL_DEMO}))
                created += 1
        db.session.flush()
        for meter_id, cid in (("METER01", "PC01"), ("METER02", "PC02")):
            if not db.session.execute(db.select(EnergyMeter).where(EnergyMeter.meter_id == meter_id)).scalar_one_or_none():
                pc = db.session.execute(db.select(Computer).where(Computer.computer_id == cid)).scalar_one()
                # Revision and protocol stay empty until the physical modules are inspected.
                db.session.add(EnergyMeter(meter_id=meter_id, assigned_computer_pk=pc.id,
                                           hardware_revision=None, communication_protocol=None))
        db.session.commit()
        click.echo(f"Registered {created} new computer(s); meters METER01->PC01, METER02->PC02 present.")

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    def create_admin(username):
        """Create the administrator account. The password is typed, never stored in code."""
        if db.session.execute(db.select(AdminUser).where(AdminUser.username == username)).scalar_one_or_none():
            raise click.ClickException(f"User {username} already exists. Use reset-admin-password.")
        password = _ask_password()
        db.session.add(AdminUser(username=username, password_hash=generate_password_hash(password), role="admin"))
        db.session.commit()
        click.echo(f"Administrator {username} created.")

    @app.cli.command("reset-admin-password")
    @click.option("--username", prompt=True)
    def reset_admin_password(username):
        admin = db.session.execute(db.select(AdminUser).where(AdminUser.username == username)).scalar_one_or_none()
        if admin is None:
            raise click.ClickException(f"No user {username}.")
        admin.password_hash = generate_password_hash(_ask_password())
        db.session.commit()
        click.echo("Password updated.")

    @app.cli.command("create-agent-key")
    @click.argument("computer_id")
    def create_agent_key(computer_id):
        """Issue an API key for one PC's monitoring agent. Shown once."""
        if not db.session.execute(db.select(Computer).where(Computer.computer_id == computer_id)).scalar_one_or_none():
            raise click.ClickException(f"{computer_id} is not registered. Run 'seed' or add it first.")
        click.echo(generate_device_key("agent", computer_id))
        click.echo("Store this key in the agent's config on that PC. It cannot be shown again.", err=True)

    @app.cli.command("create-sensor-key")
    @click.argument("name", default="raspberry-pi")
    def create_sensor_key(name):
        """Issue an API key for the Raspberry Pi DHT22/PZEM collectors. Shown once."""
        click.echo(generate_device_key("sensor", name))
        click.echo("Store this key in the collector config. It cannot be shown again.", err=True)

    @app.cli.command("revoke-key")
    @click.argument("key_prefix")
    def revoke_key(key_prefix):
        """Revoke a device key by its first 12 characters."""
        creds = db.session.execute(db.select(DeviceCredential).where(DeviceCredential.key_prefix == key_prefix,
                                                                     DeviceCredential.revoked_at.is_(None))).scalars().all()
        for c in creds:
            c.revoked_at = utcnow()
        db.session.commit()
        click.echo(f"Revoked {len(creds)} key(s).")

    @app.cli.command("send-test-email")
    def send_test_email():
        """Send one test e-mail to the alert recipients to check the SMTP settings in .env."""
        from .services.notify import build_test_message, email_configured, send_email

        if not email_configured():
            raise click.ClickException("Set SMTP_HOST, SMTP_USER and SMTP_PASSWORD in backend/.env, and add at least "
                                       "one address (dashboard Alerts page, or ALERT_EMAIL_TO in .env).")
        msg = build_test_message()
        try:
            send_email(msg)
        except Exception as e:  # show the reason plainly
            raise click.ClickException(f"Could not send: {e}")
        click.echo(f"Sent to {msg['To']}.")

    @app.cli.command("simulate-alerts")
    @click.option("--pc", "only_pc", default=None, help="Only the scenario for this PC, e.g. PC09.")
    def simulate_alerts(only_pc):
        """Create simulated unusual-condition alerts for a demonstration (marked as simulated).
        The jobs worker e-mails them within about 30 s."""
        from .services.simulate import create_simulated_alerts

        created = create_simulated_alerts(only_pc)
        for a in created:
            click.echo(f"  {a.severity:8} {a.computer.computer_id if a.computer else 'Lab':5} {a.message}")
        click.echo(f"Created {len(created)} simulated alert(s). Remove them with: flask --app wsgi clear-simulated-alerts")

    @app.cli.command("clear-simulated-alerts")
    def clear_simulated():
        """Delete every simulated alert. Real alerts are not touched."""
        from .services.simulate import clear_simulated_alerts

        click.echo(f"Deleted {clear_simulated_alerts()} simulated alert(s).")

    @app.cli.command("run-jobs")
    @click.option("--once", is_flag=True, help="Run each job once and exit.")
    @click.option("--interval", default=30, show_default=True, help="Seconds between runs.")
    def run_jobs(once, interval):
        """Background worker: heartbeat watchdog, telemetry aggregation, raw purge, alert e-mails,
        health-risk assessments."""
        from .services.notify import send_pending_alert_emails
        from .services.predictions import purge_old_predictions, run_predictions
        from .services.telemetry import aggregate_pending, purge_raw_samples
        from .services.watchdog import check_heartbeats

        last_purge = 0.0
        last_predict = 0.0
        while True:
            try:
                unreachable = check_heartbeats()
                windows = aggregate_pending()
                purged = 0
                if once or time.monotonic() - last_purge > 3600:
                    purged = purge_raw_samples()
                    purge_old_predictions()
                    last_purge = time.monotonic()
                emailed = send_pending_alert_emails()
                if once or time.monotonic() - last_predict > 300:  # health-risk assessment every 5 min
                    run_predictions()
                    last_predict = time.monotonic()
                if unreachable or windows or purged or emailed:
                    app.logger.info("jobs: %s newly unreachable, %s windows aggregated, %s raw samples purged, "
                                    "%s alert e-mail(s) sent", unreachable, windows, purged, emailed)
            except Exception:  # keep the worker alive; the error is logged
                db.session.rollback()
                app.logger.exception("Background job failed")
            if once:
                break
            time.sleep(interval)


def _ask_password():
    while True:
        pw = getpass.getpass("Password (min 12 characters): ")
        if len(pw) < 12:
            click.echo("Too short.")
            continue
        if pw != getpass.getpass("Repeat password: "):
            click.echo("Passwords do not match.")
            continue
        return pw
