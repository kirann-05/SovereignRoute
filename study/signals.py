"""From logged letter log-probabilities to correctness and confidence signals (draft section 5.3).

Every signal is a confidence in [0, 1], higher = more confident, computed from the four letter
probabilities renormalised to sum to one. The renormalisation hides how much probability sat on
invalid tokens; that is tracked separately as valid_mass and should be near 1.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from scipy.special import logsumexp

from study.records import LETTERS, McRecord
from study.synthetic import ItemSet

SIGNALS = ("msp", "margin", "ent")
_LN4 = np.log(4.0)


def letter_probs(letter_logprobs: dict[str, float]) -> np.ndarray:
    v = np.array([letter_logprobs[letter] for letter in LETTERS], dtype=np.float64)
    return np.exp(v - logsumexp(v))


def signals_from_probs(p: np.ndarray) -> tuple[float, float, float]:
    """(msp, margin, entropy-based confidence) of a 4-way distribution."""
    top2 = np.sort(p)[-2:]
    msp = float(top2[1])
    margin = float(top2[1] - top2[0])
    nz = p[p > 0]
    entropy = float(-(nz * np.log(nz)).sum())
    return msp, margin, float(np.clip(1.0 - entropy / _LN4, 0.0, 1.0))


def confidence(p: np.ndarray, signal: str) -> float:
    """One named confidence signal of a 4-way distribution (the one a deferral policy is built on)."""
    if signal not in SIGNALS:
        raise ValueError(f"unknown signal {signal!r}; choose from {SIGNALS}")
    return dict(zip(SIGNALS, signals_from_probs(p), strict=True))[signal]


@dataclass(frozen=True)
class Scored:
    config_id: str
    item_id: np.ndarray
    subject: np.ndarray
    group: np.ndarray
    correct: np.ndarray
    valid_mass: np.ndarray
    msp: np.ndarray
    margin: np.ndarray
    ent: np.ndarray

    def __len__(self) -> int:
        return len(self.item_id)

    def signal(self, name: str) -> np.ndarray:
        if name not in SIGNALS:
            raise ValueError(f"unknown signal {name!r}; choose from {SIGNALS}")
        return getattr(self, name)

    def select(self, mask: np.ndarray) -> Scored:
        return Scored(
            self.config_id,
            *(getattr(self, f)[mask] for f in ("item_id", "subject", "group", "correct", "valid_mass", "msp", "margin", "ent")),
        )

    def itemset(self, signal: str) -> ItemSet:
        """The bridge to the replay code: scores and correctness, nothing else."""
        return ItemSet(self.signal(signal).astype(np.float64), self.correct.astype(bool))

    @property
    def accuracy(self) -> float:
        return float(self.correct.mean())


def derive(records: Iterable[McRecord]) -> Scored:
    rows = list(records)
    if not rows:
        raise ValueError("no records")
    configs = {r.config_id for r in rows}
    if len(configs) != 1:
        raise ValueError(f"derive() takes one configuration at a time, got {sorted(configs)}")
    keys = [r.key for r in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate (dataset, item_id) rows in the log")
    probs = [letter_probs(r.letter_logprobs) for r in rows]
    sig = np.array([signals_from_probs(p) for p in probs])
    correct = np.array([LETTERS[int(np.argmax(p))] == r.gold for p, r in zip(probs, rows, strict=True)])
    return Scored(
        config_id=rows[0].config_id,
        item_id=np.array([r.item_id for r in rows], dtype=object),
        subject=np.array([r.subject for r in rows], dtype=object),
        group=np.array([r.group for r in rows], dtype=object),
        correct=correct,
        valid_mass=np.array([r.valid_mass for r in rows]),
        msp=sig[:, 0],
        margin=sig[:, 1],
        ent=sig[:, 2],
    )


def align(*scored: Scored) -> list[Scored]:
    """Restrict every configuration to the items all of them have, in one common order.
    Paired comparisons (the same question at BF16 and 4-bit) need exactly this."""
    common = set(scored[0].item_id)
    for s in scored[1:]:
        common &= set(s.item_id)
    order = sorted(common)
    out = []
    for s in scored:
        index = {iid: i for i, iid in enumerate(s.item_id)}
        out.append(s.select(np.array([index[iid] for iid in order], dtype=int)))
    return out
