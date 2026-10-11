from orchestration.calibrate import main
from orchestration.policy import PolicyRepository


def test_the_cli_writes_a_policy_the_service_can_load(mock_run_dir, tmp_path, capsys):
    out = tmp_path / "policies" / "p.json"
    assert main(["--run-dir", str(mock_run_dir), "--config", "S_4bit", "--alpha", "0.35", "--out", str(out)]) == 0
    policy = PolicyRepository(out).load()
    assert policy.rule == "R2-ltt" and policy.alpha == 0.35 and policy.threshold is not None and policy.calibrated
    text = capsys.readouterr().out
    assert "would keep" in text and "wrote" in text


def test_the_cli_says_so_when_no_threshold_can_be_certified(mock_run_dir, tmp_path, capsys):
    out = tmp_path / "p.json"
    assert main(["--run-dir", str(mock_run_dir), "--config", "S_4bit", "--alpha", "0.01", "--out", str(out)]) == 0
    assert PolicyRepository(out).load().threshold is None
    assert "escalate every query" in capsys.readouterr().out


def test_the_rule_and_signal_can_be_chosen(mock_run_dir, tmp_path):
    out = tmp_path / "p.json"
    main(
        [
            "--run-dir",
            str(mock_run_dir),
            "--config",
            "L_4bit",
            "--rule",
            "plug-in-empirical",
            "--signal",
            "margin",
            "--alpha",
            "0.2",
            "--out",
            str(out),
        ]
    )
    p = PolicyRepository(out).load()
    assert (p.rule, p.signal) == ("plug-in-empirical", "margin") and p.calibrated_on.endswith("L_4bit.jsonl")
