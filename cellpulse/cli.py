"""Command line: train, promote, run and serve.

    python -m cellpulse train              # detector + diagnosis model, logged and registered in MLflow
    python -m cellpulse promote            # benchmark the newest model against the champion
    python -m cellpulse run                # one week of operations with fault injection, plus a report
    python -m cellpulse serve              # REST API for scoring and diagnosis
    python -m cellpulse export             # raw tables for the BigQuery / DuckDB warehouse
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

import mlflow

from . import tracking
from .agent import OperationsAgent
from .benchmark import EVAL_DAYS, TRAIN_DAYS, benchmark, better
from .detector import AnomalyDetector
from .diagnosis import RuleDiagnoser
from .evaluation import evaluate
from .export import export
from .network import HOURS_PER_DAY, Network
from .report import write_report
from .training import train_diagnoser

MODELS_DIR = Path("models")


def _diagnoser(spec: str, models_dir: Path):
    if spec == "rules":
        return RuleDiagnoser(), "rules"
    if spec == "model":
        return tracking.load_local(models_dir / "diagnoser.pkl"), "model (local)"
    if spec.startswith("models:/"):
        return tracking.load_registered(spec), spec
    raise SystemExit(f"unknown diagnoser {spec!r}: use rules, model or a models:/ URI")


def cmd_train(args) -> int:
    tracking.configure(args.tracking_uri)
    net = Network(seed=args.seed, n_cells=args.cells)
    with mlflow.start_run(run_name="train", tags={"cellpulse.run_kind": "train"}):
        mlflow.log_params({"network_seed": args.seed, "cells": args.cells, "train_days": TRAIN_DAYS,
                           "training_seeds": f"{args.first_train_seed}-{args.first_train_seed + args.train_seeds - 1}"})
        detector = AnomalyDetector().fit(net.history(0, TRAIN_DAYS * HOURS_PER_DAY), 0)
        mlflow.log_params({f"detector.{k}": v for k, v in vars(detector.config).items()})
        mlflow.log_metric("detector.threshold", detector.threshold_)
        print("Training the diagnosis model on simulated, labelled incidents...")
        diagnoser, (X, y) = train_diagnoser(range(args.first_train_seed, args.first_train_seed + args.train_seeds),
                                            min_confidence=args.min_confidence)
        mlflow.log_metric("train.samples", len(y))
        print("Benchmarking on held-out networks...")
        scores = benchmark(diagnoser)
        mlflow.log_metrics({f"bench.{k}": v for k, v in scores.items()})
        version = tracking.log_diagnoser(diagnoser)
        tracking.save_local(detector, args.models / "detector.pkl")
        tracking.save_local(diagnoser, args.models / "diagnoser.pkl")
        mlflow.log_artifacts(str(args.models), "local_models")
    print(json.dumps({"registered_version": version, **{k: round(v, 3) for k, v in scores.items()}}, indent=2))
    return 0


def cmd_promote(args) -> int:
    client = tracking.configure(args.tracking_uri)
    versions = client.search_model_versions(f"name='{tracking.MODEL_NAME}'")
    if not versions:
        print("No registered model yet; run `python -m cellpulse train` first.")
        return 1
    candidate = args.version or max(versions, key=lambda v: int(v.version)).version
    champ = tracking.champion_version(client)
    cand_scores = benchmark(tracking.load_registered(f"models:/{tracking.MODEL_NAME}/{candidate}"))
    champ_scores = None
    if champ is not None and champ != candidate:
        champ_scores = benchmark(tracking.load_registered(f"models:/{tracking.MODEL_NAME}@{tracking.CHAMPION}"))
    rules_scores = benchmark(RuleDiagnoser())
    promote, reason = better(cand_scores, champ_scores)
    with mlflow.start_run(run_name=f"promote-v{candidate}", tags={"cellpulse.run_kind": "promotion"}):
        mlflow.log_params({"candidate": candidate, "champion": champ or "none", "promoted": promote})
        mlflow.log_metrics({f"candidate.{k}": v for k, v in cand_scores.items()})
        mlflow.log_metrics({f"rules.{k}": v for k, v in rules_scores.items()})
        if champ_scores:
            mlflow.log_metrics({f"champion.{k}": v for k, v in champ_scores.items()})
    if promote:
        client.set_registered_model_alias(tracking.MODEL_NAME, tracking.CHAMPION, candidate)
    summary = {"candidate": candidate, "previous_champion": champ, "promoted": promote, "reason": reason,
               "candidate_auto_fix": round(cand_scores["auto_fix_rate"], 3),
               "rules_auto_fix": round(rules_scores["auto_fix_rate"], 3)}
    print(json.dumps(summary, indent=2))
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps({**summary, "candidate_scores": cand_scores,
                                           "champion_scores": champ_scores, "rules_scores": rules_scores}, indent=2))
    return 0


def cmd_run(args) -> int:
    tracking.configure(args.tracking_uri)
    diagnoser, name = _diagnoser(args.diagnoser, args.models)
    net = Network(seed=args.seed, n_cells=args.cells)
    start = TRAIN_DAYS * HOURS_PER_DAY
    detector = AnomalyDetector().fit(net.history(0, start), 0)
    net.inject_random(args.faults, start + 4, start + EVAL_DAYS * HOURS_PER_DAY, severity=args.severity)
    with mlflow.start_run(run_name="operations", tags={"cellpulse.run_kind": "operations"}):
        mlflow.log_params({"seed": args.seed, "cells": args.cells, "faults": args.faults,
                           "severity": args.severity, "diagnoser": name})
        agent = OperationsAgent(net, detector, diagnoser=diagnoser)
        agent.run(start, start + (EVAL_DAYS + 1) * HOURS_PER_DAY)
        metrics, rows = evaluate(net.faults, agent.incidents)
        mlflow.log_metrics(metrics)
        path = write_report(net, metrics, rows, agent.incidents, args.out, diagnoser_name=name,
                            severity=args.severity, make_plots=not args.no_plots)
        mlflow.log_artifacts(str(args.out), "report")
    print("\n" + json.dumps({k: round(v, 3) for k, v in metrics.items()}, indent=2))
    print("Report written to", path)
    return 0


def cmd_serve(args) -> int:
    import uvicorn

    uvicorn.run("cellpulse.api:app", host=args.host, port=args.port)
    return 0


def cmd_export(args) -> int:
    counts = export(args.out, start_date=args.start_date, seed=args.seed, n_cells=args.cells,
                    n_faults=args.faults, severity=args.severity)
    print(json.dumps({**counts, "written_to": str(args.out)}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cellpulse")
    ap.add_argument("--tracking-uri", help="MLflow URI, overriding MLFLOW_TRACKING_URI")
    ap.add_argument("--models", type=Path, default=MODELS_DIR, help="local folder for the trained models")
    sub = ap.add_subparsers(dest="command", required=True)

    t = sub.add_parser("train")
    t.add_argument("--seed", type=int, default=2026)
    t.add_argument("--cells", type=int, default=12)
    t.add_argument("--first-train-seed", type=int, default=1000)
    t.add_argument("--train-seeds", type=int, default=30)
    t.add_argument("--min-confidence", type=float, default=0.7)
    t.set_defaults(func=cmd_train)

    p = sub.add_parser("promote")
    p.add_argument("--version", help="registry version to evaluate (default: newest)")
    p.add_argument("--report", type=Path)
    p.set_defaults(func=cmd_promote)

    r = sub.add_parser("run")
    r.add_argument("--seed", type=int, default=2026)
    r.add_argument("--cells", type=int, default=12)
    r.add_argument("--faults", type=int, default=10)
    r.add_argument("--severity", type=float, default=1.0)
    r.add_argument("--diagnoser", default="rules", help="rules, model, or a models:/ URI")
    r.add_argument("--out", type=Path, default=Path("runs/latest"))
    r.add_argument("--no-plots", action="store_true")
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(func=cmd_serve)

    e = sub.add_parser("export")
    e.add_argument("--out", type=Path, default=Path("warehouse/seeds"))
    e.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 12, 1), help="YYYY-MM-DD")
    e.add_argument("--seed", type=int, default=2026)
    e.add_argument("--cells", type=int, default=12)
    e.add_argument("--faults", type=int, default=10)
    e.add_argument("--severity", type=float, default=0.4)
    e.set_defaults(func=cmd_export)

    args = ap.parse_args(argv)
    if args.command in ("run", "export") and (not math.isfinite(args.severity) or not 0 < args.severity <= 2):
        ap.error("--severity must be in (0, 2]")
    if args.command == "train" and not 0 < args.min_confidence < 1:
        ap.error("--min-confidence must be between 0 and 1")
    return args.func(args)
