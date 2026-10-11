"""The same cascade as an explicit workflow, built with LangGraph.

    START -> classify -> answer_small -> verify --accept--> finalize -> END
                                           |                   ^
                                           +--defer--> escalate+

LangGraph adds control flow, not capability: there is still one task (answer a multiple-choice question)
and two models. What the graph buys is a visible, testable sequence of steps, a trace of which ones ran,
and a place to add steps later (a retry, a human-review branch) without touching the others.
"""

from __future__ import annotations

import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from orchestration.backend import ModelBackend
from orchestration.policy import DeferralPolicy
from orchestration.router import build_response, tier_score
from orchestration.schemas import AgentResponse, TierScore
from study.mmlu import GROUP_OF_SUBJECT
from study.records import McQuestion


class AgentState(TypedDict, total=False):
    question: McQuestion
    started: float
    domain: str
    small: TierScore
    large: TierScore | None
    accepted: bool
    trace: list[str]
    response: AgentResponse


def domain_of(subject: str) -> str:
    """The question's MMLU group, used to label results; it does not influence the routing decision."""
    return GROUP_OF_SUBJECT.get(subject, "other")


class GraphAgent:
    def __init__(self, small: ModelBackend, large: ModelBackend, policy: DeferralPolicy):
        self.small, self.large, self.policy = small, large, policy
        self._graph = self._build()

    # -- nodes: each takes the state and returns only the keys it changes -------------------------------
    def _classify(self, state: AgentState) -> AgentState:
        return {"domain": domain_of(state["question"].subject), "trace": state["trace"] + ["classify"]}

    def _answer_small(self, state: AgentState) -> AgentState:
        small = tier_score(self.small, state["question"], self.policy.signal)
        return {"small": small, "trace": state["trace"] + ["answer_small"]}

    def _verify(self, state: AgentState) -> AgentState:
        return {"accepted": self.policy.accepts(state["small"].confidence), "trace": state["trace"] + ["verify"]}

    def _escalate(self, state: AgentState) -> AgentState:
        large = tier_score(self.large, state["question"], self.policy.signal)
        return {"large": large, "trace": state["trace"] + ["escalate"]}

    def _finalize(self, state: AgentState) -> AgentState:
        base = build_response(self.policy, state["small"], state.get("large"), state["started"])
        trace = state["trace"] + ["finalize"]
        return {"response": AgentResponse(**base.model_dump(), domain=state["domain"], trace=trace), "trace": trace}

    @staticmethod
    def _after_verify(state: AgentState) -> str:
        return "finalize" if state["accepted"] else "escalate"

    def _build(self):
        graph = StateGraph(AgentState)
        for name, node in (
            ("classify", self._classify),
            ("answer_small", self._answer_small),
            ("verify", self._verify),
            ("escalate", self._escalate),
            ("finalize", self._finalize),
        ):
            graph.add_node(name, node)
        graph.add_edge(START, "classify")
        graph.add_edge("classify", "answer_small")
        graph.add_edge("answer_small", "verify")
        graph.add_conditional_edges("verify", self._after_verify, {"finalize": "finalize", "escalate": "escalate"})
        graph.add_edge("escalate", "finalize")
        graph.add_edge("finalize", END)
        return graph.compile()

    def run(self, question: McQuestion) -> AgentResponse:
        final = self._graph.invoke({"question": question, "started": time.perf_counter(), "trace": []})
        return final["response"]
