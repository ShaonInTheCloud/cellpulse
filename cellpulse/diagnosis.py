"""Root-cause diagnosis: which fault explains this pattern, and what to do about it.

Each fault leaves a different fingerprint across the KPIs. The rules below read the
average z-score of each KPI over the hours that confirmed the incident and pick the
cause that fits. The `Diagnoser` protocol keeps the door open for a model-based
diagnoser (for example an LLM that reads the same evidence) with the same contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from .network import KPIS


@dataclass
class Diagnosis:
    cause: str
    action: str  # a configuration change, or "escalate"
    explanation: str
    evidence: dict[str, float]


ACTIONS = {
    "antenna_tilt": ("reduce_downtilt", "Reducing the electrical downtilt by 2 degrees (remote electrical tilt)."),
    "congestion": ("offload_to_neighbours",
                   "Raising the handover offset to neighbouring cells by 3 dB to share the load."),
    "handover_misconfig": ("restore_handover_params",
                           "Restoring the neighbour list and handover thresholds to the last known good set."),
    "sleeping_cell": ("reset_radio_unit", "Resetting the radio unit remotely."),
    "interference": ("escalate",
                     "Interference comes from outside the network, so no cell setting removes it. "
                     "Raising a ticket for a spectrum scan."),
    "unknown": ("escalate", "This pattern matches no known fault. Handing it to an engineer."),
}


class Diagnoser(Protocol):
    def diagnose(self, z: np.ndarray, values: np.ndarray) -> Diagnosis:
        """z and values have shape (hours, kpis) for one cell."""


class RuleDiagnoser:
    """Deterministic, testable rules over KPI deviations."""

    def diagnose(self, z: np.ndarray, values: np.ndarray) -> Diagnosis:
        zm = dict(zip(KPIS, np.atleast_2d(z).mean(axis=0)))
        vm = dict(zip(KPIS, np.atleast_2d(values).mean(axis=0)))
        evidence = {f"z_{k}": round(float(v), 2) for k, v in zm.items()}

        if zm["throughput_mbps"] < -4 and zm["prb_util_pct"] < -3:
            cause = "sleeping_cell"
            why = (f"Load and throughput collapsed (load {vm['prb_util_pct']:.1f}%, z={zm['prb_util_pct']:+.1f}; "
                   f"throughput {vm['throughput_mbps']:.1f} Mbps, z={zm['throughput_mbps']:+.1f}) while dropped "
                   f"calls rose to {vm['drop_rate_pct']:.1f}%. The cell is on air but not serving: a sleeping cell.")
        elif zm["prb_util_pct"] > 3 and zm["throughput_mbps"] < -1.5:
            cause = "congestion"
            why = (f"Radio load is {vm['prb_util_pct']:.0f}%, far above normal for this hour "
                   f"(z={zm['prb_util_pct']:+.1f}), and throughput fell (z={zm['throughput_mbps']:+.1f}). "
                   "The cell is congested.")
        elif zm["ho_success_pct"] < -4 and abs(zm["rsrp_dbm"]) < 3:
            cause = "handover_misconfig"
            why = (f"Handover success fell to {vm['ho_success_pct']:.1f}% (z={zm['ho_success_pct']:+.1f}) "
                   "while signal and load look normal. Handover settings are likely wrong.")
        elif zm["rsrp_dbm"] < -3.5:
            cause = "antenna_tilt"
            why = (f"Signal strength fell (RSRP z={zm['rsrp_dbm']:+.1f}) together with signal quality "
                   f"(SINR z={zm['sinr_db']:+.1f}). Coverage shrank, which points to the antenna tilt.")
        elif zm["sinr_db"] < -3.5 and zm["rsrp_dbm"] > -2.5:
            cause = "interference"
            why = (f"Signal quality fell (SINR z={zm['sinr_db']:+.1f}) but signal strength is normal "
                   f"(RSRP z={zm['rsrp_dbm']:+.1f}). Something else is transmitting on the band.")
        else:
            cause = "unknown"
            worst = max(zm, key=lambda k: abs(zm[k]))
            why = f"The largest deviation is {worst} (z={zm[worst]:+.1f}), which fits no known fault."

        action, step = ACTIONS[cause]
        return Diagnosis(cause, action, f"{why} -> {step}", evidence)


class ModelDiagnoser:
    """A classifier over the same evidence (mean KPI z-scores), trained on labelled incidents.

    It abstains, and the agent escalates, when its top class is below `min_confidence`.
    A wrong automatic fix is worse than asking a person.
    """

    def __init__(self, model, classes: list[str], min_confidence: float = 0.7):
        self.model = model
        self.classes = list(classes)
        self.min_confidence = min_confidence

    @staticmethod
    def features(z: np.ndarray) -> np.ndarray:
        return np.atleast_2d(z).mean(axis=0)

    def diagnose(self, z: np.ndarray, values: np.ndarray) -> Diagnosis:
        x = self.features(z)
        proba = self.model.predict_proba(x[None])[0]
        best = int(np.argmax(proba))
        cause, confidence = self.classes[best], float(proba[best])
        evidence = {f"z_{k}": round(float(v), 2) for k, v in zip(KPIS, x)}
        evidence["confidence"] = round(confidence, 3)
        if confidence < self.min_confidence:
            return Diagnosis("unknown", "escalate",
                             f"The model's best guess is {cause} at {confidence:.0%} confidence, which is below "
                             f"the {self.min_confidence:.0%} needed to act. -> Handing it to an engineer.", evidence)
        action, step = ACTIONS[cause]
        return Diagnosis(cause, action, f"The model reads this as {cause} ({confidence:.0%} confidence). -> {step}",
                         evidence)
