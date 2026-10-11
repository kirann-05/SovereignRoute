"""Log format for the collection run (docs/collection-harness-spec.md).

One JSON line per (config, item). Logs are append-only and hold only what the model produced.
Correctness and confidence signals are derived offline (study/signals.py), so a scoring bug
never needs another run on the model.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

LETTERS = ("A", "B", "C", "D")


class McQuestion(BaseModel):
    """A four-option multiple-choice question as a live request carries it: no gold answer."""

    model_config = ConfigDict(frozen=True)

    subject: str
    question: str
    choices: tuple[str, str, str, str]


class McItem(McQuestion):
    """A benchmark question: a McQuestion plus its place in a dataset and its gold answer."""

    dataset: str
    item_id: str
    group: str
    gold: str

    @field_validator("gold")
    @classmethod
    def _gold_is_a_letter(cls, v: str) -> str:
        if v not in LETTERS:
            raise ValueError(f"gold must be one of {LETTERS}, got {v!r}")
        return v


class McRecord(BaseModel):
    """What one model configuration returned for one item."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    config_id: str
    dataset: str
    item_id: str
    subject: str
    group: str
    prompt_template_id: str
    gold: str
    # log P(letter) from the full-vocabulary softmax at the answer position, summed over the
    # token variants of the letter (" A" and "A"). Nothing is renormalised here.
    letter_logprobs: dict[str, float]
    # Probability mass that sits on the four valid letters. Low values mean the prompt is
    # wrong for this model, so every confidence signal built from it is suspect.
    valid_mass: float
    n_query_tokens: int
    ts: str

    @field_validator("letter_logprobs")
    @classmethod
    def _four_log_probabilities(cls, v: dict[str, float]) -> dict[str, float]:
        if set(v) != set(LETTERS):
            raise ValueError(f"letter_logprobs needs exactly {LETTERS}, got {sorted(v)}")
        for letter, lp in v.items():
            if not math.isfinite(lp) or lp > 1e-6:
                raise ValueError(f"letter_logprobs[{letter!r}]={lp} is not a finite log-probability")
        return v

    @model_validator(mode="after")
    def _valid_mass_matches_the_logprobs(self) -> McRecord:
        mass = sum(math.exp(lp) for lp in self.letter_logprobs.values())
        if abs(mass - self.valid_mass) > 1e-6:
            raise ValueError(f"valid_mass={self.valid_mass} does not match the letter_logprobs (sum is {mass})")
        return self

    @property
    def key(self) -> tuple[str, str]:
        return (self.dataset, self.item_id)


def repair_truncated_tail(path: Path) -> int:
    """If a run was killed mid-write the file ends in a partial line. Drop it so the next append
    starts on a clean line. Returns the number of bytes removed. Only the tail is ever repaired;
    a corrupt line anywhere else is an error when the file is read."""
    if not path.exists() or path.stat().st_size == 0:
        return 0
    data = path.read_bytes()
    if data.endswith(b"\n"):
        return 0
    keep = data.rfind(b"\n") + 1
    path.write_bytes(data[:keep])
    return len(data) - keep


def read_records(path: Path) -> Iterator[McRecord]:
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield McRecord.model_validate_json(line)
            except ValueError as e:
                raise ValueError(f"{path}:{n}: {e}") from e


def done_keys(path: Path) -> set[tuple[str, str]]:
    return {r.key for r in read_records(path)} if path.exists() else set()


def write_json(path: Path, obj: dict) -> None:
    """Atomic write, so a crash never leaves a half-written manifest."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    tmp.replace(path)
