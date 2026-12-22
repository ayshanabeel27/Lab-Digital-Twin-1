# ai-engine

Offline AI work on the lab data. Nothing here runs on the Pi; the live
dashboard's AI Health Risk page uses `backend/app/ai/engine.py`.

## Health-score model (`data/`)

The team's original design, now trained on real lab telemetry:

| File | What it does |
|---|---|
| `health_score.py` | The team's formula: 100 minus penalties for CPU, RAM, disk and process count, plus the Healthy / Warning / Critical thresholds |
| `feature_extractor.py` | Turns a record into the 7 model features; reads both the old sample format and rows of the database export |
| `train_model.py` | Trains a Random Forest to predict the health score, tests it on the newest 20 % of the data and saves `model.pkl` and `model_info.json` |
| `predictor.py` / `predict.py` | Loads the model and predicts a PC's score and status |

### Run it

```
cd ai-engine/data
pip install -r requirements.txt
python train_model.py path\to\backup\telemetry.csv
python predict.py path\to\backup\telemetry.csv
```

`telemetry.csv` (and `computers.csv` next to it, for the PC names) is the
export made with psql `\copy` before the vacation. Without an argument both
scripts use the original `sample_data.csv`.

### Result on the December 2026 export

1,868 one-minute rows from 11 PCs, 18–22 December. Trained on the oldest 80 %,
tested on the newest 374 rows:

- Test error 0.22 health points; always guessing the average would be 2.04.
- Most important inputs: RAM (39 %), process count (31 %), per-core CPU (17 %), CPU (11 %).

What this does and does not show:

- **The model is learning the formula, not failures.** Its target is the
  formula's own score, so a low error only means the Random Forest copies the
  formula well. No lab PC has failed yet, so there is nothing real to learn a
  failure from. `feedback.csv` (predicted vs actual status) is the place to
  record real outcomes; once it has some, they can become the training target.
- **It can't extrapolate.** The lab never ran above ~57 % CPU, so for a PC at
  95 % CPU (the example in `predict.py`) the model predicts 66 while the
  formula gives 48. Trust the formula for values outside the training range.
- **The thresholds put normal PCs in "Warning".** An idle lab PC already loses
  ~22 points (RAM ~43 %, disk ~59 %, ~195 processes), so 1,777 of 1,868 rows
  (95 %) score 50–80 and come out "Warning"; none are "Critical". The
  thresholds are in `health_score.py` if the team wants to recalibrate them.

## `evaluate_export.py`

Runs the dashboard's AI Health Risk engine on the same export, offline:

```
python ai-engine/evaluate_export.py path\to\backup --at "2026-12-21 16:00"
```
