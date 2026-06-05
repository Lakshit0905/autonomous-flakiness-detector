# 🧪 Autonomous Flakiness Detector

> An intelligent CI analytics platform that continuously analyzes test execution
> history, detects flaky tests with statistical & ML methods, automatically
> quarantines unstable tests, and notifies your team on Slack.

[![CI](https://img.shields.io/badge/CI-passing-brightgreen)](.github/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.12-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Flaky tests — tests that pass and fail non-deterministically on the same code —
erode trust in CI, waste engineering hours on phantom failures, and mask real
regressions. This platform turns raw test history into actionable signal:
it scores every test for flakiness, quarantines the worst offenders so they stop
blocking merges, and automatically releases them once they stabilize.

---

## ✨ Features

| # | Capability | Module |
|---|------------|--------|
| 1 | Multi-format collector (JUnit, Pytest, Playwright, GH Actions) | `collector/` |
| 2 | Statistical + ML flakiness engine (pass-rate, variance, rolling windows, Isolation Forest, Z-score, moving average) | `analyzer/` |
| 3 | Auto-quarantine with `quarantine.yaml` + audit trail | `quarantine/` |
| 4 | Slack alerting with retries | `alerts/` |
| 5 | Recovery detection (auto-release after N green runs) | `analyzer/engine.py` |
| 6 | Streamlit analytics dashboard | `dashboard/` |
| 7 | FastAPI REST API | `app/` |
| 8 | GitHub Actions integration | `.github/workflows/` |
| 9 | Synthetic dataset generator (1000 tests / 6 months) | `scripts/` |
| 10 | Production engineering: structured JSON logs, retries, typing, Pydantic | throughout |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph CI["CI Pipelines"]
        J[JUnit XML]
        P[Pytest JSON]
        PW[Playwright JSON]
        GH[GH Actions Artifacts]
    end

    J & P & PW & GH --> C[Collector / Parsers]
    C --> DB[(PostgreSQL<br/>execution history)]

    DB --> E[Flakiness Engine]
    E -->|score + risk| FR[(Flakiness Results)]
    E -->|HIGH / CRITICAL| Q[Quarantine Manager]
    Q --> YAML[quarantine.yaml]
    Q --> AUDIT[(Audit Trail)]
    E -->|green streak| R[Recovery Detector]
    R --> Q

    E --> SLACK[Slack Notifier]
    Q --> SLACK
    R --> SLACK

    DB --> API[FastAPI REST API]
    FR --> API
    DB --> DASH[Streamlit Dashboard]
    FR --> DASH

    SCHED[APScheduler] -.triggers.-> E
```

### Detection pipeline

```mermaid
sequenceDiagram
    participant CI
    participant Collector
    participant DB
    participant Engine
    participant Quarantine
    participant Slack
    CI->>Collector: upload test reports
    Collector->>DB: store normalized executions
    Engine->>DB: load history per test
    Engine->>Engine: compute composite flakiness score
    alt risk == HIGH or CRITICAL
        Engine->>Quarantine: quarantine(test, reason)
        Quarantine->>Slack: 🚨 + 🔒 alert
    end
    alt 20 consecutive passes
        Engine->>Quarantine: recover(test)
        Quarantine->>Slack: ✅ recovered
    end
```

---

## 📸 Screenshots

> _Placeholders — drop your own captures here._

| Dashboard overview | Risk distribution |
|---|---|
| `docs/img/dashboard.png` | `docs/img/risk.png` |

---

## 🚀 Installation

### Option A — Docker Compose (recommended)

```bash
git clone https://github.com/your-org/autonomous-flakiness-detector.git
cd autonomous-flakiness-detector
cp .env.example .env          # optionally add your Slack webhook
docker compose up --build
```

- API:        http://localhost:8000/docs
- Dashboard:  http://localhost:8501

### Option B — Local (SQLite, zero infra)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export AFD_DATABASE_URL="sqlite:///./afd.db"

make demo            # generate synthetic data + run analysis
make api             # http://localhost:8000/docs
make dashboard       # http://localhost:8501
```

---

## 🧑‍💻 Usage

### Generate a demo dataset

```bash
python -m scripts.generate_sample_data --tests 1000 --months 6
```

### Ingest real reports

```bash
python -m scripts.ingest_reports \
  --junit results.xml \
  --build-id "$GITHUB_RUN_ID" \
  --commit "$GITHUB_SHA" \
  --branch "$GITHUB_REF_NAME"
```

### Run an analysis pass

```bash
python -m scripts.run_analysis            # quarantines + alerts
python -m scripts.run_analysis --no-quarantine --no-notify   # dry run
```

---

## 🔌 API examples

```bash
# Trigger analysis
curl -X POST localhost:8000/analyze -H 'Content-Type: application/json' \
  -d '{"apply_quarantine": true, "notify": false}'

# List the flakiest tests (HIGH and above)
curl localhost:8000/flaky-tests

# Current quarantine
curl localhost:8000/quarantine

# Platform metrics
curl localhost:8000/metrics
```

Sample `/metrics` response:

```json
{
  "total_tests": 1000,
  "total_executions": 60000,
  "flaky_tests": 142,
  "quarantined_tests": 73,
  "risk_distribution": {"LOW": 0, "MEDIUM": 858, "HIGH": 97, "CRITICAL": 45},
  "overall_pass_rate": 0.964
}
```

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET  | `/tests` | Raw execution history (paginated) |
| GET  | `/flaky-tests` | Tests scored at/above a risk level |
| GET  | `/quarantine` | Active (or all) quarantined tests |
| POST | `/analyze` | Run the detection engine |
| POST | `/recover` | Run recovery detection |
| GET  | `/metrics` | Aggregate platform metrics |

---

## 📊 Dashboard

The Streamlit dashboard surfaces:

- KPI cards: total tests, flaky tests, quarantined, overall pass rate
- Risk distribution bar chart
- Build stability trend over time
- Top unstable tests (table + horizontal bar)
- Live quarantine list

---

## 🗺️ Roadmap

- [ ] Alembic migrations (replace `create_all`)
- [ ] Per-test ownership + CODEOWNERS-aware routing of alerts
- [ ] GitHub Checks API integration to annotate PRs directly
- [ ] Bayesian flakiness model + changepoint detection
- [ ] Root-cause clustering of correlated failures
- [ ] Cost dashboard (CI minutes wasted on reruns)
- [ ] Jira/Linear auto-ticketing for CRITICAL tests

---

## 📚 Documentation

- [docs/Design.md](docs/Design.md) — goals, constraints, decisions
- [docs/Architecture.md](docs/Architecture.md) — components & data model
- [docs/Detection-Algorithms.md](docs/Detection-Algorithms.md) — the math

## 📝 License

MIT — see [LICENSE](LICENSE).
