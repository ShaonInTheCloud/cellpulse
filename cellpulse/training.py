"""Build labelled incident data from the simulator and train the diagnosis model."""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import RandomForestClassifier

from .detector import AnomalyDetector
from .diagnosis import ModelDiagnoser
from .network import FAULT_TYPES, HOURS_PER_DAY, Network

TRAIN_DAYS = 14


def labelled_incidents(seeds, *, samples_per_seed: int = 40, severity=(0.2, 1.0), confirm_hours: int = 2):
    """Feature rows (mean z over the confirming hours) with the true fault type as label.

    Seeds here must not overlap the seeds used for evaluation.
    """
    X, y = [], []
    for seed in seeds:
        net = Network(seed=seed)
        detector = AnomalyDetector().fit(net.history(0, TRAIN_DAYS * HOURS_PER_DAY), 0)
        rng = np.random.default_rng([seed, 31337])
        for i in range(samples_per_seed):
            kind = FAULT_TYPES[i % len(FAULT_TYPES)]
            cell = int(rng.integers(net.n_cells))
            start = TRAIN_DAYS * HOURS_PER_DAY + int(rng.integers(0, 7 * HOURS_PER_DAY))
            sev = float(rng.uniform(*severity))
            net.faults = [net.inject(cell, kind, start, confirm_hours + 1, sev)]
            # Detection usually confirms one hour after the start; use the same window.
            window = range(start + 1, start + 1 + confirm_hours)
            z = np.array([detector.zscores(net.observe_hour(h), h)[cell] for h in window])
            X.append(ModelDiagnoser.features(z))
            y.append(kind)
        net.faults = []
    return np.array(X), np.array(y)


def train_diagnoser(seeds=range(1000, 1030), *, min_confidence: float = 0.7, random_state: int = 0):
    X, y = labelled_incidents(seeds)
    model = RandomForestClassifier(n_estimators=300, min_samples_leaf=2, random_state=random_state).fit(X, y)
    return ModelDiagnoser(model, list(model.classes_), min_confidence=min_confidence), (X, y)
