# Lab-Digital-Twin-1
An AI-powered Digital Twin system for smart computer laboratories that monitors computer and environmental health in real time. It predicts failures, self-retrains using new data, and enables proactive maintenance through simulations and an interactive dashboard.

## Project layout

| Folder | What it is | How to run |
| --- | --- | --- |
| `frontend/` | React + Vite dashboard and 3D digital twin | [frontend/README.md](frontend/README.md) |
| `backend/` | Flask REST API, PostgreSQL schema and migrations, background jobs | [backend/README.md](backend/README.md) |
| `pc_telemetry/` | Windows monitoring agent (service, offline buffer, session/idle state) | [pc_telemetry/README.md](pc_telemetry/README.md) |
| `ai-engine/` | Earlier AI prototype (replaced in phase 7) | |
| `hardware/` | Raspberry Pi collectors for the DHT22 and the PZEM-004T meters | [hardware/README.md](hardware/README.md) |
| `simulation/` | Earlier simulation scripts (reworked in phase 8) | |
| `docs/` | API and database documentation | [docs/api.md](docs/api.md), [docs/database.md](docs/database.md) |

