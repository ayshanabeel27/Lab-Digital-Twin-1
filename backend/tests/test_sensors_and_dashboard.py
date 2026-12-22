from conftest import ts


def test_environment_reading_stored_and_returned(client, admin, sensor_headers):
    assert admin.get("/api/environment").json["reading"] is None  # nothing invented
    r = client.post("/api/environment", json={"sensor_id": "DHT22-1", "timestamp": ts(),
                                               "ambient_temperature": 24.5, "humidity": 55.0},
                    headers=sensor_headers)
    assert r.status_code == 201
    latest = admin.get("/api/environment").json
    assert latest["ambient_temperature"] == 24.5 and latest["source"] == "measured"
    assert len(admin.get("/api/environment/history").json["readings"]) == 1


def test_environment_history_buckets(client, admin, sensor_headers):
    from datetime import datetime, timezone

    from datetime import timedelta

    base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
    # Two readings in one 10-minute bucket, one in the next, then a gap, then one more.
    for secs, temp, hum in ((60, 20.0, 50.0), (120, 22.0, 54.0), (660, 25.0, 60.0), (3000, 30.0, 40.0)):
        client.post("/api/environment", json={"sensor_id": "DHT22-1", "timestamp": ts(-secs, base),
                                              "ambient_temperature": temp, "humidity": hum},
                    headers=sensor_headers)
    frm, to = ts(0, base), ts(-3600, base)
    r = admin.get("/api/environment/history", query_string={"from": frm, "to": to, "bucket_minutes": 10}).json
    assert r["bucket_minutes"] == 10 and r["ambient_temp_warning_c"] == 30.0
    rows = r["readings"]
    assert [x["count"] for x in rows] == [2, 1, 1]  # empty buckets are left out
    assert rows[0]["ambient_temperature"] == 21.0
    assert rows[0]["temperature_min"] == 20.0 and rows[0]["temperature_max"] == 22.0
    assert rows[0]["humidity"] == 52.0 and rows[0]["timestamp"] == ts(0, base)
    assert admin.get("/api/environment/history", query_string={"bucket_minutes": 0}).status_code == 400
    assert admin.get("/api/environment/history", query_string={"bucket_minutes": "x"}).status_code == 400


def test_environment_range_validation_and_missing_values(client, sensor_headers):
    bad = {"sensor_id": "DHT22-1", "timestamp": ts(), "ambient_temperature": 120.0, "humidity": 50.0}
    assert client.post("/api/environment", json=bad, headers=sensor_headers).status_code == 422
    failed_read = {"sensor_id": "DHT22-1", "timestamp": ts(), "ambient_temperature": None, "humidity": None,
                   "data_quality_status": "read_failed"}
    assert client.post("/api/environment", json=failed_read, headers=sensor_headers).status_code == 201


def test_ambient_temperature_alert(client, admin, sensor_headers):
    client.post("/api/environment", json={"sensor_id": "DHT22-1", "timestamp": ts(), "ambient_temperature": 33.0,
                                          "humidity": 40.0}, headers=sensor_headers)
    alerts = admin.get("/api/alerts").json["alerts"]
    assert alerts[0]["alert_type"] == "ambient_temperature_high" and alerts[0]["computer_id"] is None


def test_energy_reading_linked_to_assigned_pc(client, admin, sensor_headers):
    reading = {"meter_id": "METER01", "timestamp": ts(), "voltage": 230.1, "current": 0.4,
               "active_power": 61.5, "energy_kwh": 12.3, "frequency": 50.0, "power_factor": 0.66}
    assert client.post("/api/energy", json=reading, headers=sensor_headers).status_code == 201
    energy = admin.get("/api/energy").json
    assert energy["total_active_power"] == 61.5
    assert energy["readings"][0]["computer_id"] == "PC01"
    assert admin.get("/api/energy/computers/PC01").json["measured"] is True
    assert admin.get("/api/energy/computers/PC03").json["measured"] is False
    meters = admin.get("/api/energy/meters").json["meters"]
    assert meters[0]["communication_protocol"] is None  # unverified until hardware is inspected
    assert client.post("/api/energy", json={**reading, "meter_id": "METER09"}, headers=sensor_headers).status_code == 404


def test_alert_acknowledge(client, admin, sensor_headers):
    client.post("/api/environment", json={"sensor_id": "DHT22-1", "timestamp": ts(), "ambient_temperature": 35.0},
                headers=sensor_headers)
    alert_id = admin.get("/api/alerts").json["alerts"][0]["id"]
    r = admin.post(f"/api/alerts/{alert_id}/acknowledge")
    assert r.json["alert"]["acknowledged"] is True and r.json["alert"]["acknowledged_at"]
    assert admin.get("/api/alerts").json["alerts"] == []
    assert admin.post("/api/alerts/999999/acknowledge").status_code == 404


def test_overview_counts(client, admin, agent_headers):
    client.post("/api/heartbeat", json={"computer_id": "PC01", "timestamp": ts(), "session_status": "logged_in",
                                        "usage_status": "active"}, headers=agent_headers)
    data = admin.get("/api/analytics/overview").json
    assert data["total_computers"] == 11
    assert data["counts"]["active"] == 1 and data["counts"]["healthy"] == 1 and data["counts"]["unknown"] == 10


def test_not_yet_built_features_say_so(admin):
    for method, path in (("post", "/api/predictions/run"), ("post", "/api/simulation/run"),
                         ("post", "/api/backups/run"), ("get", "/api/analytics/telemetry-validation")):
        r = getattr(admin, method)(path)
        assert r.status_code == 501 and r.json["error"]["code"] == "not_implemented", path
    assert admin.get("/api/predictions").json == {"predictions": []}
    assert admin.get("/api/explanations/PC01").status_code == 404


def test_thresholds_configurable(admin):
    assert admin.get("/api/settings/thresholds").json["thresholds"]["cpu_warning_pct"] == 85.0
    r = admin.put("/api/settings/thresholds", json={"cpu_warning_pct": 80})
    assert r.json["thresholds"]["cpu_warning_pct"] == 80
    assert admin.put("/api/settings/thresholds", json={"nonsense": 1}).status_code == 422
    assert admin.put("/api/settings/thresholds", json={"cpu_warning_pct": "high"}).status_code == 422


def test_history_range_validation(admin):
    assert admin.get("/api/computers/PC01/history?from=yesterday").status_code == 400
    assert admin.get("/api/computers/PC99").status_code == 404
