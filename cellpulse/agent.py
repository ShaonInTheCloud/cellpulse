"""The operations agent: watch every cell, open incidents, fix what it can, verify, escalate.

Hour by hour it scores each cell. Once a cell stays anomalous for `confirm_hours`
it opens an incident, diagnoses the cause, and either applies the matching
configuration change or escalates. A fix only counts once the cell has looked
normal for `verify_hours` in a row; if the anomaly persists, the agent escalates
instead of trying again blindly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .detector import AnomalyDetector
from .diagnosis import Diagnoser, Diagnosis, RuleDiagnoser
from .network import Network


@dataclass
class Incident:
    id: int
    cell: int
    first_flag_hour: int
    opened_at: int
    diagnosis: Diagnosis
    status: str = "open"  # verifying | resolved | escalated | closed
    fix_hour: int | None = None
    closed_at: int | None = None
    clean_streak: int = 0
    fail_streak: int = 0
    log: list[str] = field(default_factory=list)


@dataclass
class OperationsAgent:
    network: Network
    detector: AnomalyDetector
    diagnoser: Diagnoser = field(default_factory=RuleDiagnoser)
    verify_hours: int = 3
    incidents: list[Incident] = field(default_factory=list)
    timeline: list[dict] = field(default_factory=list)

    def __post_init__(self):
        n = self.network.n_cells
        self._streak = [0] * n
        self._buffer: list[list[tuple[np.ndarray, np.ndarray]]] = [[] for _ in range(n)]
        self._open: list[Incident | None] = [None] * n

    def log(self, hour: int, cell: int, message: str, incident: Incident | None = None):
        line = f"[hour {hour:>3}] cell {cell:>2}: {message}"
        self.timeline.append({"hour": hour, "cell": cell, "message": message,
                              "incident": incident.id if incident else None})
        if incident is not None:
            incident.log.append(line)
        print(line)

    def run(self, first_hour: int, last_hour: int) -> list[Incident]:
        confirm = self.detector.config.confirm_hours
        for hour in range(first_hour, last_hour):
            values = self.network.observe_hour(hour)
            _, flagged, z = self.detector.score(values, hour)
            for cell in range(self.network.n_cells):
                incident = self._open[cell]
                if incident is None:
                    if flagged[cell]:
                        self._streak[cell] += 1
                        self._buffer[cell].append((z[cell], values[cell]))
                    else:
                        self._streak[cell] = 0
                        self._buffer[cell].clear()
                    if self._streak[cell] >= confirm:
                        self._open_incident(cell, hour)
                else:
                    self._follow_up(incident, hour, bool(flagged[cell]))
        return self.incidents

    # ---------------------------------------------------------------- internals
    def _open_incident(self, cell: int, hour: int):
        zs = np.array([b[0] for b in self._buffer[cell]])
        vals = np.array([b[1] for b in self._buffer[cell]])
        diagnosis = self.diagnoser.diagnose(zs, vals)
        incident = Incident(
            id=len(self.incidents) + 1, cell=cell,
            first_flag_hour=hour - self._streak[cell] + 1, opened_at=hour, diagnosis=diagnosis,
        )
        self.incidents.append(incident)
        self._open[cell] = incident
        self._streak[cell] = 0
        self._buffer[cell].clear()
        self.log(hour, cell, f"INCIDENT #{incident.id} {diagnosis.cause.upper()}: {diagnosis.explanation}", incident)
        if diagnosis.action == "escalate":
            incident.status = "escalated"
            self.log(hour, cell, "ESCALATED to an engineer.", incident)
        else:
            self.network.apply_change(cell, diagnosis.action, hour)
            incident.status = "verifying"
            incident.fix_hour = hour
            self.log(hour, cell, f"Applied '{diagnosis.action}'. Verifying over the next "
                                 f"{self.verify_hours} hours.", incident)

    def _follow_up(self, incident: Incident, hour: int, flagged: bool):
        if flagged:
            incident.clean_streak = 0
            incident.fail_streak += 1
            # A single noisy hour is not proof that the fix failed; the same
            # confirmation rule that opened the incident decides.
            if incident.status == "verifying" and incident.fail_streak >= self.detector.config.confirm_hours:
                incident.status = "escalated"
                self.log(hour, incident.cell, "Still anomalous after the change, so the diagnosis or the fix "
                                              "was wrong. ESCALATED to an engineer.", incident)
            return
        incident.fail_streak = 0
        incident.clean_streak += 1
        if incident.clean_streak < self.verify_hours:
            return
        if incident.status == "verifying":
            incident.status = "resolved"
            self.log(hour, incident.cell, f"VERIFIED: normal for {self.verify_hours} hours. Incident "
                                          f"#{incident.id} resolved automatically.", incident)
        else:
            incident.status = "closed"
            self.log(hour, incident.cell, f"Back to normal. Incident #{incident.id} closed.", incident)
        incident.closed_at = hour
        self._open[incident.cell] = None
