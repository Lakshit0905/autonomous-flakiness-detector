"""Tests for the quarantine manager."""
from __future__ import annotations

import yaml

from app.models import RiskLevel
from quarantine.manager import QuarantineManager


def test_quarantine_and_recover(db, tmp_path):
    qfile = tmp_path / "q.yaml"
    mgr = QuarantineManager(db, quarantine_file=str(qfile))

    assert not mgr.is_quarantined("auth::flaky")
    mgr.quarantine("auth::flaky", "auth", "too flaky", RiskLevel.CRITICAL, 0.9)
    db.commit()

    assert mgr.is_quarantined("auth::flaky")
    payload = yaml.safe_load(qfile.read_text())
    assert payload["quarantine"][0]["test"] == "auth::flaky"

    mgr.recover("auth::flaky")
    db.commit()
    assert not mgr.is_quarantined("auth::flaky")
    payload = yaml.safe_load(qfile.read_text())
    assert payload["quarantine"] == []
