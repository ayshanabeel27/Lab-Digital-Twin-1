"""Run the lab's health-risk engine on an exported copy of the database.

Usage (from the repository root, Python 3.11+):

    python ai-engine/evaluate_export.py path/to/backup [--at "2026-12-21 16:00"]

`backup` is the folder made with the psql \\copy commands (telemetry.csv and
computers.csv are needed). It prints each PC's assessment at the chosen time,
using the 10 minutes before it as "recent" and everything earlier as history,
exactly as the backend does live. No database or web server is needed; the
engine itself lives in backend/app/ai/engine.py.
"""
import argparse
import csv
import importlib.util
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Load the engine file directly, so neither Flask nor a database is needed.
_ENGINE = Path(__file__).resolve().parent.parent / "backend" / "app" / "ai" / "engine.py"
_spec = importlib.util.spec_from_file_location("labtwin_engine", _ENGINE)
_engine = importlib.util.module_from_spec(_spec)
sys.modules["labtwin_engine"] = _engine
_spec.loader.exec_module(_engine)
FEATURES, assess = _engine.FEATURES, _engine.assess

THRESHOLDS = {"cpu_warning_pct": 85.0, "cpu_critical_pct": 95.0, "ram_warning_pct": 90.0, "ram_critical_pct": 97.0,
              "disk_warning_pct": 90.0, "disk_critical_pct": 97.0, "cpu_temp_warning_c": 80.0,
              "cpu_temp_critical_c": 90.0}


def num(v):
    return float(v) if v not in ("", None) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--at", help="local time to assess at, e.g. '2026-12-21 16:00' (default: end of the data)")
    args = ap.parse_args()
    folder = Path(args.folder)
    names = {r["id"]: r["computer_id"] for r in csv.DictReader(open(folder / "computers.csv", encoding="utf-8"))}
    by_pc = {}
    for r in csv.DictReader(open(folder / "telemetry.csv", encoding="utf-8")):
        row = {"timestamp": datetime.fromisoformat(r["timestamp"]), **{k: num(r.get(k)) for k in FEATURES}}
        by_pc.setdefault(names.get(r["computer_pk"], r["computer_pk"]), []).append(row)
    end = max(r["timestamp"] for rows in by_pc.values() for r in rows)
    at = datetime.fromisoformat(args.at).replace(tzinfo=end.tzinfo) if args.at else end + timedelta(minutes=1)
    start = at - timedelta(minutes=10)
    recent = {pc: [r for r in rows if start <= r["timestamp"] < at] for pc, rows in by_pc.items()}
    print(f"Assessed at {at:%Y-%m-%d %H:%M}  (recent = the 10 minutes before)\n")
    print(f"{'PC':5} {'level':8} {'score':>5}  reason")
    for pc in sorted(by_pc):
        if not recent[pc]:
            print(f"{pc:5} {'(off)':8} {'':>5}  no data in those 10 minutes")
            continue
        history = [r for r in by_pc[pc] if r["timestamp"] < start]
        peers = {p: rows for p, rows in recent.items() if p != pc and rows}
        a = assess(pc, recent[pc], history, peers, THRESHOLDS)
        print(f"{pc:5} {a.risk_level:8} {a.risk_score if a.risk_score is not None else '-':>5}  {a.summary}")


if __name__ == "__main__":
    main()
