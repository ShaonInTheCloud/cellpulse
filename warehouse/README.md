# CellPulse warehouse: dbt on BigQuery

CellPulse produces a reading per cell every hour and an incident whenever something breaks. This folder turns those raw files into tables people can query, and **checks each day's delivery for problems before anyone trusts the numbers**.

It targets Google BigQuery. The same models also run on DuckDB, a local database that needs no account, so anyone can try them and CI can test them on every push.

> **Status:** built and tested end to end on DuckDB. The BigQuery SQL is generated and syntax-checked in CI, but a run on a live BigQuery project hasn't been recorded here yet.

## See it without running anything

- **Sample data:** [`seeds/`](seeds) has 22 days of raw data for 12 simulated cells (6,340 rows).
- **Sample answers:**
  - [Which days had the worst deliveries, and why?](sample_results/1_days_that_need_checking.md)
  - [What does the agent fix by itself?](sample_results/2_incidents_by_cause.md)
  - [How much speed did users lose during incidents?](sample_results/3_throughput_during_incidents.md)

## How it fits together

```mermaid
flowchart LR
    K[raw_cell_kpis] --> SK[stg_cell_kpis<br/>typed and flagged]
    I[raw_incidents] --> SI[stg_incidents]
    C[raw_cells] --> F
    SK --> F[fct_cell_hour<br/>one row per cell and hour]
    SI --> F
    F --> Q[mart_data_quality_daily]
    SK --> Q
    F --> D[mart_cell_daily]
    SI --> M[mart_incidents_by_cause]
```

| Table | What it's for |
|---|---|
| `fct_cell_hour` | The clean base table. Hours that never arrived are still there, marked as missing. On BigQuery it's partitioned by day and clustered by cell, so queries scan less data. |
| `mart_data_quality_daily` | The table to alert on: missing, duplicate, null, impossible and late readings per day, with an `ok` / `check` status. |
| `mart_cell_daily` | Daily health per cell, for a dashboard. |
| `mart_incidents_by_cause` | What the agent fixed itself and what went to an engineer. |

## Testing the checks themselves

A quality check that never fires looks the same as clean data. So the export plants 72 known problems (duplicates, gaps, nulls, a radio reporting 0 dBm, late files) and records them in `injected_issues.csv`. The test [`quality_report_matches_injected_issues`](tests/quality_report_matches_injected_issues.sql) fails unless the report finds exactly those, per day and type.

There are 15 tests in total: that one, one for the table's grain, 12 column tests and a unit test for repeated deliveries.

## Run it locally

From the repository root:

```bash
python -m pip install -r requirements-warehouse.txt
cd warehouse
export DBT_PROFILES_DIR=.
dbt build                                   # load the samples, build every table, run every test
dbt compile && python make_samples.py       # refresh sample_results/
```

## Run it on BigQuery

BigQuery has a free sandbox that needs no payment card. The easiest place to run this is [Cloud Shell](https://shell.cloud.google.com), which is already logged in:

```bash
git clone https://github.com/ShaonInTheCloud/cellpulse && cd cellpulse
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-warehouse.txt
cd warehouse
export DBT_PROFILES_DIR=. GCP_PROJECT=your-project-id
dbt build --target bigquery
```

The tables appear in a dataset called `cellpulse`, in the EU by default (`BQ_DATASET` and `BQ_LOCATION` change that).

The sandbox deletes tables and date partitions after 60 days, so sample rows older than that won't stay. To make fresh dates, install the main `requirements.txt` and run this from the repository root before `dbt build`:

```bash
python -m cellpulse export --start-date 2027-02-01
```

## Limitations

- **The data is simulated**, and the data problems are planted. Real feeds fail in messier ways.
- **Every build reloads everything.** With real volumes the fact table should load only new days; the sandbox doesn't allow the `MERGE` statements that needs.
- **Nothing is scheduled.** In production an orchestrator such as Airflow would run `dbt build` after each delivery.
