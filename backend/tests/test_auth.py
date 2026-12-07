from conftest import ADMIN_PASSWORD


def test_login_logout_and_me(client):
    assert client.get("/api/auth/me").status_code == 401
    r = client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    assert r.status_code == 200 and r.json["user"]["username"] == "admin"
    assert "password_hash" not in r.json["user"]
    assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_wrong_password_rejected(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "nope"})
    assert r.status_code == 401
    assert r.json["error"]["code"] == "invalid_credentials"
    r = client.post("/api/auth/login", json={"username": "ghost", "password": "nope"})
    assert r.status_code == 401


def test_login_rate_limited(client):
    codes = [client.post("/api/auth/login", json={"username": "admin", "password": "x"}).status_code for _ in range(6)]
    assert codes[-1] == 429


def test_protected_routes_need_admin(client):
    for path in ("/api/computers", "/api/alerts", "/api/predictions", "/api/environment", "/api/energy",
                 "/api/analytics/overview", "/api/backups", "/api/settings/thresholds"):
        assert client.get(path).status_code == 401, path


def test_agent_endpoints_need_key(client, admin):
    # An admin session is not an agent key.
    assert admin.post("/api/telemetry", json={}).status_code == 401
    r = admin.post("/api/heartbeat", json={}, headers={"Authorization": "Bearer ldt_wrong"})
    assert r.status_code == 401


def test_sensor_key_cannot_post_telemetry(client, sensor_headers):
    from conftest import sample

    assert client.post("/api/telemetry", json=sample(), headers=sensor_headers).status_code == 401


def test_invalid_json_body(client):
    r = client.post("/api/auth/login", data="not json", content_type="text/plain")
    assert r.status_code == 400 and r.json["error"]["code"] == "invalid_json"
