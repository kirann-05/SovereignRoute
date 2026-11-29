"""Deferral rules R0-R2 (draft section 5.4). Each rule maps a labelled calibration
sample to a threshold theta; the small model keeps a query iff score >= theta.
theta = +inf means "defer everything".

Signals are confidences in (0, 1), higher = more confident. Every rule scans the same
threshold grid from the most conservative end. The grid must be fixed before the
calibration data is seen, or the fixed-sequence test in LearnThenTest is not valid; build
it from a separate pilot split with grid_from_pilot(). It must also start where
calibration points exist: a grid that opens above every calibration score makes every
rule stop at step one and accept nothing.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np
from scipy.stats import binom
from sklearn.isotonic import IsotonicRegression


def grid_from_pilot(
    pilot_score: np.ndarray, top_acceptance: float = 0.10, bottom_acceptance: float = 0.95, n: int = 200
) -> np.ndarray:
    """Ascending thresholds at quantiles of a pilot sample that is disjoint from the calibration
    and test data: from the one accepting `top_acceptance` of queries down to `bottom_acceptance`.

    top_acceptance is a protocol parameter. The first threshold must hold enough calibration
    points (rule of thumb: n_cal * top_acceptance >= ~100) with a pilot risk well below alpha,
    otherwise one unlucky error there stops the fixed-sequence scan and the rule accepts nothing."""
    levels = np.linspace(1 - bottom_acceptance, 1 - top_acceptance, n)
    return np.unique(np.quantile(pilot_score, levels))


class Rule(Protocol):
    name: str

    def fit(self, score: np.ndarray, correct: np.ndarray, alpha: float, delta: float) -> float: ...


def _suffix_sums(score: np.ndarray, loss: np.ndarray, grid: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each grid[j]: how many points have score >= grid[j], and the summed loss over them."""
    order = np.argsort(score)
    s = score[order]
    loss_suffix = np.concatenate([np.cumsum(loss[order][::-1])[::-1], [0.0]])
    first = np.searchsorted(s, grid, side="left")
    return len(s) - first, loss_suffix[first]


def _theta_from_scan(grid_desc: np.ndarray, passed: np.ndarray) -> float:
    """Walk from the most conservative threshold down; stop at the first failure and
    return the last threshold before it (inf if even the first one fails)."""
    fail = np.flatnonzero(~passed)
    k = int(fail[0]) if fail.size else len(passed)
    return float(grid_desc[k - 1]) if k else np.inf


class FixedThreshold:
    """R0: raw confidence against a constant. The uncalibrated baseline."""

    name = "R0-fixed"

    def __init__(self, theta: float = 0.9):
        self.theta = theta

    def fit(self, score, correct, alpha, delta) -> float:
        return self.theta


class EmpiricalRisk:
    """Plug-in rule: scan down the grid while the *observed* accepted-error rate is <= alpha.
    Same scan order as LearnThenTest with no statistical correction, so any difference
    between the two is due to the test alone."""

    name = "plug-in-empirical"

    def __init__(self, grid: np.ndarray):
        self.grid_desc = grid[::-1]

    def fit(self, score, correct, alpha, delta) -> float:
        if len(score) == 0:
            return np.inf
        n, errors = _suffix_sums(score, (~correct).astype(float), self.grid_desc)
        return _theta_from_scan(self.grid_desc, (n > 0) & (errors <= alpha * n))


class IsotonicPlugIn:
    """R1, the isotonic rule (UCCI-inspired): isotonic regression maps score -> P(correct); scan down the grid while
    the *estimated* accepted error (mean of 1 - p_hat over accepted calibration points) is <= alpha.
    Trusts the calibrator; has no finite-sample guarantee."""

    name = "R1-isotonic"

    def __init__(self, grid: np.ndarray):
        self.grid_desc = grid[::-1]

    def fit(self, score, correct, alpha, delta) -> float:
        if len(score) == 0:
            return np.inf
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=True, out_of_bounds="clip")
        err_hat = 1.0 - iso.fit(score, correct.astype(float)).predict(score)
        n, est_errors = _suffix_sums(score, err_hat, self.grid_desc)
        return _theta_from_scan(self.grid_desc, (n > 0) & (est_errors <= alpha * n))


class LearnThenTest:
    """R2: Learn-then-Test, fixed-sequence version (Angelopoulos et al. 2021).
    For each grid threshold test H: risk(theta) > alpha with the exact binomial tail of the
    observed accepted errors; walk from the most conservative threshold down, stop at the
    first threshold that cannot be rejected. With probability >= 1 - delta over the
    calibration draw, the true selective risk at the returned theta is <= alpha, provided
    calibration and test data are exchangeable. Validity needs the grid and its order to be
    fixed before seeing the data, and holds whatever the shape of risk(theta)."""

    name = "R2-ltt"

    def __init__(self, grid: np.ndarray):
        self.grid_desc = grid[::-1]

    def fit(self, score, correct, alpha, delta) -> float:
        if len(score) == 0:
            return np.inf
        n, errors = _suffix_sums(score, (~correct).astype(float), self.grid_desc)
        p = binom.cdf(errors, np.maximum(n, 1), alpha)
        p[n == 0] = 1.0
        return _theta_from_scan(self.grid_desc, p <= delta)


class LearnThenTestBonferroni:
    """R2b: same binomial tests as LearnThenTest but corrected by Bonferroni over the grid
    (reject H_j iff p_j <= delta / m); returns the lowest certified threshold. Needs no ordering
    and no good starting point, at the price of power, so give it a coarse grid
    (grid_from_pilot(..., n=20)). A robustness check on R2, which is sensitive to where its
    grid starts."""

    name = "R2b-ltt-bonf"

    def __init__(self, grid: np.ndarray):
        self.grid_desc = grid[::-1]

    def fit(self, score, correct, alpha, delta) -> float:
        if len(score) == 0:
            return np.inf
        n, errors = _suffix_sums(score, (~correct).astype(float), self.grid_desc)
        p = binom.cdf(errors, np.maximum(n, 1), alpha)
        p[n == 0] = 1.0
        certified = self.grid_desc[p <= delta / len(self.grid_desc)]
        return float(certified.min()) if certified.size else np.inf
