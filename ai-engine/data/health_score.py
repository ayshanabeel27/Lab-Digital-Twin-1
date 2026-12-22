# health_score.py
#
# The team's health score: 100 minus weighted penalties for CPU, RAM, disk
# and process count. It is also the training target for the model.

# Status thresholds used by predictor.py. Note: on the lab data collected in
# December 2026, an ordinary idle PC scores about 75-78 (RAM ~43 %, disk ~59 %
# and ~195 processes already cost ~22 points), so with HEALTHY_ABOVE = 80 most
# normal minutes come out as "Warning". See README.md before changing them.
HEALTHY_ABOVE = 80
WARNING_ABOVE = 50


def calculate_health(data):

    score = 100

    score -= data["cpu_pct"] * 0.20
    score -= data["ram_pct"] * 0.15
    score -= data["disk_pct"] * 0.10

    score -= min(data["process_count"], 200) * 0.05

    return round(max(score, 0), 2)


def status_for(score):
    if score > HEALTHY_ABOVE:
        return "Healthy"
    if score > WARNING_ABOVE:
        return "Warning"
    return "Critical"
