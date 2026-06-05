"""Tests for the ingestion service (SQLite-backed)."""
from __future__ import annotations

from datetime import UTC, datetime

from app.models import TestExecution
from collector.ingest import IngestService
from collector.parsers import ParsedExecution


def _exec(name="auth::t1", build="b1", passed=True) -> ParsedExecution:
    return ParsedExecution(
        test_name=name, suite="auth", passed=passed, build_id=build,
        commit_sha="abc", branch="main",
        timestamp=datetime.now(UTC),
    )


def test_ingest_inserts_and_dedupes(db):
    svc = IngestService(db)
    inserted = svc.ingest([_exec(), _exec(name="auth::t2")])
    assert inserted == 2
    # Re-ingesting the same (test, build, suite) is a no-op.
    again = svc.ingest([_exec()])
    assert again == 0
    assert db.query(TestExecution).count() == 2
