"""FastAPI application exposing the Flakiness Detector REST API."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from analyzer.engine import FlakinessEngine
from app.config import get_settings
from app.db import get_db, init_db
from app.logging_config import configure_logging, get_logger
from app.models import (
    FlakinessResult,
    QuarantineRecord,
    RiskLevel,
    TestExecution,
)
from app.scheduler import shutdown_scheduler, start_scheduler
from app.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    FlakinessOut,
    MetricsResponse,
    QuarantineOut,
    RecoverRequest,
    RecoverResponse,
    TestExecutionOut,
)

configure_logging()
logger = get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting application", extra={"env": settings.environment})
    init_db()
    start_scheduler()
    yield
    shutdown_scheduler()
    logger.info("Application shutdown complete")


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Autonomous CI analytics: detect, quarantine, and recover flaky tests.",
    lifespan=lifespan,
)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/tests", response_model=list[TestExecutionOut], tags=["data"])
def list_tests(
    db: Session = Depends(get_db),
    suite: str | None = None,
    limit: int = Query(100, le=1000),
    offset: int = 0,
):
    stmt = select(TestExecution).order_by(TestExecution.timestamp.desc())
    if suite:
        stmt = stmt.where(TestExecution.suite == suite)
    stmt = stmt.limit(limit).offset(offset)
    return db.execute(stmt).scalars().all()


@app.get("/flaky-tests", response_model=list[FlakinessOut], tags=["analysis"])
def flaky_tests(
    db: Session = Depends(get_db),
    min_risk: RiskLevel = RiskLevel.HIGH,
):
    order = {RiskLevel.LOW: 0, RiskLevel.MEDIUM: 1, RiskLevel.HIGH: 2, RiskLevel.CRITICAL: 3}
    threshold = order[min_risk]
    rows = db.execute(
        select(FlakinessResult).order_by(FlakinessResult.flakiness_score.desc())
    ).scalars().all()
    return [r for r in rows if order[r.risk_level] >= threshold]


@app.get("/quarantine", response_model=list[QuarantineOut], tags=["quarantine"])
def quarantine(db: Session = Depends(get_db), active_only: bool = True):
    stmt = select(QuarantineRecord).order_by(QuarantineRecord.quarantined_at.desc())
    if active_only:
        stmt = stmt.where(QuarantineRecord.active.is_(True))
    return db.execute(stmt).scalars().all()


@app.post("/analyze", response_model=AnalyzeResponse, tags=["analysis"])
def analyze(req: AnalyzeRequest, db: Session = Depends(get_db)):
    summary = FlakinessEngine(db).analyze(
        suite=req.suite,
        test_name=req.test_name,
        apply_quarantine=req.apply_quarantine,
        notify=req.notify,
    )
    return AnalyzeResponse(
        analyzed=summary.analyzed,
        flaky=summary.flaky,
        quarantined=summary.quarantined,
        recovered=summary.recovered,
        duration_seconds=summary.duration_seconds,
    )


@app.post("/recover", response_model=RecoverResponse, tags=["quarantine"])
def recover(req: RecoverRequest, db: Session = Depends(get_db)):
    engine = FlakinessEngine(db)
    before = {r.test_name for r in engine.db.execute(
        select(QuarantineRecord).where(QuarantineRecord.active.is_(True))
    ).scalars()}
    engine.detect_recoveries(notify=req.notify)
    after = {r.test_name for r in engine.db.execute(
        select(QuarantineRecord).where(QuarantineRecord.active.is_(True))
    ).scalars()}
    return RecoverResponse(recovered=sorted(before - after))


@app.get("/metrics", response_model=MetricsResponse, tags=["meta"])
def metrics(db: Session = Depends(get_db)):
    total_executions = db.scalar(select(func.count(TestExecution.id))) or 0
    total_tests = db.scalar(
        select(func.count(func.distinct(TestExecution.test_name)))
    ) or 0
    quarantined = db.scalar(
        select(func.count(QuarantineRecord.id)).where(
            QuarantineRecord.active.is_(True)
        )
    ) or 0
    passes = db.scalar(
        select(func.count(TestExecution.id)).where(TestExecution.passed.is_(True))
    ) or 0

    distribution: dict[str, int] = {lvl.value: 0 for lvl in RiskLevel}
    for level, count in db.execute(
        select(FlakinessResult.risk_level, func.count(FlakinessResult.id)).group_by(
            FlakinessResult.risk_level
        )
    ):
        distribution[level.value] = count
    flaky = distribution[RiskLevel.HIGH.value] + distribution[RiskLevel.CRITICAL.value]

    return MetricsResponse(
        total_tests=total_tests,
        total_executions=total_executions,
        flaky_tests=flaky,
        quarantined_tests=quarantined,
        risk_distribution=distribution,
        overall_pass_rate=round(passes / total_executions, 4) if total_executions else 1.0,
    )
