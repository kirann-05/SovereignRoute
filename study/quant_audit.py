"""What compression does to a confidence-gated cascade, and which checks notice it.

    uv run python -m study.quant_audit                  # claims A and B (seconds); saved claim C is carried over
    uv run python -m study.quant_audit --reuse          # claims A to C, all computed again (minutes)

The success and failure rules were written before the confirmation data was collected:
docs/study/preregistration_2026-11-29.md. H is the higher-precision build and L the compressed one, on the same
questions. H is treated as labelled and L as unlabelled; L's labels are used only to score the estimators.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import logsumexp

from study.records import LETTERS, read_records
from study.replay.metrics import SelectiveOracle
from study.replay.rules import LearnThenTest, grid_from_pilot
from study.signals import align, derive

# (run directory, H, L, model, dataset, role). "discovery" cells suggested the claims; the rest test them.
CELLS = (
    ("runs/main", "S_bf16", "S_4bit", "Llama 3.2 3B", "MMLU", "discovery"),
    ("runs/main", "L_8bit", "L_4bit", "Llama 3.1 8B (from 8-bit)", "MMLU", "discovery"),
    ("runs/main", "Q_bf16", "Q_4bit", "Qwen 3.5 2B", "MMLU", "confirmation"),
    ("runs/main", "S_bf16", "S_awq4", "Llama 3.2 3B, AWQ", "MMLU", "confirmation"),
    ("runs/main", "S_bf16", "S_mix36", "Llama 3.2 3B, mixed 3/6-bit", "MMLU", "confirmation"),
    ("runs/arc", "S_bf16", "S_4bit", "Llama 3.2 3B", "ARC", "confirmation"),
    ("runs/arc", "L_8bit", "L_4bit", "Llama 3.1 8B (from 8-bit)", "ARC", "confirmation"),
    ("runs/arc", "Q_bf16", "Q_4bit", "Qwen 3.5 2B", "ARC", "confirmation"),
    ("runs/arc", "S_bf16", "S_awq4", "Llama 3.2 3B, AWQ", "ARC", "confirmation"),
    ("runs/arc", "S_bf16", "S_mix36", "Llama 3.2 3B, mixed 3/6-bit", "ARC", "confirmation"),
)
PRIMARY = ("doc_msp", "atc_msp", "atc_ent")
ALPHAS = (0.15, 0.20, 0.25, 0.30)
DELTA, N_CAL, CONTROL_MAX, MARGIN = 0.10, 300, 0.15, 0.10


def _log_probs(path: Path, ids: Sequence[str]) -> np.ndarray:
    rows = {r.item_id: r for r in read_records(path)}
    v = np.array([[rows[i].letter_logprobs[letter] for letter in LETTERS] for i in ids])
    return v - logsumexp(v, axis=1, keepdims=True)


def _neg_entropy(p: np.ndarray) -> np.ndarray:
    return (p * np.log(np.clip(p, 1e-300, None))).sum(axis=1)


def fit_temperature(logp: np.ndarray, gold: np.ndarray) -> float:
    def nll(t: float) -> float:
        z = logp / t
        return float(-(z[np.arange(len(gold)), gold] - logsumexp(z, axis=1)).mean())

    return float(minimize_scalar(nll, bounds=(0.05, 20.0), method="bounded").x)


def _temper(logp: np.ndarray, t: float) -> np.ndarray:
    z = logp / t
    return np.exp(z - logsumexp(z, axis=1, keepdims=True))


def atc_estimate(score_h: np.ndarray, correct_h: np.ndarray, score_l: np.ndarray) -> float:
    """Average Thresholded Confidence (Garg et al. 2022): the threshold whose pass rate on H equals H's
    accuracy; the estimate is L's pass rate at that threshold."""
    k = int(round(correct_h.sum()))
    ordered = np.sort(score_h)[::-1]
    if k <= 0:
        return 0.0
    if k >= len(ordered):
        return 1.0
    threshold = (ordered[k - 1] + ordered[k]) / 2
    return float((score_l > threshold).mean())


def estimates(ph, pl, th, tl, correct_h) -> dict[str, float]:
    """Each estimator's predicted CHANGE in accuracy from H to L. ph/pl are letter probabilities, th/tl the
    same after temperature scaling (temperature fitted on H's labels)."""
    acc_h = float(correct_h.mean())
    msp_h, msp_l, tm_h, tm_l = ph.max(1), pl.max(1), th.max(1), tl.max(1)
    return {
        "doc_msp": float(msp_l.mean() - msp_h.mean()),
        "atc_msp": atc_estimate(msp_h, correct_h, msp_l) - acc_h,
        "atc_ent": atc_estimate(_neg_entropy(ph), correct_h, _neg_entropy(pl)) - acc_h,
        "avg_conf": float(msp_l.mean()) - acc_h,
        "doc_msp_temp": float(tm_l.mean() - tm_h.mean()),
        "atc_msp_temp": atc_estimate(tm_h, correct_h, tm_l) - acc_h,
    }


def kept_error(score: np.ndarray, correct: np.ndarray, coverage: float = 0.5) -> float:
    k = max(1, int(round(coverage * len(score))))
    top = np.argsort(-score, kind="stable")[:k]
    return float(1 - correct[top].mean())


def _interval(v: np.ndarray) -> list[float]:
    return [float(np.quantile(v, 0.025)), float(np.quantile(v, 0.975))]


def audit_pair(lp_h: np.ndarray, lp_l: np.ndarray, gold: np.ndarray, boot: int = 10_000, seed: int = 0) -> dict:
    """Claims A and B on one aligned pair."""
    n = len(gold)
    ph, pl = np.exp(lp_h), np.exp(lp_l)
    ch, cl = lp_h.argmax(1) == gold, lp_l.argmax(1) == gold
    temperature = fit_temperature(lp_h, gold)
    th, tl = _temper(lp_h, temperature), _temper(lp_l, temperature)
    true_change = float(cl.mean() - ch.mean())
    point = estimates(ph, pl, th, tl, ch)
    gap = kept_error(pl.max(1), cl) - kept_error(ph.max(1), ch)

    rng = np.random.default_rng(seed)
    truth, gaps = np.empty(boot), np.empty(boot)
    draws = {k: np.empty(boot) for k in point}
    for b in range(boot):
        i = rng.integers(0, n, n)
        truth[b] = cl[i].mean() - ch[i].mean()
        for k, v in estimates(ph[i], pl[i], th[i], tl[i], ch[i]).items():
            draws[k][b] = v
        gaps[b] = kept_error(pl[i].max(1), cl[i]) - kept_error(ph[i].max(1), ch[i])

    truth_ci = _interval(truth)
    testable = truth_ci[1] < 0
    rows = {}
    for k, v in point.items():
        miss_ci = _interval(draws[k] - truth)
        rows[k] = {
            "predicted_change": v,
            "predicted_ci": _interval(draws[k]),
            "minus_truth_ci": miss_ci,
            "misses": bool(testable and v > 0.5 * true_change and miss_ci[0] > 0),
        }
    kept_l = np.argsort(-pl.max(1), kind="stable")[: int(round(0.5 * n))]
    return {
        "n": n,
        "accuracy_h": float(ch.mean()),
        "accuracy_l": float(cl.mean()),
        "mean_confidence_h": float(ph.max(1).mean()),
        "mean_confidence_l": float(pl.max(1).mean()),
        "true_change": true_change,
        "true_change_ci": truth_ci,
        "testable": bool(testable),
        "estimators": rows,
        "claim_a_replicates": bool(testable and all(rows[k]["misses"] for k in PRIMARY)),
        "temperature": temperature,
        "kept_error_h": kept_error(ph.max(1), ch),
        "kept_error_l": kept_error(pl.max(1), cl),
        "kept_gap": gap,
        "kept_gap_ci": _interval(gaps),
        "claim_b_replicates": bool(_interval(gaps)[0] > 0),
        "answer_agreement_all": float((lp_h.argmax(1) == lp_l.argmax(1)).mean()),
        "answer_agreement_kept": float((lp_h.argmax(1) == lp_l.argmax(1))[kept_l].mean()),
    }


# ---------------------------------------------------------------- claim C: threshold reuse


def _reuse_once(sh, ch, sl, cl, alphas, reps: int, rng: np.random.Generator, n_cal: int):
    """Per alpha and condition: (violation rate, mean kept error, mean coverage). Every repetition re-splits:
    a 20% pilot places the grid, calibration is drawn with replacement from the other 80% (the population), and
    the chosen threshold's risk is computed exactly on that population."""
    n = len(sh)
    conditions = {"reuse": (0, 1), "control": (1, 1), "reverse": (1, 0)}  # (calibrate on, deploy on): 0 = H, 1 = L
    score, correct = (sh, sl), (ch, cl)
    risk = np.empty((len(conditions), len(alphas), reps))
    cover = np.empty_like(risk)
    for r in range(reps):
        order = rng.permutation(n)
        cut = int(round(0.2 * n))
        pilot, pop = order[:cut], order[cut:]
        cal = pop[rng.integers(0, len(pop), n_cal)]
        rules = [LearnThenTest(grid_from_pilot(score[side][pilot], top_acceptance=0.2)) for side in (0, 1)]
        oracles = [SelectiveOracle(score[side][pop], correct[side][pop]) for side in (0, 1)]
        for a, alpha in enumerate(alphas):
            theta = [rules[side].fit(score[side][cal], correct[side][cal], alpha, DELTA) for side in (0, 1)]
            for c, (fit_on, deploy_on) in enumerate(conditions.values()):
                stats = oracles[deploy_on].stats(theta[fit_on])
                risk[c, a, r], cover[c, a, r] = stats.risk, stats.acceptance
    return {
        name: {
            "violation": (risk[c] > np.asarray(alphas)[:, None]).mean(1),
            "kept_error": risk[c].mean(1),
            "coverage": cover[c].mean(1),
        }
        for c, name in enumerate(conditions)
    }


def reuse_pair(sh, ch, sl, cl, alphas=ALPHAS, reps=2000, boot=500, boot_reps=200, seed=0, n_cal=N_CAL) -> list[dict]:
    rng = np.random.default_rng(seed)
    main = _reuse_once(sh, ch, sl, cl, alphas, reps, rng, n_cal)
    samples = {k: np.empty((boot, len(alphas))) for k in ("reuse", "control", "error_gap")}
    for b in range(boot):
        i = rng.integers(0, len(sh), len(sh))
        res = _reuse_once(sh[i], ch[i], sl[i], cl[i], alphas, boot_reps, rng, n_cal)
        samples["reuse"][b], samples["control"][b] = res["reuse"]["violation"], res["control"]["violation"]
        samples["error_gap"][b] = res["reuse"]["kept_error"] - res["control"]["kept_error"]
    out = []
    for a, alpha in enumerate(alphas):
        reuse, control = float(main["reuse"]["violation"][a]), float(main["control"]["violation"][a])
        valid = control <= CONTROL_MAX
        row = {"alpha": alpha, "valid": bool(valid), "breaks": bool(valid and reuse > DELTA and reuse - control >= MARGIN)}
        for name in ("reuse", "control", "reverse"):
            for k, v in main[name].items():
                row[f"{name}_{k}"] = float(v[a])
        if boot:
            for k, v in samples.items():
                row[f"{k}_ci"] = _interval(v[:, a])
        out.append(row)
    return out


# ---------------------------------------------------------------- command line


def load_cell(run_dir: Path, h: str, low: str):
    sh, sl = align(derive(read_records(run_dir / f"{h}.jsonl")), derive(read_records(run_dir / f"{low}.jsonl")))
    ids = list(sh.item_id)
    gold_by_id = {r.item_id: LETTERS.index(r.gold) for r in read_records(run_dir / f"{h}.jsonl")}
    gold = np.array([gold_by_id[i] for i in ids])
    return sh, sl, _log_probs(run_dir / f"{h}.jsonl", ids), _log_probs(run_dir / f"{low}.jsonl", ids), gold


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reuse", action="store_true", help="also run claim C (slow)")
    ap.add_argument("--boot", type=int, default=10_000)
    ap.add_argument("--out", type=Path, default=Path("runs/main/analysis/quant_audit.json"))
    a = ap.parse_args(argv)

    results = []
    previous = json.loads(a.out.read_text())["cells"] if a.out.exists() else []
    kept_reuse = {(c["run_dir"], c["high"], c["low"]): (c.get("reuse"), c["n"]) for c in previous}
    for run_dir, h, low, model, dataset, role in CELLS:
        cell = {"run_dir": run_dir, "high": h, "low": low, "model": model, "dataset": dataset, "role": role}
        # A manifest is written only when a collection finishes, so a stopped or running one is never scored.
        if not all((Path(run_dir) / f"manifest.{c}.json").exists() for c in (h, low)):
            print(f"not run: {model} on {dataset}")
            continue
        sh, sl, lp_h, lp_l, gold = load_cell(Path(run_dir), h, low)
        cell |= audit_pair(lp_h, lp_l, gold, boot=a.boot)
        old, n = kept_reuse.get((run_dir, h, low), (None, None))
        if a.reuse:  # asked for claim C: always compute it from the logs, never take the saved one
            cell["reuse"] = reuse_pair(sh.msp, sh.correct, sl.msp, sl.correct)
        elif old and n == cell["n"]:  # not asked: carry the saved result over (it is not re-checked)
            cell["reuse"] = old
        results.append(cell)
        e = cell["estimators"]
        print(
            f"{model:26} {dataset:4} {role:12} n={cell['n']:4}  true {100 * cell['true_change']:+5.1f}"
            + "".join(f"  {k} {100 * e[k]['predicted_change']:+5.1f}{'*' if e[k]['misses'] else ' '}" for k in PRIMARY)
            + f"  {'untestable' if not cell['testable'] else 'REPLICATES' if cell['claim_a_replicates'] else 'does not'}"
            + f" | kept gap {100 * cell['kept_gap']:+5.1f} {[round(100 * x, 1) for x in cell['kept_gap_ci']]}",
            flush=True,
        )
        for r in cell.get("reuse") or []:
            if a.reuse:
                print(
                    f"    alpha {r['alpha']:.2f}  reuse {r['reuse_violation']:.2f}  control {r['control_violation']:.2f}  "
                    f"reverse {r['reverse_violation']:.2f}  kept err {r['reuse_kept_error']:.3f}  "
                    f"{'control failed' if not r['valid'] else 'BREAKS' if r['breaks'] else 'holds'}",
                    flush=True,
                )
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps({"cells": results}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
