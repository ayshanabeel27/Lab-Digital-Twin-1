"""Admin-configurable thresholds and alert e-mail recipients, with safe defaults."""
import re

from flask import current_app

from ..extensions import db
from ..models import SystemSetting

DEFAULT_THRESHOLDS = {
    "cpu_warning_pct": 85.0,
    "cpu_critical_pct": 95.0,
    "ram_warning_pct": 90.0,
    "ram_critical_pct": 97.0,
    "disk_warning_pct": 90.0,
    "disk_critical_pct": 97.0,
    "cpu_temp_warning_c": 80.0,
    "cpu_temp_critical_c": 90.0,
    # A CPU/RAM condition must hold for this many consecutive aggregate windows.
    "sustained_windows": 5,
    "ambient_temp_warning_c": 30.0,
    # Agents report idle after this many seconds without input (sent to agents in phase 4).
    "idle_threshold_s": 300,
}


def get_thresholds() -> dict:
    row = db.session.get(SystemSetting, "thresholds")
    merged = dict(DEFAULT_THRESHOLDS)
    if row and isinstance(row.value, dict):
        merged.update({k: v for k, v in row.value.items() if k in DEFAULT_THRESHOLDS})
    return merged


def update_thresholds(values: dict, admin_id: int | None) -> dict:
    unknown = set(values) - set(DEFAULT_THRESHOLDS)
    if unknown:
        from ..errors import ApiError

        raise ApiError(422, "validation_error", f"Unknown threshold(s): {', '.join(sorted(unknown))}")
    for k, v in values.items():
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
            from ..errors import ApiError

            raise ApiError(422, "validation_error", f"Threshold {k} must be a non-negative number.")
    current = get_thresholds()
    current.update(values)
    row = db.session.get(SystemSetting, "thresholds")
    if row is None:
        row = SystemSetting(key="thresholds", value=current, updated_by=admin_id)
        db.session.add(row)
    else:
        row.value = current
        row.updated_by = admin_id
    db.session.commit()
    return current


# --- Alert e-mail recipients -------------------------------------------------
# Changed from the dashboard and stored in the database. Until someone saves a
# list there, ALERT_EMAIL_TO from .env is used.
_EMAIL = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
MAX_RECIPIENTS = 20


def get_alert_recipients() -> list[str]:
    row = db.session.get(SystemSetting, "alert_recipients")
    if row and isinstance(row.value, list):
        return list(row.value)
    return list(current_app.config.get("ALERT_EMAIL_TO") or [])


def update_alert_recipients(addresses, admin_id: int | None) -> list[str]:
    from ..errors import ApiError

    if not isinstance(addresses, list) or not all(isinstance(a, str) for a in addresses):
        raise ApiError(422, "validation_error", "recipients must be a list of e-mail addresses.")
    cleaned, seen = [], set()
    for a in (x.strip() for x in addresses):
        if not a:
            continue
        if len(a) > 254 or not _EMAIL.match(a):
            raise ApiError(422, "validation_error", f"Not a valid e-mail address: {a}")
        if a.lower() not in seen:
            seen.add(a.lower())
            cleaned.append(a)
    if len(cleaned) > MAX_RECIPIENTS:
        raise ApiError(422, "validation_error", f"At most {MAX_RECIPIENTS} addresses.")
    row = db.session.get(SystemSetting, "alert_recipients")
    if row is None:
        db.session.add(SystemSetting(key="alert_recipients", value=cleaned, updated_by=admin_id))
    else:
        row.value = cleaned
        row.updated_by = admin_id
    db.session.commit()
    return cleaned
