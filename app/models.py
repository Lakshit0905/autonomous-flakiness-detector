"""SQLAlchemy ORM models — the persistence schema for the platform."""
from __future__ import annotations

import enum
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class RiskLevel(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TestExecution(Base):
    """A single execution of a single test within a build."""

    __test__ = False  # prevent pytest from collecting this ORM model as a test
    __tablename__ = "test_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_name: Mapped[str] = mapped_column(String(512), index=True)
    suite: Mapped[str] = mapped_column(String(256), index=True, default="default")
    build_id: Mapped[str] = mapped_column(String(128), index=True)
    commit_sha: Mapped[str] = mapped_column(String(64), index=True)
    branch: Mapped[str] = mapped_column(String(256), default="main", index=True)
    execution_time: Mapped[float] = mapped_column(Float, default=0.0)  # seconds
    passed: Mapped[bool] = mapped_column(Boolean, index=True)
    source: Mapped[str] = mapped_column(String(32), default="junit")  # junit/pytest/playwright/gha
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    __table_args__ = (
        UniqueConstraint(
            "test_name", "build_id", "suite", name="uq_exec_test_build_suite"
        ),
        Index("ix_exec_test_ts", "test_name", "timestamp"),
    )


class FlakinessResult(Base):
    """The latest computed flakiness assessment for a test."""

    __tablename__ = "flakiness_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_name: Mapped[str] = mapped_column(String(512), unique=True, index=True)
    suite: Mapped[str] = mapped_column(String(256), default="default")
    flakiness_score: Mapped[float] = mapped_column(Float, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    risk_level: Mapped[RiskLevel] = mapped_column(
        Enum(RiskLevel), default=RiskLevel.LOW, index=True
    )
    total_runs: Mapped[int] = mapped_column(Integer, default=0)
    status_changes: Mapped[int] = mapped_column(Integer, default=0)
    pass_rate: Mapped[float] = mapped_column(Float, default=1.0)
    anomaly_score: Mapped[float] = mapped_column(Float, default=0.0)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class QuarantineRecord(Base):
    """A test that is currently (or was previously) quarantined."""

    __tablename__ = "quarantine_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_name: Mapped[str] = mapped_column(String(512), index=True)
    suite: Mapped[str] = mapped_column(String(256), default="default")
    reason: Mapped[str] = mapped_column(Text)
    risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel))
    flakiness_score: Mapped[float] = mapped_column(Float, default=0.0)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    quarantined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AuditTrail(Base):
    """Immutable audit log of every automated action the platform takes."""

    __tablename__ = "audit_trail"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(64), index=True)  # QUARANTINE/RECOVER/ALERT/ANALYZE
    test_name: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
