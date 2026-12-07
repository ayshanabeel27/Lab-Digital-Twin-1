# Lab PC monitoring agent (Windows)

A small Python program that runs as a Windows service on each lab PC (PC01 to
PC11). It sends performance counters and the logged-in/idle state to the Flask
server on the Raspberry Pi. It keeps data on disk while the server is
unreachable and sends it later, in order.

**Privacy.** It reads only performance counters and session state. It never
records keystrokes, typed text, screens, window titles, browsing, files or
which programs are open. For "idle" it reads one number: how many seconds
since the last keyboard or mouse input.

## What it sends

| Every | Endpoint | Contents |
|---|---|---|
| 5 s (sent in batches every 15 s) | `POST /api/telemetry` | CPU % (total and per core), RAM % / used / available, disk % of the system drive, disk read/write MB/s, network sent/received MB/s, process count, uptime, boot time, CPU temperature and fan RPM (null unless LibreHardwareMonitor is running) |
| 30 s | `POST /api/heartbeat` | session (`logged_in` / `locked` / `logged_out`), usage (`active` / `idle` / `unknown`), idle seconds, agent version |
| when it happens | `POST /api/status` | `sleep`, `wake`, `shutdown` (orderly only), `lock`, `unlock`, `logon`, `logoff`, `agent_start` (with OS/CPU/RAM details), `agent_stop` |

Notes on the values:

- CPU % is the average over the whole 5 s interval (non-blocking `psutil`), not a 1 s snapshot.
- Disk and network rates are differences between two counter readings divided by the elapsed time.
  After sleep, or if a counter resets, the rate is `null` instead of a wrong number.
- A value the PC cannot provide is sent as `null`. Nothing is estimated. The Raspberry Pi's own
  CPU temperature is never used for a PC.
- "Idle" uses the threshold set on the server (`idle_threshold_s`, 300 s by default). The agent
  picks it up from each heartbeat reply.
- A power cut or crash sends nothing. The server marks the PC unreachable after 90 s without a
  heartbeat; it never guesses "shut down".

## How it is built

```
agent/
  config.py        per-PC JSON config (no IDs or keys in code)
  collector.py     psutil counters -> one sample
  sensors.py       CPU temperature / fan via LibreHardwareMonitor WMI (optional)
  buffer.py        SQLite outbox: samples and events wait here until the server confirms them
  sender.py        HTTP client; sorts errors into retry / bad key / invalid data
  runner.py        the loop: sample, flush, heartbeat, backoff (5 s to 300 s), OS events
  session_state.py logged in / locked / logged out, active / idle
  win_session.py   Windows API calls (WTS session info, last input time)
  idle_helper.py   per-user helper, see below
  service.py       Windows service: start at boot, power and session notifications
labtwin_service.py service entry point used by pythonservice.exe
installer/         install.ps1 and uninstall.ps1
configs/           PC01.json ... PC11.json templates (placeholder keys only)
tests/             unit tests (run on any OS)
```

**Why an idle helper.** The service runs in session 0, so Windows will not tell it when the
user last touched the keyboard or mouse. A tiny helper is started at each logon in the user's
own session (Task Scheduler). Every 5 s it writes the idle seconds, and nothing else, to
`C:\ProgramData\LabTwinAgent\idle\session_<id>.json`. If the helper is not running, the agent
uses the session's last-input time from Windows, and if that is not available either, usage is
reported as `unknown`.

**Outbox.** Unsent data is kept in `C:\ProgramData\LabTwinAgent\buffer.sqlite3`, up to 60,000
samples (about 3.5 days). Past that the oldest samples are dropped and the loss is logged.
Status events are never dropped. If the server rejects the API key (401/403), data is kept and
the agent retries every 5 minutes.

## Install on one PC (do this on one PC first)

On the Raspberry Pi (or wherever the backend runs):

```bash
cd backend
flask --app wsgi create-agent-key PC01     # prints the key once; copy it
```

On the lab PC, in an **elevated** PowerShell:

1. Install Python 3.11 or newer, 64-bit, from python.org with **Install for all users** and
   **Add python.exe to PATH** ticked. pywin32 services do not work reliably from a per-user
   Python or a virtual environment.
2. Copy the `pc_telemetry` folder to the PC.
3. Edit `configs\PC01.json`: set `server_url` to the Pi's address (for example
   `http://192.168.1.50`, the address in the templates is only an example) and paste the key
   into `api_key`. Do not commit the edited file.
4. Optional, for CPU temperature and fan: install
   [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) and keep
   it running (Options: Run on Windows startup, Start minimized). Its WMI sensors are read from
   `root\LibreHardwareMonitor`. Without it, these two values are `null`. Some boards expose no
   fan reading even with it.
5. Run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File installer\install.ps1 -ConfigFile configs\PC01.json
   ```
   The script copies the agent to `C:\Program Files\LabTwinAgent`, installs `psutil` and
   `pywin32`, stores the config in `C:\ProgramData\LabTwinAgent\config.json` (readable only by
   SYSTEM and Administrators), runs `python -m agent check`, installs the `LabTwinAgent` service
   (automatic start, restart on failure) and a logon task for the idle helper.
6. Log off and on again.

### Checks on that PC

| Do this | Expect on the dashboard (within about 30 s) |
|---|---|
| Wait after install | PC01 online, CPU/RAM values updating |
| Lock the PC (Win+L) | session `locked` |
| Unlock, leave mouse and keyboard alone for 5 min | usage `idle` |
| Move the mouse | usage `active` |
| Sign out | session `logged_out` |
| Sleep, then wake | `sleep` then `wake` events; a short gap in telemetry |
| Unplug the network cable for 2 min, reconnect | PC unreachable, then online; the 2 min of samples arrive afterwards |
| Shut down normally | `shutdown` event (if the network was still up) |
| Pull the power | after 90 s, unreachable (not "shut down") |

Logs: `C:\ProgramData\LabTwinAgent\logs\agent.log`. Windows Event Viewer → Application shows
service start errors.

Useful commands:

```powershell
cd "C:\Program Files\LabTwinAgent"
python -m agent check --config C:\ProgramData\LabTwinAgent\config.json   # one sample + one heartbeat
Get-Service LabTwinAgent; Restart-Service LabTwinAgent
powershell -ExecutionPolicy Bypass -File <pc_telemetry>\installer\uninstall.ps1   # keeps data unless -RemoveData
```

Running `python -m agent run --config ...` in a console is for testing only. Stop the service
first: only one copy may run at a time. Console mode gets no sleep/lock notifications.

## Development and tests

```bash
cd pc_telemetry
pip install psutil pytest
python -m pytest -q
```

The tests run on Linux/macOS with fakes for the server, clock and counters, and one sample
from the real `psutil`. The Windows-only parts (`win_session.py`, `service.py`, the idle helper,
`install.ps1`, LibreHardwareMonitor) have **not** been run yet. They need the one-PC check above.

## Known limits

- Session lock detection uses `WTSSessionInfoEx`; Windows 7 reports the lock flag reversed. The
  agent assumes Windows 10/11.
- Only the console session (the person at the PC) counts. Remote Desktop lock/unlock events are
  ignored.
- On a clean service stop, samples taken after the last flush stay in the outbox and are sent at
  the next start.
- Users can write to the `idle` folder (the helper needs this), so a user could fake their own
  idle time. It affects only that PC's active/idle label.
