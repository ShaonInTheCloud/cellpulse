"""Score the agent against the faults the simulator really injected."""

from __future__ import annotations

from .agent import Incident
from .network import CURES, Fault


def _match(fault: Fault, incidents: list[Incident]) -> Incident | None:
    stop = fault.end if fault.fixed_at is None else fault.fixed_at
    for inc in incidents:
        if inc.cell == fault.cell and fault.start <= inc.first_flag_hour < stop + 1:
            return inc
    return None


def evaluate(faults: list[Fault], incidents: list[Incident]) -> tuple[dict[str, float], list[dict]]:
    rows, matched = [], set()
    for fault in faults:
        inc = _match(fault, incidents)
        row = {
            "cell": fault.cell, "fault": fault.kind, "start": fault.start, "planned_end": fault.end,
            "detected": inc is not None, "incident": inc.id if inc else None,
            "delay_h": (inc.opened_at - fault.start) if inc else None,
            "diagnosis": inc.diagnosis.cause if inc else None,
            "correct": bool(inc and inc.diagnosis.cause == fault.kind),
            "action": inc.diagnosis.action if inc else None,
            "outcome": inc.status if inc else "missed",
            "fault_hours_saved": (fault.end - fault.fixed_at) if fault.fixed_at is not None else 0,
            "fixable": CURES[fault.kind] is not None,
        }
        if inc:
            matched.add(inc.id)
        rows.append(row)

    detected = [r for r in rows if r["detected"]]
    fixable = [r for r in rows if r["fixable"]]
    false_incidents = [inc for inc in incidents if inc.id not in matched]
    n_faults, n_inc = len(rows), len(incidents)
    metrics = {
        "faults": n_faults,
        "incidents": n_inc,
        "recall": len(detected) / n_faults if n_faults else 1.0,
        "precision": (n_inc - len(false_incidents)) / n_inc if n_inc else 1.0,
        "false_incidents": len(false_incidents),
        "mean_detection_delay_h": (sum(r["delay_h"] for r in detected) / len(detected)) if detected else 0.0,
        "diagnosis_accuracy": (sum(r["correct"] for r in detected) / len(detected)) if detected else 0.0,
        "auto_resolved": sum(r["outcome"] == "resolved" for r in rows),
        "auto_fix_rate": (sum(r["outcome"] == "resolved" for r in fixable) / len(fixable)) if fixable else 0.0,
        "escalated": sum(r["outcome"] in ("escalated", "closed") for r in detected),
        "fault_hours_saved": sum(r["fault_hours_saved"] for r in rows),
    }
    return metrics, rows
