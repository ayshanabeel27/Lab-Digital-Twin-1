"""Consistent JSON errors: {"error": {"code", "message", "details"}}."""
import logging

from flask import jsonify
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

log = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def error_response(status, code, message, details=None):
    body = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return jsonify(body), status


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def _api_error(e):
        return error_response(e.status, e.code, e.message, e.details)

    @app.errorhandler(ValidationError)
    def _validation(e):
        details = [
            {"field": ".".join(str(p) for p in err["loc"]), "message": err["msg"]}
            for err in e.errors(include_url=False, include_input=False)
        ]
        return error_response(422, "validation_error", "Request body is invalid.", details)

    @app.errorhandler(HTTPException)
    def _http(e):
        code = {429: "rate_limited"}.get(e.code, (e.name or "error").lower().replace(" ", "_"))
        return error_response(e.code, code, e.description or e.name)

    @app.errorhandler(Exception)
    def _unexpected(e):
        log.exception("Unhandled error")
        return error_response(500, "internal_error", "Internal server error.")


def not_implemented(phase: int, what: str):
    """Honest 501 for endpoints whose logic arrives in a later phase."""
    return error_response(501, "not_implemented", f"{what} is not implemented yet (planned for phase {phase}).")
