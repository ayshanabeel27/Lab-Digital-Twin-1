# feature_extractor.py
#
# Turns one telemetry record into the model's 7 features, in a fixed order.
# It accepts both the original sample format (cpu_core_avg, net_sent, ...)
# and a row of the lab database export, telemetry.csv (cpu_per_core,
# net_sent_rate, net_recv_rate, ...), so the same model works on either.
import json

FEATURES = ["cpu_pct", "cpu_core_avg", "ram_pct", "disk_pct", "net_sent", "net_received", "process_count"]


def _core_avg(data):
    if data.get("cpu_core_avg") is not None:
        return float(data["cpu_core_avg"])
    cores = data.get("cpu_per_core")
    if isinstance(cores, str):
        cores = json.loads(cores) if cores.strip().startswith("[") else None
    if cores:
        return sum(cores) / len(cores)
    return float(data["cpu_pct"])  # no per-core data: the overall CPU % is the best stand-in


def extract_features(data):
    return [
        float(data["cpu_pct"]),
        _core_avg(data),
        float(data["ram_pct"]),
        float(data["disk_pct"]),
        float(data.get("net_sent", data.get("net_sent_rate")) or 0.0),
        float(data.get("net_received", data.get("net_recv_rate")) or 0.0),
        float(data["process_count"]),
    ]
