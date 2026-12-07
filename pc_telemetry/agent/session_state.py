"""Who is using the PC, from Windows session information (no sensors).

- session_status: logged_in / locked / logged_out, from the Windows Terminal
  Services API for the active console session.
- usage_status: active / idle, from the time since the last keyboard or mouse
  input compared with the idle threshold. Only that duration is read; never
  which keys or what was typed.

A Windows service runs in session 0 and cannot call GetLastInputInfo for the
user's session (it would report session 0's input). The per-user idle helper
(idle_helper.py, started at logon) writes the user's idle seconds to
<data_dir>/idle/session_<id>.json and the service reads it. When neither the
helper nor the session's LastInputTime is available, usage is "unknown".
"""
import json
import logging
import sys
import time
from pathlib import Path

log = logging.getLogger("labtwin.session")
HELPER_MAX_AGE_S = 20


def classify_usage(idle_seconds, threshold):
    if idle_seconds is None:
        return "unknown"
    return "idle" if idle_seconds >= threshold else "active"


def read_helper_idle(idle_dir: Path, session_id: int, now=None):
    """Idle seconds written by the user's helper, or None if missing/stale."""
    path = idle_dir / f"session_{session_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    now = now or time.time()
    age = now - float(data.get("written_at", 0))
    if age < 0 or age > HELPER_MAX_AGE_S:
        return None
    return float(data["idle_seconds"]) + age


class SessionMonitor:
    def __init__(self, idle_dir: Path, in_service: bool):
        self.idle_dir = idle_dir
        self.in_service = in_service
        self.idle_threshold_s = 300.0

    def read(self) -> dict:
        if sys.platform != "win32":
            # Development on Linux/macOS: session detection is Windows-only.
            return {"session_status": "unknown", "usage_status": "unknown", "idle_seconds": None}
        from . import win_session

        info = win_session.console_session()
        if info is None or not info["user"]:
            return {"session_status": "logged_out", "usage_status": "unknown", "idle_seconds": None}
        session = "locked" if info["locked"] else "logged_in"
        idle = read_helper_idle(self.idle_dir, info["session_id"])
        if idle is None and not self.in_service:
            idle = win_session.own_idle_seconds()
        if idle is None:
            idle = info["last_input_idle_s"]  # may be None on some Windows builds
        return {
            "session_status": session,
            "usage_status": classify_usage(idle, self.idle_threshold_s),
            "idle_seconds": round(idle, 1) if idle is not None else None,
        }
