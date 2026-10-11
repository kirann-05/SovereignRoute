"""Exact selective risk / acceptance on a fixed labelled test set (draft section 5.6)."""
from __future__ import annotations

from typing import NamedTuple

import numpy as np


class Stats(NamedTuple):
    risk: float        # P(small model wrong | accepted); 0.0 when nothing is accepted
    acceptance: float  # fraction of queries the small model keeps
    n_accepted: int


class SelectiveOracle:
    """Pre-sorts a test set once so that any threshold is evaluated in O(log n);
    the replay loops evaluate thousands of thresholds against the same test set."""

    def __init__(self, score: np.ndarray, correct: np.ndarray):
        order = np.argsort(score)
        self._score = score[order]
        wrong = (~correct[order]).astype(float)
        self._wrong_suffix = np.concatenate([np.cumsum(wrong[::-1])[::-1], [0.0]])

    def stats(self, theta: float) -> Stats:
        first = int(np.searchsorted(self._score, theta, side="left"))
        n = len(self._score) - first
        if n == 0:
            return Stats(0.0, 0.0, 0)
        return Stats(float(self._wrong_suffix[first] / n), n / len(self._score), n)
