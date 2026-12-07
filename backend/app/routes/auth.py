from flask import Blueprint, jsonify, session
from werkzeug.security import check_password_hash

from ..auth import admin_required, require_json
from ..errors import ApiError
from ..extensions import db, limiter
from ..models import AdminUser
from ..schemas import LoginIn
from ..utils import iso, utcnow

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
# Used to keep failed-login timing the same whether or not the user exists.
_DUMMY_HASH = "scrypt:32768:8:1$k5V0yWm8r1gHq3Fz$" + "0" * 128


def _admin_json(a):
    return {"id": a.id, "username": a.username, "role": a.role, "last_login": iso(a.last_login)}


@bp.post("/login")
@limiter.limit("5 per minute; 30 per hour")
def login():
    body = LoginIn.model_validate(require_json())
    admin = db.session.execute(db.select(AdminUser).where(AdminUser.username == body.username)).scalar_one_or_none()
    ok = check_password_hash(admin.password_hash if admin else _DUMMY_HASH, body.password)
    if not admin or not ok:
        raise ApiError(401, "invalid_credentials", "Incorrect username or password.")
    session.clear()
    session.permanent = True
    session["admin_id"] = admin.id
    admin.last_login = utcnow()
    db.session.commit()
    return jsonify({"user": _admin_json(admin)})


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@bp.get("/me")
@admin_required
def me():
    from flask import g

    return jsonify({"user": _admin_json(g.admin)})
