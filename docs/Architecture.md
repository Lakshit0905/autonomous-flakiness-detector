# Architecture

## Components

| Layer | Module | Responsibility |
|-------|--------|----------------|
| Collector | `collector/parsers.py`, `collector/ingest.py` | Normalize reports → persist executions (idempotent) |
| Storage | `app/models.py`, `app/db.py` | PostgreSQL schema via SQLAlchemy 2.0 |
| Engine | `analyzer/algorithms.py`, `analyzer/scoring.py`, `analyzer/engine.py` | Statistics → composite score → risk → persist |
| Quarantine | `quarantine/manager.py` | Maintain `quarantine.yaml`, DB records, audit trail |
| Recovery | `analyzer/engine.py::detect_recoveries` | Release tests after N green runs |
| Alerts | `alerts/slack.py` | Slack Block-Kit messages with retries |
| API | `app/main.py`, `app/schemas.py` | FastAPI REST surface |
| Dashboard | `dashboard/app.py` | Streamlit analytics UI |
| Scheduler | `app/scheduler.py` | APScheduler periodic analysis |

## Data model

```mermaid
erDiagram
    TEST_EXECUTIONS ||--o{ FLAKINESS_RESULTS : "aggregated into"
    TEST_EXECUTIONS {
        int id PK
        string test_name
        string suite
        string build_id
        string commit_sha
        string branch
        float execution_time
        bool passed
        string source
        datetime timestamp
    }
    FLAKINESS_RESULTS {
        int id PK
        string test_name UK
        float flakiness_score
        float confidence
        enum risk_level
        int total_runs
        int status_changes
        float pass_rate
        float anomaly_score
    }
    QUARANTINE_RECORDS {
        int id PK
        string test_name
        string reason
        enum risk_level
        bool active
        datetime quarantined_at
        datetime released_at
    }
    AUDIT_TRAIL {
        int id PK
        string action
        string test_name
        string detail
        datetime created_at
    }
```

A unique constraint on `(test_name, build_id, suite)` makes ingestion idempotent.
Indexes on `test_name`, `timestamp`, `risk_level`, and `active` keep the hot
query paths (history-per-test, dashboard aggregates) fast.

## Request lifecycle (POST /analyze)

1. `FlakinessEngine.analyze` loads history into a Pandas frame.
2. Group by `test_name`; run pure algorithms + Isolation Forest per group.
3. Compute composite score → risk level; upsert `FlakinessResult`.
4. HIGH/CRITICAL with ≥ `quarantine_min_runs` → quarantine + audit + Slack.
5. Recovery sweep releases tests with `recovery_consecutive_passes` greens.
6. Write a single `ANALYZE` audit row; commit; return a summary.

## Deployment

`docker-compose.yml` wires three services: `db` (Postgres 16), `api`
(Uvicorn/FastAPI, runs the scheduler), and `dashboard` (Streamlit). The API
container initializes the schema on startup via `docker/entrypoint.sh`.
