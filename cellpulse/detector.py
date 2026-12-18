"""Anomaly detector: a per-cell, per-hour baseline plus an Isolation Forest.

Raw KPIs swing with the daily traffic cycle, so the detector first learns what each
cell normally looks like at each hour of the day. It then scores how far an hour sits
from that baseline (robust z-scores), and an Isolation Forest decides whether that
combination of deviations is unusual. The z-scores are kept, because they are also
what the diagnosis reads.
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest

from .network import HOURS_PER_DAY, KPIS

MAD_TO_SD = 1.4826


@dataclass
class DetectorConfig:
    n_estimators: int = 200
    train_quantile: float = 0.002  # share of training hours allowed above the threshold
    min_abs_z: float = 4.0  # at least one KPI must sit this far from its baseline
    hard_z: float = 9.0  # any single KPI this far from its baseline is anomalous on its own
    confirm_hours: int = 2  # consecutive anomalous hours before an incident opens
    random_state: int = 0


@dataclass
class AnomalyDetector:
    config: DetectorConfig = field(default_factory=DetectorConfig)
    median_: np.ndarray | None = None  # (cells, 24, kpis)
    scale_: np.ndarray | None = None  # (cells, kpis)
    forest_: IsolationForest | None = None
    threshold_: float | None = None
    first_hour_: int = 0

    # ----------------------------------------------------------------- training
    def fit(self, history: np.ndarray, first_hour: int = 0) -> AnomalyDetector:
        """Learn from fault-free history of shape (hours, cells, kpis)."""
        hours, cells, kpis = history.shape
        if kpis != len(KPIS):
            raise ValueError(f"expected {len(KPIS)} KPIs, got {kpis}")
        if hours < 2 * HOURS_PER_DAY:
            raise ValueError("need at least two days of history to learn a daily baseline")
        self.first_hour_ = first_hour
        hod = (np.arange(hours) + first_hour) % HOURS_PER_DAY
        self.median_ = np.stack(
            [np.median(history[hod == h], axis=0) for h in range(HOURS_PER_DAY)], axis=1,
        )
        residual = history - self.median_[:, hod, :].transpose(1, 0, 2)
        mad = np.median(np.abs(residual - np.median(residual, axis=0)), axis=0)
        self.scale_ = np.maximum(MAD_TO_SD * mad, 1e-3)

        z = self._z(history, first_hour).reshape(-1, kpis)
        self.forest_ = IsolationForest(
            n_estimators=self.config.n_estimators, random_state=self.config.random_state,
        ).fit(z)
        scores = -self.forest_.score_samples(z)  # higher = more unusual
        self.threshold_ = float(np.quantile(scores, 1 - self.config.train_quantile))
        return self

    # ------------------------------------------------------------------ scoring
    def zscores(self, values: np.ndarray, first_hour: int) -> np.ndarray:
        """Robust z-scores for values of shape (hours, cells, kpis) or (cells, kpis)."""
        self._check_fitted()
        return self._z(values, first_hour)

    def _z(self, values: np.ndarray, first_hour: int) -> np.ndarray:
        single = values.ndim == 2
        values = values[None] if single else values
        hod = (np.arange(values.shape[0]) + first_hour) % HOURS_PER_DAY
        baseline = self.median_[:, hod, :].transpose(1, 0, 2)
        z = (values - baseline) / self.scale_
        return z[0] if single else z

    def score(self, values: np.ndarray, hour: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Score one hour for every cell: (anomaly score, is_anomalous, z-scores)."""
        z = self.zscores(values, hour)
        scores = -self.forest_.score_samples(z)
        worst = np.abs(z).max(axis=1)
        # The forest catches unusual combinations of moderate deviations. Its score
        # saturates for points far outside the training data, so a gross deviation in
        # any single KPI is flagged on its own.
        flagged = ((scores > self.threshold_) & (worst >= self.config.min_abs_z)) | (worst >= self.config.hard_z)
        return scores, flagged, z

    # ------------------------------------------------------------ persistence
    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as fh:
            pickle.dump(self, fh)
        return path

    @staticmethod
    def load(path: str | Path) -> AnomalyDetector:
        with Path(path).open("rb") as fh:
            return pickle.load(fh)  # noqa: S301 - only load detectors this project wrote

    def _check_fitted(self):
        if self.median_ is None or self.forest_ is None:
            raise RuntimeError("detector is not fitted; call fit() first")
