"""Service settings, read from the environment so the same code runs in a test, on a laptop and in a container."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    backend: str = "mock"  # "mock" (no model, anywhere) or "mlx" (real models, Apple Silicon)
    small_repo: str | None = None  # Hugging Face repo of the small model, already in the local cache
    large_repo: str | None = None
    policy_path: Path | None = None
    mmlu_dir: Path | None = None  # holds dev-*.parquet: the few-shot examples the prompt needs
    prefix_cache_tokens: int = 4096  # per model: how many subjects' prompt prefixes stay cached (about 0.5 GB each)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        path = lambda key: Path(env[key]) if env.get(key) else None  # noqa: E731
        return cls(
            backend=env.get("SR_BACKEND", "mock"),
            small_repo=env.get("SR_SMALL_REPO"),
            large_repo=env.get("SR_LARGE_REPO"),
            policy_path=path("SR_POLICY_PATH"),
            mmlu_dir=path("SR_MMLU_DIR"),
            prefix_cache_tokens=int(env.get("SR_PREFIX_CACHE_TOKENS", "4096")),
        )
