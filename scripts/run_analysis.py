"""Run a one-off analysis pass from the CLI (used by CI). 

Usage: python -m scripts.run_analysis [--no-quarantine] [--no-notify]
"""
from __future__ import annotations

import argparse
import json

from analyzer.engine import FlakinessEngine
from app.db import session_scope
from app.logging_config import configure_logging, get_logger

logger = get_logger(__name__)


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-quarantine", action="store_true")
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument("--report", default="data/analysis_report.json")
    args = parser.parse_args()

    with session_scope() as db:
        summary = FlakinessEngine(db).analyze(
            apply_quarantine=not args.no_quarantine,
            notify=not args.no_notify,
        )
    report = {
        "analyzed": summary.analyzed,
        "flaky": summary.flaky,
        "quarantined": summary.quarantined,
        "recovered": summary.recovered,
        "duration_seconds": summary.duration_seconds,
    }
    with open(args.report, "w") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
