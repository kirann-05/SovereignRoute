import json

import numpy as np
import pytest

from study.collect import collect
from study.compare import (
    ProbSet,
    cascade_rows,
    conformal_accept,
    conformal_tau,
    large_tier_rows,
    load_probs,
    main,
    precision_rows,
    shift_rows,
    throughput,
)
from study.engines import MockEngine
from study.mmlu import shots_by_subject
from tests.conftest import make_items

SUBJECTS = ("college_physics", "high_school_us_history", "econometrics", "professional_accounting")


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("run")
    items = make_items(3000, subjects=SUBJECTS)
    shots = shots_by_subject(make_items(20, subjects=SUBJECTS, split="dev"), 5)
    for cfg, n, seconds in (("S_bf16", 3000, 800.0), ("S_4bit", 3000, 600.0), ("L_4bit", 3000, 2000.0)):
        collect(
            MockEngine(cfg), items[:n], shots, config_id=cfg, run_id="t", log_path=d / f"{cfg}.jsonl", progress=lambda _: None
        )
        (d / f"manifest.{cfg}.json").write_text(json.dumps({"collection": {"items_new": n, "seconds": seconds}}))
    return d


def test_conformal_threshold_covers_the_gold_option_at_the_promised_rate():
    rng = np.random.default_rng(0)
    p_gold = rng.beta(2, 1, 20_000)
    for alpha in (0.1, 0.25, 0.3):
        tau = conformal_tau(p_gold[:500], alpha)
        assert np.mean(p_gold[500:] >= tau) >= 1 - alpha - 0.03  # coverage on fresh data


def test_conformal_accept_keeps_only_singleton_sets():
    s = ProbSet(
        item_id=np.array(["a", "b", "c"], dtype=object),
        group=np.array(["stem"] * 3, dtype=object),
        p1=np.array([0.9, 0.5, 0.2]),
        p2=np.array([0.05, 0.4, 0.2]),
        p_gold=np.array([0.9, 0.4, 0.2]),
        correct=np.array([True, False, True]),
    )
    assert conformal_accept(s, 0.3).tolist() == [True, False, False]  # two options above 0.3, then none
    assert conformal_accept(s, 0.45).tolist() == [True, True, False]


def test_load_probs_matches_the_logged_correctness(run_dir):
    s = load_probs(run_dir, "S_4bit")
    assert len(s) == 3000 and np.all(s.p1 >= s.p2) and np.all(s.p_gold <= s.p1 + 1e-12)
    assert np.array_equal(s.correct, np.isclose(s.p_gold, s.p1))


def test_certified_rule_keeps_its_promise_where_the_calibrate_once_baselines_are_scored(run_dir):
    full, quant = load_probs(run_dir, "S_bf16"), load_probs(run_dir, "S_4bit")
    rows = precision_rows(full, quant, [0.3], 0.1, 300, 100, 0)
    ours = [r for r in rows if r.method.startswith("Learn-then-Test")]
    assert len(rows) == 5 and len(ours) == 1
    assert ours[0].violation <= 0.15 and ours[0].mean_risk <= 0.3
    shift = shift_rows(quant, [0.3], 0.1, 300, 100, 50, 0)
    assert len(shift) == 5 and all(0 <= r.acceptance <= 1 for r in shift)


def test_cascade_compute_follows_measured_throughput(run_dir):
    assert throughput(run_dir, "S_4bit") == pytest.approx(5.0)
    rows = cascade_rows(run_dir, [0.3], 0.1, 0)
    always_large, always_small = rows[0], rows[1]
    assert always_large["compute"] == 1.0 and always_small["compute"] == pytest.approx((1 / 5.0) / (2000 / 3000))
    for r in rows[2:]:
        assert r["compute"] == pytest.approx(always_small["compute"] + (1 - r["kept"]))


def test_cli_writes_the_comparison_json(run_dir, capsys):
    assert main(["--run-dir", str(run_dir), "--alpha", "0.3", "--draws", "20", "--k", "50"]) == 0
    out = json.loads((run_dir / "analysis" / "comparison.json").read_text())
    assert {"settings", "guarantee", "cascade"} <= out.keys()
    assert "Learn-then-Test" in capsys.readouterr().out


def test_large_tier_rows_change_only_the_escalated_answers(run_dir, tmp_path):
    assert large_tier_rows(run_dir, [0.3], 0.1, 0) == []  # needs both 8B builds
    import shutil

    d = tmp_path / "run"
    shutil.copytree(run_dir, d)
    items = make_items(3000, subjects=SUBJECTS)
    shots = shots_by_subject(make_items(20, subjects=SUBJECTS, split="dev"), 5)
    collect(
        MockEngine("L_8bit"), items, shots, config_id="L_8bit", run_id="t", log_path=d / "L_8bit.jsonl", progress=lambda _: None
    )
    rows = large_tier_rows(d, [0.3], 0.1, 0, n_splits=5)
    first, second = rows
    assert (first["large"], second["large"]) == ("L_4bit", "L_8bit")
    assert first["kept"] == second["kept"] and first["kept_error"] == second["kept_error"]  # same 3B decisions
    assert first["gain_vs_first"] == 0 and first["splits_better"] == first["splits_worse"] == 0
    # compute against always-8B: the 3B always runs (600 s vs 2000 s for 3000 items), the 8B on what is escalated
    assert first["compute"] == pytest.approx(0.3 + (1 - first["kept"])) and second["compute"] is None
    assert second["splits_better"] + second["splits_worse"] <= 5
