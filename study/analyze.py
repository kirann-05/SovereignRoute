"""Collection logs -> the tables behind RQ1-RQ3 (draft sections 5.5-5.6).

    uv run python -m study.analyze describe  --run-dir runs/pilot --configs S_bf16 S_4bit
    uv run python -m study.analyze precision --run-dir runs/pilot --ref S_bf16 --dep S_4bit --alpha 0.2 0.25
    uv run python -m study.analyze shift     --run-dir runs/pilot --config S_4bit --alpha 0.2

Every experiment splits the logged items into three disjoint parts: a pilot part (only used to place the
threshold grid, see study/replay/rules.py), a calibration pool (repeated draws of n_cal items), and a
fixed test part on which the realised selective risk is measured exactly. Paired comparisons use the
same indices for every precision, so a difference between precisions is a difference between models,
not between samples.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

from study.records import read_records
from study.replay.experiment import GuaranteeResult, guarantee_experiment, k_budget_experiment
from study.replay.rules import EmpiricalRisk, FixedThreshold, IsotonicPlugIn, LearnThenTest, grid_from_pilot
from study.signals import SIGNALS, Scored, align, derive

COVERAGE_LEVELS = (0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0)


def load(run_dir: Path, config_id: str) -> Scored:
    return derive(read_records(Path(run_dir) / f"{config_id}.jsonl"))


# ---------------------------------------------------------------- descriptive


def ece(score: np.ndarray, correct: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error with equal-mass bins (equal-width bins are mostly empty for a
    4-way confidence that piles up near 1)."""
    order = np.argsort(score)
    total = 0.0
    for chunk in np.array_split(order, bins):
        if len(chunk):
            total += len(chunk) / len(score) * abs(correct[chunk].mean() - score[chunk].mean())
    return float(total)


def _auroc(correct: np.ndarray, score: np.ndarray) -> float:
    return float(roc_auc_score(correct, score)) if 0 < correct.sum() < len(correct) else float("nan")


def descriptive(s: Scored) -> dict:
    return {
        "config": s.config_id,
        "n": len(s),
        "accuracy": s.accuracy,
        "mean_msp": float(s.msp.mean()),
        "overconfidence": float(s.msp.mean() - s.accuracy),
        "ece_msp": ece(s.msp, s.correct),
        "auroc_msp": _auroc(s.correct, s.msp),
        "auroc_margin": _auroc(s.correct, s.margin),
        "auroc_ent": _auroc(s.correct, s.ent),
        "valid_mass_mean": float(s.valid_mass.mean()),
        "valid_mass_min": float(s.valid_mass.min()),
    }


def risk_coverage(s: Scored, signal: str, levels: Sequence[float] = COVERAGE_LEVELS) -> list[dict]:
    """Selective risk if the small model keeps its top-`level` most confident queries."""
    score = s.signal(signal)
    out = []
    for level in levels:
        thr = np.quantile(score, 1 - level) if level < 1 else -np.inf
        kept = score >= thr
        out.append({"coverage": float(kept.mean()), "risk": float(1 - s.correct[kept].mean())})
    return out


# ---------------------------------------------------------------- splits and rules


@dataclass(frozen=True)
class Split:
    pilot: np.ndarray
    pool: np.ndarray
    test: np.ndarray


def three_way_split(
    n: int, seed: int, fractions: tuple[float, float, float] = (0.2, 0.4, 0.4), indices: np.ndarray | None = None
) -> Split:
    idx = np.arange(n) if indices is None else np.asarray(indices)
    idx = np.random.default_rng(seed).permutation(idx)
    a, b = int(round(fractions[0] * len(idx))), int(round((fractions[0] + fractions[1]) * len(idx)))
    return Split(np.sort(idx[:a]), np.sort(idx[a:b]), np.sort(idx[b:]))


def make_rules(grid: np.ndarray, fixed_threshold: float) -> list:
    return [FixedThreshold(fixed_threshold), EmpiricalRisk(grid), IsotonicPlugIn(grid), LearnThenTest(grid)]


def _row(label: dict, rule_name: str, r: GuaranteeResult) -> dict:
    return {**label, "rule": rule_name, **{k: v for k, v in asdict(r).items()}}


# ---------------------------------------------------------------- RQ1: precision transfer


def precision_transfer(
    ref: Scored,
    dep: Scored,
    signal: str,
    alphas: Sequence[float],
    delta: float,
    n_cal: int,
    draws: int,
    seed: int = 0,
    top_acceptance: float = 0.2,
    fixed_threshold: float = 0.9,
) -> list[dict]:
    """Calibrate at one precision, deploy at the other, in all four combinations."""
    ref, dep = align(ref, dep)
    split = three_way_split(len(ref), seed)
    if n_cal > len(split.pool):
        raise ValueError(f"n_cal={n_cal} exceeds the calibration pool of {len(split.pool)} items; lower n_cal or collect more")
    rng = np.random.default_rng(seed + 1)
    rows = []
    for cal_name, cal in ((ref.config_id, ref), (dep.config_id, dep)):
        cal_items = cal.itemset(signal)
        grid = grid_from_pilot(cal_items.score[split.pilot], top_acceptance=top_acceptance)
        pool = cal_items.take(split.pool)
        for test_name, test_s in ((ref.config_id, ref), (dep.config_id, dep)):
            test = test_s.itemset(signal).take(split.test)
            for alpha in alphas:
                for rule in make_rules(grid, fixed_threshold):
                    r = guarantee_experiment(rule, pool, test, alpha, delta, n_cal, draws, rng)
                    rows.append(_row({"calibrate": cal_name, "deploy": test_name, "alpha": alpha}, rule.name, r))
    return rows


# ---------------------------------------------------------------- RQ2: subject shift


def subject_shift(
    s: Scored,
    signal: str,
    source_groups: Sequence[str],
    target_groups: Sequence[str],
    alphas: Sequence[float],
    delta: float,
    n_cal: int,
    draws: int,
    seed: int = 0,
    top_acceptance: float = 0.2,
    fixed_threshold: float = 0.9,
) -> list[dict]:
    """Calibrate on `source_groups`, test on `target_groups`, next to a no-shift control that calibrates
    and tests inside the source groups."""
    items = s.itemset(signal)
    in_source, in_target = np.isin(s.group, list(source_groups)), np.isin(s.group, list(target_groups))
    if np.any(in_source & in_target):
        raise ValueError("source and target groups overlap")
    src_idx, tgt_idx = np.flatnonzero(in_source), np.flatnonzero(in_target)
    split = three_way_split(len(s), seed, indices=src_idx)
    if n_cal > len(split.pool):
        raise ValueError(f"n_cal={n_cal} exceeds the source calibration pool of {len(split.pool)} items")
    grid = grid_from_pilot(items.score[split.pilot], top_acceptance=top_acceptance)
    pool = items.take(split.pool)
    rng = np.random.default_rng(seed + 1)
    rows = []
    for condition, test in (
        ("no shift (source -> source)", items.take(split.test)),
        ("shift (source -> target)", items.take(tgt_idx)),
    ):
        for alpha in alphas:
            for rule in make_rules(grid, fixed_threshold):
                r = guarantee_experiment(rule, pool, test, alpha, delta, n_cal, draws, rng)
                rows.append(_row({"condition": condition, "alpha": alpha, "n_test": len(test)}, rule.name, r))
    return rows


# ---------------------------------------------------------------- RQ3: label budget


def label_budget(
    s: Scored,
    signal: str,
    source_groups: Sequence[str],
    target_groups: Sequence[str],
    alpha: float,
    delta: float,
    n_cal: int,
    ks: Sequence[int],
    draws: int,
    seed: int = 0,
    top_acceptance: float = 0.2,
) -> list[dict]:
    """k labelled target queries (drawn from half of the target items; the other half is the test set)
    used alone ('target_only') or added to a source sample ('pooled'), rule R2 only."""
    items = s.itemset(signal)
    src_idx = np.flatnonzero(np.isin(s.group, list(source_groups)))
    tgt_idx = np.flatnonzero(np.isin(s.group, list(target_groups)))
    src = three_way_split(len(s), seed, indices=src_idx)
    tgt = three_way_split(len(s), seed + 7, fractions=(0.0, 0.5, 0.5), indices=tgt_idx)
    grid = grid_from_pilot(items.score[src.pilot], top_acceptance=top_acceptance)
    source, target_pool, target_test = items.take(src.pool), items.take(tgt.pool), items.take(tgt.test)
    rng = np.random.default_rng(seed + 1)
    rows = []
    for k in ks:
        if k > len(target_pool):
            continue
        for variant in ("target_only", "pooled"):
            r = k_budget_experiment(
                LearnThenTest(grid),
                source,
                target_pool,
                target_test,
                alpha,
                delta,
                k,
                min(n_cal, len(source)),
                draws,
                rng,
                variant,
            )
            rows.append(_row({"k": k, "variant": variant, "alpha": alpha, "n_target_test": len(target_test)}, "R2-ltt", r))
    return rows


# ---------------------------------------------------------------- printing


def _fmt(v) -> str:
    return f"{v:6.3f}" if isinstance(v, float) else f"{v!s:>6}"


def print_rows(
    rows: list[dict],
    label_cols: Sequence[str],
    value_cols: Sequence[str] = ("gvr", "gvr_nonvacuous", "excess_risk", "mean_acceptance", "frac_vacuous"),
) -> None:
    cols = list(label_cols) + ["rule"] + list(value_cols)
    widths = {c: max(len(c), *(len(_fmt(r[c]).strip()) for r in rows)) for c in cols}
    print("  " + "  ".join(c.ljust(widths[c]) for c in cols))
    for r in rows:
        print("  " + "  ".join(_fmt(r[c]).strip().ljust(widths[c]) for c in cols))


def _save(run_dir: Path, name: str, payload) -> None:
    out = Path(run_dir) / "analysis"
    out.mkdir(exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(payload, indent=2, default=float) + "\n", encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--run-dir", type=Path, required=True)
    common.add_argument("--signal", choices=SIGNALS, default="msp")
    common.add_argument("--delta", type=float, default=0.10)
    common.add_argument("--n-cal", type=int, default=300)
    common.add_argument("--draws", type=int, default=300)
    common.add_argument("--seed", type=int, default=0)
    common.add_argument("--top-acceptance", type=float, default=0.2)

    d = sub.add_parser("describe", parents=[common])
    d.add_argument("--configs", nargs="+", required=True)
    p = sub.add_parser("precision", parents=[common])
    p.add_argument("--ref", required=True)
    p.add_argument("--dep", required=True)
    p.add_argument("--alpha", type=float, nargs="+", required=True)
    for name in ("shift", "budget"):
        q = sub.add_parser(name, parents=[common])
        q.add_argument("--config", required=True)
        q.add_argument("--source", nargs="+", default=["humanities", "social_sciences", "other"])
        q.add_argument("--target", nargs="+", default=["stem"])
        q.add_argument("--alpha", type=float, nargs="+", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "describe":
        stats = []
        for cfg in a.configs:
            s = load(a.run_dir, cfg)
            stats.append(descriptive(s))
            print(f"\n{cfg}: risk if the small model keeps its top-X% most confident ({a.signal})")
            for row in risk_coverage(s, a.signal):
                print(f"  keep {row['coverage']:5.0%}  risk {row['risk']:.3f}")
        print("\n" + "  ".join(f"{k:>16}" for k in stats[0]))
        for st in stats:
            print("  ".join(f"{v:>16.3f}" if isinstance(v, float) else f"{v!s:>16}" for v in st.values()))
        _save(a.run_dir, "describe", stats)
    elif a.cmd == "precision":
        rows = precision_transfer(
            load(a.run_dir, a.ref), load(a.run_dir, a.dep), a.signal, a.alpha, a.delta, a.n_cal, a.draws, a.seed, a.top_acceptance
        )
        print_rows(rows, ["calibrate", "deploy", "alpha"])
        _save(a.run_dir, f"precision_{a.ref}_to_{a.dep}_{a.signal}", rows)
    elif a.cmd == "shift":
        rows = subject_shift(
            load(a.run_dir, a.config), a.signal, a.source, a.target, a.alpha, a.delta, a.n_cal, a.draws, a.seed, a.top_acceptance
        )
        print_rows(rows, ["condition", "alpha", "n_test"])
        _save(a.run_dir, f"shift_{a.config}_{a.signal}", rows)
    else:
        rows = label_budget(
            load(a.run_dir, a.config),
            a.signal,
            a.source,
            a.target,
            a.alpha[0],
            a.delta,
            a.n_cal,
            (0, 25, 50, 100, 200, 400, 800),
            a.draws,
            a.seed,
            a.top_acceptance,
        )
        print_rows(rows, ["k", "variant", "n_target_test"])
        _save(a.run_dir, f"budget_{a.config}_{a.signal}", rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
