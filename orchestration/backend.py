"""Model backends: what the service asks, independent of which model answers.

`ModelBackend` is the interface the service depends on. `EngineBackend` adapts the study's `McEngine`
(the code that runs a model and reads its answer-letter probabilities) to that interface, and
`create_backends` chooses mock or real models from the settings. Adding a third kind of model means
writing one engine and one line in the factory; nothing else in the service changes.
"""

from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from orchestration.config import Settings
from orchestration.schemas import Tier
from study.engines import McEngine, MockEngine
from study.mmlu import load_split, shots_by_subject
from study.records import McItem, McQuestion


class UnknownSubjectError(ValueError):
    """The request names a subject for which there are no few-shot examples to build the prompt from."""


@dataclass(frozen=True)
class BackendScore:
    letter_logprobs: dict[str, float]
    n_query_tokens: int
    latency_ms: float


class ModelBackend(ABC):
    tier: Tier
    name: str

    @abstractmethod
    def score(self, question: McQuestion) -> BackendScore:
        """Log-probability of each answer letter for the question."""

    @abstractmethod
    def describe(self) -> dict: ...

    def close(self) -> None:  # noqa: B027  (an optional hook: backends with nothing to release need not override it)
        pass


class ShotProvider(Protocol):
    def has(self, subject: str) -> bool: ...
    def shots(self, subject: str) -> list[McItem]: ...


class NoShots:
    """For the mock: accepts any subject and supplies no examples (the mock does not read the prompt)."""

    def has(self, subject: str) -> bool:
        return True

    def shots(self, subject: str) -> list[McItem]:
        return []


class MmluDevShots:
    """The five MMLU dev examples per subject: the same few-shot prefix the model was calibrated with."""

    def __init__(self, mmlu_dir: Path | str, k: int = 5):
        self._by_subject = shots_by_subject(load_split(mmlu_dir, "dev"), k)

    def has(self, subject: str) -> bool:
        return subject in self._by_subject

    def shots(self, subject: str) -> list[McItem]:
        return self._by_subject[subject]


class EngineBackend(ModelBackend):
    """Adapter: presents a `McEngine` as a `ModelBackend`.

    The engine keeps one few-shot prefix cached at a time, so it is told about a new subject only when the
    subject changes, and a lock keeps concurrent requests from interleaving inside it.
    """

    def __init__(self, tier: Tier, name: str, engine: McEngine, shots: ShotProvider):
        self.tier, self.name = tier, name
        self._engine, self._shots = engine, shots
        self._subject: str | None = None
        self._lock = threading.Lock()

    def score(self, question: McQuestion) -> BackendScore:
        if not self._shots.has(question.subject):
            raise UnknownSubjectError(f"no few-shot examples for subject {question.subject!r}")
        with self._lock:
            t0 = time.perf_counter()
            if question.subject != self._subject:
                self._engine.start_subject(question.subject, self._shots.shots(question.subject))
                self._subject = question.subject
            logprobs, n_tokens = self._engine.letter_logprobs(question)
            return BackendScore(logprobs, n_tokens, (time.perf_counter() - t0) * 1000)

    def describe(self) -> dict:
        return {"tier": self.tier.value, "name": self.name, **self._engine.describe()}

    def close(self) -> None:
        self._engine.close()


def create_backends(settings: Settings) -> tuple[ModelBackend, ModelBackend]:
    """Factory: (small, large) backends for the configured kind of model."""
    shots: ShotProvider = MmluDevShots(settings.mmlu_dir) if settings.mmlu_dir else NoShots()
    if settings.backend == "mock":
        return (
            EngineBackend(Tier.SMALL, "mock-small", MockEngine("S_4bit"), shots),
            EngineBackend(Tier.LARGE, "mock-large", MockEngine("L_4bit"), shots),
        )
    if settings.backend == "mlx":
        if not (settings.small_repo and settings.large_repo):
            raise ValueError("the mlx backend needs SR_SMALL_REPO and SR_LARGE_REPO")
        if settings.mmlu_dir is None:
            raise ValueError("the mlx backend needs SR_MMLU_DIR: the prompt is built from its few-shot examples")
        from study.mlx_engine import MlxMcEngine  # imported here so the mock path works without MLX installed

        return (
            EngineBackend(Tier.SMALL, settings.small_repo, MlxMcEngine(settings.small_repo, "S_4bit"), shots),
            EngineBackend(Tier.LARGE, settings.large_repo, MlxMcEngine(settings.large_repo, "L_4bit"), shots),
        )
    raise ValueError(f"unknown backend {settings.backend!r}; choose 'mock' or 'mlx'")
