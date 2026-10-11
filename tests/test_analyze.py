import json

import numpy as np
import pytest

from study.analyze import (
    descriptive,
    ece,
    label_budget,
    load,
    main,
    precision_transfer,
    risk_coverage,
    subject_shift,
    three_way_split,
)
from study.collect import collect
from study.engines import MockEngine
from study.mmlu import shots_by_subject
from tests.conftest import make_items

SUBJECTS = ("college_physics", "high_school_us_history", "econometrics", "professional_accounting")


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("run")
    items = make_items(4000, subjects=SUBJECTS)
    shots = shots_by_subject(make_items(20, subjects=SUBJECTS, split="dev"), 5)
    for cfg in ("S_bf16", "S_4bit"):
        collect(MockEngine(cfg), items, shots, config_id=cfg, run_id="t", log_path=d / f"{cfg}.jsonl", progress=lambda _: None)
    return d


def test_ece_is_small_when_calibrated_and_equals_the_gap_when_overconfident():
    rng = np.random.default_rng(0)
    score = rng.uniform(0.25, 1.0, 40_000)
    assert ece(score, rng.random(40_000) < score) < 0.02
    assert ece(score, rng.random(40_000) < score - 0.15) == pytest.approx(0.15, abs=0.02)


def test_three_way_split_is_a_disjoint_partition():
    s = three_way_split(1000, seed=3)
    parts = [s.pilot, s.pool, s.test]
    assert sorted(np.concatenate(parts).tolist()) == list(range(1000))
    assert [len(p) for p in parts] == [200, 400, 400]
    assert np.array_equal(three_way_split(1000, seed=3).pool, s.pool) and not np.array_equal(
        three_way_split(1000, seed=4).pool, s.pool
    )
    sub = three_way_split(0, seed=0, indices=np.arange(100, 200))
    assert set(np.concatenate([sub.pilot, sub.pool, sub.test])) == set(range(100, 200))


def test_descriptive_shows_the_mock_story(run_dir):
    bf16, four = descriptive(load(run_dir, "S_bf16")), descriptive(load(run_dir, "S_4bit"))
    assert 0.4 < bf16["accuracy"] < 0.9 and bf16["overconfidence"] > 0.05 and bf16["auroc_msp"] > 0.6
    assert four["accuracy"] < bf16["accuracy"] and four["overconfidence"] > bf16["overconfidence"]
    assert four["valid_mass_min"] > 0.9


def test_risk_coverage_ends_at_full_coverage_and_falls_as_the_model_gets_pickier(run_dir):
    s = load(run_dir, "S_bf16")
    rc = risk_coverage(s, "msp")
    assert rc[-1]["coverage"] == 1.0 and rc[-1]["risk"] == pytest.approx(1 - s.accuracy)
    assert rc[0]["risk"] < rc[3]["risk"] < rc[-1]["risk"]


def test_precision_transfer_breaks_the_guarantee_when_precisions_differ(run_dir):
    rows = precision_transfer(
        load(run_dir, "S_bf16"), load(run_dir, "S_4bit"), "msp", [0.30], 0.10, n_cal=600, draws=120, seed=0, top_acceptance=0.3
    )
    assert len(rows) == 2 * 2 * 1 * 4
    ltt = {(r["calibrate"], r["deploy"]): r for r in rows if r["rule"] == "R2-ltt"}
    assert ltt[("S_bf16", "S_4bit")]["gvr"] > 0.5  # calibrated on BF16, deployed at 4-bit
    assert ltt[("S_4bit", "S_4bit")]["gvr"] <= 0.10 + 0.12  # matched precision keeps it (n=120 draws -> loose bound)
    plug = {(r["calibrate"], r["deploy"]): r for r in rows if r["rule"] == "plug-in-empirical"}
    assert plug[("S_bf16", "S_bf16")]["gvr"] > ltt[("S_bf16", "S_bf16")]["gvr"]


def test_precision_transfer_refuses_an_oversized_calibration_sample(run_dir):
    with pytest.raises(ValueError, match="calibration pool"):
        precision_transfer(load(run_dir, "S_bf16"), load(run_dir, "S_4bit"), "msp", [0.3], 0.1, n_cal=5000, draws=5)


def test_subject_shift_returns_both_conditions_with_the_right_test_sizes(run_dir):
    s = load(run_dir, "S_bf16")
    rows = subject_shift(
        s, "msp", ["humanities", "social_sciences", "other"], ["stem"], [0.30], 0.10, n_cal=400, draws=40, top_acceptance=0.3
    )
    assert {r["condition"] for r in rows} == {"no shift (source -> source)", "shift (source -> target)"}
    n_stem = int(np.sum(s.group == "stem"))
    assert {r["n_test"] for r in rows if r["condition"].startswith("shift")} == {n_stem}
    with pytest.raises(ValueError, match="overlap"):
        subject_shift(s, "msp", ["stem", "other"], ["stem"], [0.3], 0.1, 10, 5)


def test_label_budget_with_no_labels_and_target_only_certifies_nothing(run_dir):
    rows = label_budget(
        load(run_dir, "S_bf16"),
        "msp",
        ["humanities", "social_sciences", "other"],
        ["stem"],
        alpha=0.30,
        delta=0.10,
        n_cal=400,
        ks=(0, 50, 100000),
        draws=30,
        top_acceptance=0.3,
    )
    by = {(r["k"], r["variant"]): r for r in rows}
    assert by[(0, "target_only")]["frac_vacuous"] == 1.0
    assert all(r["k"] != 100000 for r in rows)  # budgets larger than the pool are skipped
    assert {r["variant"] for r in rows} == {"target_only", "pooled"}


def test_cli_prints_and_saves(run_dir, capsys):
    assert main(["describe", "--run-dir", str(run_dir), "--configs", "S_bf16", "S_4bit"]) == 0
    assert "keep" in capsys.readouterr().out
    assert (
        main(
            [
                "precision",
                "--run-dir",
                str(run_dir),
                "--ref",
                "S_bf16",
                "--dep",
                "S_4bit",
                "--alpha",
                "0.3",
                "--n-cal",
                "500",
                "--draws",
                "20",
                "--top-acceptance",
                "0.3",
            ]
        )
        == 0
    )
    saved = json.loads((run_dir / "analysis" / "precision_S_bf16_to_S_4bit_msp.json").read_text())
    assert len(saved) == 16 and {"gvr", "excess_risk", "rule"} <= set(saved[0])
