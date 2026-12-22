"""Runs the health-risk engine over the stored per-minute telemetry and keeps
one Prediction row per PC per run (from the jobs worker every few minutes, or
POST /api/predictions/run)."""
from datetime import timedelta

from sqlalchemy import select

from ..ai.engine import FEATURES, MODEL_VERSION, assess
from ..extensions import db
from ..models import Computer, Prediction, Telemetry
from ..utils import utcnow
from .settings import get_thresholds

RECENT_MIN = 10
HISTORY_DAYS = 14
COLUMNS = ["timestamp", *FEATURES]


def _rows(pc_pk, since, until):
    res = db.session.execute(
        select(*[getattr(Telemetry, c) for c in COLUMNS])
        .where(Telemetry.computer_pk == pc_pk, Telemetry.timestamp >= since, Telemetry.timestamp < until)
        .order_by(Telemetry.timestamp)
    ).all()
    return [dict(zip(COLUMNS, r)) for r in res]


def run_predictions(now=None) -> int:
    """Assess every enabled PC that sent data in the last RECENT_MIN minutes.
    PCs that are off are skipped, so their last assessment stays visible."""
    now = now or utcnow()
    recent_from = now - timedelta(minutes=RECENT_MIN)
    pcs = db.session.execute(select(Computer).where(Computer.is_enabled.is_(True))).scalars().all()
    recent = {pc.computer_id: _rows(pc.id, recent_from, now) for pc in pcs}
    thresholds = get_thresholds()
    written = 0
    for pc in pcs:
        if not recent[pc.computer_id]:
            continue
        history = _rows(pc.id, now - timedelta(days=HISTORY_DAYS), recent_from)
        peers = {cid: rows for cid, rows in recent.items() if cid != pc.computer_id and rows}
        a = assess(pc.computer_id, recent[pc.computer_id], history, peers, thresholds)
        db.session.add(Prediction(
            computer_pk=pc.id, timestamp=now, model_version=MODEL_VERSION, risk_score=a.risk_score,
            risk_level=a.risk_level, prediction_type="health_risk", prediction_horizon="current",
            features_used=a.features_used, explanation=a.explanation(), explanation_summary=a.summary,
            recommended_action=a.recommended_action, data_quality=a.data_quality))
        written += 1
    db.session.commit()
    return written


def purge_old_predictions(now=None, keep_days=30) -> int:
    now = now or utcnow()
    n = db.session.query(Prediction).filter(Prediction.timestamp < now - timedelta(days=keep_days)).delete()
    db.session.commit()
    return n
