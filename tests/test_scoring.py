"""Unit tests for composite scoring and risk classification."""
from __future__ import annotations

import numpy as np

from analyzer import algorithms
from analyzer.scoring import classify_risk, composite_score, isolation_forest_anomaly
from app.models import RiskLevel


def test_classify_risk_thresholds():
    assert classify_risk(0.05) == RiskLevel.LOW
    assert classify_risk(0.20) == RiskLevel.MEDIUM
    assert classify_risk(0.45) == RiskLevel.HIGH
    assert classify_risk(0.90) == RiskLevel.CRITICAL


def test_stable_test_scores_low():
    results = [True] * 50
    algo = algorithms.analyze(results, [1.0] * 50, (10, 25, 50))
    score = composite_score(algo, 0.0)
    assert score.risk_level == RiskLevel.LOW
    assert score.flakiness_score < 0.1
    assert score.confidence == 1.0


def test_highly_flaky_scores_high():
    results = [i % 2 == 0 for i in range(50)]
    algo = algorithms.analyze(results, [1.0] * 50, (10, 25, 50))
    score = composite_score(algo, 0.5)
    assert score.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
    assert score.flakiness_score > 0.5


def test_isolation_forest_small_sample_returns_zeros():
    matrix = np.array([[1.0, 1.0], [0.0, 2.0]])
    out = isolation_forest_anomaly(matrix)
    assert out.shape == (2,)
    assert np.all(out == 0)
