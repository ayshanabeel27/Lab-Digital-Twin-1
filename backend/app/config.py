"""Configuration from environment variables. No secrets live in code."""
import os
from pathlib import Path


def _load_dotenv() -> None:
    """Read backend/.env if present (simple KEY=VALUE lines, no overrides)."""
    path = Path(__file__).resolve().parent.parent / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_size": 5, "max_overflow": 5}
    CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8  # admin session: 8 hours

    HEARTBEAT_TIMEOUT_S = _int("HEARTBEAT_TIMEOUT_S", 90)
    RAW_TELEMETRY_RETENTION_H = _int("RAW_TELEMETRY_RETENTION_H", 24)
    AGGREGATION_WINDOW_S = _int("AGGREGATION_WINDOW_S", 60)
    # Agent timestamps further than this in the future are rejected.
    MAX_CLOCK_SKEW_S = _int("MAX_CLOCK_SKEW_S", 300)
    MAX_BATCH_SIZE = _int("MAX_BATCH_SIZE", 500)

    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL")
    RATELIMIT_ENABLED = True
