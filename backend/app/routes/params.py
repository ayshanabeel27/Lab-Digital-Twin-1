from datetime import datetime, timedelta, timezone

from ..errors import ApiError
from ..utils import utcnow

MAX_RANGE_DAYS = 31


def _parse(value, name):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(400, "bad_request", f"'{name}' must be an ISO 8601 timestamp.") from None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_range(args, default_hours=24):
    until = _parse(args["to"], "to") if "to" in args else utcnow()
    since = _parse(args["from"], "from") if "from" in args else until - timedelta(hours=default_hours)
    if since >= until:
        raise ApiError(400, "bad_request", "'from' must be before 'to'.")
    if until - since > timedelta(days=MAX_RANGE_DAYS):
        raise ApiError(400, "bad_request", f"Range is limited to {MAX_RANGE_DAYS} days.")
    return since, until


def parse_limit(args, default=100, maximum=1000):
    try:
        n = int(args.get("limit", default))
    except ValueError:
        raise ApiError(400, "bad_request", "'limit' must be an integer.") from None
    return max(1, min(n, maximum))
