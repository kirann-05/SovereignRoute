import math

import numpy as np
import pytest

from study.records import LETTERS, McRecord
from study.signals import align, derive, letter_probs, signals_from_probs
from study.synthetic import ItemSet


def lp(*probs, mass=1.0):
    """letter_logprobs for the given four probabilities (scaled by `mass` to mimic invalid-token loss)."""
    return {letter: (math.log(p * mass) if p > 0 else -200.0) for letter, p in zip(LETTERS, probs, strict=True)}


def rec(item_id, probs, gold, config="S_4bit", mass=0.96, subject="econometrics", group="social_sciences"):
    logprobs = lp(*probs, mass=mass)
    return McRecord(
        run_id="r",
        config_id=config,
        dataset="mmlu",
        item_id=item_id,
        subject=subject,
        group=group,
        prompt_template_id="t",
        gold=gold,
        letter_logprobs=logprobs,
        valid_mass=sum(math.exp(v) for v in logprobs.values()),
        n_query_tokens=10,
        ts="t",
    )


def test_probs_are_renormalised_and_ignore_the_invalid_mass():
    a = letter_probs(lp(0.7, 0.2, 0.05, 0.05, mass=1.0))
    b = letter_probs(lp(0.7, 0.2, 0.05, 0.05, mass=0.3))
    assert a.sum() == pytest.approx(1.0) and np.allclose(a, b)


def test_uniform_distribution_has_no_confidence():
    msp, margin, ent = signals_from_probs(np.full(4, 0.25))
    assert (msp, margin, ent) == (pytest.approx(0.25), pytest.approx(0.0), pytest.approx(0.0))


def test_certain_distribution_has_full_confidence():
    msp, margin, ent = signals_from_probs(np.array([1.0, 0.0, 0.0, 0.0]))
    assert (msp, margin, ent) == (pytest.approx(1.0), pytest.approx(1.0), pytest.approx(1.0))


def test_known_distribution():
    p = np.array([0.1, 0.7, 0.2, 0.0])
    msp, margin, ent = signals_from_probs(p)
    entropy = -(0.1 * math.log(0.1) + 0.7 * math.log(0.7) + 0.2 * math.log(0.2))
    assert msp == pytest.approx(0.7) and margin == pytest.approx(0.5) and ent == pytest.approx(1 - entropy / math.log(4))


@pytest.mark.parametrize("probs", [(0.97, 0.01, 0.01, 0.01), (0.4, 0.3, 0.2, 0.1), (0.25, 0.25, 0.25, 0.25), (0.5, 0.5, 0, 0)])
def test_every_signal_stays_in_the_unit_interval(probs):
    assert all(0.0 <= s <= 1.0 for s in signals_from_probs(np.array(probs)))


def test_more_peaked_means_more_confident_on_every_signal():
    flat, peaked = np.array([0.4, 0.3, 0.2, 0.1]), np.array([0.8, 0.1, 0.05, 0.05])
    assert all(b > a for a, b in zip(signals_from_probs(flat), signals_from_probs(peaked), strict=True))


def test_derive_scores_correctness_from_the_argmax():
    s = derive([rec("a", (0.7, 0.1, 0.1, 0.1), "A"), rec("b", (0.1, 0.1, 0.7, 0.1), "A"), rec("c", (0.1, 0.1, 0.1, 0.7), "D")])
    assert s.correct.tolist() == [True, False, True] and s.accuracy == pytest.approx(2 / 3)
    assert len(s) == 3 and s.valid_mass == pytest.approx([0.96] * 3)


def test_derive_refuses_mixed_configs_and_duplicates():
    with pytest.raises(ValueError, match="one configuration"):
        derive([rec("a", (0.7, 0.1, 0.1, 0.1), "A"), rec("b", (0.7, 0.1, 0.1, 0.1), "A", config="L_4bit")])
    with pytest.raises(ValueError, match="duplicate"):
        derive([rec("a", (0.7, 0.1, 0.1, 0.1), "A"), rec("a", (0.7, 0.1, 0.1, 0.1), "A")])
    with pytest.raises(ValueError, match="no records"):
        derive([])


def test_itemset_is_the_bridge_to_the_replay_code():
    s = derive([rec("a", (0.7, 0.1, 0.1, 0.1), "A"), rec("b", (0.4, 0.3, 0.2, 0.1), "B")])
    items = s.itemset("msp")
    assert (
        isinstance(items, ItemSet)
        and items.score.tolist() == pytest.approx([0.7, 0.4])
        and items.correct.tolist() == [True, False]
    )
    with pytest.raises(ValueError, match="unknown signal"):
        s.itemset("vibes")


def test_align_keeps_common_items_in_one_order():
    a = derive([rec("c", (0.7, 0.1, 0.1, 0.1), "A"), rec("a", (0.7, 0.1, 0.1, 0.1), "A"), rec("b", (0.7, 0.1, 0.1, 0.1), "A")])
    b = derive(
        [
            rec("b", (0.1, 0.7, 0.1, 0.1), "B", config="S_bf16"),
            rec("c", (0.1, 0.7, 0.1, 0.1), "B", config="S_bf16"),
            rec("z", (0.1, 0.7, 0.1, 0.1), "B", config="S_bf16"),
        ]
    )
    x, y = align(a, b)
    assert x.item_id.tolist() == y.item_id.tolist() == ["b", "c"]
    assert x.config_id == "S_4bit" and y.config_id == "S_bf16"
