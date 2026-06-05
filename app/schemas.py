"""Pydantic request/response schemas for the REST API."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import RiskLevel


class TestExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    test_name: str
    suite: str
    build_id: str
    commit_sha: str
    branch: str
    execution_time: float
    passed: bool
    source: str
    timestamp: datetime


class FlakinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    test_name: str
    suite: str
    flakiness_score: float
    confidence: float
    risk_level: RiskLevel
    total_runs: int
    status_changes: int
    pass_rate: float
    anomaly_score: float
    updated_at: datetime


class QuarantineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    test_name: str
    suite: str
    reason: str
    risk_level: RiskLevel
    flakiness_score: float
    active: bool
    quarantined_at: datetime
    released_at: datetime | None


class AnalyzeRequest(BaseModel):
    """Optional filters controlling which tests get re-analyzed."""

    suite: str | None = Field(default=None, description="Restrict to one suite.")
    test_name: str | None = Field(default=None, description="Restrict to one test.")
    apply_quarantine: bool = Field(
        default=True, description="Auto-quarantine HIGH/CRITICAL tests."
    )
    notify: bool = Field(default=True, description="Send Slack alerts for changes.")


class AnalyzeResponse(BaseModel):
    analyzed: int
    flaky: int
    quarantined: int
    recovered: int
    duration_seconds: float


class RecoverRequest(BaseModel):
    notify: bool = True


class RecoverResponse(BaseModel):
    recovered: list[str]


class MetricsResponse(BaseModel):
    total_tests: int
    total_executions: int
    flaky_tests: int
    quarantined_tests: int
    risk_distribution: dict[str, int]
    overall_pass_rate: float
