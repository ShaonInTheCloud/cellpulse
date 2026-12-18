import numpy as np
import pytest

from cellpulse.detector import AnomalyDetector
from tests.conftest import TRAIN_HOURS


def test_quiet_week_raises_almost_no_flags(fitted):
    net, det = fitted
    flags = [det.score(net.observe_hour(h), h)[1] for h in range(TRAIN_HOURS, TRAIN_HOURS + 168)]
    assert np.mean(flags) < 0.005


@pytest.mark.parametrize("kind", ["antenna_tilt", "interference", "congestion", "sleeping_cell",
                                  "handover_misconfig"])
def test_every_fault_type_is_flagged(fitted, kind):
    net, det = fitted
    net.faults = []
    net.inject(4, kind, TRAIN_HOURS + 30, 6)
    try:
        flagged = [det.score(net.observe_hour(h), h)[1][4] for h in range(TRAIN_HOURS + 31, TRAIN_HOURS + 35)]
    finally:
        net.faults = []
    assert all(flagged)


def test_save_and_load(tmp_path, fitted):
    net, det = fitted
    path = det.save(tmp_path / "d.pkl")
    again = AnomalyDetector.load(path)
    values = net.observe_hour(TRAIN_HOURS + 3)
    np.testing.assert_allclose(det.score(values, TRAIN_HOURS + 3)[0], again.score(values, TRAIN_HOURS + 3)[0])


def test_needs_enough_history():
    with pytest.raises(ValueError):
        AnomalyDetector().fit(np.zeros((10, 3, 6)))
    with pytest.raises(RuntimeError):
        AnomalyDetector().zscores(np.zeros((3, 6)), 0)
