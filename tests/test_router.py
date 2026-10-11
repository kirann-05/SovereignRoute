import pytest

from orchestration.backend import EngineBackend, NoShots
from orchestration.graph_agent import GraphAgent, domain_of
from orchestration.policy import DeferralPolicy
from orchestration.router import Cascade
from orchestration.schemas import Tier
from study.engines import MockEngine
from study.records import McQuestion

SUBJECTS = ("college_physics", "high_school_us_history", "econometrics", "professional_accounting")
ACCEPT_PATH = ["classify", "answer_small", "verify", "finalize"]
ESCALATE_PATH = ["classify", "answer_small", "verify", "escalate", "finalize"]


def policy(threshold, signal="msp"):
    return DeferralPolicy(
        rule="R2-ltt",
        signal=signal,
        threshold=threshold,
        alpha=0.3,
        delta=0.1,
        n_calibration=100,
        calibrated_on="x",
        created="t",
        calibrated=True,
    )


def questions(n):
    return [
        McQuestion(subject=SUBJECTS[i % 4], question=f"Question {i}: pick the right one?", choices=("w", "x", "y", "z"))
        for i in range(n)
    ]


class Counting(EngineBackend):
    """A backend that counts how often it is asked: the cost the cascade exists to save."""

    def __init__(self, tier, name, config):
        super().__init__(tier, name, MockEngine(config), NoShots())
        self.calls = 0

    def score(self, question):
        self.calls += 1
        return super().score(question)


@pytest.fixture
def backends():
    return Counting(Tier.SMALL, "small", "S_4bit"), Counting(Tier.LARGE, "large", "L_4bit")


def test_a_trusting_policy_never_asks_the_large_model(backends):
    small, large = backends
    cascade = Cascade(small, large, policy(0.0))
    results = [cascade.answer(q) for q in questions(40)]
    assert not any(r.escalated for r in results) and large.calls == 0 and small.calls == 40
    assert all(r.tier is Tier.SMALL and r.answer == r.small.answer and r.large is None for r in results)


@pytest.mark.parametrize("threshold", [None, 2.0])
def test_a_distrustful_policy_always_escalates(backends, threshold):
    small, large = backends
    results = [Cascade(small, large, policy(threshold)).answer(q) for q in questions(40)]
    assert all(r.escalated and r.tier is Tier.LARGE and r.answer == r.large.answer for r in results)
    assert small.calls == large.calls == 40


def test_the_large_model_is_asked_exactly_when_the_policy_defers(backends):
    small, large = backends
    p = policy(0.8)
    cascade = Cascade(small, large, p)
    results = [cascade.answer(q) for q in questions(120)]
    deferred = sum(not p.accepts(r.small.confidence) for r in results)
    assert large.calls == deferred == sum(r.escalated for r in results)
    assert 0 < deferred < 120, "a threshold of 0.8 should split the mock's queries"


def test_a_response_describes_both_tiers_and_the_policy(backends):
    r = Cascade(*backends, policy(2.0)).answer(questions(1)[0])
    assert r.policy.rule == "R2-ltt" and r.threshold == 2.0 and r.latency_ms >= r.small.latency_ms
    assert sum(r.small.probabilities.values()) == pytest.approx(1.0) and r.confidence == r.small.confidence


@pytest.mark.parametrize("signal", ["msp", "margin", "ent"])
def test_the_policy_signal_decides_which_confidence_is_compared(backends, signal):
    r = Cascade(*backends, policy(0.5, signal)).answer(questions(1)[0])
    assert r.confidence == r.small.confidence and 0.0 <= r.confidence <= 1.0


@pytest.mark.parametrize("threshold", [None, 0.0, 0.6, 0.8, 0.95])
def test_the_workflow_makes_the_same_decisions_as_the_cascade(threshold):
    qs = questions(80)
    s1, l1 = Counting(Tier.SMALL, "s", "S_4bit"), Counting(Tier.LARGE, "l", "L_4bit")
    s2, l2 = Counting(Tier.SMALL, "s", "S_4bit"), Counting(Tier.LARGE, "l", "L_4bit")
    cascade, agent = Cascade(s1, l1, policy(threshold)), GraphAgent(s2, l2, policy(threshold))
    for q in qs:
        a, b = cascade.answer(q), agent.run(q)
        assert (a.answer, a.tier, a.escalated, a.confidence) == (b.answer, b.tier, b.escalated, b.confidence)
        assert b.trace == (ESCALATE_PATH if b.escalated else ACCEPT_PATH)
    assert (s1.calls, l1.calls) == (s2.calls, l2.calls)


def test_the_workflow_labels_the_domain_without_letting_it_change_the_decision():
    assert [domain_of(s) for s in SUBJECTS] == ["stem", "humanities", "social_sciences", "other"]
    assert domain_of("not_a_subject") == "other"
    agent = GraphAgent(Counting(Tier.SMALL, "s", "S_4bit"), Counting(Tier.LARGE, "l", "L_4bit"), policy(0.8))
    assert {agent.run(q).domain for q in questions(8)} == {"stem", "humanities", "social_sciences", "other"}
