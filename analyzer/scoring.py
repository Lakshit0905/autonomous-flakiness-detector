"""Composite flakiness scoring and risk classification."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import IsolationForest

from analyzer.algorithms import AlgorithmResult
from app.config import get_settings
from app.models import RiskLevel

settings = get_settings()

# Weights for the composite score. They sum to 1.0. Tuned so the
# transition-rate (the canonical flakiness definition) dominates while the
# anomaly signals refine the result.
WEIGHTS = {
    "status_change_rate": 0.45,
    "failure_variance_norm": 0.20,  # variance is in [0, 0.25] -> normalise *4
    "moving_average_instability": 0.20,
    "zscore_anomaly": 0.15,
}


@dataclass
class Score:
    flakiness_score: float
    confidence: float
    risk_level: RiskLevel
    anomaly_score: float


def composite_score(algo: AlgorithmResult, iforest_anomaly: float) -> Score:
    """Blend the individual signals into a single 0..1 flakiness score."""
    failure_variance_norm = min(algo.failure_variance * 4.0, 1.0)

    base = (
        WEIGHTS["status_change_rate"] * algo.status_change_rate
        + WEIGHTS["failure_variance_norm"] * failure_variance_norm
        + WEIGHTS["moving_average_instability"]
        * min(algo.moving_average_instability * 2.0, 1.0)
        + WEIGHTS["zscore_anomaly"] * algo.zscore_anomaly
    )

    # The unsupervised isolation-forest signal nudges the score up to 15%.
    score = float(min(base * (1.0 + 0.15 * iforest_anomaly), 1.0))

    # Confidence grows with sample size and saturates around 50 runs.
    confidence = float(min(algo.total_runs / 50.0, 1.0))

    return Score(
        flakiness_score=round(score, 4),
        confidence=round(confidence, 4),
        risk_level=classify_risk(score),
        anomaly_score=round(iforest_anomaly, 4),
    )


def classify_risk(score: float) -> RiskLevel:
    """Map a flakiness score onto a discrete risk level."""
    if score < settings.risk_low_max:
        return RiskLevel.LOW
    if score < settings.risk_medium_max:
        return RiskLevel.MEDIUM
    if score < settings.risk_high_max:
        return RiskLevel.HIGH
    return RiskLevel.CRITICAL


def isolation_forest_anomaly(feature_matrix: np.ndarray) -> np.ndarray:
    """Return a per-row anomaly score in 0..1 using Isolation Forest.

    Higher means more anomalous. Used as an unsupervised cross-check on the
    deterministic statistics. Falls back gracefully on tiny datasets.
    """
    if feature_matrix.shape[0] < 8:
        return np.zeros(feature_matrix.shape[0])
    model = IsolationForest(
        contamination=settings.iforest_contamination,
        random_state=42,
        n_estimators=128,
    )
    model.fit(feature_matrix)
    # decision_function: higher == more normal. Invert and min-max to 0..1.
    raw = -model.decision_function(feature_matrix)
    lo, hi = raw.min(), raw.max()
    if hi - lo < 1e-9:
        return np.zeros_like(raw)
    return (raw - lo) / (hi - lo)
