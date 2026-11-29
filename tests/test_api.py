import pytest
from fastapi.testclient import TestClient

from orchestration.backend import EngineBackend, create_backends
from orchestration.config import Settings
from orchestration.main import create_app
from orchestration.policy import PolicyRepository, calibrate
from orchestration.schemas import Tier
from study.analyze import load
from study.engines import MockEngine

GOOD = {
    "subject": "college_physics",
    "question": "What is the SI unit of force?",
    "choices": ["newton", "joule", "watt", "pascal"],
}


@pytest.fixture
def client():
    with TestClient(create_app(Settings(backend="mock"))) as c:
        yield c


def test_health_names_the_backend_and_admits_the_policy_is_uncalibrated(client):
    body = client.get("/health").json()
    assert body == {
        "status": "ok",
        "backend": "mock",
        "small_model": "mock-small",
        "large_model": "mock-large",
        "policy_calibrated": False,
    }


def test_policy_endpoint_shows_the_default(client):
    body = client.get("/policy").json()
    assert body["calibrated"] is False and body["alpha"] is None and body["threshold"] == 0.9


@pytest.mark.parametrize("path", ["/answer", "/agent/run"])
def test_answer_returns_a_complete_response(client, path):
    r = client.post(path, json=GOOD)
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] in "ABCD" and body["tier"] in ("small", "large")
    assert body["escalated"] == (body["large"] is not None) == (body["tier"] == "large")
    assert body["small"]["tier"] == "small" and abs(sum(body["small"]["probabilities"].values()) - 1) < 1e-9
    assert body["policy"]["rule"] == "R0-fixed" and body["latency_ms"] >= 0


def test_the_agent_endpoint_adds_a_trace_and_a_domain(client):
    body = client.post("/agent/run", json=GOOD).json()
    assert body["domain"] == "stem" and body["trace"][0] == "classify" and body["trace"][-1] == "finalize"
    assert ("escalate" in body["trace"]) == body["escalated"]


def test_both_endpoints_agree(client):
    a, b = client.post("/answer", json=GOOD).json(), client.post("/agent/run", json=GOOD).json()
    assert (a["answer"], a["tier"], a["escalated"], a["confidence"]) == (b["answer"], b["tier"], b["escalated"], b["confidence"])


@pytest.mark.parametrize(
    "change",
    [
        {"choices": ["a", "b", "c"]},  # too few
        {"choices": ["a", "b", "c", "d", "e"]},  # too many
        {"choices": ["a", "b", "c", "  "]},  # blank choice
        {"question": "   "},  # blank question
        {"question": "x" * 8001},  # too long
        {"choices": ["a", "b", "c", "d" * 2001]},  # choice too long
        {"subject": ""},  # no subject
        {"surprise": "field"},  # unknown field
    ],
)
def test_malformed_requests_are_rejected_with_422(client, change):
    assert client.post("/answer", json=GOOD | change).status_code == 422


def test_a_missing_field_is_rejected(client):
    assert client.post("/answer", json={"subject": "college_physics"}).status_code == 422


def test_a_subject_with_no_few_shot_examples_is_a_clear_400():
    class OnlyPhysics:
        def has(self, s):
            return s == "college_physics"

        def shots(self, s):
            return []

    small = EngineBackend(Tier.SMALL, "s", MockEngine("S_4bit"), OnlyPhysics())
    large = EngineBackend(Tier.LARGE, "l", MockEngine("L_4bit"), OnlyPhysics())
    with TestClient(create_app(Settings(), small=small, large=large)) as c:
        assert c.post("/answer", json=GOOD).status_code == 200
        for path in ("/answer", "/agent/run"):
            r = c.post(path, json=GOOD | {"subject": "virology"})
            assert r.status_code == 400 and "virology" in r.json()["detail"]


def test_the_contract_is_published_as_openapi(client):
    spec = client.get("/openapi.json").json()
    assert set(spec["paths"]) == {
        "/health",
        "/policy",
        "/answer",
        "/agent/run",
        "/subjects",
        "/results",
        "/evaluation/questions",
        "/sovereignty",
        "/demo/questions",
    }  # "/" is the page
    assert {"QuestionRequest", "AnswerResponse", "AgentResponse", "PolicyInfo"} <= set(spec["components"]["schemas"])


def test_a_calibrated_policy_file_is_loaded_and_reported(mock_run_dir, tmp_path):
    p = calibrate(load(mock_run_dir, "S_4bit"), "R2-ltt", "msp", 0.35, 0.1, source="runs/x/S_4bit.jsonl")
    PolicyRepository(tmp_path / "p.json").save(p)
    with TestClient(create_app(Settings(policy_path=tmp_path / "p.json"))) as c:
        body = c.get("/policy").json()
        assert body["calibrated"] is True and body["threshold"] == p.threshold and body["calibrated_on"] == "runs/x/S_4bit.jsonl"
        assert c.get("/health").json()["policy_calibrated"] is True


def test_a_missing_policy_file_stops_the_service_at_start_up(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_app(Settings(policy_path=tmp_path / "nope.json"))


def test_injecting_only_one_backend_is_an_error():
    small, _ = create_backends(Settings())
    with pytest.raises(ValueError, match="both backends or neither"):
        create_app(Settings(), small=small)


def test_a_calibrated_service_escalates_a_share_of_queries_and_not_all(mock_run_dir, tmp_path):
    """From logs to a running service: calibrate on the mock's logs, serve, and watch the routing."""
    p = calibrate(load(mock_run_dir, "S_4bit"), "R2-ltt", "msp", 0.30, 0.1, source="s")
    assert p.threshold is not None
    with TestClient(create_app(Settings(), policy=p)) as c:
        escalated = [c.post("/answer", json=GOOD | {"question": f"Question number {i}?"}).json()["escalated"] for i in range(150)]
    assert 0.05 < sum(escalated) / 150 < 0.95


def test_workbench_page_is_served_and_self_contained(client):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert "SovereignRoute" in page and "/agent/run" in page and "/results" in page
    # Sovereignty: the page must not pull scripts, styles, fonts or images from anywhere else.
    for marker in ("http://", "https://"):
        external = [line for line in page.splitlines() if marker in line and "w3.org/2000/svg" not in line]
        assert not external, external


def test_subjects_lists_every_mmlu_subject_with_its_group(client):
    subjects = client.get("/subjects").json()["subjects"]
    assert len(subjects) == 57
    assert {"name": "college_physics", "group": "stem"} in subjects


def test_results_reads_the_analysis_files(tmp_path):
    (tmp_path / "describe.json").write_text('[{"config": "S_4bit", "n": 3}]')
    with TestClient(create_app(Settings(backend="mock"), results_dir=tmp_path)) as c:
        body = c.get("/results").json()
    assert body["available"] is True and body["describe"] == [{"config": "S_4bit", "n": 3}] and "comparison" not in body
    with TestClient(create_app(Settings(backend="mock"), results_dir=tmp_path / "missing")) as c:
        assert c.get("/results").json() == {"available": False}


def test_evaluation_questions_come_from_the_pool_with_gold_answers():
    from tests.conftest import make_items

    items = make_items(40, subjects=("college_physics", "econometrics"))
    with TestClient(create_app(Settings(backend="mock"), eval_pool=lambda: items)) as c:
        body = c.get("/evaluation/questions", params={"n": 10, "seed": 3}).json()
        again = c.get("/evaluation/questions", params={"n": 10, "seed": 3}).json()
        assert c.get("/evaluation/questions", params={"n": 0}).status_code == 422
    assert body["available"] is True and body["pool"] == 40 and len(body["questions"]) == 10
    assert body == again  # the same seed gives the same questions
    q = body["questions"][0]
    assert q["gold"] in "ABCD" and len(q["choices"]) == 4 and q["subject"] in ("college_physics", "econometrics")


def test_evaluation_without_mmlu_data_says_so_instead_of_failing(client):
    body = client.get("/evaluation/questions").json()
    assert body["available"] is False and "SR_MMLU_DIR" in body["reason"] and body["questions"] == []


def test_held_out_pool_skips_every_question_in_a_collection_log(mock_run_dir, tmp_path):
    """The mock logs hold test rows 0-2999; a split of 3010 rows leaves exactly the last ten for live evaluation."""
    from orchestration.main import held_out_pool
    from tests.conftest import make_items, write_parquet

    subjects = ("college_physics", "high_school_us_history", "econometrics", "professional_accounting")
    write_parquet(tmp_path, "test", make_items(3010, subjects=subjects))
    pool = held_out_pool(tmp_path, mock_run_dir)
    assert sorted(it.item_id for it in pool) == [f"mmlu/test/{i:05d}" for i in range(3000, 3010)]
    with pytest.raises(FileNotFoundError, match="SR_MMLU_DIR"):
        held_out_pool(None, mock_run_dir)


def test_sovereignty_flags_an_outside_peer_and_accepts_loopback():
    from sovereignty.egress_monitor import Connection

    local = [
        Connection(1, "python", "TCP", "127.0.0.1:8000", "127.0.0.1:52000", "ESTABLISHED"),
        Connection(1, "python", "TCP", "127.0.0.1:8000", None, "LISTEN"),
    ]
    outside = local + [Connection(1, "python", "TCP", "192.168.1.5:50000", "142.250.1.1:443", "ESTABLISHED")]
    with TestClient(create_app(Settings(backend="mock"), sockets=lambda: local)) as c:
        body = c.get("/sovereignty").json()
    assert body["clean"] is True and body["sockets"] == 2 and body["external"] == [] and body["exposed_listeners"] == []
    assert body["inbound_clients"] == []
    with TestClient(create_app(Settings(backend="mock"), sockets=lambda: outside)) as c:
        body = c.get("/sovereignty").json()
    assert body["clean"] is False and body["external"] == ["python[1] TCP 192.168.1.5:50000 -> 142.250.1.1:443 ESTABLISHED"]


def test_sovereignty_runs_against_the_real_operating_system(client):
    body = client.get("/sovereignty").json()  # lsof on this machine; the test client opens no sockets
    if body.get("available") is False:  # a sandbox can block lsof; report that as not checked, never as passed
        pytest.skip(f"lsof cannot run here: {body.get('reason')}")
    assert set(body) >= {"clean", "checked_at", "pid", "sockets", "external", "exposed_listeners"}


def test_sovereignty_without_lsof_reports_unavailable_rather_than_clean():
    def missing():
        raise FileNotFoundError("lsof")

    with TestClient(create_app(Settings(backend="mock"), sockets=missing)) as c:
        body = c.get("/sovereignty").json()
    assert body["available"] is False and body["clean"] is None


def test_the_workbench_script_parses(client, tmp_path):
    """A syntax error in the page script blanks every page; node checks it when it is installed."""
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = client.get("/").text
    script = page[page.index("<script>") + len("<script>") : page.rindex("</script>")]
    (tmp_path / "page.js").write_text(script, encoding="utf-8")
    result = subprocess.run([node, "--check", str(tmp_path / "page.js")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_results_summarize_production_runs_from_their_question_logs(tmp_path):
    import json

    report = {"run": {"policy_alpha": 0.15}, "egress": {"clean": True, "polls": 3}, "latency_ms_p50": 1.0, "latency_ms_p95": 2.0}
    (tmp_path / "live_arc_alpha015.json").write_text(json.dumps(report))
    rows = [{"gold": "A", "answer": "A", "escalated": False, "small_answer": "A", "large_answer": None},
            {"gold": "B", "answer": "B", "escalated": True, "small_answer": "C", "large_answer": "B"}]  # fmt: skip
    (tmp_path / "live_arc_alpha015.questions.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    with TestClient(create_app(Settings(backend="mock"), results_dir=tmp_path)) as c:
        prod = c.get("/results").json()["production"]
    assert [p["label"] for p in prod] == ["ARC-Challenge (new dataset)"]  # the MMLU run is absent, so it is skipped
    assert prod[0]["summary"]["accuracy"]["rate"] == 1.0 and prod[0]["summary"]["kept_error"]["k"] == 0


def test_demo_questions_are_served_and_each_is_a_valid_request(client):
    qs = client.get("/demo/questions").json()["questions"]
    assert len(qs) >= 6 and {q["expected_route"] for q in qs} == {"small", "large"}
    for q in qs:
        assert client.post("/answer", json={k: q[k] for k in ("subject", "question", "choices")}).status_code == 200
