"""M10, the difficulty predictor: a classifier trained to predict whether the small model answers correctly.

    uv run python -m study.difficulty --run-dir runs/main --config S_4bit

It is one of the candidate confidence signals of the detailed design (report Section 8). It is trained on the
logged answers of the deployed small model and evaluated on held-out questions against the model's own top
answer probability. Features come only from what the cascade knows before it decides: the small model's answer
probabilities (top probability, margin, normalised entropy, mass on valid letters), the prompt length, the
subject group, and the training-set accuracy of the question's subject (smoothed, computed on the training
part only, so no test label leaks in).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from study.records import read_records
from study.signals import derive

GROUPS = ("stem", "humanities", "social_sciences", "other")
FEATURES = ("top probability", "margin", "entropy confidence", "valid mass", "log prompt tokens", "subject accuracy",
            *(f"group: {g}" for g in GROUPS))  # fmt: skip
SMOOTHING = 10  # pseudo-questions at the overall training accuracy, for subjects with few training questions


@dataclass(frozen=True)
class Dataset:
    """One row per logged question of one configuration."""

    subject: np.ndarray
    group: np.ndarray
    msp: np.ndarray
    margin: np.ndarray
    ent: np.ndarray
    valid_mass: np.ndarray
    n_tokens: np.ndarray
    correct: np.ndarray

    def __len__(self) -> int:
        return len(self.correct)


def load_dataset(run_dir: Path, config_id: str) -> Dataset:
    rows = list(read_records(Path(run_dir) / f"{config_id}.jsonl"))
    s = derive(rows)
    return Dataset(
        subject=s.subject,
        group=s.group,
        msp=s.msp,
        margin=s.margin,
        ent=s.ent,
        valid_mass=s.valid_mass,
        n_tokens=np.array([r.n_query_tokens for r in rows], dtype=float),
        correct=s.correct.astype(bool),
    )


def subject_accuracy(d: Dataset, train: np.ndarray) -> np.ndarray:
    """Smoothed accuracy of each question's subject, measured on the training rows only."""
    total, right = Counter(d.subject[train]), Counter(d.subject[train][d.correct[train]])
    prior = float(d.correct[train].mean())
    return np.array([(right[x] + SMOOTHING * prior) / (total[x] + SMOOTHING) for x in d.subject])


def features(d: Dataset, train: np.ndarray) -> np.ndarray:
    groups = [(d.group == g).astype(float) for g in GROUPS]
    return np.column_stack([d.msp, d.margin, d.ent, d.valid_mass, np.log(d.n_tokens), subject_accuracy(d, train), *groups])


def make_models(seed: int = 0) -> dict:
    return {
        "Logistic regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
        "Gradient boosting": HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200, random_state=seed),
    }


def split(n: int, test_fraction: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    idx = np.random.default_rng(seed).permutation(n)
    cut = int(round(n * (1 - test_fraction)))
    return np.sort(idx[:cut]), np.sort(idx[cut:])


def auroc(correct: np.ndarray, score: np.ndarray) -> float:
    return float(roc_auc_score(correct, score)) if 0 < correct.sum() < len(correct) else float("nan")


def train_and_evaluate(d: Dataset, test_fraction: float = 0.3, seed: int = 0) -> dict:
    """Fit each model on the training part; score every signal on the held-out part."""
    train, test = split(len(d), test_fraction, seed)
    x = features(d, train)
    out = {"n_train": len(train), "n_test": len(test), "test_accuracy": float(d.correct[test].mean()),
           "auroc": {"Top probability (no training)": auroc(d.correct[test], d.msp[test])}, "scores": {}}  # fmt: skip
    out["scores"]["Top probability (no training)"] = d.msp[test]
    for name, model in make_models(seed).items():
        model.fit(x[train], d.correct[train])
        p = model.predict_proba(x[test])[:, 1]
        out["auroc"][name] = auroc(d.correct[test], p)
        out["scores"][name] = p
    out["correct_test"] = d.correct[test]
    return out


def learning_curve(d: Dataset, sizes: Sequence[int], repeats: int = 10, test_fraction: float = 0.3, seed: int = 0) -> list[dict]:
    """Held-out AUROC of logistic regression as the training set grows (mean and spread over repeats)."""
    rows = []
    for size in sizes:
        scores, base = [], []
        for r in range(repeats):
            train, test = split(len(d), test_fraction, seed + r)
            train = np.random.default_rng(seed + 100 + r).choice(train, min(size, len(train)), replace=False)
            if d.correct[train].all() or not d.correct[train].any():
                continue
            x = features(d, train)
            model = make_models(seed)["Logistic regression"]
            model.fit(x[train], d.correct[train])
            scores.append(auroc(d.correct[test], model.predict_proba(x[test])[:, 1]))
            base.append(auroc(d.correct[test], d.msp[test]))
        rows.append({"n_train": int(size), "auroc_mean": float(np.mean(scores)), "auroc_sd": float(np.std(scores)),
                     "baseline_mean": float(np.mean(base))})  # fmt: skip
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", type=Path, default=Path("runs/main"))
    ap.add_argument("--config", default="S_4bit")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    d = load_dataset(a.run_dir, a.config)
    res = train_and_evaluate(d, seed=a.seed)
    curve = learning_curve(d, (100, 250, 500, 1000, 2000), seed=a.seed)
    print(f"{a.config}: {res['n_train']} training and {res['n_test']} held-out questions")
    for name, value in res["auroc"].items():
        print(f"  held-out AUROC  {name:32} {value:.3f}")
    print("  learning curve (logistic regression, mean over 10 repeats):")
    for r in curve:
        print(
            f"    {r['n_train']:5d} training questions  AUROC {r['auroc_mean']:.3f} ± {r['auroc_sd']:.3f}"
            f"  (top probability {r['baseline_mean']:.3f})"
        )
    out = a.run_dir / "analysis"
    out.mkdir(exist_ok=True)
    payload = {"config": a.config, "n_train": res["n_train"], "n_test": res["n_test"], "auroc": res["auroc"]}
    payload["learning_curve"] = curve
    (out / f"difficulty_{a.config}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
