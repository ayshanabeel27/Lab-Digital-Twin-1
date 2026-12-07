# Database

PostgreSQL 16 (15+ works). Schema is managed by Alembic migrations in
`backend/migrations/`. All timestamps are `timestamptz` stored in UTC.

## Tables

| Table | Purpose | Retention |
| --- | --- | --- |
| `computers` | Registered PCs (PC01–PC11 from `flask seed`) | kept |
| `computer_state` | Current session, usage, power, connectivity, last heartbeat (one row per PC) | current only |
| `telemetry_samples` | Raw agent samples every 5–10 s (staging) | aggregated, then deleted after `RAW_TELEMETRY_RETENTION_H` (24 h) |
| `telemetry` | One aggregate row per PC per window (60 s): mean/max CPU, RAM, temperature, I/O rates, sample count, data quality | kept |
| `computer_status_events` | Every change of session/usage/power/connectivity, plus explicit sleep/wake/shutdown/lock events and watchdog timeouts | kept |
| `occupancy_status` | Session/usage changes from Windows (no sensors) | kept |
| `environmental_readings` | DHT22 temperature and humidity | kept |
| `energy_meters` | Two PZEM-004T meters; `assigned_computer_pk` links a meter to a PC (spec's `computers.assigned_meter_id` is read from here to avoid a circular key) | kept |
| `energy_readings` | Meter readings, with the PC measured at that moment | kept |
| `predictions` | Risk scores, model version, features, explanation (phase 7) | kept |
| `alerts` | Threshold and prediction alerts; acknowledged by/at; resolved_at when the condition clears | kept |
| `admin_users` | Administrator accounts (scrypt password hashes) | kept |
| `device_credentials` | SHA-256 hashes of agent and sensor API keys | kept |
| `model_registry` | Trained model versions and metrics (phase 7) | kept |
| `simulation_runs` | Simulation inputs and results, isolated from real data (phase 8) | kept |
| `backup_history` | Backup runs and verification (phase 9) | kept |
| `system_settings` | Admin-configurable thresholds | kept |

Only raw samples are ever deleted, and only after they have been rolled into
`telemetry`. Nothing is deleted on a 30-day cycle; the 30-day cycle is for
backups (phase 9).

## Storage policy

Agents post every 5–10 s. The worker (`flask run-jobs`) every 30 s:

1. marks PCs unreachable when the heartbeat is older than `HEARTBEAT_TIMEOUT_S`
   and raises a `missing_heartbeat` warning (not for PCs that reported sleep
   or an orderly shutdown);
2. rolls complete 60 s windows of raw samples into `telemetry` and evaluates
   threshold alerts (sustained CPU/RAM, disk nearly full, CPU temperature
   when the PC can report it);
3. hourly, deletes aggregated raw samples older than 24 h.

At 11 PCs × one sample per 5 s, raw staging holds about 190,000 rows (24 h)
and `telemetry` grows by about 16,000 rows a day.

## Migrations

```bash
cd backend
flask --app wsgi db upgrade                   # apply
flask --app wsgi db migrate -m "describe"     # after changing app/models
flask --app wsgi db downgrade                 # step back one revision
```
