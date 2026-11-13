import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from evaluation.harness import EvalReport, TransportError, evaluate, main, percentile, to_payload
from orchestration.config import Settings
from orchestration.main import create_app
from orchestration.policy import DeferralPolicy
from tests.conftest import make_items


@pytest.mark.parametrize("q", [0, 1, 25, 50, 90, 95, 99, 100])
def test_percentile_matches_numpy(q):
    values = np.random.default_rng(0).exponential(100, 257).tolist()
    assert percentile(values, q) == pytest.approx(np.percentile(values, q))


def test_p95_is_never_below_p50():
    # the earlier scaffold used the wrong interpolation weight and could produce p95 < p50
    for seed in range(50):
        values = np.random.default_rng(seed).uniform(0, 1000, int(np.random.default_rng(seed).integers(2, 40))).tolist()
        assert percentile(values, 95) >= percentile(values, 50)


def test_percentile_edge_cases():
    assert percentile([7.0], 95) == 7.0 and percentile([1, 3], 50) == 2.0
    with pytest.raises(ValueError):
        percentile([], 50)
    with pytest.raises(ValueError):
        percentile([1], 101)


class Scripted:
    """A transport that replays canned responses, so every metric can be checked by hand."""

    def __init__(self, responses):
        self.responses = list(responses)

    def post(self, path, payload):
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def resp(answer, escalated, small_ms=10.0, large_ms=40.0):
    return {
        "answer": answer,
        "escalated": escalated,
        "small": {"latency_ms": small_ms},
        "large": {"latency_ms": large_ms} if escalated else None,
    }


def test_metrics_are_computed_from_the_answers_and_routing():
    items = make_items(4)  # golds are A, B, C, D in order
    transport = Scripted([resp("A", False), resp("D", False), resp("C", True), resp("A", True)])
    report = evaluate(transport, items)
    assert report.accuracy == 0.5 and report.escalation_rate == 0.5
    assert report.accepted_accuracy == 0.5 and report.escalated_accuracy == 0.5
    assert report.mean_small_ms == 10.0 and report.mean_large_ms == 40.0
    assert report.n_requests == 4 and report.n_errors == 0
    assert report.estimated_speedup_vs_always_large == pytest.approx(40.0 / report.latency_ms_mean)


def test_a_cascade_that_never_escalates_reports_no_large_model_numbers():
    report = evaluate(Scripted([resp("A", False), resp("B", False)]), make_items(2))
    assert report.mean_large_ms is None and report.escalated_accuracy is None and report.estimated_speedup_vs_always_large is None
    assert report.accepted_accuracy == 1.0


def test_failed_requests_are_counted_and_the_run_continues():
    report = evaluate(Scripted([TransportError("boom"), resp("B", False)]), make_items(2))
    assert report.n_errors == 1 and report.n_requests == 2 and report.accuracy == 1.0


def test_a_dead_service_is_an_error_not_a_zero_accuracy():
    with pytest.raises(RuntimeError, match="all 2 requests failed"):
        evaluate(Scripted([TransportError("x"), TransportError("y")]), make_items(2))


def test_the_payload_has_no_gold_answer():
    payload = to_payload(make_items(1)[0])
    assert set(payload) == {"subject", "question", "choices"} and len(payload["choices"]) == 4


class ClientTransport:
    def __init__(self, client):
        self.client = client

    def post(self, path, payload):
        r = self.client.post(path, json=payload)
        if r.status_code != 200:
            raise TransportError(r.text)
        return r.json()


def test_against_the_real_app_with_mock_models():
    policy = DeferralPolicy(
        rule="R2-ltt",
        signal="msp",
        threshold=0.8,
        alpha=0.3,
        delta=0.1,
        n_calibration=100,
        calibrated_on="x",
        created="t",
        calibrated=True,
    )
    items = make_items(120)
    with TestClient(create_app(Settings(), policy=policy)) as c:
        for endpoint in ("/answer", "/agent/run"):
            r = evaluate(ClientTransport(c), items, endpoint)
            assert isinstance(r, EvalReport) and r.n_errors == 0
            assert 0 < r.escalation_rate < 1 and 0 <= r.accuracy <= 1
            assert r.latency_ms_p50 <= r.latency_ms_p95 <= r.latency_ms_max


def test_the_cli_writes_a_report(mmlu_dir, tmp_path, capsys):
    out = tmp_path / "report.json"
    with TestClient(create_app(Settings())) as c:
        assert (
            main(
                ["--mmlu-dir", str(mmlu_dir), "--n", "30", "--json-out", str(out)],
                transport_factory=lambda url: ClientTransport(c),
            )
            == 0
        )
    saved = json.loads(out.read_text())
    assert saved["n_requests"] == 30 and saved["run"]["n"] == 30 and saved["run"]["endpoint"] == "/answer"
    assert "30 held-out questions" in capsys.readouterr().out
