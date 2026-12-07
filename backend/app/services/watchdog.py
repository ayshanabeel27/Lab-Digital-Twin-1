"""Marks PCs unreachable when heartbeats stop. A missing heartbeat is never
reported as a shutdown or a hardware failure."""
from datetime import timedelta

from flask import current_app
from sqlalchemy import select

from ..extensions import db
from ..models import Computer, ComputerState
from ..utils import utcnow
from . import alerts as alert_svc
from .computers import record_state_change


def check_heartbeats(now=None) -> int:
    now = now or utcnow()
    timeout = timedelta(seconds=current_app.config["HEARTBEAT_TIMEOUT_S"])
    stale = db.session.execute(
        select(ComputerState, Computer)
        .join(Computer, Computer.id == ComputerState.computer_pk)
        .where(
            ComputerState.connectivity_status == "online",
            ComputerState.last_heartbeat < now - timeout,
            Computer.is_enabled.is_(True),
        )
    ).all()
    for state, pc in stale:
        record_state_change(pc, state, now, connectivity="unreachable", event_type="heartbeat_timeout",
                            source="watchdog", details={"last_heartbeat": state.last_heartbeat.isoformat()})
        # A PC that reported sleep or an orderly shutdown is expected to go quiet.
        if state.power_state not in ("sleep", "shutdown"):
            alert_svc.raise_alert(
                pc.id, "missing_heartbeat", "warning",
                f"No heartbeat from {pc.computer_id} for over {timeout.seconds} s. It is unreachable; "
                "this does not mean it has failed or shut down.",
                "Check that the PC is powered on, connected to the network and that the agent is running.",
                when=now,
            )
    db.session.commit()
    return len(stale)
