"""Score round 2 by docs/study/preregistration_round2_2026-11-29.md. No model needed.

uv run python scripts/round2/score.py              # writes runs/main/analysis/round2.json
uv run python scripts/round2/score.py --dry-run    # checks the verdict code on round 1's four new cases
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from study import quant_audit as qa  # noqa: E402

BUILDS = (("S_q3", "S_bf16"), ("S_mix46", "S_bf16"), ("Q_q3", "Q_bf16"), ("Q_mix46", "Q_bf16"))
RUNS = (("main", "MMLU"), ("arc", "ARC"))
ROUND2 = [(run, data, high, low) for low, high in BUILDS for run, data in RUNS]
DRY = [("main", "MMLU", "S_bf16", "S_mix36"), ("arc", "ARC", "S_bf16", "S_4bit"),
       ("arc", "ARC", "Q_bf16", "Q_4bit"), ("arc", "ARC", "S_bf16", "S_mix36")]  # fmt: skip


def verdict(cells: list[dict]) -> dict:
    """cells: [{"build", "true_change", "estimators"}]. Applies the primary verdict rules."""
    results = []
    for c in cells:
        for name in qa.PRIMARY:
            e = c["estimators"][name]
            low, high = e["minus_truth_ci"]
            results.append(
                {
                    "build": c["build"],
                    "estimator": name,
                    "wrong": low > 0 or high < 0,
                    "error": e["predicted_change"] - c["true_change"],
                }  # fmt: skip
            )

    def share(rows):
        return [sum(r["wrong"] for r in rows), len(rows)]

    builds = sorted({r["build"] for r in results})
    without = {b: share([r for r in results if r["build"] != b]) for b in builds}
    overall = share(results)
    supported = 2 * overall[0] > overall[1] and all(2 * w > n for w, n in without.values())
    directions = {}
    for label, sign in (("too_optimistic", 1), ("too_pessimistic", -1)):
        rows = [r for r in results if r["wrong"] and sign * r["error"] > 0]
        directions[label] = {"results": len(rows), "builds": len({r["build"] for r in rows})}
    enough = len(cells) >= 4
    return {
        "cases": len(cells),
        "wrong": overall,
        "wrong_without_each_build": without,
        "directions": directions,
        "d2_supported": bool(supported) if enough else None,
        "either_direction": bool(all(d["results"] >= 3 and d["builds"] >= 2 for d in directions.values())) if enough else None,
    }


def bonferroni_count(cells: list[tuple], total: int, boot: int = 10_000, seed: int = 0) -> int:
    count = 0
    for lp_h, lp_l, gold in cells:
        ph, pl = np.exp(lp_h), np.exp(lp_l)
        ch, cl = lp_h.argmax(1) == gold, lp_l.argmax(1) == gold
        t = qa.fit_temperature(lp_h, gold)
        th, tl = qa._temper(lp_h, t), qa._temper(lp_l, t)
        rng = np.random.default_rng(seed)
        diff = np.empty((boot, len(qa.PRIMARY)))
        for b in range(boot):
            i = rng.integers(0, len(gold), len(gold))
            est = qa.estimates(ph[i], pl[i], th[i], tl[i], ch[i])
            diff[b] = [est[k] - (cl[i].mean() - ch[i].mean()) for k in qa.PRIMARY]
        low, high = np.quantile(diff, [0.025 / total, 1 - 0.025 / total], axis=0)
        count += int(((low > 0) | (high < 0)).sum())
    return count


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", type=Path, default=ROOT / "runs" / "main" / "analysis" / "round2.json")
    a = ap.parse_args(argv)
    cells, arrays, not_run = [], [], []
    for run, data, high, low in DRY if a.dry_run else ROUND2:
        run_dir = ROOT / "runs" / run
        if not (run_dir / f"manifest.{low}.json").exists():  # written only when a collection finishes
            not_run.append(f"{low} on {data}")
            continue
        sh, sl, lp_h, lp_l, gold = qa.load_cell(run_dir, high, low)
        cell = {"build": low, "dataset": data, **qa.audit_pair(lp_h, lp_l, gold)}
        if not a.dry_run:
            cell["reuse"] = qa.reuse_pair(sh.msp, sh.correct, sl.msp, sl.correct)
        cells.append(cell)
        arrays.append((lp_h, lp_l, gold))
        e = cell["estimators"]
        print(f"{low:8} {data:4} true {100 * cell['true_change']:+5.1f}  " + "  ".join(
            f"{k} {100 * v['predicted_change']:+5.1f}" for k, v in e.items()))  # fmt: skip
        for r in cell.get("reuse") or []:
            outcome = "control failed" if not r["valid"] else "BREAKS" if r["breaks"] else "does not meet the break rule"
            print(f"    alpha {r['alpha']:.2f} reuse miss {r['reuse_violation']:.2f}"
                  f" recalibrated {r['control_violation']:.2f} {outcome}")  # fmt: skip
    out = {"not_run": not_run, "cells": cells}
    if cells:
        out["verdict"] = verdict(cells)
        out["verdict"]["bonferroni_wrong"] = bonferroni_count(arrays, out["verdict"]["wrong"][1])
        names = list(cells[0]["estimators"])
        mae = {k: float(np.mean([abs(c["estimators"][k]["predicted_change"] - c["true_change"]) for c in cells])) for k in names}
        mae["no_change"] = float(np.mean([abs(c["true_change"]) for c in cells]))
        out["mean_absolute_error"] = mae
        print(json.dumps(out["verdict"], indent=2))
        print("mean absolute error (points):", {k: round(100 * v, 1) for k, v in mae.items()})
    print("not run:", not_run or "none")
    if not a.dry_run and cells:
        a.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
