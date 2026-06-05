"""Database-backed analysis engine.

Orchestrates: pull execution history -> run algorithms -> score -> persist
``FlakinessResult`` -> trigger quarantine / recovery -> emit Slack alerts.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from analyzer import algorithms
from analyzer.scoring import composite_score, isolation_forest_anomaly
from app.config import get_settings
from app.logging_config import get_logger
from app.models import (
    AuditTrail,
    FlakinessResult,
    RiskLevel,
    TestExecution,
)

logger = get_logger(__name__)
settings = get_settings()


@dataclass
class AnalysisSummary:
    analyzed: int = 0
    flaky: int = 0
    quarantined: int = 0
    recovered: int = 0
    duration_seconds: float = 0.0


class FlakinessEngine:
    """High-level façade used by the API, scheduler, and CLI scripts."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = settings

    # ------------------------------------------------------------------ #
    # Data access
    # ------------------------------------------------------------------ #
    def _load_history(
        self, suite: str | None, test_name: str | None
    ) -> pd.DataFrame:
        stmt = select(TestExecution).order_by(TestExecution.timestamp.asc())
        if suite:
            stmt = stmt.where(TestExecution.suite == suite)
        if test_name:
            stmt = stmt.where(TestExecution.test_name == test_name)
        rows = self.db.execute(stmt).scalars().all()
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame(
            [
                {
                    "test_name": r.test_name,
                    "suite": r.suite,
                    "passed": r.passed,
                    "execution_time": r.execution_time,
                    "timestamp": r.timestamp,
                }
                for r in rows
            ]
        )

    # ------------------------------------------------------------------ #
    # Core analysis
    # ------------------------------------------------------------------ #
    def analyze(
        self,
        suite: str | None = None,
        test_name: str | None = None,
        apply_quarantine: bool = True,
        notify: bool = True,
    ) -> AnalysisSummary:
        start = time.perf_counter()
        summary = AnalysisSummary()
        df = self._load_history(suite, test_name)
        if df.empty:
            logger.info("No execution history found for analysis.")
            return summary

        # Lazy imports avoid a hard dependency cycle and keep pure-stats tests
        # free of side-effectful modules.
        from alerts.slack import SlackNotifier
        from quarantine.manager import QuarantineManager

        quarantine_mgr = QuarantineManager(self.db)
        notifier = SlackNotifier()

        for name, group in df.groupby("test_name"):
            group = group.sort_values("timestamp")
            results = group["passed"].astype(bool).tolist()
            durations = group["execution_time"].astype(float).tolist()

            algo = algorithms.analyze(results, durations, self.settings.rolling_windows)
            anomaly = self._row_anomaly(group)
            score = composite_score(algo, anomaly)
            summary.analyzed += 1

            previous = self.db.execute(
                select(FlakinessResult).where(FlakinessResult.test_name == name)
            ).scalar_one_or_none()
            previously_flaky = (
                previous is not None
                and previous.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
            )

            self._upsert_result(previous, name, group, algo, score)

            is_flaky = score.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
            if is_flaky:
                summary.flaky += 1

            # --- Quarantine newly-flaky tests ---
            if (
                apply_quarantine
                and is_flaky
                and algo.total_runs >= self.settings.quarantine_min_runs
                and not quarantine_mgr.is_quarantined(name)
            ):
                reason = self._build_reason(algo, score)
                quarantine_mgr.quarantine(
                    test_name=name,
                    suite=str(group["suite"].iloc[0]),
                    reason=reason,
                    risk_level=score.risk_level,
                    flakiness_score=score.flakiness_score,
                )
                summary.quarantined += 1
                if notify:
                    notifier.flaky_detected(
                        name, score.flakiness_score, score.risk_level.value
                    )
                    notifier.quarantine_applied(name, reason)
            elif notify and is_flaky and not previously_flaky:
                notifier.flaky_detected(
                    name, score.flakiness_score, score.risk_level.value
                )

        # --- Recovery sweep ---
        summary.recovered = self.detect_recoveries(notify=notify)

        self.db.add(
            AuditTrail(
                action="ANALYZE",
                detail=json.dumps(
                    {
                        "analyzed": summary.analyzed,
                        "flaky": summary.flaky,
                        "quarantined": summary.quarantined,
                        "recovered": summary.recovered,
                    }
                ),
            )
        )
        self.db.commit()
        summary.duration_seconds = round(time.perf_counter() - start, 3)
        logger.info(
            "Analysis complete",
            extra={
                "analyzed": summary.analyzed,
                "flaky": summary.flaky,
                "quarantined": summary.quarantined,
                "recovered": summary.recovered,
                "duration_seconds": summary.duration_seconds,
            },
        )
        return summary

    # ------------------------------------------------------------------ #
    # Recovery
    # ------------------------------------------------------------------ #
    def detect_recoveries(self, notify: bool = True) -> int:
        """Release quarantined tests that have been green for N runs."""
        from alerts.slack import SlackNotifier
        from quarantine.manager import QuarantineManager

        quarantine_mgr = QuarantineManager(self.db)
        notifier = SlackNotifier()
        recovered = 0
        n = self.settings.recovery_consecutive_passes

        for record in quarantine_mgr.active_records():
            recent = self.db.execute(
                select(TestExecution.passed)
                .where(TestExecution.test_name == record.test_name)
                .order_by(TestExecution.timestamp.desc())
                .limit(n)
            ).scalars().all()
            if len(recent) >= n and all(recent):
                quarantine_mgr.recover(record.test_name)
                recovered += 1
                if notify:
                    notifier.test_recovered(record.test_name, n)
        return recovered

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _row_anomaly(self, group: pd.DataFrame) -> float:
        """Mean isolation-forest anomaly score across a test's executions."""
        features = np.column_stack(
            [
                group["passed"].astype(float).to_numpy(),
                group["execution_time"].astype(float).to_numpy(),
            ]
        )
        scores = isolation_forest_anomaly(features)
        return float(scores.mean()) if scores.size else 0.0

    def _upsert_result(
        self, previous, name, group, algo, score
    ) -> None:
        details = json.dumps(
            {
                "windows": [w.__dict__ for w in algo.windows],
                "failure_variance": algo.failure_variance,
                "moving_average_instability": algo.moving_average_instability,
                "zscore_anomaly": algo.zscore_anomaly,
            }
        )
        if previous is None:
            self.db.add(
                FlakinessResult(
                    test_name=name,
                    suite=str(group["suite"].iloc[0]),
                    flakiness_score=score.flakiness_score,
                    confidence=score.confidence,
                    risk_level=score.risk_level,
                    total_runs=algo.total_runs,
                    status_changes=algo.status_changes,
                    pass_rate=algo.pass_rate,
                    anomaly_score=score.anomaly_score,
                    details_json=details,
                )
            )
        else:
            previous.flakiness_score = score.flakiness_score
            previous.confidence = score.confidence
            previous.risk_level = score.risk_level
            previous.total_runs = algo.total_runs
            previous.status_changes = algo.status_changes
            previous.pass_rate = algo.pass_rate
            previous.anomaly_score = score.anomaly_score
            previous.details_json = details

    @staticmethod
    def _build_reason(algo, score) -> str:
        return (
            f"Flakiness score {score.flakiness_score:.2f} "
            f"({score.risk_level.value}); pass_rate={algo.pass_rate:.2f}, "
            f"{algo.status_changes} status changes across {algo.total_runs} runs, "
            f"confidence={score.confidence:.2f}."
        )
