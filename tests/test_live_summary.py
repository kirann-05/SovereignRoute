import json

import pytest

from evaluation.live_summary import summarize, wilson


def test_wilson_matches_a_known_interval_and_handles_the_edges():
    lo, hi = wilson(55, 576)
    assert lo == pytest.approx(0.0741, abs=1e-3) and hi == pytest.approx(0.1222, abs=1e-3)
    assert wilson(0, 0) is None
    assert wilson(0, 10)[0] == 0.0 and wilson(10, 10)[1] == 1.0


def test_summary_counts_kept_and_escalated_answers(tmp_path):
    rows = [
        {"gold": "A", "answer": "A", "escalated": False, "small_answer": "A", "large_answer": None},
        {"gold": "B", "answer": "C", "escalated": False, "small_answer": "C", "large_answer": None},
        {"gold": "C", "answer": "C", "escalated": True, "small_answer": "D", "large_answer": "C"},
        {"gold": "D", "error": True},
    ]
    path = tmp_path / "q.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    s = summarize(path)
    assert s["questions"] == 4 and s["errors"] == 1
    assert s["accuracy"]["k"] == 2 and s["accuracy"]["n"] == 3
    assert (s["kept_error"]["k"], s["kept_error"]["n"]) == (1, 2)
    assert s["small_alone_accuracy"]["k"] == 1 and s["large_accuracy_on_escalated"]["rate"] == 1.0
