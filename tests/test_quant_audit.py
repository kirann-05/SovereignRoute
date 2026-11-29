import numpy as np
from scipy.special import logsumexp

from study.quant_audit import atc_estimate, audit_pair, kept_error, reuse_pair


def _logp(z):
    return z - logsumexp(z, axis=1, keepdims=True)


def _pair(n=600, seed=0):
    rng = np.random.default_rng(seed)
    gold = rng.integers(0, 4, n)
    z = rng.normal(size=(n, 4))
    z[np.arange(n), gold] += 1.5
    return _logp(z), gold


def test_atc_returns_source_accuracy_when_nothing_changes():
    rng = np.random.default_rng(1)
    score, correct = rng.random(500), rng.random(500) < 0.6
    assert abs(atc_estimate(score, correct, score) - correct.mean()) < 1e-9


def test_kept_error_keeps_the_most_confident_half():
    score = np.array([0.9, 0.8, 0.2, 0.1])
    correct = np.array([True, False, False, False])
    assert kept_error(score, correct) == 0.5


def test_identical_builds_are_not_testable_and_miss_nothing():
    lp, gold = _pair()
    res = audit_pair(lp, lp, gold, boot=200)
    assert res["true_change"] == 0 and not res["testable"] and not res["claim_a_replicates"]
    assert res["answer_agreement_all"] == 1.0 and res["kept_gap"] == 0


def test_a_worse_but_more_confident_build_is_missed():
    lp, gold = _pair(1500)
    rng = np.random.default_rng(2)
    low = lp.copy()
    hit = rng.random(len(gold)) < 0.12  # move the top answer away from the truth, then sharpen every output
    low[hit, gold[hit]] = low[hit].min(axis=1) - 1.0
    res = audit_pair(lp, _logp(low * 1.4), gold, boot=300)
    assert res["testable"] and res["true_change"] < 0
    assert res["estimators"]["doc_msp"]["misses"]


def test_reuse_control_matches_reverse_for_identical_builds():
    lp, gold = _pair(800)
    score, correct = np.exp(lp).max(1), lp.argmax(1) == gold
    rows = reuse_pair(score, correct, score, correct, alphas=(0.3,), reps=150, boot=0)
    assert rows[0]["reuse_violation"] == rows[0]["control_violation"] == rows[0]["reverse_violation"]
    assert rows[0]["control_violation"] <= 0.18 and not rows[0]["breaks"]
