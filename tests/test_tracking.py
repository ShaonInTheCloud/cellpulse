import json

from cellpulse.cli import main


def test_train_promote_run_end_to_end(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("cellpulse.cli.benchmark", lambda d: {
        "wrong_actions": 0, "recall": 1.0, "precision": 1.0, "auto_fix_rate": 0.9, "diagnosis_accuracy": 0.9})
    uri = f"sqlite:///{tmp_path / 'm.db'}"
    assert main(["--tracking-uri", uri, "train", "--train-seeds", "2", "--cells", "6"]) == 0
    assert (tmp_path / "models" / "detector.pkl").exists()
    assert main(["--tracking-uri", uri, "promote", "--report", "promo.json"]) == 0
    assert json.loads((tmp_path / "promo.json").read_text())["promoted"] is True
    assert main(["--tracking-uri", uri, "run", "--diagnoser", "models:/cellpulse-diagnoser@champion",
                 "--faults", "3", "--cells", "6", "--no-plots", "--out", "out"]) == 0
    report = (tmp_path / "out" / "report.md").read_text()
    assert "Faults and what the agent did" in report
