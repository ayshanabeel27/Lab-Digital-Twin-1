"""Predict one PC's health.

    python predict.py                              # the built-in example below
    python predict.py path/to/telemetry.csv        # the latest row of every PC in a lab export
"""
import sys

import pandas as pd

from predictor import predict_health

if len(sys.argv) > 1:
    df = pd.read_csv(sys.argv[1]).dropna(subset=["cpu_pct", "ram_pct", "disk_pct", "process_count"])
    names = {}
    computers = sys.argv[1].replace("telemetry.csv", "computers.csv")
    try:
        names = dict(pd.read_csv(computers)[["id", "computer_id"]].values)
    except FileNotFoundError:
        pass
    latest = df.sort_values("timestamp").groupby("computer_pk").tail(1)
    for row in latest.to_dict("records"):
        row["computer_id"] = names.get(row["computer_pk"], f"pk{row['computer_pk']}")
        print(row["timestamp"], predict_health(row))
else:
    sample = {
        "computer_id": "PC002",
        "cpu_pct": 95,
        "cpu_core_avg": 90,
        "ram_pct": 92,
        "disk_pct": 88,
        "net_sent": 300,
        "net_received": 250,
        "process_count": 280
    }
    print(predict_health(sample))
