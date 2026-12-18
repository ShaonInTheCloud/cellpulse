"""Simulated mobile network: hourly KPIs per cell, with faults of known root cause.

Every value is generated from a seed keyed on (cell, hour), so the same hour always
reads the same, and a fault that the agent fixes stops from the next hour onwards.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

KPIS = ("rsrp_dbm", "sinr_db", "prb_util_pct", "throughput_mbps", "drop_rate_pct", "ho_success_pct")

KPI_LABELS = {
    "rsrp_dbm": "Signal strength (RSRP, dBm)",
    "sinr_db": "Signal quality (SINR, dB)",
    "prb_util_pct": "Radio load (PRB utilisation, %)",
    "throughput_mbps": "User throughput (Mbps)",
    "drop_rate_pct": "Dropped calls (%)",
    "ho_success_pct": "Handover success (%)",
}

FAULT_TYPES = ("antenna_tilt", "interference", "congestion", "sleeping_cell", "handover_misconfig")

# The configuration change that cures each fault. Anything else leaves it in place.
CURES = {
    "antenna_tilt": "reduce_downtilt",
    "congestion": "offload_to_neighbours",
    "handover_misconfig": "restore_handover_params",
    "sleeping_cell": "reset_radio_unit",
    "interference": None,  # external source: no setting on the cell removes it
}

HOURS_PER_DAY = 24


@dataclass
class Fault:
    cell: int
    kind: str
    start: int
    end: int  # first hour without the fault
    severity: float = 1.0  # 1.0 = a clear-cut fault; smaller values are subtler
    fixed_at: int | None = None

    def active(self, hour: int) -> bool:
        stop = self.end if self.fixed_at is None else min(self.end, self.fixed_at)
        return self.start <= hour < stop


@dataclass
class CellProfile:
    rsrp0: float
    sinr0: float
    load0: float
    peak_hour: float


@dataclass
class Network:
    """A cluster of cells with a diurnal traffic pattern and injectable faults."""

    seed: int = 2026
    n_cells: int = 12
    faults: list[Fault] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)

    def __post_init__(self):
        self.cells = []
        for cell in range(self.n_cells):
            rng = np.random.default_rng([self.seed, cell, 7919])
            self.cells.append(CellProfile(
                rsrp0=rng.uniform(-96, -80),
                sinr0=rng.uniform(10, 17),
                load0=rng.uniform(0.45, 0.78),
                peak_hour=rng.uniform(14, 19),
            ))

    # ------------------------------------------------------------------ faults
    def inject(self, cell: int, kind: str, start: int, duration: int, severity: float = 1.0) -> Fault:
        if kind not in FAULT_TYPES:
            raise ValueError(f"unknown fault type {kind!r}")
        if not 0 < severity <= 2:
            raise ValueError("severity must be in (0, 2]")
        fault = Fault(cell, kind, start, start + duration, severity)
        self.faults.append(fault)
        return fault

    def inject_random(self, n_faults: int, first_hour: int, last_hour: int, *,
                      severity: float = 1.0, rng_seed: int | None = None):
        """Spread faults of every type over distinct cells in [first_hour, last_hour)."""
        rng = np.random.default_rng([self.seed if rng_seed is None else rng_seed, 104729])
        cells = rng.permutation(self.n_cells)
        for i in range(n_faults):
            kind = FAULT_TYPES[i % len(FAULT_TYPES)]
            duration = int(rng.integers(10, 31))
            start = int(rng.integers(first_hour, max(first_hour + 1, last_hour - duration)))
            self.inject(int(cells[i % self.n_cells]), kind, start, duration, severity)
        return self.faults

    def active_fault(self, cell: int, hour: int) -> Fault | None:
        for fault in self.faults:
            if fault.cell == cell and fault.active(hour):
                return fault
        return None

    def apply_change(self, cell: int, change: str, hour: int) -> bool:
        """Apply a configuration change at the end of `hour`. Returns True if it cured the fault."""
        self.changes.append({"cell": cell, "change": change, "hour": hour})
        fault = self.active_fault(cell, hour)
        if fault is not None and CURES.get(fault.kind) == change:
            fault.fixed_at = hour + 1
            return True
        return False

    # -------------------------------------------------------------- telemetry
    def observe(self, cell: int, hour: int) -> dict[str, float]:
        p = self.cells[cell]
        rng = np.random.default_rng([self.seed, cell, hour])
        hod = hour % HOURS_PER_DAY
        diurnal = 0.2 + 0.8 * (0.5 + 0.5 * np.cos(2 * np.pi * (hod - p.peak_hour) / HOURS_PER_DAY))
        prb = float(np.clip(100 * p.load0 * diurnal + rng.normal(0, 3), 1, 100))
        rsrp = p.rsrp0 + rng.normal(0, 1.0)
        sinr = p.sinr0 - 0.02 * prb + rng.normal(0, 0.8)
        ho = 98.8 + rng.normal(0, 0.4)
        extra_drop = 0.0

        fault = self.active_fault(cell, hour)
        ramp = 1.0
        if fault is not None:
            ramp = (0.7 if hour == fault.start else 1.0) * fault.severity
            if fault.kind == "antenna_tilt":
                rsrp -= 9 * ramp
                sinr -= 4 * ramp
                extra_drop += 1.2 * ramp
            elif fault.kind == "interference":
                sinr -= 9 * ramp
                extra_drop += 1.5 * ramp
            elif fault.kind == "congestion":
                target = 97 + rng.normal(0, 1.2)
                prb = float(np.clip(prb + (target - prb) * min(1.0, ramp), 1, 100))
                extra_drop += 1.5 * ramp
            elif fault.kind == "handover_misconfig":
                ho -= 12 * ramp
                extra_drop += 1.0 * ramp

        throughput = max(0.0, (8 + 2.2 * sinr) * (1 - 0.6 * (prb / 100) ** 4) + rng.normal(0, 1.2))
        drop = 0.4 + 0.04 * max(0.0, prb - 80) + abs(rng.normal(0, 0.08)) + extra_drop

        if fault is not None and fault.kind == "sleeping_cell":
            # The cell still reports, but carries no traffic and drops what reaches it.
            keep = max(0.0, 1 - ramp)  # a partly sleeping cell still carries some traffic
            prb = float(prb * keep + rng.uniform(0, 1.5))
            throughput = float(throughput * keep + abs(rng.normal(0, 0.2)))
            drop += 12 * ramp

        return {
            "rsrp_dbm": float(rsrp),
            "sinr_db": float(sinr),
            "prb_util_pct": float(prb),
            "throughput_mbps": float(throughput),
            "drop_rate_pct": float(drop),
            "ho_success_pct": float(np.clip(ho, 0, 100)),
        }

    def observe_hour(self, hour: int) -> np.ndarray:
        """All cells for one hour, shape (n_cells, len(KPIS))."""
        return np.array([[self.observe(c, hour)[k] for k in KPIS] for c in range(self.n_cells)])

    def history(self, first_hour: int, last_hour: int) -> np.ndarray:
        """KPIs for [first_hour, last_hour), shape (hours, n_cells, len(KPIS))."""
        return np.stack([self.observe_hour(h) for h in range(first_hour, last_hour)])
