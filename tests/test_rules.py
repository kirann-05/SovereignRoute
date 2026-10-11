"""Unit tests for the deferral rules: hand-checkable cases, no simulation."""

import numpy as np
import pytest

from study.replay.rules import (
    EmpiricalRisk,
    FixedThreshold,
    IsotonicPlugIn,
    LearnThenTest,
    LearnThenTestBonferroni,
    _suffix_sums,
    _theta_from_scan,
    grid_from_pilot,
)


def test_suffix_sums_known_answer():
    score = np.array([0.1, 0.5, 0.9])
    loss = np.array([1.0, 0.0, 1.0])
    n, total = _suffix_sums(score, loss, np.array([0.05, 0.5, 0.95]))
    assert n.tolist() == [3, 2, 0]
    assert total.tolist() == [2.0, 1.0, 0.0]


def test_theta_from_scan():
    grid_desc = np.array([0.9, 0.7, 0.5])
    assert _theta_from_scan(grid_desc, np.array([True, True, False])) == 0.7
    assert _theta_from_scan(grid_desc, np.array([True, True, True])) == 0.5
    assert _theta_from_scan(grid_desc, np.array([False, True, True])) == np.inf


def test_scan_stops_at_first_failure_even_if_later_thresholds_pass():
    grid_desc = np.array([0.9, 0.7, 0.5])
    assert _theta_from_scan(grid_desc, np.array([True, False, True])) == 0.9


GRID = np.array([0.5, 0.9])


def test_ltt_certifies_when_binomial_tail_is_small():
    # 20 accepted points, 0 errors: P(Bin(20, .2) <= 0) = .8**20 = 0.0115 <= delta
    score, correct = np.full(20, 0.99), np.ones(20, dtype=bool)
    assert LearnThenTest(GRID).fit(score, correct, alpha=0.2, delta=0.1) == 0.5


def test_ltt_refuses_when_tail_is_too_large():
    # 2 errors in 20: P(Bin(20, .2) <= 2) = 0.206 > delta
    score, correct = np.full(20, 0.99), np.ones(20, dtype=bool)
    correct[:2] = False
    assert LearnThenTest(GRID).fit(score, correct, alpha=0.2, delta=0.1) == np.inf


def test_plug_in_accepts_what_ltt_refuses():
    # Same data: observed error rate 0.1 <= alpha, so the plug-in rule is happy; LTT is not.
    score, correct = np.full(20, 0.99), np.ones(20, dtype=bool)
    correct[:2] = False
    assert EmpiricalRisk(GRID).fit(score, correct, alpha=0.2, delta=0.1) == 0.5


@pytest.mark.parametrize("rule_cls", [EmpiricalRisk, IsotonicPlugIn, LearnThenTest, LearnThenTestBonferroni])
def test_empty_calibration_defers_everything(rule_cls):
    assert rule_cls(GRID).fit(np.array([]), np.array([], dtype=bool), 0.2, 0.1) == np.inf


def test_no_calibration_points_above_the_grid_defers_everything():
    # Every rule needs evidence at the first threshold; absence of data is not evidence of safety.
    score, correct = np.full(50, 0.2), np.ones(50, dtype=bool)
    for rule in (EmpiricalRisk(GRID), IsotonicPlugIn(GRID), LearnThenTest(GRID), LearnThenTestBonferroni(GRID)):
        assert rule.fit(score, correct, 0.2, 0.1) == np.inf


def test_fixed_threshold_ignores_data():
    assert FixedThreshold(0.8).fit(np.array([]), np.array([], dtype=bool), 0.2, 0.1) == 0.8


def test_ltt_is_never_less_conservative_than_plug_in():
    # With delta <= 0.5, rejecting H (risk > alpha) requires observed errors < n * alpha, so the
    # LTT-certified prefix is contained in the plug-in prefix: theta_ltt >= theta_plugin.
    rng = np.random.default_rng(0)
    grid = grid_from_pilot(rng.beta(5, 2, 5000), top_acceptance=0.1)
    for _ in range(200):
        n = int(rng.integers(30, 1500))
        score = rng.beta(5, 2, n)
        correct = rng.random(n) < score
        a = float(rng.uniform(0.1, 0.4))
        assert LearnThenTest(grid).fit(score, correct, a, 0.1) >= EmpiricalRisk(grid).fit(score, correct, a, 0.1)


def test_grid_from_pilot_is_ascending_and_spans_the_requested_acceptance_range():
    pilot = np.random.default_rng(1).random(10_000)
    g = grid_from_pilot(pilot, top_acceptance=0.1, bottom_acceptance=0.9, n=50)
    assert np.all(np.diff(g) > 0)
    assert (pilot >= g[-1]).mean() == pytest.approx(0.10, abs=0.01)
    assert (pilot >= g[0]).mean() == pytest.approx(0.90, abs=0.01)
