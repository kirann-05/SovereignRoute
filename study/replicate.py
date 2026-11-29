"""Precision reuse across model families: calibrate Learn-then-Test on the higher-precision build, deploy it on
the lower-precision one, for every model pair whose logs exist.

    uv run python -m study.replicate --run-dir runs/main

Rules fixed before the second family (Qwen 3.5) was collected, so they cannot be tuned to its result:
  * Targets alpha in {0.15, 0.20, 0.25, 0.30}, delta = 0.10, 300 calibration draws of n_cal items, seed 0.
  * A cell counts only if its control holds: LTT calibrated and tested on the deployed (lower-precision) build
    breaks the target in at most CONTROL_MAX of draws. Otherwise the test set cannot resolve that target for
    that model and the cell is reported as "control failed", not as a result.
  * Reuse "breaks" when its violation rate exceeds delta and exceeds the control's by at least MARGIN (set after
    the Llama results, before any Qwen data existed: a 0.11 against 0.02 cell is noise, not a break).
  * Explanation tested: reuse breaks when the deployed build is more over-confident (mean top probability minus
    accuracy) than the build the threshold was set on, i.e. delta_overconfidence > 0.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from study.analyze import descriptive, load, precision_transfer
from study.signals import align

PAIRS = (("S_bf16", "S_4bit", "Llama 3.2 3B"), ("L_8bit", "L_4bit", "Llama 3.1 8B"), ("Q_bf16", "Q_4bit", "Qwen 3.5 2B"))
ALPHAS = (0.15, 0.20, 0.25, 0.30)
DELTA, DRAWS, SEED, CONTROL_MAX, MARGIN = 0.10, 300, 0, 0.15, 0.10


def pair_rows(run_dir: Path, ref_id: str, dep_id: str, family: str, n_cal: int = 300) -> dict:
    ref, dep = align(load(run_dir, ref_id), load(run_dir, dep_id))
    d_ref, d_dep = descriptive(ref), descriptive(dep)
    rows = [r for r in precision_transfer(ref, dep, "msp", ALPHAS, DELTA, n_cal, DRAWS, SEED) if r["rule"] == "R2-ltt"]
    cell = {(r["calibrate"], r["deploy"], r["alpha"]): r for r in rows}
    out = []
    for a in ALPHAS:
        reuse, control, reverse = cell[(ref_id, dep_id, a)], cell[(dep_id, dep_id, a)], cell[(dep_id, ref_id, a)]
        valid = control["gvr"] <= CONTROL_MAX
        out.append({
            "alpha": a, "valid": valid,
            "reuse_violation": reuse["gvr"], "reuse_mean_error": reuse["mean_risk"], "reuse_kept": reuse["mean_acceptance"],
            "control_violation": control["gvr"], "control_mean_error": control["mean_risk"],
            "reverse_violation": reverse["gvr"],
            "breaks": valid and reuse["gvr"] > DELTA and reuse["gvr"] - control["gvr"] >= MARGIN,
        })  # fmt: skip
    return {
        "family": family, "reference": ref_id, "deployed": dep_id, "n_items": len(ref), "n_cal": n_cal,
        "accuracy": {ref_id: d_ref["accuracy"], dep_id: d_dep["accuracy"]},
        "overconfidence": {ref_id: d_ref["overconfidence"], dep_id: d_dep["overconfidence"]},
        "delta_overconfidence": d_dep["overconfidence"] - d_ref["overconfidence"],
        "ece": {ref_id: d_ref["ece_msp"], dep_id: d_dep["ece_msp"]},
        "auroc": {ref_id: d_ref["auroc_msp"], dep_id: d_dep["auroc_msp"]},
        "rows": out,
    }  # fmt: skip


def replication(run_dir: Path) -> dict:
    pairs = [
        pair_rows(run_dir, a, b, fam)
        for a, b, fam in PAIRS
        if (run_dir / f"{a}.jsonl").exists() and (run_dir / f"{b}.jsonl").exists()
    ]
    settings = {"alphas": ALPHAS, "delta": DELTA, "draws": DRAWS, "seed": SEED, "control_max": CONTROL_MAX, "margin": MARGIN}
    return {"settings": settings, "pairs": pairs}


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", type=Path, default=Path("runs/main"))
    a = ap.parse_args(argv)
    res = replication(a.run_dir)
    for p in res["pairs"]:
        acc = " / ".join(f"{k} {v:.3f}" for k, v in p["accuracy"].items())
        print(f"\n{p['family']}: {p['reference']} -> {p['deployed']}, n={p['n_items']}, accuracy {acc}, "
              f"over-confidence change {p['delta_overconfidence']:+.3f}")  # fmt: skip
        print(f"  {'alpha':>5} {'reuse broke':>11} {'reuse err':>9} {'control broke':>13} {'reverse broke':>13}  verdict")
        for r in p["rows"]:
            verdict = "control failed" if not r["valid"] else ("BREAKS" if r["breaks"] else "holds")
            print(f"  {r['alpha']:5.2f} {r['reuse_violation']:11.2f} {r['reuse_mean_error']:9.3f} "
                  f"{r['control_violation']:13.2f} {r['reverse_violation']:13.2f}  {verdict}")  # fmt: skip
    out = a.run_dir / "analysis"
    out.mkdir(exist_ok=True)
    (out / "replication.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
