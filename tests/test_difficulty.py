import json

import numpy as np
import pytest

from study.collect import collect
from study.difficulty import (
    FEATURES,
    features,
    learning_curve,
    load_dataset,
    main,
    split,
    subject_accuracy,
    train_and_evaluate,
)
from study.engines import MockEngine
from study.mmlu import shots_by_subject
from tests.conftest import make_items

SUBJECTS = ("college_physics", "high_school_us_history", "econometrics", "professional_accounting")


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("run")
    items = make_items(1200, subjects=SUBJECTS)
    shots = shots_by_subject(make_items(20, subjects=SUBJECTS, split="dev"), 5)
    collect(
        MockEngine("S_4bit"), items, shots, config_id="S_4bit", run_id="t", log_path=d / "S_4bit.jsonl", progress=lambda _: None
    )
    return d


def test_split_is_a_disjoint_partition():
    train, test = split(100, 0.3, seed=1)
    assert len(train) == 70 and len(test) == 30 and not set(train) & set(test)
    assert sorted(np.concatenate([train, test]).tolist()) == list(range(100))


def test_subject_accuracy_uses_training_labels_only(run_dir):
    d = load_dataset(run_dir, "S_4bit")
    train, test = split(len(d), 0.3, seed=0)
    before = subject_accuracy(d, train)
    flipped = d.__class__(**{**d.__dict__, "correct": np.where(np.isin(np.arange(len(d)), test), ~d.correct, d.correct)})
    assert np.allclose(subject_accuracy(flipped, train), before)  # changing test labels changes nothing
    assert features(d, train).shape == (len(d), len(FEATURES))


def test_training_produces_valid_held_out_scores(run_dir):
    d = load_dataset(run_dir, "S_4bit")
    res = train_and_evaluate(d, seed=0)
    assert res["n_train"] + res["n_test"] == len(d)
    assert set(res["auroc"]) == {"Top probability (no training)", "Logistic regression", "Gradient boosting"}
    assert all(0.5 < v <= 1.0 for v in res["auroc"].values())  # every signal ranks better than chance on the mock
    assert all(len(p) == res["n_test"] for p in res["scores"].values())


def test_learning_curve_reports_each_size(run_dir):
    d = load_dataset(run_dir, "S_4bit")
    rows = learning_curve(d, (100, 400), repeats=3)
    assert [r["n_train"] for r in rows] == [100, 400]
    assert all(0 < r["auroc_sd"] < 0.2 and 0.5 < r["baseline_mean"] <= 1 for r in rows)


def test_cli_writes_the_results(run_dir, capsys):
    assert main(["--run-dir", str(run_dir), "--config", "S_4bit"]) == 0
    out = json.loads((run_dir / "analysis" / "difficulty_S_4bit.json").read_text())
    assert out["n_train"] + out["n_test"] == 1200 and len(out["learning_curve"]) == 5
    assert "held-out AUROC" in capsys.readouterr().out
