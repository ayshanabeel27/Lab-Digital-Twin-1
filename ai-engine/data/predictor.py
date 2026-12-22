import json
import os
import pickle

import pandas as pd

from feature_extractor import FEATURES, extract_features
from health_score import calculate_health, status_for

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(BASE_DIR, "model.pkl"), "rb") as f:
    model = pickle.load(f)

INFO_PATH = os.path.join(BASE_DIR, "model_info.json")
MODEL_INFO = json.load(open(INFO_PATH)) if os.path.exists(INFO_PATH) else {}


def predict_health(data):

    features = extract_features(data)

    predicted_score = float(model.predict(pd.DataFrame([features], columns=FEATURES))[0])

    health_score = calculate_health(data)

    return {
        "computer_id": data["computer_id"],
        "health_score": round(health_score, 2),
        "predicted_score": round(predicted_score, 2),
        "status": status_for(health_score),
        "trained_on": MODEL_INFO.get("trained_on", "sample_data.csv"),
    }
