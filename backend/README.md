# Backend — Flask REST API

Flask 3 + SQLAlchemy 2 + Alembic on PostgreSQL. Serves the React dashboard,
the Windows monitoring agents and the Raspberry Pi sensor collectors.
See `../docs/api.md` and `../docs/database.md`.

## First-time setup (Linux / Raspberry Pi OS)

```bash
# 1. PostgreSQL role and database (pick your own password)
sudo -u postgres psql -c "CREATE ROLE digitaltwin LOGIN PASSWORD 'choose-a-password'"
sudo -u postgres psql -c "CREATE DATABASE digital_twin OWNER digitaltwin"

# 2. Python environment
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

# 3. Configuration (never commit .env)
cp .env.example .env
#   set SECRET_KEY (python -c "import secrets; print(secrets.token_hex(32))")
#   set DATABASE_URL with the password from step 1

# 4. Schema, PCs, admin account, device keys
flask --app wsgi db upgrade
flask --app wsgi seed                       # PC01-PC11, METER01->PC01, METER02->PC02
flask --app wsgi create-admin               # prompts for username and password
flask --app wsgi create-agent-key PC01      # one per PC; printed once
flask --app wsgi create-sensor-key          # for the Pi collectors; printed once
```

## Run

```bash
# Development API on http://localhost:5000
flask --app wsgi run --debug

# Background jobs (heartbeat watchdog, 1-minute aggregation, raw purge)
flask --app wsgi run-jobs

# Production (Nginx and systemd units come in phase 10)
gunicorn --workers 2 --bind 127.0.0.1:5000 wsgi:app
```

Frontend against this backend: in `frontend/`, set `VITE_DATA_MODE=live` in
`.env.local` and run `npm run dev`; Vite proxies `/api` to port 5000.

## Tests

The tests need a throwaway PostgreSQL database; they wipe it on every test.

```bash
sudo -u postgres psql -c "CREATE DATABASE digital_twin_test OWNER digitaltwin"
pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgresql+psycopg://digitaltwin:PASSWORD@localhost:5432/digital_twin_test
pytest -q
```

## Other commands

`reset-admin-password`, `revoke-key <first 12 chars of key>`,
`run-jobs --once`.
