"""The statistics sanity test (docs/collection-harness-spec.md, step 3 of mock-first development).

On exchangeable synthetic data, Learn-then-Test must violate its target no more often than
delta, within Monte-Carlo error. The plug-in rules must NOT: that is what shows the test has
the power to detect a broken guarantee, and that the whole point of R2 is real. If any of
this fails, do not trust a single number the replay code produces on real data.

Seeds are fixed, so outcomes are deterministic. The tolerance is three binomial standard
errors of the estimated violation rate.
"""

import numpy as np
import pytest

from study.replay.experiment import guarantee_experiment, k_budget_experiment
from study.replay.rules import EmpiricalRisk, IsotonicPlugIn, LearnThenTest, LearnThenTestBonferroni, grid_from_pilot
from study.synthetic import SyntheticSpec, draw_latents, generate, observe, shifted

DELTA, N_CAL, DRAWS = 0.10, 1000, 1000
TOLERANCE = 3 * np.sqrt(DELTA * (1 - DELTA) / DRAWS)
SPEC = SyntheticSpec()


@pytest.fixture(scope="module")
def world():
    rng = np.random.default_rng(2026)
    pilot = generate(5_000, SPEC, "bf16", rng)
    lat = draw_latents(50_000, SPEC, rng)
    return {
        "rng": rng,
        "grid": grid_from_pilot(pilot.score),
        "coarse_grid": grid_from_pilot(pilot.score, n=20),
        "cal_bf16": observe(lat, SPEC, "bf16", rng),
        "cal_int4": observe(lat, SPEC, "int4", rng),
        "test_bf16": generate(100_000, SPEC, "bf16", rng),
        "test_int4": generate(100_000, SPEC, "int4", rng),
    }


@pytest.mark.parametrize("alpha", [0.25, 0.30, 0.35])
def test_ltt_keeps_its_promise_when_data_is_exchangeable(world, alpha):
    r = guarantee_experiment(
        LearnThenTest(world["grid"]), world["cal_bf16"], world["test_bf16"], alpha, DELTA, N_CAL, DRAWS, world["rng"]
    )
    assert r.gvr <= DELTA + TOLERANCE
    assert r.mean_acceptance > 0.3, "a rule that accepts nothing keeps any promise; require real acceptance"


def test_bonferroni_variant_also_keeps_its_promise(world):
    r = guarantee_experiment(
        LearnThenTestBonferroni(world["coarse_grid"]),
        world["cal_bf16"],
        world["test_bf16"],
        0.30,
        DELTA,
        N_CAL,
        DRAWS,
        world["rng"],
    )
    assert r.gvr <= DELTA + TOLERANCE
    assert r.mean_acceptance > 0.3


@pytest.mark.parametrize("rule_cls", [EmpiricalRisk, IsotonicPlugIn])
def test_plug_in_rules_break_the_promise_on_exchangeable_data(world, rule_cls):
    r = guarantee_experiment(
        rule_cls(world["grid"]), world["cal_bf16"], world["test_bf16"], 0.30, DELTA, N_CAL, DRAWS, world["rng"]
    )
    assert r.gvr > 0.3, "the check cannot detect a violated guarantee"


def test_precision_mismatch_breaks_ltt_but_matched_precision_does_not(world):
    ltt = LearnThenTest(world["grid"])
    mismatched = guarantee_experiment(ltt, world["cal_bf16"], world["test_int4"], 0.30, DELTA, N_CAL, DRAWS, world["rng"])
    matched = guarantee_experiment(ltt, world["cal_int4"], world["test_int4"], 0.30, DELTA, N_CAL, DRAWS, world["rng"])
    assert mismatched.gvr > 0.5
    assert matched.gvr <= DELTA + TOLERANCE


def test_domain_shift_breaks_ltt(world):
    target = generate(100_000, shifted(SPEC, 0.3, 0.3), "bf16", world["rng"])
    r = guarantee_experiment(LearnThenTest(world["grid"]), world["cal_bf16"], target, 0.30, DELTA, N_CAL, DRAWS, world["rng"])
    assert r.gvr > 0.5 and r.excess_risk > 0.02


def test_target_only_recalibration_is_vacuous_without_labels_and_less_so_with_many(world):
    rng = world["rng"]
    tspec = shifted(SPEC, 0.3, 0.3)
    pool, target_test = generate(5_000, tspec, "bf16", rng), generate(100_000, tspec, "bf16", rng)
    ltt = LearnThenTest(world["grid"])

    def run(k):
        return k_budget_experiment(ltt, world["cal_bf16"], pool, target_test, 0.30, DELTA, k, N_CAL, 300, rng, "target_only")

    none, few, many = run(0), run(100), run(1000)
    assert none.frac_vacuous == 1.0
    assert many.frac_vacuous < few.frac_vacuous
    assert many.gvr_nonvacuous <= DELTA + 3 * np.sqrt(DELTA * (1 - DELTA) / 300) + 0.05  # certified draws keep the promise


def test_unweighted_pooling_with_a_large_source_sample_stays_violated(world):
    rng = world["rng"]
    tspec = shifted(SPEC, 0.3, 0.3)
    pool, target_test = generate(5_000, tspec, "bf16", rng), generate(100_000, tspec, "bf16", rng)
    r = k_budget_experiment(
        LearnThenTest(world["grid"]), world["cal_bf16"], pool, target_test, 0.30, DELTA, 250, N_CAL, 300, rng, "pooled"
    )
    assert r.gvr > 0.5
