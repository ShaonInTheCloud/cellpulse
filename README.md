# CellPulse: self-healing anomaly detection for a mobile network

CellPulse watches every cell in a (simulated) mobile network, hour by hour. When a cell starts misbehaving it **detects the anomaly, works out the root cause, applies the matching configuration change, and verifies that the fix worked**. If it can't fix the problem, or isn't sure enough of the cause, it escalates to an engineer instead of guessing.

It's built as a full MLOps project. Two models (an anomaly detector and a root-cause classifier) are trained, tracked and registered in MLflow. The classifier is promoted to production only if it beats the current champion on a fixed benchmark. Everything is served through a REST API, packaged in Docker and tested in CI on every push.

> CellPulse is the telecom sibling of [Heartbeat](https://github.com/ShaonInTheCloud/heartbeat), an agentic calibration loop for a simulated qubit. Both follow the same pattern: measure, judge against explicit gates, act, verify, escalate.

## What the agent's log looks like

```
[hour 378] cell 11: INCIDENT #4 ANTENNA_TILT: The model reads this as antenna_tilt (98% confidence).
           -> Reducing the electrical downtilt by 2 degrees (remote electrical tilt).
[hour 378] cell 11: Applied 'reduce_downtilt'. Verifying over the next 3 hours.
[hour 381] cell 11: VERIFIED: normal for 3 hours. Incident #4 resolved automatically.
[hour 450] cell  3: INCIDENT #10 INTERFERENCE: The model reads this as interference (99% confidence).
           -> Interference comes from outside the network, so no cell setting removes it.
              Raising a ticket for a spectrum scan.
[hour 450] cell  3: ESCALATED to an engineer.
[hour 479] cell  3: Back to normal. Incident #10 closed.
```

The full report from a week of operations, with every fault plotted, is in [`runs/latest/report.md`](runs/latest/report.md).

![faults](runs/latest/faults.png)

## Results

The benchmark covers 5 held-out networks of 12 cells. Each network gets one week of operations with 10 injected faults, at two severities. Severity 1.0 is a clear-cut fault; 0.4 is a subtle one.

| Diagnoser | Severity | Faults detected | False incidents | Correct root cause | Fixable faults auto-resolved | Wrong automatic actions |
|---|---|---|---|---|---|---|
| Rules | 1.0 | 100% | 0 | 100% | 100% | 0 |
| Rules | 0.4 | 100% | 0 | 72% | 68% | 0 |
| **Trained model (champion)** | 1.0 | 100% | 0 | 100% | 100% | 0 |
| **Trained model (champion)** | 0.4 | 100% | 0 | **98%** | **98%** | 0 |

Faults are detected about **one hour** after they start. On subtle faults the hand-written rules often can't name the cause, so they escalate. That's safe, but slow. The trained classifier names the cause correctly 98% of the time and still escalates when its confidence is below 70%. Neither diagnoser has taken a wrong automatic action on the benchmark.

## Data warehouse

[`warehouse/`](warehouse) turns the telemetry and incidents into analytics tables with **dbt on BigQuery** (or DuckDB locally), with daily data-quality checks that are themselves tested against planted problems. It includes [sample data](warehouse/seeds) and [sample query results](warehouse/sample_results).

## The network and its faults

`cellpulse/network.py` simulates a cluster of cells with a daily traffic cycle and six KPIs per cell per hour:

| KPI | Meaning |
|---|---|
| `rsrp_dbm` | Signal strength |
| `sinr_db` | Signal quality (signal vs. interference and noise) |
| `prb_util_pct` | Radio load (share of resource blocks in use) |
| `throughput_mbps` | User throughput |
| `drop_rate_pct` | Dropped calls |
| `ho_success_pct` | Handover success |

Each fault type leaves its own fingerprint, and each has (or lacks) a cure:

| Fault | Fingerprint | Agent's action |
|---|---|---|
| Antenna tilt | Signal strength and quality fall together | Reduce downtilt (remote electrical tilt) |
| Congestion | Load near 100%, throughput down | Offload to neighbouring cells |
| Handover misconfiguration | Handover success collapses, signal normal | Restore handover parameters |
| Sleeping cell | On air but carrying no traffic, calls dropping | Reset the radio unit remotely |
| External interference | Quality falls, strength normal | **Escalate**: no cell setting removes it |
| Anything else, or low confidence | - | **Escalate** |

A fix only counts once the cell has been normal for three hours in a row. If the anomaly persists after the change, the agent escalates rather than trying again blindly.

## How it works

```mermaid
flowchart LR
    Net[Cell KPIs, hourly] --> Base[Per-cell, per-hour baseline]
    Base --> Z[Robust z-scores]
    Z --> IF[Isolation Forest + gross-deviation check]
    IF -->|2 anomalous hours| Diag[Root-cause diagnoser]
    Diag -->|fixable| Act[Apply config change] --> Verify[Verify for 3 hours]
    Diag -->|interference / unsure| Esc[Escalate to engineer]
    Verify -->|still anomalous| Esc
```

| Module | Role |
|---|---|
| `cellpulse/network.py` | Network simulator: daily traffic cycle, five fault types with adjustable severity, configuration changes that cure (or don't cure) them. |
| `cellpulse/detector.py` | Learns each cell's normal behaviour at each hour of the day, then scores deviations with robust z-scores and an Isolation Forest. |
| `cellpulse/diagnosis.py` | `RuleDiagnoser` (transparent rules) and `ModelDiagnoser` (a classifier that abstains when unsure), behind one `Diagnoser` interface. |
| `cellpulse/training.py` | Generates labelled incidents from simulated networks and trains the classifier. Training seeds never overlap benchmark seeds. |
| `cellpulse/agent.py` | The operations loop: confirm, diagnose, act, verify, escalate. Every decision is logged in plain English. |
| `cellpulse/evaluation.py` | Scores a run against the faults that were really injected. |
| `cellpulse/benchmark.py` | Fixed scenarios and the promotion gate. |
| `cellpulse/tracking.py` | MLflow tracking, model registry and the `champion` alias. |
| `cellpulse/api.py` | FastAPI service: `/score` and `/diagnose`. |
| `cellpulse/export.py` | Exports a run as raw warehouse tables, with known data problems planted for the quality checks. |

## Run it

```bash
python -m pip install -r requirements.txt

python -m cellpulse train      # train both models, benchmark, register in MLflow
python -m cellpulse promote    # compare the newest model with the champion; promote if better
python -m cellpulse run --diagnoser 'models:/cellpulse-diagnoser@champion' --severity 0.4
python -m cellpulse run --diagnoser rules --seed 7 --faults 12 --out runs/seed7
python -m cellpulse serve      # REST API on http://127.0.0.1:8000 (docs at /docs)
python -m cellpulse export     # raw tables for the warehouse

python -m pytest -q
```

Training, promotion and every operations run are tracked in the `cellpulse` MLflow experiment (default store `sqlite:///mlflow.db`; set `MLFLOW_TRACKING_URI` or `--tracking-uri` to use another). Open the UI with `mlflow ui --backend-store-uri sqlite:///mlflow.db`.

### Promotion gate

A candidate model is promoted to `champion` only if:
1. It passes the safety and detection gates: at most 2 wrong automatic actions across the benchmark, recall ≥ 95%, precision ≥ 90%.
2. It takes no more wrong actions than the current champion.
3. It beats the champion on auto-fix rate, then on diagnosis accuracy.

The rule-based diagnoser is benchmarked in the same promotion run as a reference.

### API

```bash
curl -X POST http://127.0.0.1:8000/score -H 'content-type: application/json' -d '{
  "hour": 400,
  "samples": [{"cell": 0, "rsrp_dbm": -88, "sinr_db": 12, "prb_util_pct": 0.5,
               "throughput_mbps": 0.1, "drop_rate_pct": 14, "ho_success_pct": 98}]}'
```

The response gives each cell's anomaly score, whether it's anomalous, and the z-score of every KPI. `POST /diagnose` takes a few hours of samples for one cell and returns the cause, the action and a plain-English explanation.

### Docker

```bash
docker compose up --build --wait mlflow
docker compose run --rm jobs python -m cellpulse train
docker compose run --rm jobs python -m cellpulse promote
docker compose up --wait api            # API on localhost:8000, MLflow UI on localhost:5000
docker compose down
```

## Testing and CI

The test suite covers:
- **Simulator:** reproducible readings, each fault moving its own KPI, only the right change curing a fault.
- **Detector:** almost no flags in a quiet week; every fault type flagged; save and load.
- **Diagnosers:** every fingerprint mapped to the right cause and action; the model abstaining when unsure.
- **Agent:** fix and verify, escalation for interference, escalation when a fix fails, no incidents without faults.
- **API:** scoring, diagnosis and input validation.
- **Tracking:** the full train, promote and run flow against a real MLflow store.

GitHub Actions runs lint and tests, then trains, promotes and runs a week of operations with subtle faults, and uploads the report. A second job builds the Docker image, trains inside the container, starts the API and smoke-tests it.

## Limitations

- **The network is simulated.** Real KPIs are noisier, faults overlap, and neighbouring cells affect each other. Here one cell's fault doesn't spill onto its neighbours.
- **Fault effects are stylised**, so clear-cut faults are easy. The subtle-fault benchmark is the more meaningful number.
- **The "fixes" are simulated configuration changes**, not calls to a real network management system.
- **The detector is fitted per network** from two weeks of fault-free history, and needs retraining when cells are added.

## Roadmap

1. **Neighbour effects:** congestion offload should raise load on neighbouring cells, and the agent should check that it doesn't create a new problem there.
2. **Real data:** run the detector on a public telecom KPI dataset to measure false alarms on real traffic.
3. **Drift monitoring:** track false-incident rate and detection delay over time, and retrain the baseline when traffic patterns change.
4. **An LLM diagnoser** behind the same `Diagnoser` interface (for example a fine-tuned Qwen model reading the KPI evidence), benchmarked against the champion.
5. **Cloud deployment:** Terraform for the API and MLflow server on AWS.
