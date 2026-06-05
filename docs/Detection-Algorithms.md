# Detection Algorithms

Notation: `results` is the chronological list of booleans for one test
(`True` = pass). All signals are normalized to `[0, 1]` before weighting.

## 1. Status-change rate (primary signal)

```
status_change_rate = status_changes / (total_runs - 1)
```

A test that alternates pass/fail every run → 1.0; an always-green or always-red
test → 0.0. This is the canonical definition of flakiness and carries the
highest weight.

## 2. Failure variance

Variance of the binary outcome series. Maximized (0.25) when passes and
failures are evenly split — i.e. maximally inconsistent. Normalized via `×4`.

## 3. Rolling-window analysis

Pass-rate and change-rate are recomputed over the most recent **10, 25, and 50**
runs. This surfaces *recently* destabilized tests even when their lifetime
average still looks healthy, and feeds the dashboard's trend views.

## 4. Statistical anomaly detection

- **Z-score** on execution *durations*: the max absolute z-score, mapped so
  that `z ≈ 3` → 1.0. Wild timing variance signals races/timeouts.
- **Moving average instability**: standard deviation of the windowed
  moving-average pass-rate. Stable tests have a flat MA (low σ); flaky tests
  oscillate (high σ).
- **Isolation Forest**: an unsupervised model over `(passed, execution_time)`
  features flags anomalous executions. Used only as a cross-check (it requires
  ≥ 8 samples and only nudges the score by up to 15%).

## Composite score

```
base = 0.45 · status_change_rate
     + 0.20 · failure_variance_norm
     + 0.20 · moving_average_instability_norm
     + 0.15 · zscore_anomaly

flakiness_score = min(base · (1 + 0.15 · iforest_anomaly), 1.0)
```

### Confidence

```
confidence = min(total_runs / 50, 1.0)
```

More history → more trustworthy score. Saturates at 50 runs.

### Risk classification

| Score range | Risk | Action |
|-------------|------|--------|
| `[0.00, 0.10)` | LOW | none |
| `[0.10, 0.30)` | MEDIUM | watch |
| `[0.30, 0.60)` | HIGH | quarantine |
| `[0.60, 1.00]` | CRITICAL | quarantine + page |

Thresholds are configurable via `AFD_RISK_*` environment variables.

## Recovery

A quarantined test is released when its **last 20 runs are all green**
(`recovery_consecutive_passes`). This is deliberately stricter than the
quarantine trigger to avoid thrashing (quarantine → release → re-quarantine).
