"""The round 2 verdict code must not let one build, or too few cases, carry the claim."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("round2_score", Path(__file__).parents[1] / "scripts" / "round2" / "score.py")
score = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score)


def cell(build, errors, wrong):
    estimators = {
        name: {"predicted_change": e, "minus_truth_ci": ([0.01, 0.02] if e > 0 else [-0.02, -0.01]) if w else [-0.01, 0.01]}
        for name, e, w in zip(score.qa.PRIMARY, errors, wrong, strict=True)
    }
    return {"build": build, "true_change": 0.0, "estimators": estimators}


def test_one_build_cannot_carry_the_claim():
    cells = [cell("a", [-0.1] * 3, [True] * 3) for _ in range(2)]
    cells += [cell(b, [0.1] * 3, [True, False, False]) for b in ("b", "c", "d") for _ in range(2)]
    v = score.verdict(cells)
    assert v["wrong"] == [12, 24]
    assert v["d2_supported"] is False
    assert v["either_direction"] is False  # every pessimistic result comes from one build


def test_supported_when_it_survives_removing_any_build():
    cells = [cell(b, [0.1, -0.1, 0.1], [True] * 3) for b in "abcd"]
    v = score.verdict(cells)
    assert v["d2_supported"] is True and v["either_direction"] is True


def test_no_verdict_with_fewer_than_four_cases():
    v = score.verdict([cell("a", [0.1] * 3, [True] * 3)] * 3)
    assert v["d2_supported"] is None and v["either_direction"] is None
