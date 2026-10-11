"""Synthetic confidence/correctness data with a known ground truth.

Used to test the replay machinery before any real model output exists (no GPU needed).
The numbers it produces say nothing about real models; the knobs only reproduce the
*qualitative* story the paper is about:

  * the small model is miscalibrated (overconfident) even at full precision
  * "int4" mostly preserves how well confidence ranks items but shifts its calibration
    and costs a little accuracy, mostly on items the model was already unsure about
  * a domain shift makes queries harder and the model more overconfident on them
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

_EPS = 1e-6


def _logit(p):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return np.log(p / (1 - p))


def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


@dataclass(frozen=True)
class SyntheticSpec:
    q_alpha: float = 4.0       # q ~ Beta(q_alpha, q_beta) is each item's true P(correct) at reference precision
    q_beta: float = 2.0
    slope: float = 0.7         # logit(score) = slope * logit(q) + bias + noise
    bias: float = 0.8          # > 0: overconfident
    noise_sd: float = 0.6
    int4_acc_drop: float = 0.3   # q' = q * (1 - drop * (1 - q)): loses accuracy where q is low
    int4_bias: float = 0.5       # extra overconfidence at int4
    int4_noise_sd: float = 0.3   # extra score noise at int4, added in quadrature


def shifted(spec: SyntheticSpec, hardness: float = 0.0, extra_bias: float = 0.0) -> SyntheticSpec:
    """A target domain: harder queries (q shifts toward 0) and extra overconfidence."""
    return replace(
        spec,
        q_alpha=spec.q_alpha / (1 + hardness),
        q_beta=spec.q_beta * (1 + hardness),
        bias=spec.bias + extra_bias,
    )


@dataclass(frozen=True)
class Latents:
    """Per-item truth shared across precisions, so the same items can be observed at bf16 and int4."""
    q: np.ndarray  # true P(correct) at bf16
    u: np.ndarray  # item is correct iff u < effective q


@dataclass(frozen=True)
class ItemSet:
    score: np.ndarray    # confidence in (0, 1)
    correct: np.ndarray  # bool

    def __len__(self) -> int:
        return len(self.score)

    def take(self, idx: np.ndarray) -> "ItemSet":
        return ItemSet(self.score[idx], self.correct[idx])

    def concat(self, other: "ItemSet") -> "ItemSet":
        return ItemSet(np.concatenate([self.score, other.score]), np.concatenate([self.correct, other.correct]))


def draw_latents(n: int, spec: SyntheticSpec, rng: np.random.Generator) -> Latents:
    return Latents(q=rng.beta(spec.q_alpha, spec.q_beta, n), u=rng.random(n))


def observe(lat: Latents, spec: SyntheticSpec, precision: str, rng: np.random.Generator) -> ItemSet:
    """What the small model returns at the given precision. rng drives only the score noise."""
    q_eff, bias, noise = lat.q, spec.bias, spec.noise_sd
    if precision == "int4":
        q_eff = lat.q * (1 - spec.int4_acc_drop * (1 - lat.q))
        bias += spec.int4_bias
        noise = float(np.hypot(noise, spec.int4_noise_sd))
    elif precision != "bf16":
        raise ValueError(f"unknown precision {precision!r}")
    score = _sigmoid(spec.slope * _logit(lat.q) + bias + rng.normal(0.0, noise, len(lat.q)))
    return ItemSet(np.clip(score, _EPS, 1 - _EPS), lat.u < q_eff)


def generate(n: int, spec: SyntheticSpec, precision: str, rng: np.random.Generator) -> ItemSet:
    return observe(draw_latents(n, spec, rng), spec, precision, rng)
