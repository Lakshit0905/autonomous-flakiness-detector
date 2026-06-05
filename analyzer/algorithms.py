"""Pure statistical algorithms for flakiness detection.

Every function here is side-effect free and operates on plain sequences so it
can be unit-tested in isolation without a database or any I/O.

Conventions
-----------
``results`` is a list of booleans ordered oldest -> newest, where ``True``
means the test passed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class WindowStat:
    window: int
    runs: int
    pass_rate: float
    status_changes: int
    change_rate: float


@dataclass
class AlgorithmResult:
    """Aggregated output of all detection algorithms for one test."""

    total_runs: int
    pass_rate: float
    status_changes: int
    status_change_rate: float
    failure_variance: float
    windows: list[WindowStat] = field(default_factory=list)
    zscore_anomaly: float = 0.0
    moving_average_instability: float = 0.0


def status_changes(results: list[bool]) -> int:
    """Count transitions between pass and fail (the core flakiness signal)."""
    if len(results) < 2:
        return 0
    return sum(1 for a, b in zip(results, results[1:], strict=False) if a != b)


def status_change_rate(results: list[bool]) -> float:
    """flakiness via transitions: status_changes / (total_runs - 1).

    A test that alternates pass/fail/pass/fail every run approaches 1.0; a test
    that is always green or always red is 0.0.
    """
    if len(results) < 2:
        return 0.0
    return status_changes(results) / (len(results) - 1)


def pass_rate(results: list[bool]) -> float:
    if not results:
        return 1.0
    return sum(1 for r in results if r) / len(results)


def failure_variance(results: list[bool]) -> float:
    """Variance of the binary outcome series.

    Maximised (0.25) when outcomes are evenly split — i.e. maximally
    inconsistent — and 0 when the test is perfectly stable either way.
    """
    if not results:
        return 0.0
    arr = np.asarray([0.0 if r else 1.0 for r in results])  # 1.0 == failure
    return float(np.var(arr))


def rolling_windows(
    results: list[bool], windows: tuple[int, ...]
) -> list[WindowStat]:
    """Compute pass-rate and change-rate over the most recent N runs."""
    stats: list[WindowStat] = []
    for w in windows:
        recent = results[-w:]
        stats.append(
            WindowStat(
                window=w,
                runs=len(recent),
                pass_rate=round(pass_rate(recent), 4),
                status_changes=status_changes(recent),
                change_rate=round(status_change_rate(recent), 4),
            )
        )
    return stats


def zscore_anomaly(durations: list[float]) -> float:
    """Largest absolute z-score among execution durations, normalised to 0..1.

    Wildly varying execution time is a strong secondary flakiness indicator
    (e.g. race conditions, timeouts).
    """
    if len(durations) < 3:
        return 0.0
    arr = np.asarray(durations, dtype=float)
    std = arr.std()
    if std == 0:
        return 0.0
    z = np.abs((arr - arr.mean()) / std)
    # Map a z-score of 3 (a clear outlier) to ~1.0.
    return float(min(z.max() / 3.0, 1.0))


def moving_average_instability(results: list[bool], window: int = 5) -> float:
    """Std-dev of the moving-average pass rate.

    A stable test has a flat moving average (low std); a flaky test's moving
    average oscillates (high std).
    """
    if len(results) < window + 1:
        return 0.0
    series = np.asarray([1.0 if r else 0.0 for r in results])
    kernel = np.ones(window) / window
    ma = np.convolve(series, kernel, mode="valid")
    return float(ma.std())


def analyze(
    results: list[bool],
    durations: list[float],
    windows: tuple[int, ...],
) -> AlgorithmResult:
    """Run the full algorithm suite over a test's execution history."""
    return AlgorithmResult(
        total_runs=len(results),
        pass_rate=round(pass_rate(results), 4),
        status_changes=status_changes(results),
        status_change_rate=round(status_change_rate(results), 4),
        failure_variance=round(failure_variance(results), 4),
        windows=rolling_windows(results, windows),
        zscore_anomaly=round(zscore_anomaly(durations), 4),
        moving_average_instability=round(moving_average_instability(results), 4),
    )
