"""Synthetic test-history generator for local demos (no real CI required).

Produces ~1000 tests across 6 months with three behavioural archetypes:

  * stable        — passes ~99.5% of the time
  * intermittent  — occasional, clustered failures (e.g. resource contention)
  * highly_flaky  — frequent pass/fail oscillation (race conditions, timing)

Usage:
    python -m scripts.generate_sample_data --tests 1000 --months 6
"""
from __future__ import annotations

import argparse
import random
from datetime import UTC, datetime, timedelta

import numpy as np

from app.db import init_db, session_scope
from app.logging_config import configure_logging, get_logger
from app.models import TestExecution

logger = get_logger(__name__)

SUITES = ["auth", "payments", "checkout", "search", "profile", "api", "ui", "infra"]
BRANCHES = ["main", "main", "main", "develop", "release"]  # weighted toward main


def _archetype(i: int) -> str:
    r = i % 100
    if r < 80:
        return "stable"
    if r < 95:
        return "intermittent"
    return "highly_flaky"


def _passed(archetype: str, run_index: int, rng: random.Random) -> bool:
    if archetype == "stable":
        return rng.random() > 0.005
    if archetype == "intermittent":
        # Failures cluster every ~15 runs to mimic environmental issues.
        in_cluster = (run_index // 15) % 4 == 0
        return rng.random() > (0.25 if in_cluster else 0.02)
    # highly_flaky: near coin-flip with a slight pass bias
    return rng.random() > 0.45


def generate(num_tests: int, months: int, runs_per_test: int, seed: int) -> int:
    rng = random.Random(seed)
    np.random.seed(seed)
    init_db()

    start = datetime.now(UTC) - timedelta(days=30 * months)
    interval = timedelta(days=(30 * months) / max(runs_per_test, 1))

    total = 0
    with session_scope() as db:
        batch: list[TestExecution] = []
        for t in range(num_tests):
            suite = SUITES[t % len(SUITES)]
            test_name = f"{suite}.test_case_{t:04d}"
            archetype = _archetype(t)
            base_time = 0.5 + rng.random() * 4.0  # seconds
            for run in range(runs_per_test):
                ts = start + interval * run
                passed = _passed(archetype, run, rng)
                # Flaky tests also have noisier execution time.
                jitter = rng.gauss(0, base_time * (0.5 if archetype == "highly_flaky" else 0.1))
                exec_time = max(0.01, base_time + jitter + (0 if passed else base_time * 0.3))
                batch.append(
                    TestExecution(
                        test_name=test_name,
                        suite=suite,
                        build_id=f"build-{run:05d}",
                        commit_sha=f"{rng.getrandbits(40):010x}",
                        branch=rng.choice(BRANCHES),
                        execution_time=round(exec_time, 3),
                        passed=passed,
                        source="synthetic",
                        timestamp=ts,
                    )
                )
                total += 1
            if len(batch) >= 5000:
                db.bulk_save_objects(batch)
                db.flush()
                batch.clear()
                logger.info("Inserted batch", extra={"tests_done": t + 1})
        if batch:
            db.bulk_save_objects(batch)
    logger.info("Sample data generated", extra={"tests": num_tests, "executions": total})
    return total


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="Generate synthetic test history.")
    parser.add_argument("--tests", type=int, default=1000)
    parser.add_argument("--months", type=int, default=6)
    parser.add_argument("--runs-per-test", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    count = generate(args.tests, args.months, args.runs_per_test, args.seed)
    print(f"Generated {count} executions across {args.tests} tests.")


if __name__ == "__main__":
    main()
