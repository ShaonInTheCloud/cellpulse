"""Fixed scenarios for comparing diagnosers: same networks, same faults, same seeds."""

from __future__ import annotations

import contextlib
import io

import numpy as np

from .agent import OperationsAgent
from .detector import AnomalyDetector
from .evaluation import evaluate
from .network import HOURS_PER_DAY, Network

TRAIN_DAYS = 14
EVAL_DAYS = 7
BENCHMARK_SEEDS = (11, 23, 37, 51, 68)  # disjoint from the training seeds (1000+)
BENCHMARK_SEVERITIES = (1.0, 0.4)


def run_scenario(diagnoser, seed: int, severity: float, *, n_faults: int = 10, quiet: bool = True):
    net = Network(seed=seed)
    start = TRAIN_DAYS * HOURS_PER_DAY
    detector = AnomalyDetector().fit(net.history(0, start), 0)
    net.inject_random(n_faults, start + 4, start + EVAL_DAYS * HOURS_PER_DAY, severity=severity)
    agent = OperationsAgent(net, detector, diagnoser=diagnoser)
    sink = io.StringIO() if quiet else None
    with contextlib.redirect_stdout(sink) if quiet else contextlib.nullcontext():
        agent.run(start, start + (EVAL_DAYS + 1) * HOURS_PER_DAY)
    metrics, rows = evaluate(net.faults, agent.incidents)
    wrong = sum(1 for r in rows if r["detected"] and not r["correct"] and r["diagnosis"] != "unknown")
    metrics["wrong_actions"] = wrong
    return metrics


def benchmark(diagnoser, seeds=BENCHMARK_SEEDS, severities=BENCHMARK_SEVERITIES) -> dict[str, float]:
    """Mean metrics per severity plus overall, e.g. {'sev0.4.diagnosis_accuracy': ...}."""
    out: dict[str, float] = {}
    keys = ("recall", "precision", "diagnosis_accuracy", "auto_fix_rate", "mean_detection_delay_h")
    overall = {k: [] for k in (*keys, "wrong_actions", "false_incidents")}
    for sev in severities:
        runs = [run_scenario(diagnoser, s, sev) for s in seeds]
        for k in overall:
            vals = [r[k] for r in runs]
            overall[k].extend(vals)
            out[f"sev{sev:g}.{k}"] = float(np.mean(vals))
    for k, vals in overall.items():
        out[k] = float(np.sum(vals) if k in ("wrong_actions", "false_incidents") else np.mean(vals))
    return out


def better(candidate: dict[str, float], champion: dict[str, float] | None) -> tuple[bool, str]:
    """Promotion gate: never more wrong actions, then higher auto-fix rate, then accuracy."""
    if candidate["wrong_actions"] > 2 or candidate["recall"] < 0.95 or candidate["precision"] < 0.9:
        return False, "candidate fails the safety and detection gates"
    if champion is None:
        return True, "no champion yet"
    if candidate["wrong_actions"] > champion["wrong_actions"]:
        return False, "candidate takes more wrong actions than the champion"
    key = ("auto_fix_rate", "diagnosis_accuracy")
    cand, champ = tuple(candidate[k] for k in key), tuple(champion[k] for k in key)
    if cand > champ:
        return True, f"auto-fix {cand[0]:.3f} vs {champ[0]:.3f}, accuracy {cand[1]:.3f} vs {champ[1]:.3f}"
    return False, "candidate is not better than the champion"
