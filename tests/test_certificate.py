import json

from fastapi.testclient import TestClient

from orchestration.certificate import apply_certificate, build_fingerprint
from orchestration.config import Settings
from orchestration.main import create_app
from orchestration.policy import DeferralPolicy, PolicyRepository, default_policy

ENGINE = {
    "engine": "mlx",
    "repo": "org/model-4bit",
    "revision": "abc",
    "quantization": {"bits": 4, "group_size": 64},
    "versions": {"mlx": "1.0", "mlx-lm": "1.0", "python": "3.12.1"},
    "peak_memory_gb": 2.7,
}
QUESTION = {"subject": "college_physics", "question": "Unit of force?", "choices": ["newton", "joule", "watt", "pascal"]}


def _policy(build, threshold=0.0):
    return DeferralPolicy(
        rule="R2-ltt", signal="msp", threshold=threshold, alpha=0.15, delta=0.1, n_calibration=100,
        calibrated_on="x", created="now", calibrated=True, build=build,
    )  # fmt: skip


def test_the_same_build_is_verified_and_irrelevant_details_are_ignored():
    policy = _policy(build_fingerprint(ENGINE))
    running = ENGINE | {"peak_memory_gb": 9.9, "versions": ENGINE["versions"] | {"python": "3.13.0"}}
    checked = apply_certificate(policy, running)
    assert checked.certificate == "verified" and checked.threshold == 0.0 and checked.calibrated


def test_any_change_to_the_build_withdraws_the_threshold():
    policy = _policy(build_fingerprint(ENGINE))
    changes = (
        {"revision": "def"},
        {"quantization": {"bits": 3, "group_size": 64}},
        {"versions": {"mlx": "1.1", "mlx-lm": "1.0"}},
        {"prefix_reuse": "none (full pass per question)"},
    )
    for change in changes:
        checked = apply_certificate(policy, ENGINE | change)
        assert checked.certificate == "mismatch", change
        assert checked.threshold is None and not checked.calibrated and not checked.accepts(1.0)
        assert len(checked.certificate_differences) == 1


def test_a_per_layer_quantization_difference_stays_readable():
    mixed = {"bits": 4, "group_size": 64} | {f"layer{i}": {"bits": 3} for i in range(200)}
    checked = apply_certificate(_policy(build_fingerprint(ENGINE)), ENGINE | {"quantization": mixed})
    assert checked.certificate_differences == [
        "quantization: calibrated on 4-bit, group 64, running 4-bit, group 64 with 200 per-layer settings"
    ]


def test_a_changed_prompt_template_is_a_mismatch():
    policy = _policy(build_fingerprint(ENGINE, "old-template"))
    assert apply_certificate(policy, ENGINE).certificate == "mismatch"


def test_nothing_to_compare_is_reported_as_unverified_not_verified():
    for policy in (_policy(None), default_policy()):
        assert apply_certificate(policy, ENGINE).certificate == "unverified"
    # mock models standing in for real ones (the Docker demo) cannot be checked against a real build
    checked = apply_certificate(_policy(build_fingerprint(ENGINE)), {"engine": "mock", "config_id": "S_4bit"})
    assert checked.certificate == "unverified" and checked.threshold == 0.0


def test_the_service_escalates_every_question_when_the_build_changed():
    wrong = _policy({"engine": "mock", "config_id": "S_bf16"})  # the mock backend serves S_4bit
    with TestClient(create_app(Settings(backend="mock"), policy=wrong)) as client:
        assert client.get("/policy").json()["certificate"] == "mismatch"
        assert client.get("/health").json()["policy_calibrated"] is False
        for path in ("/answer", "/agent/run"):
            body = client.post(path, json=QUESTION).json()
            assert body["escalated"] and body["tier"] == "large" and body["threshold"] is None


def test_the_service_uses_the_threshold_when_the_build_matches():
    right = _policy({"engine": "mock", "config_id": "S_4bit"})
    with TestClient(create_app(Settings(backend="mock"), policy=right)) as client:
        assert client.get("/policy").json()["certificate"] == "verified"
        assert not client.post("/answer", json=QUESTION).json()["escalated"]


def test_the_status_is_never_stored_in_the_policy_file(tmp_path):
    path = tmp_path / "p.json"
    PolicyRepository(path).save(apply_certificate(_policy(build_fingerprint(ENGINE)), ENGINE))
    saved = json.loads(path.read_text())
    assert "certificate" not in saved and saved["build"]["revision"] == "abc"
