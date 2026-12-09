"""Command line.

    python -m collector run   [--config PATH]   run (systemd starts this)
    python -m collector check [--config PATH]   read every sensor once and print it (sends nothing)
    python -m collector probe [--port /dev/serial0]
        look for a PZEM-004T at address 1 and 0xF8 and print its raw registers
    python -m collector set-address --port /dev/ttyUSB0 --address 2
        give a PZEM-004T its own Modbus address (only that meter connected)
"""
import argparse
import json
import signal
import sys

from . import __version__
from .config import ConfigError, load_config


def build_sources(cfg):
    from .dht import Dht22, make_backend
    from .pzem import PzemMeter
    from .runner import Source

    sources = []
    if cfg.dht.enabled:
        sources.append(Source(cfg.dht.sensor_id, "environment", Dht22(cfg.dht.sensor_id, make_backend(cfg.dht)),
                              cfg.dht.interval_s))
    for m in cfg.meters:
        if m.enabled:
            sources.append(Source(m.meter_id, "energy", PzemMeter(m.meter_id, m.port, m.address), m.interval_s))
    return sources


def cmd_run(args):
    from .logger import setup_logging
    from .outbox import Outbox
    from .runner import CollectorRunner
    from .sender import Sender

    cfg = load_config(args.config)
    setup_logging(cfg.log_dir)
    runner = CollectorRunner(cfg, build_sources(cfg), Outbox(cfg.buffer_path, cfg.max_buffered), Sender(cfg))
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: runner.stop_event.set())
    runner.run()


def cmd_check(args):
    from .timesync import clock_synchronized

    cfg = load_config(args.config)
    print(f"Collector {__version__}; server {cfg.api_base}; key {cfg.api_key[:12]}…")
    print("Clock synchronised:", {True: "yes", False: "NO (readings are held until it is)",
                                  None: "cannot check"}[clock_synchronized()])
    failed = False
    for s in build_sources(cfg):
        reading = s.reader.read()
        print(f"{s.name}: {json.dumps(reading)}")
        failed |= reading["data_quality_status"] != "ok"
    sys.exit(1 if failed else 0)


def cmd_probe(args):
    """Find a PZEM on a port: tries address 1 and the general address 0xF8."""
    from .modbus import GENERAL_ADDRESS
    from .pzem import PzemMeter, decode

    found = False
    for addr in dict.fromkeys([args.address, 1, GENERAL_ADDRESS]):
        meter = PzemMeter("probe", args.port, addr, retries=1)
        try:
            regs = meter.read_registers()
        except Exception as e:  # report every failure; this is a diagnostic
            print(f"address {addr:#04x}: no valid reply ({e})")
            continue
        finally:
            meter.close()
        found = True
        print(f"address {addr:#04x}: OK  registers={regs}")
        print(f"  decoded: {json.dumps(decode(regs))}")
        break
    if not found:
        print("No meter answered. Check: TX/RX crossed (PZEM TX -> Pi pin 10, PZEM RX -> Pi pin 8), "
              "VCC and GND connected, UART enabled with the serial console off, and the meter's AC side powered.")
    sys.exit(0 if found else 1)


def cmd_set_address(args):
    from .pzem import PzemMeter

    meter = PzemMeter("setup", args.port)
    meter.set_address(args.address)
    print(f"Meter on {args.port} now answers at address {args.address}. Test read: {meter.read()}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m collector")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("run", cmd_run), ("check", cmd_check)):
        sp = sub.add_parser(name)
        sp.add_argument("--config")
        sp.set_defaults(func=fn)
    pr = sub.add_parser("probe", help="look for a PZEM-004T on a serial port and print its raw registers")
    pr.add_argument("--port", default="/dev/serial0")
    pr.add_argument("--address", type=int, default=1)
    pr.set_defaults(func=cmd_probe)
    sa = sub.add_parser("set-address", help="set a PZEM-004T's Modbus address (connect only that meter)")
    sa.add_argument("--port", required=True)
    sa.add_argument("--address", type=int, required=True)
    sa.set_defaults(func=cmd_set_address)
    args = p.parse_args(argv)
    try:
        args.func(args)
    except ConfigError as e:
        sys.exit(f"Config error: {e}")


if __name__ == "__main__":
    main()
