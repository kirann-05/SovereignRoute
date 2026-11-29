"""`--reuse` must compute claim C again, even when the output file already holds a result for the same questions."""

import json

import numpy as np

from study import quant_audit as qa


def test_reuse_flag_never_returns_the_saved_result(tmp_path, monkeypatch):
    run = tmp_path / "run"
    run.mkdir()
    for config in ("H", "L"):
        (run / f"manifest.{config}.json").write_text("{}")
    monkeypatch.setattr(qa, "CELLS", ((str(run), "H", "L", "m", "d", "confirmation"),))
    score = type("S", (), {"msp": np.zeros(4), "correct": np.ones(4, bool)})()
    monkeypatch.setattr(qa, "load_cell", lambda *a: (score, score, None, None, None))
    estimator = {"predicted_change": 0.0, "misses": False}
    audit = {"n": 4, "true_change": 0.0, "testable": False, "claim_a_replicates": False, "kept_gap": 0.0,
             "kept_gap_ci": [0.0, 0.0], "estimators": dict.fromkeys(qa.PRIMARY, estimator)}  # fmt: skip
    monkeypatch.setattr(qa, "audit_pair", lambda *a, **k: dict(audit))
    fresh = [{"alpha": 0.2, "reuse_violation": 0.5, "control_violation": 0.0, "reverse_violation": 0.0,
              "reuse_kept_error": 0.1, "valid": True, "breaks": True}]  # fmt: skip
    monkeypatch.setattr(qa, "reuse_pair", lambda *a: fresh)
    out = tmp_path / "out.json"
    saved = {"cells": [{"run_dir": str(run), "high": "H", "low": "L", "n": 4, "reuse": [{"stale": True}]}]}

    out.write_text(json.dumps(saved))
    assert qa.main(["--reuse", "--out", str(out)]) == 0
    assert json.loads(out.read_text())["cells"][0]["reuse"] == fresh

    out.write_text(json.dumps(saved))
    assert qa.main(["--out", str(out)]) == 0
    assert json.loads(out.read_text())["cells"][0]["reuse"] == [{"stale": True}]
