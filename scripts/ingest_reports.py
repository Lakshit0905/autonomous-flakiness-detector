"""Ingest test reports from disk into the database.

Usage:
    python -m scripts.ingest_reports --junit results.xml --build-id 123 \
        --commit abc123 --branch main
"""
from __future__ import annotations

import argparse

from app.db import init_db, session_scope
from app.logging_config import configure_logging, get_logger
from collector import parsers
from collector.ingest import IngestService

logger = get_logger(__name__)


def main() -> None:
    configure_logging()
    p = argparse.ArgumentParser()
    p.add_argument("--junit")
    p.add_argument("--pytest-json")
    p.add_argument("--playwright-json")
    p.add_argument("--gha-artifact")
    p.add_argument("--build-id", default="local")
    p.add_argument("--commit", default="unknown")
    p.add_argument("--branch", default="main")
    args = p.parse_args()

    meta = {"build_id": args.build_id, "commit_sha": args.commit, "branch": args.branch}
    parsed = []
    if args.junit:
        parsed += parsers.parse_junit_xml(args.junit, **meta)
    if args.pytest_json:
        parsed += parsers.parse_pytest_json(args.pytest_json, **meta)
    if args.playwright_json:
        parsed += parsers.parse_playwright_json(args.playwright_json, **meta)
    if args.gha_artifact:
        parsed += parsers.parse_github_actions_artifact(args.gha_artifact, **meta)

    init_db()
    with session_scope() as db:
        inserted = IngestService(db).ingest(parsed)
    print(f"Parsed {len(parsed)} executions, inserted {inserted}.")


if __name__ == "__main__":
    main()
