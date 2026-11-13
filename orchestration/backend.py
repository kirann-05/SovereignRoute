"""Model backends: what the service asks, independent of which model answers.

`ModelBackend` is the interface the service depends on. `EngineBackend` adapts the study's `McEngine`
(the code that runs a model and reads its answer-letter probabilities) to that interface, and
`create_backends` chooses mock or real models from the settings. Adding a third kind of model means
writing one engine and one line in the factory; nothing else in the service changes.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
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

    Every call into the engine runs on one dedicated thread that the backend owns. That does two jobs.
    It serialises requests, because the engine keeps a single mutable few-shot cache. And it keeps a real
    model on the thread that created it: MLX binds its GPU streams to the creating thread, while a web
    server answers each request on whichever worker thread is free. Build a real engine with `create`,
    which runs the factory on the backend's own thread; a ready-made engine that is not bound to a thread
    (the mock) can be passed to the constructor directly.
    """

    def __init__(self, tier: Tier, name: str, engine: McEngine, shots: ShotProvider, worker: ThreadPoolExecutor | None = None):
        self.tier, self.name = tier, name
        self._engine, self._shots = engine, shots
        self._subject: str | None = None
        self._worker = worker or ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"engine-{name}")

    @classmethod
    def create(cls, tier: Tier, name: str, factory: Callable[[], McEngine], shots: ShotProvider) -> EngineBackend:
        """Build the engine on the thread that will run it for the rest of its life."""
        worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"engine-{name}")
        return cls(tier, name, worker.submit(factory).result(), shots, worker)

    def score(self, question: McQuestion) -> BackendScore:
        if not self._shots.has(question.subject):
            raise UnknownSubjectError(f"no few-shot examples for subject {question.subject!r}")
        return self._worker.submit(self._score_on_worker, question).result()

    def _score_on_worker(self, question: McQuestion) -> BackendScore:
        t0 = time.perf_counter()
        if question.subject != self._subject:
            self._engine.start_subject(question.subject, self._shots.shots(question.subject))
            self._subject = question.subject
        logprobs, n_tokens = self._engine.letter_logprobs(question)
        return BackendScore(logprobs, n_tokens, (time.perf_counter() - t0) * 1000)

    def describe(self) -> dict:
        return {"tier": self.tier.value, "name": self.name, **self._worker.submit(self._engine.describe).result()}

    def close(self) -> None:
        self._worker.submit(self._engine.close).result()
        self._worker.shutdown(wait=True)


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

        small_repo, large_repo, budget = settings.small_repo, settings.large_repo, settings.prefix_cache_tokens
        return (
            EngineBackend.create(Tier.SMALL, small_repo, lambda: MlxMcEngine(small_repo, "S_4bit", budget), shots),
            EngineBackend.create(Tier.LARGE, large_repo, lambda: MlxMcEngine(large_repo, "L_4bit", budget), shots),
        )
    raise ValueError(f"unknown backend {settings.backend!r}; choose 'mock' or 'mlx'")
