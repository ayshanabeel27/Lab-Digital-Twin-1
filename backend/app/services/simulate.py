"""Simulated unusual conditions for demonstrations. They become ordinary
alerts marked details.simulated = true: shown on the dashboard, e-mailed like
real ones, never merged with or resolved by real readings, and removable with
`flask clear-simulated-alerts`. No telemetry or sensor readings are written,
so the collected data stays genuine."""
from sqlalchemy import select

from ..extensions import db
from ..models import Alert, Computer
from ..utils import utcnow

# (computer_id or None for the room, alert_type, severity, message, recommended action)
SCENARIOS = [
    ("PC09", "high_cpu_temperature", "critical", "CPU temperature 93 °C.",
     "Check cooling and airflow."),
    ("PC05", "sustained_high_cpu", "critical", "CPU usage at or above 95% for 5 minutes.",
     "Check which processes are using the CPU. High usage alone is not a fault."),
    ("PC03", "high_ram", "warning", "RAM usage at or above 90% for 5 minutes.",
     "Check for processes with growing memory use."),
    ("PC07", "disk_nearly_full", "critical", "Disk 98% full.", "Free disk space."),
    ("PC11", "missing_heartbeat", "warning",
     "No heartbeat from PC11 for over 90 s. It is unreachable; this does not mean it has failed or shut down.",
     "Check that the PC is powered on, connected to the network and that the agent is running."),
    (None, "ambient_temperature_high", "warning", "Lab ambient temperature 33.5 °C (DHT22_01).",
     "Check room cooling and ventilation."),
]


def simulated_filter():
    return Alert.details["simulated"].astext == "true"


def create_simulated_alerts(only_pc=None) -> list[Alert]:
    now = utcnow()
    created = []
    for cid, kind, severity, message, action in SCENARIOS:
        if only_pc and cid != only_pc:
            continue
        pc = None
        if cid:
            pc = db.session.execute(select(Computer).where(Computer.computer_id == cid)).scalar_one_or_none()
            if pc is None:
                continue
        alert = Alert(computer_pk=pc.id if pc else None, timestamp=now, alert_type=kind, severity=severity,
                      message="[Simulated] " + message, recommended_action=action,
                      details={"simulated": True})
        db.session.add(alert)
        created.append(alert)
    db.session.commit()
    return created


def clear_simulated_alerts() -> int:
    rows = db.session.execute(select(Alert).where(simulated_filter())).scalars().all()
    for a in rows:
        db.session.delete(a)
    db.session.commit()
    return len(rows)
