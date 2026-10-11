"""The synthetic generator must reproduce the qualitative story it is used to test."""

import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from study.synthetic import SyntheticSpec, draw_latents, generate, observe, shifted

SPEC = SyntheticSpec()


def test_same_seed_same_data():
    a = generate(1000, SPEC, "bf16", np.random.default_rng(3))
    b = generate(1000, SPEC, "bf16", np.random.default_rng(3))
    assert np.array_equal(a.score, b.score) and np.array_equal(a.correct, b.correct)


def test_unknown_precision_is_rejected():
    with pytest.raises(ValueError):
        generate(10, SPEC, "int3", np.random.default_rng(0))


def test_int4_is_less_accurate_and_more_overconfident_but_ranks_about_as_well():
    rng = np.random.default_rng(5)
    lat = draw_latents(100_000, SPEC, rng)
    bf16, int4 = observe(lat, SPEC, "bf16", rng), observe(lat, SPEC, "int4", rng)
    assert int4.correct.mean() < bf16.correct.mean() - 0.03
    assert int4.score.mean() > bf16.score.mean() + 0.03
    assert abs(roc_auc_score(int4.correct, int4.score) - roc_auc_score(bf16.correct, bf16.score)) < 0.03


def test_precisions_share_the_same_items():
    rng = np.random.default_rng(6)
    lat = draw_latents(50_000, SPEC, rng)
    bf16, int4 = observe(lat, SPEC, "bf16", rng), observe(lat, SPEC, "int4", rng)
    # int4 can only lose correct answers relative to bf16, never gain them
    assert not np.any(int4.correct & ~bf16.correct)


def test_shift_makes_queries_harder():
    rng = np.random.default_rng(7)
    src = generate(50_000, SPEC, "bf16", rng)
    tgt = generate(50_000, shifted(SPEC, hardness=0.5, extra_bias=0.5), "bf16", rng)
    assert tgt.correct.mean() < src.correct.mean() - 0.05
    assert tgt.score.mean() > src.score.mean() - 0.05  # but not correspondingly less confident
