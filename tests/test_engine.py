"""Integration tests for the analysis engine end-to-end on SQLite."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from analyzer.engine import FlakinessEngine
from app.models import FlakinessResult, QuarantineRecord, RiskLevel, TestExecution


def _seed(db, name, pattern, suite="auth", offset=0):
    base = datetime.now(UTC) - timedelta(days=30)
    for i, passed in enumerate(pattern):
        idx = i + offset
        db.add(
            TestExecution(
                test_name=name, suite=suite, build_id=f"b{idx:04d}",
                commit_sha="abc", branch="main", execution_time=1.0,
                passed=passed, source="test",
                timestamp=base + timedelta(hours=idx),
            )
        )
    db.commit()


def test_engine_flags_and_quarantines_flaky_test(db, monkeypatch):
    monkeypatch.setenv("AFD_QUARANTINE_FILE", "data/test_quarantine.yaml")
    _seed(db, "auth::stable", [True] * 40)
    _seed(db, "auth::flaky", [i % 2 == 0 for i in range(40)])

    summary = FlakinessEngine(db).analyze(apply_quarantine=True, notify=False)

    assert summary.analyzed == 2
    assert summary.flaky >= 1

    flaky = db.query(FlakinessResult).filter_by(test_name="auth::flaky").one()
    stable = db.query(FlakinessResult).filter_by(test_name="auth::stable").one()
    assert flaky.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
    assert stable.risk_level == RiskLevel.LOW

    q = db.query(QuarantineRecord).filter_by(test_name="auth::flaky", active=True).all()
    assert len(q) == 1


def test_engine_recovers_stable_quarantined_test(db, monkeypatch):
    monkeypatch.setenv("AFD_QUARANTINE_FILE", "data/test_quarantine.yaml")
    # First make it flaky and quarantine it.
    _seed(db, "auth::recovering", [i % 2 == 0 for i in range(30)])
    FlakinessEngine(db).analyze(apply_quarantine=True, notify=False)
    assert db.query(QuarantineRecord).filter_by(active=True).count() == 1

    # Now add 20 consecutive passes -> should recover.
    _seed(db, "auth::recovering", [True] * 20, suite="auth", offset=100)
    recovered = FlakinessEngine(db).detect_recoveries(notify=False)
    assert recovered == 1
    assert db.query(QuarantineRecord).filter_by(active=True).count() == 0
