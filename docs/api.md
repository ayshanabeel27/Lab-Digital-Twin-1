# REST API

Base path `/api`. JSON in and out. Timestamps are ISO 8601 with a UTC offset
(`2026-12-07T09:00:00+00:00`); timestamps without an offset are rejected.

## Authentication

| Caller | How | Used for |
| --- | --- | --- |
| Administrator (browser) | `POST /api/auth/login` sets an HttpOnly session cookie (8 h) | Every `GET` and admin action |
| Windows agent (one key per PC) | `Authorization: Bearer ldt_…` from `flask create-agent-key PC01` | telemetry, heartbeat, status, occupancy |
| Raspberry Pi collectors | `Authorization: Bearer ldt_…` from `flask create-sensor-key` | environment, energy |

Only a SHA-256 hash of each device key is stored. An agent key can only post
data for its own `computer_id` (403 otherwise). Login is rate limited to
5 per minute and 30 per hour per IP.

## Errors

Every error has the same shape:

```json
{"error": {"code": "validation_error", "message": "Request body is invalid.",
           "details": [{"field": "cpu_pct", "message": "Input should be less than or equal to 100"}]}}
```

Codes: `invalid_json` 400, `bad_request` 400, `unauthorized` 401,
`invalid_credentials` 401, `forbidden` 403, `computer_disabled` 403,
`not_found` 404, `conflict` 409, `batch_too_large` 413,
`validation_error` 422, `rate_limited` 429, `not_implemented` 501
(feature planned for a later phase), `internal_error` 500.

## Endpoints

### Auth
| Method | Path | Notes |
| --- | --- | --- |
| POST | `/auth/login` | `{"username", "password"}` → `{"user": {...}}` |
| POST | `/auth/logout` | Clears the session |
| GET | `/auth/me` | Current administrator or 401 |

### Computers (admin)
| Method | Path | Notes |
| --- | --- | --- |
| GET | `/computers` | All PCs with status, health and latest telemetry (shape below) |
| POST | `/computers` | `{"computer_id": "PC12", "room_id": "LAB01", ...}` → 201; 409 if it exists |
| GET | `/computers/<id>` | One PC |
| PUT | `/computers/<id>` | Partial update: `room_id`, `computer_name`, `model`, `operating_system`, `hardware_details`, `is_enabled` |
| GET | `/computers/<id>/status` | Status plus the last 50 status events |
| GET | `/computers/<id>/telemetry` | Latest raw sample + last hour of 1-minute aggregates |
| GET | `/computers/<id>/history?from=&to=` | 1-minute aggregates, default last 24 h, max 31 days |

Computer object:

```json
{
  "computer_id": "PC01", "room_id": "LAB01", "computer_name": "Lab PC 01", "is_enabled": true,
  "assigned_meter_id": "METER01", "source": "live",
  "status": {"session_status": "logged_in", "usage_status": "active", "power_state": "awake",
             "connectivity_status": "online", "last_heartbeat": "2026-12-07T09:00:05+00:00"},
  "health": {"level": "healthy", "risk_score": null, "model_version": null,
             "explanation_summary": "No threshold alerts are open. No prediction model has run yet.",
             "source": "threshold_alerts"},
  "telemetry": {"timestamp": "...", "cpu_pct": 12.5, "ram_pct": 40.0, "cpu_temperature": null, "...": "..."}
}
```

`connectivity_status` is `online` only while heartbeats arrive within
`HEARTBEAT_TIMEOUT_S` (default 90 s); otherwise `unreachable` (or `unknown`
if the PC never reported). It never says "shut down". `health.source` is
`threshold_alerts` until the phase 7 prediction pipeline writes predictions,
then `prediction`. An unreachable PC has health `unknown`, never `critical`.

### Agent ingestion (agent key)
| Method | Path | Body |
| --- | --- | --- |
| POST | `/telemetry` | One sample, or `{"samples": [...]}` (max 500) for buffered uploads. Re-sent samples with the same timestamp are ignored, so retries are safe. → `{"received", "stored"}` |
| POST | `/heartbeat` | `{"computer_id", "timestamp", "session_status", "usage_status", "power_state", "idle_seconds", "agent_version"}` → includes `config.idle_threshold_s` |
| POST | `/status` | `{"computer_id", "timestamp", "event_type"}` with `event_type` one of `sleep, wake, shutdown, lock, unlock, logon, logoff, agent_start, agent_stop` |
| POST | `/occupancy` | `{"computer_id", "timestamp", "session_status", "usage_status", "idle_seconds"}` |

Telemetry sample fields (all optional except `computer_id`, `timestamp`;
send `null` when a value is unavailable, never a guess): `cpu_pct`,
`cpu_per_core` [%], `ram_pct`, `ram_used_gb`, `ram_available_gb`, `disk_pct`,
`disk_read_rate`, `disk_write_rate`, `net_sent_rate`, `net_recv_rate` (all
MB/s, computed from counter deltas), `process_count`, `cpu_temperature` (°C),
`uptime_s`.

### Occupancy (admin)
| GET | `/occupancy?computer_id=&limit=` | Session/usage change history |
| --- | --- | --- |

### Environment and energy
| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| POST | `/environment` | sensor | `{"sensor_id", "timestamp", "ambient_temperature", "humidity", "data_quality_status"}`; failed reads may send nulls |
| GET | `/environment` | admin | Latest reading, or `{"reading": null}` |
| GET | `/environment/history?from=&to=` | admin | |
| POST | `/energy` | sensor | `{"meter_id", "timestamp", "voltage", "current", "active_power", "energy_kwh", "frequency", "power_factor"}`; the reading is linked to the PC the meter is assigned to at that moment |
| GET | `/energy` | admin | Latest reading per meter + `total_active_power` (measured meters only) |
| GET | `/energy/meters` | admin | Meter registry; revision and protocol stay null until verified |
| GET | `/energy/computers/<id>?from=&to=` | admin | `measured: false` for PCs without a meter |

### Alerts, predictions, analytics (admin)
| Method | Path | Notes |
| --- | --- | --- |
| GET | `/alerts?status=open|all&computer_id=&severity=&limit=` | Open = not acknowledged and not resolved |
| POST | `/alerts/<id>/acknowledge` | Records who and when |
| GET | `/predictions` | Latest per PC (empty until phase 7) |
| GET | `/predictions/<id>` | History for one PC |
| POST | `/predictions/run` | 501 until phase 7 |
| GET | `/explanations/<id>` | Latest prediction's explanation; 404 if none |
| POST | `/simulation/run` | 501 until phase 8 |
| GET | `/simulation/history`, `/simulation/<run_id>` | Stored runs |
| GET | `/telemetry?from=&to=` | Aggregates for all PCs, default last hour |
| GET | `/analytics/overview` | Counts by state and health, open alerts |
| GET | `/analytics/computers?from=&to=` | Per-PC averages and maxima |
| GET | `/analytics/telemetry-validation?computer_id=PC01&from=&to=` | Measured (meter) vs estimated (from CPU usage) power: MAE, RMSE, MAPE, accuracy, per workload level and per minute. `status: "insufficient_data"` with `problems` until 30 matched minutes with varied CPU load exist |
| GET | `/analytics/environment`, `/analytics/energy` | 501 until phase 9 |
| GET | `/backups`, `/backups/history` | Backup history |
| POST | `/backups/run` | 501 until phase 9 |
| GET / PUT | `/settings/thresholds` | Alert thresholds; PUT takes a partial object |
| GET | `/health` | Liveness check (no auth) |
