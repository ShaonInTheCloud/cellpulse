"""REST API: score live KPIs and diagnose a cell, using the trained models.

    uvicorn cellpulse.api:app            # or: python -m cellpulse serve

Models load from CELLPULSE_MODELS (default ./models), written by `python -m cellpulse train`.
Set CELLPULSE_DIAGNOSER=rules to use the rule-based diagnoser instead of the model.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import __version__, tracking
from .detector import AnomalyDetector
from .diagnosis import RuleDiagnoser
from .network import KPIS

app = FastAPI(title="CellPulse", version=__version__,
              description="Anomaly detection and root-cause diagnosis for mobile network cells.")


class KpiSample(BaseModel):
    cell: int = Field(ge=0)
    rsrp_dbm: float
    sinr_db: float
    prb_util_pct: float = Field(ge=0, le=100)
    throughput_mbps: float = Field(ge=0)
    drop_rate_pct: float = Field(ge=0, le=100)
    ho_success_pct: float = Field(ge=0, le=100)

    def vector(self) -> list[float]:
        return [getattr(self, k) for k in KPIS]


class ScoreRequest(BaseModel):
    hour: int = Field(ge=0, description="hour index since the start of the training data")
    samples: list[KpiSample] = Field(min_length=1)


class DiagnoseRequest(BaseModel):
    cell: int = Field(ge=0)
    hours: list[int] = Field(min_length=1)
    samples: list[KpiSample] = Field(min_length=1)


@lru_cache(maxsize=1)
def models():
    root = Path(os.getenv("CELLPULSE_MODELS", "models"))
    try:
        detector: AnomalyDetector = tracking.load_local(root / "detector.pkl")
    except FileNotFoundError as error:
        raise HTTPException(503, "No trained detector found. Run `python -m cellpulse train` first.") from error
    if os.getenv("CELLPULSE_DIAGNOSER", "model") == "rules" or not (root / "diagnoser.pkl").exists():
        diagnoser = RuleDiagnoser()
    else:
        diagnoser = tracking.load_local(root / "diagnoser.pkl")
    return detector, diagnoser


def _check_cells(detector: AnomalyDetector, cells: list[int]):
    n = detector.median_.shape[0]
    bad = sorted({c for c in cells if c >= n})
    if bad:
        raise HTTPException(422, f"unknown cells {bad}; the detector knows cells 0-{n - 1}")


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.post("/score")
def score(req: ScoreRequest):
    detector, _ = models()
    _check_cells(detector, [s.cell for s in req.samples])
    z_all = []
    for s in req.samples:
        z = (np.array(s.vector()) - detector.median_[s.cell, req.hour % 24]) / detector.scale_[s.cell]
        z_all.append(z)
    z_all = np.array(z_all)
    scores = -detector.forest_.score_samples(z_all)
    worst = np.abs(z_all).max(axis=1)
    cfg = detector.config
    flagged = ((scores > detector.threshold_) & (worst >= cfg.min_abs_z)) | (worst >= cfg.hard_z)
    return {"hour": req.hour, "results": [
        {"cell": s.cell, "anomaly_score": round(float(sc), 4), "anomalous": bool(f),
         "z": {k: round(float(v), 2) for k, v in zip(KPIS, z)}}
        for s, sc, f, z in zip(req.samples, scores, flagged, z_all)
    ]}


@app.post("/diagnose")
def diagnose(req: DiagnoseRequest):
    detector, diagnoser = models()
    if len(req.hours) != len(req.samples):
        raise HTTPException(422, "hours and samples must have the same length")
    if any(s.cell != req.cell for s in req.samples):
        raise HTTPException(422, "every sample must belong to the requested cell")
    _check_cells(detector, [req.cell])
    values = np.array([s.vector() for s in req.samples])
    z = np.array([(v - detector.median_[req.cell, h % 24]) / detector.scale_[req.cell]
                  for v, h in zip(values, req.hours)])
    d = diagnoser.diagnose(z, values)
    return {"cell": req.cell, "cause": d.cause, "action": d.action, "explanation": d.explanation,
            "evidence": d.evidence}
