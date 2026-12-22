"""Train the health-score model.

    python train_model.py                          # the 5-row sample_data.csv (as before)
    python train_model.py path/to/telemetry.csv    # the lab's exported telemetry

With the lab export, every 1-minute row becomes one training example, the
target is the team's health score (health_score.py) for that row, and the
model is tested on the most recent 20 % of the data, which it never saw while
training. The result is printed and saved with the model in model_info.json.
"""
import json
import pickle
import sys
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error

from feature_extractor import FEATURES, extract_features
from health_score import calculate_health, status_for

HERE = Path(__file__).resolve().parent
source = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "sample_data.csv"
df = pd.read_csv(source)
real = "health_score" not in df.columns  # the lab export has no score column; compute it

if real:
    df = df.dropna(subset=["cpu_pct", "ram_pct", "disk_pct", "process_count"])
    df = df.sort_values("timestamp").reset_index(drop=True)
    df["health_score"] = [calculate_health(r) for r in df.to_dict("records")]

X = pd.DataFrame([extract_features(r) for r in df.to_dict("records")], columns=FEATURES)
y = df["health_score"]

info = {"trained_on": source.name, "rows": len(df), "features": FEATURES}
if real:
    split = int(len(df) * 0.8)
    model = RandomForestRegressor(n_estimators=50, random_state=42, max_depth=8, min_samples_leaf=5)
    model.fit(X[:split], y[:split])
    pred = model.predict(X[split:])
    mae = mean_absolute_error(y[split:], pred)
    baseline = mean_absolute_error(y[split:], [y[:split].mean()] * (len(df) - split))
    statuses = y.map(status_for).value_counts().to_dict()
    info.update({
        "from": str(df["timestamp"].iloc[0]), "to": str(df["timestamp"].iloc[-1]),
        "test_rows": len(df) - split, "test_mae": round(mae, 3), "baseline_mae": round(baseline, 3),
        "status_counts": statuses,
        "importance": dict(sorted(zip(FEATURES, model.feature_importances_.round(3).tolist()), key=lambda kv: -kv[1])),
    })
    print(f"Trained on {split} rows, tested on the newest {len(df) - split} rows ({info['from']} to {info['to']})")
    print(f"Test error: {mae:.2f} points (always guessing the average would be {baseline:.2f})")
    print("Health status of all rows:", statuses)
    print("Feature importance:", info["importance"])
    model.fit(X, y)  # final model uses all the data
    model.n_jobs = None
else:
    model = RandomForestRegressor(n_estimators=100, random_state=42)
    model.fit(X, y)

with open(HERE / "model.pkl", "wb") as f:
    pickle.dump(model, f)
with open(HERE / "model_info.json", "w") as f:
    json.dump(info, f, indent=2)

print("Model trained and saved")
