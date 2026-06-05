"""Quarantine engine: maintains quarantine.yaml + DB records + audit trail."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.logging_config import get_logger
from app.models import AuditTrail, QuarantineRecord, RiskLevel

logger = get_logger(__name__)
settings = get_settings()


class QuarantineManager:
    """Single source of truth for quarantine state.

    Keeps the human-readable ``quarantine.yaml`` (consumed by CI to skip tests)
    in sync with the database and writes an audit record for every transition.
    """

    def __init__(self, db: Session, quarantine_file: str | None = None) -> None:
        self.db = db
        self.path = Path(quarantine_file or settings.quarantine_file)

    # ----------------------------- queries ----------------------------- #
    def active_records(self) -> list[QuarantineRecord]:
        return list(
            self.db.execute(
                select(QuarantineRecord).where(QuarantineRecord.active.is_(True))
            ).scalars()
        )

    def is_quarantined(self, test_name: str) -> bool:
        return (
            self.db.execute(
                select(QuarantineRecord).where(
                    QuarantineRecord.test_name == test_name,
                    QuarantineRecord.active.is_(True),
                )
            ).first()
            is not None
        )

    # ----------------------------- mutations ---------------------------- #
    def quarantine(
        self,
        test_name: str,
        suite: str,
        reason: str,
        risk_level: RiskLevel,
        flakiness_score: float,
    ) -> QuarantineRecord:
        record = QuarantineRecord(
            test_name=test_name,
            suite=suite,
            reason=reason,
            risk_level=risk_level,
            flakiness_score=flakiness_score,
            active=True,
        )
        self.db.add(record)
        self.db.add(
            AuditTrail(action="QUARANTINE", test_name=test_name, detail=reason)
        )
        self.db.flush()
        self._sync_file()
        logger.warning(
            "Test quarantined",
            extra={"test": test_name, "risk": risk_level.value, "reason": reason},
        )
        return record

    def recover(self, test_name: str) -> None:
        records = self.db.execute(
            select(QuarantineRecord).where(
                QuarantineRecord.test_name == test_name,
                QuarantineRecord.active.is_(True),
            )
        ).scalars().all()
        for rec in records:
            rec.active = False
            rec.released_at = datetime.now(UTC)
        self.db.add(
            AuditTrail(
                action="RECOVER",
                test_name=test_name,
                detail="Released after sustained stability.",
            )
        )
        self.db.flush()
        self._sync_file()
        logger.info("Test recovered from quarantine", extra={"test": test_name})

    # ------------------------------ file -------------------------------- #
    def _sync_file(self) -> None:
        """Write the canonical quarantine.yaml consumed by CI pipelines."""
        active = self.active_records()
        payload = {
            "generated_at": datetime.now(UTC).isoformat(),
            "quarantine": [
                {
                    "test": r.test_name,
                    "suite": r.suite,
                    "risk": r.risk_level.value,
                    "score": round(r.flakiness_score, 3),
                    "reason": r.reason,
                }
                for r in sorted(active, key=lambda x: x.test_name)
            ],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(yaml.safe_dump(payload, sort_keys=False))
