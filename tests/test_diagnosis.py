import numpy as np
import pytest

from cellpulse.diagnosis import RuleDiagnoser
from cellpulse.network import KPIS
from cellpulse.training import train_diagnoser


def z_with(**kw):
    z = np.zeros((2, len(KPIS)))
    for k, v in kw.items():
        z[:, KPIS.index(k)] = v
    return z


VALUES = np.full((2, len(KPIS)), 50.0)


@pytest.mark.parametrize("z,cause,action", [
    (z_with(throughput_mbps=-12, prb_util_pct=-6, drop_rate_pct=40), "sleeping_cell", "reset_radio_unit"),
    (z_with(prb_util_pct=9, throughput_mbps=-5), "congestion", "offload_to_neighbours"),
    (z_with(ho_success_pct=-20), "handover_misconfig", "restore_handover_params"),
    (z_with(rsrp_dbm=-9, sinr_db=-5), "antenna_tilt", "reduce_downtilt"),
    (z_with(sinr_db=-10), "interference", "escalate"),
    (z_with(drop_rate_pct=8), "unknown", "escalate"),
])
def test_rules_map_fingerprints_to_causes(z, cause, action):
    d = RuleDiagnoser().diagnose(z, VALUES)
    assert (d.cause, d.action) == (cause, action)
    assert "->" in d.explanation


@pytest.fixture(scope="module")
def model():
    diagnoser, (X, y) = train_diagnoser(range(1000, 1006))
    return diagnoser


def test_model_learns_the_fingerprints(model):
    d = model.diagnose(z_with(rsrp_dbm=-9, sinr_db=-5, drop_rate_pct=30), VALUES)
    assert d.cause == "antenna_tilt"
    assert d.evidence["confidence"] >= model.min_confidence


def test_model_abstains_when_unsure(model):
    model_strict = type(model)(model.model, model.classes, min_confidence=1.01)
    d = model_strict.diagnose(z_with(rsrp_dbm=-9, sinr_db=-5), VALUES)
    assert (d.cause, d.action) == ("unknown", "escalate")
