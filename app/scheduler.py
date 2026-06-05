"""APScheduler background job that runs analysis on an interval."""
from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler

from analyzer.engine import FlakinessEngine
from app.config import get_settings
from app.db import session_scope
from app.logging_config import get_logger

logger = get_logger(__name__)
_scheduler: BackgroundScheduler | None = None


def _run_analysis_job() -> None:
    logger.info("Scheduled analysis job started")
    with session_scope() as db:
        FlakinessEngine(db).analyze()


def start_scheduler() -> BackgroundScheduler | None:
    global _scheduler
    settings = get_settings()
    if not settings.scheduler_enabled:
        logger.info("Scheduler disabled by configuration")
        return None
    if _scheduler is not None:
        return _scheduler
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        _run_analysis_job,
        "interval",
        minutes=settings.analysis_interval_minutes,
        id="flakiness_analysis",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "Scheduler started",
        extra={"interval_minutes": settings.analysis_interval_minutes},
    )
    return _scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
