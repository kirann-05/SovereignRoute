"""Head-to-head comparison: the base papers' deferral rules as published vs our deployment protocol.

    uv run python -m study.compare --run-dir runs/main --alpha 0.25 0.30

Base methods, re-implemented on our logs with the same splits and draws:
  * UCCI-style isotonic rule (Kotte 2026): isotonic map from confidence to error, threshold where the
    estimated error of kept answers reaches alpha. No finite-sample guarantee.
  * Conformal-Cascade-style set-size rule (Dou et al. 2026): split-conformal prediction sets over the
    four options (score 1 - p_gold); the small model keeps a question when its set is a singleton. Its
    promise is accepting-tier coverage >= 1 - alpha, i.e. error of kept answers <= alpha on average.
    We use the single-pass letter probabilities, not their 16-sample agreement score.
Both papers calibrate once, at full precision and in-distribution, and name recalibration under shift as
future work. Our protocol: the Learn-then-Test certified threshold, recalibrated on the deployed model
(4-bit scores) and on in-domain labels.

Every row reports the mean realised error of kept answers (the promise of the base methods, on average),
how often it exceeds alpha (Learn-then-Test promises at most delta of calibrations), and the share of
questions the small model keeps.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from study.analyze import three_way_split
from study.records import read_records
from study.replay.experiment import resplit
from study.replay.rules import IsotonicPlugIn, LearnThenTest, grid_from_pilot
from study.signals import LETTERS, letter_probs

THROUGHPUT_KEYS = ("items_new", "seconds")


# ---------------------------------------------------------------- data


@dataclass(frozen=True)
class ProbSet:
    """Per-question top two option probabilities, the probability of the gold option, and correctness."""

    item_id: np.ndarray
    group: np.ndarray
    p1: np.ndarray
    p2: np.ndarray
    p_gold: np.ndarray
    correct: np.ndarray

    def __len__(self) -> int:
        return len(self.item_id)

    def take(self, idx: np.ndarray) -> ProbSet:
        return ProbSet(*(getattr(self, f)[idx] for f in ("item_id", "group", "p1", "p2", "p_gold", "correct")))


def load_probs(run_dir: Path, config_id: str) -> ProbSet:
    rows = list(read_records(Path(run_dir) / f"{config_id}.jsonl"))
    probs = np.array([letter_probs(r.letter_logprobs) for r in rows])
    gold = np.array([LETTERS.index(r.gold) for r in rows])
    top2 = np.sort(probs, axis=1)[:, -2:]
    return ProbSet(
        item_id=np.array([r.item_id for r in rows], dtype=object),
        group=np.array([r.group for r in rows], dtype=object),
        p1=top2[:, 1],
        p2=top2[:, 0],
        p_gold=probs[np.arange(len(rows)), gold],
        correct=probs.argmax(axis=1) == gold,
    )


def align_probs(*sets: ProbSet) -> list[ProbSet]:
    common = set(sets[0].item_id)
    for s in sets[1:]:
        common &= set(s.item_id)
    order = sorted(common)
    out = []
    for s in sets:
        index = {iid: i for i, iid in enumerate(s.item_id)}
        out.append(s.take(np.array([index[i] for i in order], dtype=int)))
    return out


# ---------------------------------------------------------------- rules as acceptance functions


def conformal_tau(p_gold: np.ndarray, alpha: float) -> float:
    """Split-conformal threshold on option probability: the set {c : p_c >= tau} covers the gold
    option with probability >= 1 - alpha (score 1 - p_gold, finite-sample corrected quantile)."""
    n = len(p_gold)
    level = min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)
    qhat = float(np.quantile(1.0 - p_gold, level, method="higher"))
    return 1.0 - qhat


def conformal_accept(s: ProbSet, tau: float) -> np.ndarray:
    """Keep the small model's answer when the prediction set is exactly one option."""
    return (s.p1 >= tau) & (s.p2 < tau)


@dataclass(frozen=True)
class Row:
    method: str
    condition: str
    alpha: float
    mean_risk: float  # mean error of kept answers over calibration draws
    violation: float  # fraction of draws whose error of kept answers exceeds alpha
    acceptance: float  # mean share of questions the small model keeps
    n_test: int
    n_cal: int


def _risk(accept: np.ndarray, correct: np.ndarray) -> tuple[float, float]:
    kept = int(accept.sum())
    return (float((~correct[accept]).mean()) if kept else 0.0), kept / len(accept)


def run_method(method: str, cal: ProbSet, test: ProbSet, grid: np.ndarray, alpha: float, delta: float) -> tuple[float, float]:
    """One repetition: fit `method` on the calibration sample, return (error of kept answers, share kept)."""
    if method == "conformal":
        accept = conformal_accept(test, conformal_tau(cal.p_gold, alpha))
    else:
        rule = IsotonicPlugIn(grid) if method == "isotonic" else LearnThenTest(grid)
        accept = test.p1 >= rule.fit(cal.p1, cal.correct, alpha, delta)
    return _risk(accept, test.correct)


def _aggregate(got: list[tuple[float, float]], alpha: float) -> tuple[float, float, float]:
    risks = np.array([r for r, _ in got])
    return float(risks.mean()), float((risks > alpha).mean()), float(np.mean([a for _, a in got]))


LABEL = {
    "isotonic": "UCCI-style isotonic",
    "conformal": "Conformal-Cascade-style set size",
    "ltt": "Learn-then-Test (certified)",
}


def precision_rows(full: ProbSet, quant: ProbSet, alphas, delta, n_cal, draws, seed) -> list[Row]:
    """Deployed model: 3B at 4-bit. Base methods as published calibrate at full precision; the same
    methods recalibrated on the 4-bit model are shown too, so the rule and the protocol are separated.
    Every repetition re-splits, and every method sees the same split and the same calibration questions."""
    full, quant = align_probs(full, quant)
    rows = []
    for alpha in alphas:
        rng = np.random.default_rng(seed + 1)
        got: dict = {}
        n_test = 0
        for _ in range(draws):
            pilot, pop = resplit(np.arange(len(full)), rng)
            cal_idx = pop[rng.integers(0, len(pop), n_cal)]
            test = quant.take(pop)
            n_test = len(pop)
            for method in ("isotonic", "conformal", "ltt"):
                for cal_name, cal in (("calibrated at BF16", full), ("recalibrated at 4-bit", quant)):
                    if method == "ltt" and cal_name.startswith("calibrated at BF16"):
                        continue
                    grid = grid_from_pilot(cal.p1[pilot], top_acceptance=0.2)
                    result = run_method(method, cal.take(cal_idx), test, grid, alpha, delta)
                    got.setdefault((method, cal_name), []).append(result)
        for (method, cal_name), results in got.items():
            m, v, a = _aggregate(results, alpha)
            rows.append(Row(LABEL[method], f"precision shift, {cal_name}", alpha, m, v, a, n_test, n_cal))
    return rows


def shift_rows(s: ProbSet, alphas, delta, n_cal, k, draws, seed) -> list[Row]:
    """Deployed on STEM questions. Base methods calibrate on the source subjects (n_cal); the same methods and
    Learn-then-Test are also given k labelled STEM questions. Every repetition re-splits the source pilot."""
    src_idx = np.flatnonzero(np.isin(s.group, ["humanities", "social_sciences", "other"]))
    tgt_idx = np.flatnonzero(s.group == "stem")
    test = s.take(tgt_idx)
    rows = []
    for alpha in alphas:
        rng = np.random.default_rng(seed + 1)
        got: dict = {}
        for _ in range(draws):
            pilot, pop = resplit(src_idx, rng)
            grid = grid_from_pilot(s.p1[pilot], top_acceptance=0.2)
            samples = (
                ("calibrated on source subjects", s.take(pop[rng.integers(0, len(pop), n_cal)]), n_cal),
                (f"recalibrated on {k} STEM labels", s.take(tgt_idx[rng.integers(0, len(tgt_idx), k)]), k),
            )
            for method in ("isotonic", "conformal", "ltt"):
                for cal_name, cal, n in samples:
                    if method == "ltt" and cal_name.startswith("calibrated on source"):
                        continue
                    got.setdefault((method, cal_name, n), []).append(run_method(method, cal, test, grid, alpha, delta))
        for (method, cal_name, n), results in got.items():
            m, v, a = _aggregate(results, alpha)
            rows.append(Row(LABEL[method], f"subject shift, {cal_name}", alpha, m, v, a, len(test), n))
    return rows


def throughput(run_dir: Path, config_id: str) -> float:
    """Questions per second from the collection manifest (same collector, prefix cache and duty cycle)."""
    m = json.loads((Path(run_dir) / f"manifest.{config_id}.json").read_text(encoding="utf-8"))["collection"]
    return m["items_new"] / m["seconds"]


N_SPLITS = 20


def _cascade_split(full, quant, large, t_s, t_l, alphas, delta, seed) -> list[dict]:
    """One random pilot/calibration/test split: always-8B, always-3B, and the cascade under each method."""
    split = three_way_split(len(quant), seed)
    t = split.test
    out = [
        {"method": "Always 8B (4-bit)", "alpha": None, "accuracy": float(large.correct[t].mean()), "kept": 0.0,
         "kept_error": None, "compute": 1.0},
        {"method": "Always 3B (4-bit)", "alpha": None, "accuracy": float(quant.correct[t].mean()), "kept": 1.0,
         "kept_error": float((~quant.correct[t]).mean()), "compute": t_s / t_l},
    ]  # fmt: skip
    test_q, test_l = quant.take(t), large.take(t)
    grid_full = grid_from_pilot(full.p1[split.pilot], top_acceptance=0.2)
    grid_quant = grid_from_pilot(quant.p1[split.pilot], top_acceptance=0.2)
    pool_full, pool_quant = full.take(split.pool), quant.take(split.pool)
    for alpha in alphas:
        accepts = {
            "UCCI-style isotonic, calibrated at BF16": test_q.p1
            >= IsotonicPlugIn(grid_full).fit(pool_full.p1, pool_full.correct, alpha, delta),
            "Conformal-Cascade-style, calibrated at BF16": conformal_accept(test_q, conformal_tau(pool_full.p_gold, alpha)),
            "Learn-then-Test, recalibrated at 4-bit": test_q.p1
            >= LearnThenTest(grid_quant).fit(pool_quant.p1, pool_quant.correct, alpha, delta),
        }
        for name, acc in accepts.items():
            final = np.where(acc, test_q.correct, test_l.correct)
            err, kept = _risk(acc, test_q.correct)
            out.append(
                {"method": name, "alpha": alpha, "accuracy": float(final.mean()), "kept": kept, "kept_error": err,
                 "compute": (t_s + (1 - kept) * t_l) / t_l}
            )  # fmt: skip
    for r in out:
        r["n_test"] = len(t)
    return out


def cascade_rows(run_dir: Path, alphas, delta, seed, n_splits: int = N_SPLITS) -> list[dict]:
    """End-to-end on the questions logged for all three configurations, averaged over n_splits random
    pilot/calibration/test splits (seeds seed .. seed + n_splits - 1), so one lucky split cannot set the
    headline. Relative compute is time per question against always-8B, with the 3B model always run first
    and the 8B model only for deferred questions. `kept_error` is the error of the kept answers pooled over
    splits; `accuracy_sd` is the spread of the cascade accuracy across splits."""
    full, quant, large = align_probs(*(load_probs(run_dir, c) for c in ("S_bf16", "S_4bit", "L_4bit")))
    t_s, t_l = 1 / throughput(run_dir, "S_4bit"), 1 / throughput(run_dir, "L_4bit")
    per_split = [_cascade_split(full, quant, large, t_s, t_l, alphas, delta, seed + i) for i in range(n_splits)]
    out = []
    for k, first in enumerate(per_split[0]):
        rows = [split[k] for split in per_split]
        kept_n = np.array([r["kept"] * r["n_test"] for r in rows])
        errs = [r["kept_error"] for r in rows]
        out.append(
            {
                "method": first["method"],
                "alpha": first["alpha"],
                "accuracy": float(np.mean([r["accuracy"] for r in rows])),
                "accuracy_sd": float(np.std([r["accuracy"] for r in rows])),
                "kept": float(np.mean([r["kept"] for r in rows])),
                "kept_error": None
                if errs[0] is None
                else float(sum(e * n for e, n in zip(errs, kept_n, strict=True)) / max(kept_n.sum(), 1)),
                "compute": float(np.mean([r["compute"] for r in rows])),
                "n_test": first["n_test"],
                "n_splits": n_splits,
            }
        )
    return out


LARGE_TIERS = ("L_4bit", "L_8bit")
TARGET_ALPHAS = (0.10, 0.15, 0.20, 0.25, 0.30)  # the error-target trade-off shown on the workbench


def large_tier_rows(run_dir: Path, alphas, delta, seed, n_splits: int = N_SPLITS) -> list[dict]:
    """Which 8B build to escalate to. Same questions, same 20 splits and the same certified 3B threshold as
    cascade_rows (so the kept answers, and their error, are identical); only the escalated answers differ.
    `gain_vs_first` is the paired accuracy difference against the first tier, split by split. `compute` (time per
    question against always using that tier, from measured throughput, as in cascade_rows) is given for the first
    tier only: the two 8B builds were collected under different machine load, so their throughputs are not comparable."""
    run_dir = Path(run_dir)
    tiers = [c for c in LARGE_TIERS if (run_dir / f"{c}.jsonl").exists()]
    if len(tiers) < 2:
        return []
    quant, *larges = align_probs(*(load_probs(run_dir, c) for c in ("S_4bit", *tiers)))
    t_s, t_first = 1 / throughput(run_dir, "S_4bit"), 1 / throughput(run_dir, tiers[0])
    out = []
    for alpha in alphas:
        acc = {c: [] for c in tiers}
        always = {c: [] for c in tiers}
        kept, kept_err = [], []
        for i in range(n_splits):
            split = three_way_split(len(quant), seed + i)
            t, pool = split.test, quant.take(split.pool)
            thr = LearnThenTest(grid_from_pilot(quant.p1[split.pilot], top_acceptance=0.2)).fit(
                pool.p1, pool.correct, alpha, delta
            )
            accept = quant.p1[t] >= thr
            kept.append(accept.mean())
            kept_err.append(float((~quant.correct[t][accept]).mean()) if accept.any() else 0.0)
            for c, large in zip(tiers, larges, strict=True):
                acc[c].append(float(np.where(accept, quant.correct[t], large.correct[t]).mean()))
                always[c].append(float(large.correct[t].mean()))
        base = np.array(acc[tiers[0]])
        for c in tiers:
            gain = np.array(acc[c]) - base
            out.append(
                {
                    "large": c,
                    "alpha": alpha,
                    "accuracy": float(np.mean(acc[c])),
                    "accuracy_sd": float(np.std(acc[c])),
                    "always_large_accuracy": float(np.mean(always[c])),
                    "kept": float(np.mean(kept)),
                    "kept_error": float(np.mean(kept_err)),
                    "gain_vs_first": float(gain.mean()),
                    "compute": float((t_s + (1 - np.mean(kept)) * t_first) / t_first) if c == tiers[0] else None,
                    "splits_better": int((gain > 0).sum()),
                    "splits_worse": int((gain < 0).sum()),
                    "n_test": len(split.test),
                    "n_splits": n_splits,
                }
            )
    return out


def comparison(run_dir: Path, alphas: Sequence[float], delta: float, n_cal: int, k: int, draws: int, seed: int) -> dict:
    full, quant = load_probs(run_dir, "S_bf16"), load_probs(run_dir, "S_4bit")
    rows = precision_rows(full, quant, alphas, delta, n_cal, draws, seed) + shift_rows(
        quant, alphas, delta, n_cal, k, draws, seed
    )
    return {
        "settings": {"alphas": list(alphas), "delta": delta, "n_cal": n_cal, "k": k, "draws": draws, "seed": seed},
        "guarantee": [asdict(r) for r in rows],
        "cascade": cascade_rows(run_dir, alphas, delta, seed),
        "large_tier": large_tier_rows(run_dir, alphas, delta, seed),
        "targets": large_tier_rows(run_dir, TARGET_ALPHAS, delta, seed),
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", type=Path, default=Path("runs/main"))
    ap.add_argument("--alpha", type=float, nargs="+", default=[0.25, 0.30])
    ap.add_argument("--delta", type=float, default=0.10)
    ap.add_argument("--n-cal", type=int, default=300)
    ap.add_argument("--k", type=int, default=200)
    ap.add_argument("--draws", type=int, default=300)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    res = comparison(a.run_dir, a.alpha, a.delta, a.n_cal, a.k, a.draws, a.seed)
    print(f"{'method':36} {'condition':48} {'alpha':>5} {'mean err':>8} {'broken':>7} {'kept':>6}")
    for r in res["guarantee"]:
        print(
            f"{r['method']:36} {r['condition']:48} {r['alpha']:5.2f} "
            f"{r['mean_risk']:8.3f} {r['violation']:7.2f} {r['acceptance']:6.2f}"
        )
    print(f"\n{'cascade method':46} {'alpha':>5} {'acc':>6} {'kept':>5} {'kept err':>8} {'compute':>7}")
    for r in res["cascade"]:
        alpha = "" if r["alpha"] is None else f"{r['alpha']:.2f}"
        err = "" if r["kept_error"] is None else f"{r['kept_error']:.3f}"
        print(f"{r['method']:46} {alpha:>5} {r['accuracy']:6.3f} {r['kept']:5.2f} {err:>8} {r['compute']:7.2f}")
    if res["large_tier"]:
        print(f"\n{'escalate to':12} {'alpha':>5} {'acc':>6} {'always':>6} {'kept err':>8} {'gain':>6} {'better':>6}")
        for r in res["large_tier"]:
            print(
                f"{r['large']:12} {r['alpha']:5.2f} {r['accuracy']:6.3f} {r['always_large_accuracy']:6.3f} "
                f"{r['kept_error']:8.3f} {r['gain_vs_first']:+6.3f} {r['splits_better']:>3}/{r['n_splits']}"
            )
    out = a.run_dir / "analysis"
    out.mkdir(exist_ok=True)
    (out / "comparison.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
