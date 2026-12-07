"""Command line.

    python -m agent run   [--config PATH]   run in this console (for testing)
    python -m agent check [--config PATH] [--offline]
                                            print one sample and the session state,
                                            then send one heartbeat (unless --offline)
    python -m agent idle-helper             per-user idle helper (normally started at logon)

The Windows service is installed with installer/install.ps1.
"""
import argparse
import json
import signal
import sys

from . import __version__


def cmd_run(args):
    from .app import build_runner

    runner = build_runner(args.config, console=True, in_service=False)
    signal.signal(signal.SIGINT, lambda *_: runner.stop())
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, lambda *_: runner.stop())
    runner.run()


def cmd_check(args):
    from .collector import Collector, system_info
    from .config import load_config
    from .sender import Sender, SendError
    from .session_state import SessionMonitor

    cfg = load_config(args.config)
    print(f"Agent {__version__}: {cfg.computer_id} in {cfg.room_id}, server {cfg.api_base}, "
          f"key {cfg.api_key[:12]}…")
    print("System:", json.dumps(system_info(), indent=2))
    collector = Collector(cfg)
    import time

    time.sleep(min(cfg.sample_interval_s, 2))
    sample = collector.collect()
    print("Sample:", json.dumps(sample, indent=2))
    if sample["cpu_temperature"] is None:
        print("Note: CPU temperature / fan unavailable (LibreHardwareMonitor not running?). Sent as null.")
    state = SessionMonitor(cfg.idle_dir, in_service=False).read()
    print("Session:", json.dumps(state))
    if args.offline:
        return
    try:
        resp = Sender(cfg).heartbeat({"computer_id": cfg.computer_id, "timestamp": sample["timestamp"],
                                      "power_state": "awake", "agent_version": __version__, **state})
    except SendError as e:
        sys.exit(f"Heartbeat FAILED: {e}")
    print("Heartbeat OK. Server time:", resp.get("server_time"), "config:", resp.get("config"))


def cmd_idle_helper(_args):
    from .idle_helper import main

    main()


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m agent", description="Lab Digital Twin monitoring agent")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run in the foreground")
    r.add_argument("--config")
    r.set_defaults(func=cmd_run)
    c = sub.add_parser("check", help="test the config, collection and server connection")
    c.add_argument("--config")
    c.add_argument("--offline", action="store_true", help="do not contact the server")
    c.set_defaults(func=cmd_check)
    h = sub.add_parser("idle-helper", help="per-user idle time helper")
    h.set_defaults(func=cmd_idle_helper)
    args = p.parse_args(argv)
    from .config import ConfigError
    from .single_instance import AlreadyRunning

    try:
        args.func(args)
    except (ConfigError, AlreadyRunning) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
