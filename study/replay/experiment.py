"""Repeated-draw experiments behind RQ1-RQ3 (draft sections 5.5-5.6)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from study.replay.metrics import SelectiveOracle
from study.replay.rules import Rule
from study.synthetic import ItemSet


@dataclass(frozen=True)
class GuaranteeResult:
    gvr: float  # guarantee-violation rate: fraction of draws with test risk > alpha (nominal <= delta)
    excess_risk: float  # mean of max(test risk - alpha, 0)
    mean_risk: float
    mean_acceptance: float
    frac_vacuous: float  # draws where the rule accepted nothing (a guarantee that holds trivially)
    gvr_nonvacuous: float  # violation rate among draws that accepted something (nan if none did)
    n_draws: int


PILOT_FRACTION = 0.2


def resplit(indices: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """A fresh random (pilot, population) split. The pilot only places the threshold grid. Calibration samples are
    drawn from the population with replacement, and a threshold's risk is measured exactly on that population, so
    calibration and deployment are exchangeable unless an experiment deliberately makes them differ. Doing this in
    every repetition matters: with one fixed split, violation rates swung from about 0 to 100% with the split seed."""
    order = rng.permutation(indices)
    cut = int(round(PILOT_FRACTION * len(order)))
    return order[:cut], order[cut:]


def summarise(stats: list, alpha: float) -> GuaranteeResult:
    """GuaranteeResult from one (risk, acceptance, n_accepted) per repetition."""
    risk = np.array([s.risk for s in stats])
    nonvacuous = np.array([s.n_accepted > 0 for s in stats])
    return GuaranteeResult(
        gvr=float(np.mean(risk > alpha)),
        excess_risk=float(np.mean(np.maximum(risk - alpha, 0.0))),
        mean_risk=float(risk.mean()),
        mean_acceptance=float(np.mean([s.acceptance for s in stats])),
        frac_vacuous=float(1 - nonvacuous.mean()),
        gvr_nonvacuous=float(np.mean(risk[nonvacuous] > alpha)) if nonvacuous.any() else float("nan"),
        n_draws=len(stats),
    )


def _summarise(thetas: list[float], oracle: SelectiveOracle, alpha: float) -> GuaranteeResult:
    return summarise([oracle.stats(t) for t in thetas], alpha)


def guarantee_experiment(
    rule: Rule,
    cal_pool: ItemSet,
    test: ItemSet,
    alpha: float,
    delta: float,
    n_cal: int,
    n_draws: int,
    rng: np.random.Generator,
) -> GuaranteeResult:
    """Draw n_cal calibration points from cal_pool, fit the rule, score the threshold on the
    whole test set. Repeat n_draws times. Exchangeable if cal_pool and test come from the
    same distribution; precision mismatch or domain shift if they do not."""
    oracle = SelectiveOracle(test.score, test.correct)
    thetas = []
    for _ in range(n_draws):
        cal = cal_pool.take(rng.choice(len(cal_pool), n_cal, replace=False))
        thetas.append(rule.fit(cal.score, cal.correct, alpha, delta))
    return _summarise(thetas, oracle, alpha)


def k_budget_experiment(
    rule: Rule,
    source: ItemSet,
    target_pool: ItemSet,
    target_test: ItemSet,
    alpha: float,
    delta: float,
    k: int,
    n_cal: int,
    n_draws: int,
    rng: np.random.Generator,
    variant: str,
) -> GuaranteeResult:
    """Recalibrate with k labelled target queries drawn from target_pool, then score on the
    held-out target_test. variant 'target_only' uses just those k; 'pooled' adds them to an
    n_cal-sized source sample (unweighted union)."""
    if variant not in ("target_only", "pooled"):
        raise ValueError(f"unknown variant {variant!r}")
    oracle = SelectiveOracle(target_test.score, target_test.correct)
    thetas = []
    for _ in range(n_draws):
        cal = target_pool.take(rng.choice(len(target_pool), k, replace=False))
        if variant == "pooled":
            cal = source.take(rng.choice(len(source), n_cal, replace=False)).concat(cal)
        thetas.append(rule.fit(cal.score, cal.correct, alpha, delta))
    return _summarise(thetas, oracle, alpha)
