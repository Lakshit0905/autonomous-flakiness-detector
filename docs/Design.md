# Design

## Problem

Flaky tests pass and fail non-deterministically on identical code. They:

- Block merges and trigger expensive reruns (wasted CI minutes).
- Train engineers to ignore red builds — masking *real* regressions.
- Are hard to spot manually because any single run looks legitimate.

## Goals

1. **Quantify** flakiness objectively from execution history, not gut feel.
2. **Act** automatically — quarantine the worst offenders so they stop gating merges.
3. **Self-heal** — release tests once they prove stable again, with no human in the loop.
4. **Be observable** — every automated decision is auditable and announced on Slack.
5. **Run anywhere** — full local demo on SQLite; production on PostgreSQL + Docker.

## Non-goals

- Fixing the flaky test (that's a human + code change).
- Replacing the test runner; we only *consume* its reports.

## Key design decisions

| Decision | Rationale |
|----------|-----------|
| Pure algorithm core (`analyzer/algorithms.py`) separated from I/O | Deterministic, fast unit tests with no DB |
| Composite weighted score instead of a single metric | No single statistic captures flakiness; transitions dominate, anomalies refine |
| Isolation Forest as an *unsupervised cross-check*, not the primary signal | Robust on unlabeled data, but small samples are unreliable — so it only nudges ±15% |
| `quarantine.yaml` as the source of truth for CI | Human-readable, diffable, version-controlled; CI can consume it without DB access |
| Pydantic settings with `AFD_` env prefix | 12-factor config; secrets never committed |
| Structured JSON logs | Directly ingestible by log pipelines |
| Idempotent ingestion (unique constraint on test+build+suite) | Safe to re-run; no double counting |

## Configuration knobs

All tunable via environment (`app/config.py`): risk thresholds, rolling windows,
`quarantine_min_runs`, `recovery_consecutive_passes`, Isolation Forest
contamination, Slack retries, scheduler interval.

## Failure handling

- Slack delivery retries with linear backoff and degrades to a logged no-op.
- Ingestion de-duplicates rather than failing on replays.
- Analysis is transactional; a crash mid-run rolls back cleanly.
