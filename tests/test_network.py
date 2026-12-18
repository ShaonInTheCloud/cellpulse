import numpy as np
import pytest

from cellpulse.network import KPIS, Network


def test_observations_are_reproducible():
    a, b = Network(seed=5), Network(seed=5)
    assert a.observe(3, 100) == b.observe(3, 100)
    assert Network(seed=6).observe(3, 100) != a.observe(3, 100)


def test_daily_traffic_cycle():
    net = Network(seed=1)
    load = net.history(0, 48)[:, :, KPIS.index("prb_util_pct")].mean(axis=1)
    assert load.max() - load.min() > 20


@pytest.mark.parametrize("kind,kpi,sign", [
    ("antenna_tilt", "rsrp_dbm", -1),
    ("interference", "sinr_db", -1),
    ("congestion", "prb_util_pct", 1),
    ("sleeping_cell", "throughput_mbps", -1),
    ("handover_misconfig", "ho_success_pct", -1),
])
def test_each_fault_moves_its_kpi(kind, kpi, sign):
    clean = Network(seed=3).observe(2, 205)[kpi]
    net = Network(seed=3)
    net.inject(2, kind, 200, 10)
    assert sign * (net.observe(2, 205)[kpi] - clean) > 3


def test_only_the_right_change_cures_a_fault():
    net = Network(seed=3)
    fault = net.inject(2, "antenna_tilt", 200, 20)
    assert not net.apply_change(2, "offload_to_neighbours", 202)
    assert fault.active(204)
    assert net.apply_change(2, "reduce_downtilt", 203)
    assert not fault.active(204)


def test_interference_cannot_be_fixed_from_the_cell():
    net = Network(seed=3)
    net.inject(2, "interference", 200, 20)
    for change in ("reduce_downtilt", "offload_to_neighbours", "restore_handover_params", "reset_radio_unit"):
        assert not net.apply_change(2, change, 205)


def test_rejects_bad_faults():
    net = Network()
    with pytest.raises(ValueError):
        net.inject(0, "meteor", 0, 1)
    with pytest.raises(ValueError):
        net.inject(0, "congestion", 0, 1, severity=0)


def test_history_shape():
    assert Network(n_cells=4).history(0, 10).shape == (10, 4, len(KPIS))
    assert np.isfinite(Network().history(0, 30)).all()
