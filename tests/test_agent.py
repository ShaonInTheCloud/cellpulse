from cellpulse.agent import OperationsAgent
from cellpulse.benchmark import better, run_scenario
from cellpulse.diagnosis import Diagnosis, RuleDiagnoser
from cellpulse.evaluation import evaluate
from cellpulse.network import Network
from tests.conftest import TRAIN_HOURS


def run(net, det, diagnoser=None, hours=96):
    agent = OperationsAgent(net, det, diagnoser=diagnoser or RuleDiagnoser())
    agent.run(TRAIN_HOURS, TRAIN_HOURS + hours)
    return agent


def fresh(fitted):
    net, det = fitted
    return Network(seed=net.seed), det


def test_fixes_and_verifies_a_tilt_fault(fitted):
    net, det = fresh(fitted)
    fault = net.inject(5, "antenna_tilt", TRAIN_HOURS + 10, 40)
    agent = run(net, det)
    [inc] = agent.incidents
    assert inc.diagnosis.cause == "antenna_tilt" and inc.status == "resolved"
    assert fault.fixed_at is not None and fault.fixed_at < fault.end
    assert any("VERIFIED" in line for line in inc.log)


def test_escalates_interference_and_closes_when_it_clears(fitted):
    net, det = fresh(fitted)
    net.inject(5, "interference", TRAIN_HOURS + 10, 12)
    [inc] = run(net, det).incidents
    assert inc.diagnosis.action == "escalate" and inc.status == "closed"


class WrongDiagnoser:
    def diagnose(self, z, values):
        return Diagnosis("congestion", "offload_to_neighbours", "always congestion", {})


def test_escalates_when_the_fix_does_not_work(fitted):
    net, det = fresh(fitted)
    net.inject(5, "antenna_tilt", TRAIN_HOURS + 10, 30)
    [inc] = run(net, det, WrongDiagnoser()).incidents
    assert inc.status in ("escalated", "closed")
    assert any("Still anomalous" in line for line in inc.log)


def test_no_faults_no_incidents(fitted):
    net, det = fresh(fitted)
    assert run(net, det, hours=168).incidents == []


def test_evaluation_counts_hits_and_saved_hours(fitted):
    net, det = fresh(fitted)
    net.inject(1, "congestion", TRAIN_HOURS + 10, 20)
    net.inject(2, "interference", TRAIN_HOURS + 30, 10)
    agent = run(net, det)
    metrics, rows = evaluate(net.faults, agent.incidents)
    assert metrics["recall"] == 1 and metrics["precision"] == 1
    assert metrics["auto_fix_rate"] == 1 and metrics["fault_hours_saved"] > 10


def test_full_scenario_meets_the_bar():
    m = run_scenario(RuleDiagnoser(), seed=11, severity=1.0)
    assert m["recall"] >= 0.9 and m["precision"] >= 0.9 and m["wrong_actions"] == 0


def test_promotion_gate():
    good = {"wrong_actions": 0, "recall": 1.0, "precision": 1.0, "auto_fix_rate": 0.9, "diagnosis_accuracy": 0.9}
    assert better(good, None)[0]
    assert not better({**good, "wrong_actions": 3}, None)[0]
    assert not better(good, {**good, "auto_fix_rate": 0.95})[0]
    assert better({**good, "auto_fix_rate": 0.95}, good)[0]
