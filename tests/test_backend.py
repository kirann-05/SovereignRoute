import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from orchestration.backend import EngineBackend, MmluDevShots, NoShots, UnknownSubjectError, create_backends
from orchestration.config import Settings
from orchestration.schemas import Tier
from study.engines import MockEngine
from study.records import McQuestion


def question(subject="college_physics", text="What is the unit of force?"):
    return McQuestion(subject=subject, question=text, choices=("newton", "joule", "watt", "pascal"))


class OnlyPhysics:
    def has(self, subject):
        return subject == "college_physics"

    def shots(self, subject):
        return []


def test_the_engine_is_told_about_a_subject_only_when_it_changes():
    engine = MockEngine("S_4bit")
    backend = EngineBackend(Tier.SMALL, "m", engine, NoShots())
    for subject in ("college_physics", "college_physics", "econometrics", "econometrics", "college_physics"):
        backend.score(question(subject))
    assert engine.subjects_started == ["college_physics", "econometrics", "college_physics"]


def test_a_subject_without_examples_is_refused_before_any_model_work():
    engine = MockEngine("S_4bit")
    backend = EngineBackend(Tier.SMALL, "m", engine, OnlyPhysics())
    with pytest.raises(UnknownSubjectError, match="econometrics"):
        backend.score(question("econometrics"))
    assert engine.subjects_started == []


def test_a_score_has_the_four_letters_a_token_count_and_a_latency():
    s = EngineBackend(Tier.LARGE, "m", MockEngine("L_4bit"), NoShots()).score(question())
    assert set(s.letter_logprobs) == {"A", "B", "C", "D"} and s.n_query_tokens > 0 and s.latency_ms >= 0


def test_the_mock_answers_a_live_question_deterministically():
    backend = EngineBackend(Tier.SMALL, "m", MockEngine("S_4bit"), NoShots())
    assert backend.score(question()).letter_logprobs == backend.score(question()).letter_logprobs
    assert backend.score(question()).letter_logprobs != backend.score(question(text="A different question?")).letter_logprobs


def test_dev_shots_come_from_the_parquet_files(mmlu_dir):
    shots = MmluDevShots(mmlu_dir)
    assert shots.has("college_physics") and not shots.has("virology")
    assert len(shots.shots("college_physics")) == 5


def test_the_factory_builds_a_mock_pair():
    small, large = create_backends(Settings(backend="mock"))
    assert (small.tier, large.tier) == (Tier.SMALL, Tier.LARGE) and small.describe()["engine"] == "mock"


@pytest.mark.parametrize(
    "settings, message",
    [
        (Settings(backend="quantum"), "unknown backend"),
        (Settings(backend="mlx"), "SR_SMALL_REPO"),
        (Settings(backend="mlx", small_repo="a", large_repo="b"), "SR_MMLU_DIR"),
    ],
)
def test_the_factory_rejects_a_misconfiguration(settings, message):
    with pytest.raises(ValueError, match=message):
        create_backends(settings)


def test_settings_are_read_from_the_environment():
    s = Settings.from_env({"SR_BACKEND": "mlx", "SR_SMALL_REPO": "a/b", "SR_POLICY_PATH": "/tmp/p.json"})
    assert (s.backend, s.small_repo, str(s.policy_path), s.large_repo, s.mmlu_dir) == ("mlx", "a/b", "/tmp/p.json", None, None)
    assert Settings.from_env({}).backend == "mock"
    assert Settings.from_env({}).prefix_cache_tokens == 4096
    assert Settings.from_env({"SR_PREFIX_CACHE_TOKENS": "0"}).prefix_cache_tokens == 0


def test_concurrent_requests_never_overlap_inside_the_engine():
    """The engine holds one mutable few-shot cache. Two requests inside it at once would corrupt it."""

    class Probe:
        def __init__(self):
            self.inside, self.max_inside, self.guard = 0, 0, threading.Lock()

        def start_subject(self, subject, shots):
            pass

        def letter_logprobs(self, q):
            with self.guard:
                self.inside += 1
                self.max_inside = max(self.max_inside, self.inside)
            time.sleep(0.002)
            with self.guard:
                self.inside -= 1
            return {"A": -0.1, "B": -3.0, "C": -3.0, "D": -3.0}, 5

        def describe(self):
            return {}

        def close(self):
            pass

    probe = Probe()
    backend = EngineBackend(Tier.SMALL, "m", probe, NoShots())
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: backend.score(question(text=f"q{i}")), range(40)))
    assert probe.max_inside == 1


def test_an_engine_is_built_and_used_on_one_dedicated_thread():
    """MLX binds its GPU streams to the thread that creates them, so the engine must never hop threads,
    however many request threads the web server uses."""
    created, used = set(), set()

    class Probe:
        def __init__(self):
            created.add(threading.get_ident())

        def start_subject(self, subject, shots):
            used.add(threading.get_ident())

        def letter_logprobs(self, q):
            used.add(threading.get_ident())
            return {"A": -0.1, "B": -3.0, "C": -3.0, "D": -3.0}, 5

        def describe(self):
            used.add(threading.get_ident())
            return {}

        def close(self):
            used.add(threading.get_ident())

    backend = EngineBackend.create(Tier.SMALL, "m", Probe, NoShots())
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda i: backend.score(question(text=f"q{i}")), range(12)))
    backend.describe()
    backend.close()
    assert len(created) == 1 and used == created
    assert threading.get_ident() not in created
