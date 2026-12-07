"""Per-user idle helper, started at logon (Task Scheduler, runs as the user).

Every 5 s it writes the number of seconds since the last keyboard/mouse input
in this user's session to <data_dir>/idle/session_<id>.json, for the agent
service to read. It records only that number: no keys, text or screen data.

Run with pythonw so no window appears:  pythonw -m agent.idle_helper
"""
import json
import os
import sys
import time

from .config import default_data_dir


def main():
    if sys.platform != "win32":
        sys.exit("The idle helper only runs on Windows.")
    from . import win_session
    from .single_instance import AlreadyRunning, acquire

    try:
        acquire("Local\\LabTwinIdleHelper")  # one per user session
    except AlreadyRunning:
        return
    idle_dir = default_data_dir() / "idle"
    idle_dir.mkdir(parents=True, exist_ok=True)
    path = idle_dir / f"session_{win_session.own_session_id()}.json"
    tmp = path.with_suffix(".tmp")
    while True:
        idle = win_session.own_idle_seconds()
        if idle is not None:
            tmp.write_text(json.dumps({"idle_seconds": round(idle, 1), "written_at": time.time()}), encoding="utf-8")
            os.replace(tmp, path)
        time.sleep(5)


if __name__ == "__main__":
    main()
