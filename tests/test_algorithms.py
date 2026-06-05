"""Unit tests for the pure statistical algorithms."""
from __future__ import annotations

import pytest

from analyzer import algorithms


def test_status_changes_counts_transitions():
    assert algorithms.status_changes([True, False, True, False]) == 3
    assert algorithms.status_changes([True, True, True]) == 0
    assert algorithms.status_changes([]) == 0


def test_status_change_rate_bounds():
    assert algorithms.status_change_rate([True] * 10) == 0.0
    # Perfect alternation -> rate of 1.0
    alt = [i % 2 == 0 for i in range(10)]
    assert algorithms.status_change_rate(alt) == pytest.approx(1.0)


def test_pass_rate():
    assert algorithms.pass_rate([True, False, True, True]) == pytest.approx(0.75)
    assert algorithms.pass_rate([]) == 1.0


def test_failure_variance_max_when_balanced():
    balanced = [True, False] * 10
    stable = [True] * 20
    assert algorithms.failure_variance(balanced) > algorithms.failure_variance(stable)
    assert algorithms.failure_variance(stable) == 0.0


def test_rolling_windows_lengths():
    results = [True, False] * 30
    stats = algorithms.rolling_windows(results, (10, 25, 50))
    assert [s.window for s in stats] == [10, 25, 50]
    assert stats[0].runs == 10
    assert stats[2].runs == 50


def test_zscore_anomaly_detects_outlier():
    durations = [1.0] * 20 + [50.0]
    assert algorithms.zscore_anomaly(durations) > 0.5
    assert algorithms.zscore_anomaly([1.0, 1.0]) == 0.0


def test_moving_average_instability():
    stable = algorithms.moving_average_instability([True] * 30)
    flaky = algorithms.moving_average_instability([True, False] * 15)
    assert flaky > stable


def test_analyze_aggregates():
    results = [True, False] * 25
    durations = [1.0] * 50
    res = algorithms.analyze(results, durations, (10, 25, 50))
    assert res.total_runs == 50
    assert res.status_change_rate > 0.9
    assert len(res.windows) == 3
