import pytest

from orchestration.policy import RULES, DeferralPolicy, PolicyRepository, calibrate, default_policy
from study.analyze import load


def policy(threshold, **over):
    base = dict(
        rule="R2-ltt",
        signal="msp",
        threshold=threshold,
        alpha=0.3,
        delta=0.1,
        n_calibration=100,
        calibrated_on="x",
        created="2026-10-12T00:00:00+00:00",
        calibrated=True,
    )
    base.update(over)
    return DeferralPolicy(**base)


def test_the_default_policy_is_labelled_uncalibrated():
    p = default_policy()
    assert p.calibrated is False and p.alpha is None and p.delta is None and p.n_calibration == 0
    assert p.accepts(0.95) and not p.accepts(0.5)


def test_acceptance_is_at_or_above_the_threshold():
    p = policy(0.8)
    assert p.accepts(0.8) and p.accepts(0.81) and not p.accepts(0.7999)


def test_a_policy_with_no_threshold_accepts_nothing():
    assert not policy(None).accepts(1.0)


def test_repository_round_trip_and_missing_file(tmp_path):
    repo = PolicyRepository(tmp_path / "sub" / "p.json")
    with pytest.raises(FileNotFoundError, match="policy file not found"):
        repo.load()
    repo.save(policy(0.77))
    assert repo.load() == policy(0.77) and not list(tmp_path.rglob("*.tmp"))


def test_calibration_produces_a_provenance_stamped_policy(mock_run_dir):
    s = load(mock_run_dir, "S_4bit")
    p = calibrate(s, "R2-ltt", "msp", alpha=0.35, delta=0.1, source="runs/x/S_4bit.jsonl")
    assert p.threshold is not None and 0.25 < p.threshold <= 1.0
    assert (p.rule, p.signal, p.alpha, p.delta, p.calibrated, p.calibrated_on) == (
        "R2-ltt",
        "msp",
        0.35,
        0.1,
        True,
        "runs/x/S_4bit.jsonl",
    )
    assert p.n_calibration == len(s) - round(0.2 * len(s))


def test_calibration_is_deterministic_in_the_seed(mock_run_dir):
    s = load(mock_run_dir, "S_4bit")
    a, b = (calibrate(s, "R2-ltt", "msp", 0.35, 0.1, source="s", seed=3).threshold for _ in range(2))
    assert a == b


def test_an_unreachable_target_fails_safe_by_accepting_nothing(mock_run_dir):
    p = calibrate(load(mock_run_dir, "S_4bit"), "R2-ltt", "msp", alpha=0.01, delta=0.1, source="s")
    assert p.threshold is None and not p.accepts(1.0)


def test_the_certified_rule_is_more_conservative_than_the_plug_in(mock_run_dir):
    s = load(mock_run_dir, "S_4bit")
    plug = calibrate(s, "plug-in-empirical", "msp", 0.3, 0.1, source="s").threshold
    ltt = calibrate(s, "R2-ltt", "msp", 0.3, 0.1, source="s").threshold
    assert ltt is None or (plug is not None and ltt >= plug)


def test_the_fixed_rule_is_not_called_calibrated(mock_run_dir):
    p = calibrate(load(mock_run_dir, "S_4bit"), "R0-fixed", "msp", 0.3, 0.1, source="s", fixed_threshold=0.85)
    assert p.threshold == 0.85 and p.calibrated is False


@pytest.mark.parametrize("rule", RULES)
def test_every_rule_runs(mock_run_dir, rule):
    p = calibrate(load(mock_run_dir, "S_4bit"), rule, "margin", 0.35, 0.1, source="s")
    assert p.rule == rule and p.signal == "margin"


@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(rule="magic"), "unknown rule"),
        (dict(signal="vibes"), "unknown signal"),
        (dict(alpha=0.0), "strictly between"),
        (dict(delta=1.0), "strictly between"),
    ],
)
def test_bad_arguments_are_rejected(mock_run_dir, kwargs, message):
    args = dict(rule="R2-ltt", signal="msp", alpha=0.3, delta=0.1) | kwargs
    with pytest.raises(ValueError, match=message):
        calibrate(load(mock_run_dir, "S_4bit"), args.pop("rule"), args.pop("signal"), source="s", **args)


def test_calibrating_on_a_handful_of_items_is_refused(mock_run_dir):
    s = load(mock_run_dir, "S_4bit")
    tiny = s.select(s.correct.nonzero()[0][:10])
    with pytest.raises(ValueError, match="so few"):
        calibrate(tiny, "R2-ltt", "msp", 0.3, 0.1, source="s")
