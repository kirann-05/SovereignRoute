"""The cascade: ask the small model, keep its answer if the policy trusts it, otherwise ask the large one.

This is the whole routing decision in one place. The LangGraph agent (graph_agent.py) runs the same steps as
a state machine and must reach the same decisions; a test holds the two together.
"""

from __future__ import annotations

import time

import numpy as np

from orchestration.backend import ModelBackend
from orchestration.policy import DeferralPolicy
from orchestration.schemas import AnswerResponse, Letter, TierScore
from study.records import LETTERS, McQuestion
from study.signals import confidence, letter_probs


def tier_score(backend: ModelBackend, question: McQuestion, signal: str) -> TierScore:
    """Run one tier and summarise it: its answer, its probabilities, and its confidence under `signal`."""
    result = backend.score(question)
    probs = letter_probs(result.letter_logprobs)
    best: Letter = LETTERS[int(np.argmax(probs))]  # type: ignore[assignment]
    return TierScore(
        tier=backend.tier,
        model=backend.name,
        answer=best,
        probabilities={letter: float(p) for letter, p in zip(LETTERS, probs, strict=True)},
        confidence=confidence(probs, signal),
        latency_ms=result.latency_ms,
    )


def build_response(policy: DeferralPolicy, small: TierScore, large: TierScore | None, started: float) -> AnswerResponse:
    """Assemble the reply. Shared by the cascade and the agent so that they cannot drift apart."""
    final = large or small
    return AnswerResponse(
        answer=final.answer,
        tier=final.tier,
        escalated=large is not None,
        confidence=small.confidence,
        threshold=policy.threshold,
        small=small,
        large=large,
        policy=policy.info(),
        latency_ms=(time.perf_counter() - started) * 1000,
    )


class Cascade:
    def __init__(self, small: ModelBackend, large: ModelBackend, policy: DeferralPolicy):
        self.small, self.large, self.policy = small, large, policy

    def answer(self, question: McQuestion) -> AnswerResponse:
        started = time.perf_counter()
        small = tier_score(self.small, question, self.policy.signal)
        if self.policy.accepts(small.confidence):
            return build_response(self.policy, small, None, started)
        return build_response(self.policy, small, tier_score(self.large, question, self.policy.signal), started)
