"""Tests run against a real PostgreSQL database (TEST_DATABASE_URL), which is
wiped for every test. All data created here is test data, never lab data."""
import os
from datetime import datetime, timedelta, timezone

import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from app.config import TestConfig
from app.extensions import db, limiter

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL is not set", allow_module_level=True)

ADMIN_PASSWORD = "test-password-123"


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.drop_all()
        db.create_all()
        limiter.reset()
        app.test_cli_runner().invoke(args=["seed"])
        from app.models import AdminUser

        db.session.add(AdminUser(username="admin", password_hash=generate_password_hash(ADMIN_PASSWORD)))
        db.session.commit()
        yield app
        db.session.remove()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    return client


@pytest.fixture
def agent_headers(app):
    from app.auth import generate_device_key

    return {"Authorization": "Bearer " + generate_device_key("agent", "PC01")}


@pytest.fixture
def sensor_headers(app):
    from app.auth import generate_device_key

    return {"Authorization": "Bearer " + generate_device_key("sensor", "raspberry-pi")}


def ts(seconds_ago=0, base=None):
    base = base or datetime.now(timezone.utc)
    return (base - timedelta(seconds=seconds_ago)).isoformat()


def sample(pc="PC01", seconds_ago=0, base=None, **kw):
    s = {"computer_id": pc, "timestamp": ts(seconds_ago, base), "cpu_pct": 20.0, "ram_pct": 40.0,
         "disk_pct": 50.0, "cpu_per_core": [10.0, 30.0], "process_count": 150,
         "disk_read_rate": 0.5, "disk_write_rate": 0.2, "net_sent_rate": 0.1, "net_recv_rate": 0.3,
         "cpu_temperature": None, "fan_rpm": None}
    s.update(kw)
    return s
