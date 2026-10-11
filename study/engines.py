"""The interface between the collector and a model, plus a deterministic mock.

The collector never touches a model directly. It talks to an McEngine, so the whole pipeline
(collect -> log -> derive -> replay) runs on a laptop with no model at all, and the real MLX
engine is swapped in without changing anything downstream.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import Protocol

import numpy as np

from study.records import LETTERS, McItem, McQuestion


class McEngine(Protocol):
    def start_subject(self, subject: str, shots: Sequence[McItem]) -> None:
        """Called whenever the subject changes; the engine may cache the few-shot prefix."""

    def letter_logprobs(self, item: McQuestion) -> tuple[dict[str, float], int]:
        """(log P of each answer letter, number of query tokens processed)."""

    def describe(self) -> dict:
        """Everything needed to say exactly what produced the numbers."""

    def close(self) -> None: ...


def _seed(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256("|".join(parts).encode()).digest()[:8], "big")


class MockEngine:
    """Synthetic model with the same qualitative behaviour as study/synthetic.py: overconfident, a
    bigger model is more accurate, 4-bit loses accuracy where the model was already unsure and
    becomes more overconfident while ranking about as well. Deterministic in (config_id, item_id),
    and the same item has the same latent difficulty under every config."""

    def __init__(self, config_id: str):
        self.config_id = config_id
        self.small = config_id.startswith("S")
        self.four_bit = "4bit" in config_id
        self.subjects_started: list[str] = []

    def start_subject(self, subject: str, shots: Sequence[McItem]) -> None:
        self.subjects_started.append(subject)

    def letter_logprobs(self, item: McQuestion) -> tuple[dict[str, float], int]:
        # A benchmark item has a gold answer and a stable id. A live question has neither, so the mock
        # derives a pseudo-answer and an id from the question text; it only has to be deterministic.
        gold = item.gold if isinstance(item, McItem) else LETTERS[_seed("gold", item.question) % 4]
        item_id = item.item_id if isinstance(item, McItem) else item.question
        item_rng = np.random.default_rng(_seed("item", item_id))
        q = float(item_rng.beta(4.0 if self.small else 6.0, 2.0))
        u = float(item_rng.random())
        wrong = [letter for letter in LETTERS if letter != gold][int(item_rng.integers(3))]
        rng = np.random.default_rng(_seed("cfg", self.config_id, item_id))
        q_eff = q * (1 - 0.3 * (1 - q)) if self.four_bit else q
        pred = gold if u < q_eff else wrong
        bias = 0.8 + (0.5 if self.four_bit else 0.0)
        noise = float(np.hypot(0.6, 0.3 if self.four_bit else 0.0))
        z = 0.7 * np.log(q / (1 - q)) + bias + rng.normal(0.0, noise)
        p_top = 0.25 + 0.75 / (1 + np.exp(-z))
        others = rng.dirichlet([1.0, 1.0, 1.0]) * (1 - p_top)
        probs = dict(zip([letter for letter in LETTERS if letter != pred], others, strict=True))
        probs[pred] = p_top
        mass = 0.97 - 0.02 * float(rng.random())
        return {letter: float(np.log(probs[letter] * mass)) for letter in LETTERS}, max(1, len(item.question) // 4)

    def describe(self) -> dict:
        return {"engine": "mock", "config_id": self.config_id}

    def close(self) -> None:
        pass
