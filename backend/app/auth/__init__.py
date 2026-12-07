"""Administrator sessions and device (agent / sensor collector) API keys."""
import hashlib
import secrets
from functools import wraps

from flask import g, request, session

from ..errors import ApiError
from ..extensions import db
from ..models import AdminUser, DeviceCredential
from ..utils import utcnow

KEY_PREFIX = "ldt_"


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_device_key(kind: str, name: str) -> str:
    """Create and store a new key; returns the plain key (shown once)."""
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    db.session.add(DeviceCredential(kind=kind, name=name, key_hash=hash_key(raw), key_prefix=raw[:12]))
    db.session.commit()
    return raw


def current_admin():
    admin_id = session.get("admin_id")
    if admin_id is None:
        return None
    return db.session.get(AdminUser, admin_id)


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        admin = current_admin()
        if admin is None:
            raise ApiError(401, "unauthorized", "Administrator sign-in required.")
        g.admin = admin
        return view(*args, **kwargs)

    return wrapper


def device_required(kind: str):
    """Require `Authorization: Bearer <key>` for a device of the given kind."""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                raise ApiError(401, "unauthorized", "Device API key required.")
            cred = db.session.execute(
                db.select(DeviceCredential).where(
                    DeviceCredential.key_hash == hash_key(header[7:].strip()),
                    DeviceCredential.revoked_at.is_(None),
                )
            ).scalar_one_or_none()
            if cred is None or cred.kind != kind:
                raise ApiError(401, "unauthorized", "Invalid or revoked device API key.")
            cred.last_used_at = utcnow()
            g.device = cred
            return view(*args, **kwargs)

        return wrapper

    return decorator


def require_json():
    data = request.get_json(silent=True)
    if data is None:
        raise ApiError(400, "invalid_json", "Request body must be JSON (Content-Type: application/json).")
    return data
