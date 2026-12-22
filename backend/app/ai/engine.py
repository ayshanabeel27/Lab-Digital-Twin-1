"""Explainable health-risk scoring for lab PCs.

No PC in the lab has failed yet, so there are no failure labels to learn
from. Instead the engine learns what is *normal* from the collected data and
scores how far each PC's recent behaviour is from it, in three ways:

1. Fixed limits: the admin thresholds (CPU temperature, disk, CPU, RAM).
2. Its own history: robust z-scores (median / MAD) against the same PC's
   readings over the training window, so a PC that suddenly behaves
   differently stands out.
3. Its peers: the PC compared with the median of the other lab PCs, so a PC
   that is *always* different (e.g. always hot) stands out even though its
   own history looks "normal".

Every point of the score comes from a named factor with the numbers behind
it, which is the explanation shown on the dashboard. Pure Python, no
third-party dependencies, so it runs on the Raspberry Pi as is.
"""
from dataclasses import dataclass, field
from statistics import median

MODEL_VERSION = "health-risk-1.0"

FEATURES = {
    # name: (label, unit, higher_is_worse)
    "cpu_temperature": ("CPU temperature", "°C", True),
    "cpu_pct": ("CPU usage", "%", True),
    "ram_pct": ("RAM usage", "%", True),
    "disk_pct": ("Disk usage", "%", True),
    "process_count": ("Running processes", "", True),
}

MIN_HISTORY = 30  # minutes of history needed before own-history comparisons are made
MIN_RECENT = 3  # minutes of recent data needed to score at all
Z_NOTABLE = 3.5  # robust z-score from which a deviation counts


@dataclass
class Factor:
    feature: str
    kind: str  # "limit" | "own_history" | "peers"
    points: float
    text: str

    def as_dict(self):
        return {"feature": self.feature, "kind": self.kind, "points": round(self.points, 1), "text": self.text}


@dataclass
class Assessment:
    computer_id: str
    risk_score: float | None
    risk_level: str
    factors: list = field(default_factory=list)
    summary: str = ""
    recommended_action: str | None = None
    data_quality: str = "ok"
    features_used: list = field(default_factory=list)
    recent: dict = field(default_factory=dict)

    def explanation(self):
        return {"factors": [f.as_dict() for f in self.factors], "recent": self.recent, "method": __doc__.strip().split("\n\n")[1]}


def _vals(rows, key):
    return [r[key] for r in rows if r.get(key) is not None]


def robust_stats(values):
    """Median and scaled MAD (≈ standard deviation for normal data); None if too few values."""
    if len(values) < 5:
        return None
    m = median(values)
    mad = median(abs(v - m) for v in values) * 1.4826
    return m, mad


def robust_z(value, stats, floor):
    m, mad = stats
    return (value - m) / max(mad, floor)


# Smallest spread assumed per feature, so a perfectly flat history does not turn
# tiny changes into huge z-scores.
SPREAD_FLOOR = {"cpu_temperature": 2.0, "cpu_pct": 5.0, "ram_pct": 3.0, "disk_pct": 1.0, "process_count": 15.0}


def _fmt(v, unit):
    return f"{v:.0f}{(' ' + unit) if unit and unit != '%' else unit}"


def assess(computer_id, recent, history, peers_recent, thresholds):
    """Score one PC.

    recent:       the PC's last few minutes (per-minute aggregate rows, dicts)
    history:      the PC's training window (older per-minute rows)
    peers_recent: {other_pc_id: its recent rows}
    thresholds:   admin thresholds (get_thresholds())
    """
    if len(recent) < MIN_RECENT:
        return Assessment(computer_id, None, "unknown", summary="Not enough recent data to assess this PC.",
                          data_quality="insufficient_recent_data")
    factors = []
    now = {k: (median(_vals(recent, k)) if _vals(recent, k) else None) for k in FEATURES}
    used = [k for k, v in now.items() if v is not None]

    # 1. Fixed limits ------------------------------------------------------
    temp = now.get("cpu_temperature")
    if temp is not None:
        warn, crit = thresholds["cpu_temp_warning_c"], thresholds["cpu_temp_critical_c"]
        if temp >= crit:
            factors.append(Factor("cpu_temperature", "limit", 60, f"CPU temperature {temp:.0f} °C is at or above the critical limit ({crit:.0f} °C)."))
        elif temp >= warn:
            factors.append(Factor("cpu_temperature", "limit", 35, f"CPU temperature {temp:.0f} °C is above the warning limit ({warn:.0f} °C)."))
        elif temp >= warn - 10:
            factors.append(Factor("cpu_temperature", "limit", 10 * (temp - (warn - 10)) / 10,
                                  f"CPU temperature {temp:.0f} °C is within 10 °C of the warning limit ({warn:.0f} °C)."))
    disk = now.get("disk_pct")
    if disk is not None:
        if disk >= thresholds["disk_critical_pct"]:
            factors.append(Factor("disk_pct", "limit", 50, f"Disk is {disk:.0f}% full (critical limit {thresholds['disk_critical_pct']:.0f}%)."))
        elif disk >= thresholds["disk_warning_pct"]:
            factors.append(Factor("disk_pct", "limit", 30, f"Disk is {disk:.0f}% full (warning limit {thresholds['disk_warning_pct']:.0f}%)."))
    for key, prefix in (("cpu_pct", "cpu"), ("ram_pct", "ram")):
        v = now.get(key)
        if v is not None and v >= thresholds[f"{prefix}_warning_pct"]:
            factors.append(Factor(key, "limit", 20, f"{FEATURES[key][0]} {v:.0f}% over the last minutes (warning limit {thresholds[f'{prefix}_warning_pct']:.0f}%)."))

    # 2. Own history -------------------------------------------------------
    if len(history) >= MIN_HISTORY:
        for key, (label, unit, worse_up) in FEATURES.items():
            v, stats = now.get(key), robust_stats(_vals(history, key))
            if v is None or stats is None:
                continue
            z = robust_z(v, stats, SPREAD_FLOOR[key])
            if (z if worse_up else -z) >= Z_NOTABLE:
                pts = min(25.0, 5 * (z - Z_NOTABLE + 1))
                factors.append(Factor(key, "own_history", pts,
                                      f"{label} {_fmt(v, unit)} is unusually high for this PC (its usual is about {_fmt(stats[0], unit)})."))

    # 3. Peers -------------------------------------------------------------
    for key, (label, unit, _) in FEATURES.items():
        v = now.get(key)
        if v is None or key == "disk_pct":
            continue
        peer_vals = [median(_vals(rows, key)) for rows in peers_recent.values() if _vals(rows, key)]
        if len(peer_vals) < 3:
            continue
        m = median(peer_vals)
        mad = max(median(abs(p - m) for p in peer_vals) * 1.4826, SPREAD_FLOOR[key])
        z = (v - m) / mad
        if z >= Z_NOTABLE:
            pts = min(25.0, 5 * (z - Z_NOTABLE + 1))
            factors.append(Factor(key, "peers", pts,
                                  f"{label} {_fmt(v, unit)} is far above the other lab PCs (their median is {_fmt(m, unit)})."))

    score = min(100.0, sum(f.points for f in factors))
    level = "critical" if score >= 60 else "warning" if score >= 25 else "healthy"
    factors.sort(key=lambda f: -f.points)
    quality = "ok" if len(history) >= MIN_HISTORY else "limited_history"
    if temp is None:
        quality += ",no_cpu_temperature"
    summary = factors[0].text if factors else "Behaving normally compared with its own history and the other PCs."
    if len(factors) > 1:
        summary += f" (+{len(factors) - 1} more factor{'s' if len(factors) > 2 else ''})"
    action = _action(factors) if factors else None
    return Assessment(computer_id, round(score, 1), level, factors, summary, action, quality, used,
                      {k: (round(v, 1) if v is not None else None) for k, v in now.items()})


def _action(factors):
    top = factors[0].feature
    return {
        "cpu_temperature": "Check the PC's cooling: clean dust from fans and vents and make sure the airflow is not blocked.",
        "disk_pct": "Free disk space (old downloads, temporary files, unused software).",
        "cpu_pct": "Check which programs keep the CPU busy (Task Manager).",
        "ram_pct": "Check for programs using a lot of memory; consider closing or restarting them.",
        "process_count": "Check for unexpected background programs or start-up items.",
    }.get(top)
