"""The API contract: every request and response shape the service exposes.

Everything else in the service is built against these models. Change one here and the compiler of
choice (the tests, and FastAPI's generated OpenAPI document) shows who is affected, so a change to
this file is a deliberate act.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Letter = Literal["A", "B", "C", "D"]
Signal = Literal["msp", "margin", "ent"]

MAX_QUESTION_CHARS = 8000  # bounds the work one request can ask for (non-functional requirement NFR-2)
MAX_CHOICE_CHARS = 2000


class Tier(StrEnum):
    SMALL = "small"
    LARGE = "large"


class QuestionRequest(BaseModel):
    """A four-option multiple-choice question."""

    model_config = ConfigDict(extra="forbid")

    subject: str = Field(
        min_length=1, max_length=100, description="MMLU subject, e.g. 'college_physics'; it selects the few-shot examples"
    )
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    choices: list[str] = Field(min_length=4, max_length=4, description="exactly four options, A to D in order")

    @field_validator("question")
    @classmethod
    def _question_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("question must not be blank")
        return v

    @field_validator("choices")
    @classmethod
    def _choices_ok(cls, v: list[str]) -> list[str]:
        for c in v:
            if not c.strip():
                raise ValueError("choices must not be blank")
            if len(c) > MAX_CHOICE_CHARS:
                raise ValueError(f"a choice is longer than {MAX_CHOICE_CHARS} characters")
        return v


class PolicyInfo(BaseModel):
    """The deferral policy in force, with the provenance an auditor needs."""

    rule: str
    signal: Signal
    threshold: float | None = Field(
        description="accept the small tier's answer iff its confidence is at least this; null means always escalate"
    )
    alpha: float | None = Field(
        description="target error rate among answers the small tier keeps; null for the uncalibrated default"
    )
    delta: float | None = Field(
        description="allowed probability that the calibration misses that target; null for the uncalibrated default"
    )
    n_calibration: int
    calibrated_on: str
    created: str
    calibrated: bool = Field(description="false for the built-in default, which has no statistical backing")
    build: dict | None = Field(default=None, description="fingerprint of the model build the threshold was calibrated on")
    certificate: Literal["verified", "unverified", "mismatch"] = Field(
        default="unverified",
        description="whether the loaded small model is that build; on 'mismatch' the threshold is withdrawn",
    )
    certificate_differences: list[str] = Field(default_factory=list)


class TierScore(BaseModel):
    """What one tier said about the question."""

    tier: Tier
    model: str
    answer: Letter
    probabilities: dict[Letter, float]
    confidence: float
    latency_ms: float


class AnswerResponse(BaseModel):
    answer: Letter
    tier: Tier = Field(description="the tier whose answer is returned")
    escalated: bool
    confidence: float = Field(description="the small tier's confidence under the policy's signal")
    threshold: float | None
    small: TierScore
    large: TierScore | None = None
    policy: PolicyInfo
    latency_ms: float


class AgentResponse(AnswerResponse):
    domain: str = Field(description="MMLU group of the subject (stem, humanities, social_sciences, other)")
    trace: list[str] = Field(description="the workflow nodes visited, in order")


class HealthResponse(BaseModel):
    status: Literal["ok"]
    backend: str
    small_model: str
    large_model: str
    policy_calibrated: bool


class ErrorResponse(BaseModel):
    detail: str
