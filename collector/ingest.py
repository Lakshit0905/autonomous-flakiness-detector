"""Ingestion service: persist parsed executions into PostgreSQL."""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.logging_config import get_logger
from app.models import TestExecution
from collector.parsers import ParsedExecution

logger = get_logger(__name__)


class IngestService:
    """Bulk-insert parsed executions with idempotent de-duplication."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def ingest(self, executions: Iterable[ParsedExecution]) -> int:
        executions = list(executions)
        if not executions:
            return 0

        inserted = 0
        dialect = self.db.bind.dialect.name if self.db.bind else "sqlite"

        for exe in executions:
            values = {
                "test_name": exe.test_name,
                "suite": exe.suite,
                "build_id": exe.build_id,
                "commit_sha": exe.commit_sha,
                "branch": exe.branch,
                "execution_time": exe.execution_time,
                "passed": exe.passed,
                "source": exe.source,
                "timestamp": exe.timestamp,
            }
            if dialect == "postgresql":
                stmt = (
                    pg_insert(TestExecution)
                    .values(**values)
                    .on_conflict_do_nothing(
                        constraint="uq_exec_test_build_suite"
                    )
                )
                result = self.db.execute(stmt)
                inserted += result.rowcount or 0
            else:
                # Portable fallback (used by SQLite-backed unit tests).
                try:
                    with self.db.begin_nested():
                        self.db.add(TestExecution(**values))
                    inserted += 1
                except IntegrityError:
                    pass

        self.db.commit()
        logger.info(
            "Ingested executions",
            extra={"received": len(executions), "inserted": inserted},
        )
        return inserted
