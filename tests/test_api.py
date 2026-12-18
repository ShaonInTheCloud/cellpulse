import pytest
from fastapi.testclient import TestClient

from cellpulse import api
from cellpulse.diagnosis import RuleDiagnoser
from tests.conftest import TRAIN_HOURS


@pytest.fixture()
def client(fitted, monkeypatch):
    net, det = fitted
    monkeypatch.setattr(api, "models", lambda: (det, RuleDiagnoser()))
    return TestClient(api.app), net


def sample(net, cell, hour):
    return {"cell": cell, **net.observe(cell, hour)}


def test_health(client):
    c, _ = client
    assert c.get("/health").json()["status"] == "ok"


def test_score_flags_a_sleeping_cell(client):
    c, net = client
    hour = TRAIN_HOURS + 20
    normal = c.post("/score", json={"hour": hour, "samples": [sample(net, 0, hour)]}).json()
    assert normal["results"][0]["anomalous"] is False
    bad = {**sample(net, 0, hour), "prb_util_pct": 0.5, "throughput_mbps": 0.1, "drop_rate_pct": 14}
    flagged = c.post("/score", json={"hour": hour, "samples": [bad]}).json()
    assert flagged["results"][0]["anomalous"] is True


def test_diagnose(client):
    c, net = client
    hours = [TRAIN_HOURS + 20, TRAIN_HOURS + 21]
    samples = [{**sample(net, 0, h), "ho_success_pct": 86.0} for h in hours]
    out = c.post("/diagnose", json={"cell": 0, "hours": hours, "samples": samples}).json()
    assert out["cause"] == "handover_misconfig" and out["action"] == "restore_handover_params"


def test_rejects_unknown_cells_and_bad_input(client):
    c, net = client
    s = {**sample(net, 0, 5), "cell": 99}
    assert c.post("/score", json={"hour": 5, "samples": [s]}).status_code == 422
    assert c.post("/score", json={"hour": 5, "samples": []}).status_code == 422
    assert c.post("/diagnose", json={"cell": 0, "hours": [1, 2], "samples": [sample(net, 0, 1)]}).status_code == 422
