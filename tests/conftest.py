import os

import pytest

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

from cellpulse.detector import AnomalyDetector  # noqa: E402
from cellpulse.network import HOURS_PER_DAY, Network  # noqa: E402

TRAIN_HOURS = 14 * HOURS_PER_DAY


@pytest.fixture(scope="session")
def fitted():
    net = Network(seed=2026)
    return net, AnomalyDetector().fit(net.history(0, TRAIN_HOURS), 0)
