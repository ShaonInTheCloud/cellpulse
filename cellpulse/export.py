"""Export a run as raw warehouse tables: cells, hourly KPIs and incidents.

Real telemetry never arrives clean, so the export can also plant a known set of
ingestion problems (duplicates, gaps, nulls, impossible values, late files). What was
planted is written to `injected_issues.csv`, so the warehouse checks can be tested
against the truth instead of being trusted.
"""

from __future__ import annotations

import contextlib
import csv
import io
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from .agent import OperationsAgent
from .benchmark import EVAL_DAYS, TRAIN_DAYS
from .detector import AnomalyDetector
from .diagnosis import Diagnoser, RuleDiagnoser
from .network import HOURS_PER_DAY, KPIS, Network

ISSUES = ("duplicate", "missing", "null_value", "out_of_range", "late")
DEFAULT_ISSUES = {"duplicate": 18, "missing": 14, "null_value": 12, "out_of_range": 8, "late": 20}
BAD_RSRP = 0.0  # a radio reporting 0 dBm is a sensor default, not a measurement


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def simulate(seed: int, n_cells: int, n_faults: int, severity: float,
             diagnoser: Diagnoser | None = None) -> tuple[Network, OperationsAgent, int]:
    """Two quiet weeks, one week with faults, one day to let open incidents settle."""
    net = Network(seed=seed, n_cells=n_cells)
    start = TRAIN_DAYS * HOURS_PER_DAY
    last = start + (EVAL_DAYS + 1) * HOURS_PER_DAY
    detector = AnomalyDetector().fit(net.history(0, start), 0)
    net.inject_random(n_faults, start + 4, start + EVAL_DAYS * HOURS_PER_DAY, severity=severity)
    agent = OperationsAgent(net, detector, diagnoser=diagnoser or RuleDiagnoser())
    with contextlib.redirect_stdout(io.StringIO()):
        agent.run(start, last)
    return net, agent, last


def kpi_rows(net: Network, hours: int, start: datetime, issues: dict[str, int]) -> tuple[list[dict], Counter]:
    """One row per cell and hour, with `issues` planted on distinct cell-hours."""
    rng = np.random.default_rng([net.seed, 15485863])
    total = sum(issues.values())
    if total > hours * net.n_cells:
        raise ValueError("more issues than cell-hours")
    picks = rng.choice(hours * net.n_cells, size=total, replace=False)
    plan = dict(zip((int(p) for p in picks), (k for k, n in issues.items() for _ in range(n)), strict=True))

    rows, planted = [], Counter()
    for hour in range(hours):
        measured = start + timedelta(hours=hour)
        for cell in range(net.n_cells):
            issue = plan.get(hour * net.n_cells + cell)
            if issue:
                planted[(measured.date().isoformat(), issue)] += 1
            if issue == "missing":
                continue
            loaded = measured + timedelta(hours=1, minutes=int(rng.integers(2, 15)))
            if issue == "late":
                loaded += timedelta(hours=int(rng.integers(8, 30)))
            row = {"cell_id": cell, "measured_at": _stamp(measured), "loaded_at": _stamp(loaded),
                   **{k: round(v, 3) for k, v in net.observe(cell, hour).items()}}
            if issue == "null_value":
                row["throughput_mbps"] = ""
            elif issue == "out_of_range":
                row["rsrp_dbm"] = BAD_RSRP
            rows.append(row)
            if issue == "duplicate":
                rows.append({**row, "loaded_at": _stamp(loaded + timedelta(minutes=30))})
    return rows, planted


def incident_rows(agent: OperationsAgent, start: datetime) -> list[dict]:
    def at(hour):
        return "" if hour is None else _stamp(start + timedelta(hours=hour))

    return [{"incident_id": i.id, "cell_id": i.cell, "first_flag_at": at(i.first_flag_hour),
             "opened_at": at(i.opened_at), "fix_applied_at": at(i.fix_hour), "closed_at": at(i.closed_at),
             "diagnosed_cause": i.diagnosis.cause, "action_taken": i.diagnosis.action, "status": i.status}
            for i in agent.incidents]


def _write(path: Path, rows: list[dict], fields: list[str]):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def export(out: Path, *, start_date: date, seed: int = 2026, n_cells: int = 12, n_faults: int = 10,
           severity: float = 0.4, issues: dict[str, int] | None = None) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)
    start = datetime(start_date.year, start_date.month, start_date.day)
    net, agent, hours = simulate(seed, n_cells, n_faults, severity)
    kpis, planted = kpi_rows(net, hours, start, DEFAULT_ISSUES if issues is None else issues)
    incidents = incident_rows(agent, start)
    cells = [{"cell_id": i, "cell_name": f"CELL-{i:03d}", "peak_hour": round(p.peak_hour, 1)}
             for i, p in enumerate(net.cells)]
    truth = [{"issue_date": d, "issue": i, "cell_hours": n} for (d, i), n in sorted(planted.items())]
    _write(out / "raw_cells.csv", cells, ["cell_id", "cell_name", "peak_hour"])
    _write(out / "raw_cell_kpis.csv", kpis, ["cell_id", "measured_at", "loaded_at", *KPIS])
    _write(out / "raw_incidents.csv", incidents,
           ["incident_id", "cell_id", "first_flag_at", "opened_at", "fix_applied_at", "closed_at",
            "diagnosed_cause", "action_taken", "status"])
    _write(out / "injected_issues.csv", truth, ["issue_date", "issue", "cell_hours"])
    return {"cells": len(cells), "kpi_rows": len(kpis), "incidents": len(incidents),
            "planted_issues": sum(planted.values())}
