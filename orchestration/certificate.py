"""A calibrated threshold is a statement about one model build. This module checks that the build being served is it.

A build is identified by everything recorded at collection time that can change the answer probabilities: the
weights (repository and revision), the quantization, the MLX libraries, how the prompt cache is reused, and the
prompt template. `calibrate` stores that fingerprint in the policy. At start-up the service compares it with the
small model it actually loaded. On any difference the threshold is withdrawn and every question goes to the large
model, until the labelled questions are run again on this build and the threshold is recalibrated:

    uv run python -m study.collect ... --config-id <new> --repo <new build> --run-id <run>
    uv run python -m orchestration.calibrate --run-dir runs/<run> --config <new> ... --out policies/<new>.json

The check is an engineering safeguard, not a statistical test: it says the certificate does not apply, not that the
new build is worse. It compares identifiers, so it cannot see a change that leaves all of them the same.
"""

from __future__ import annotations

from orchestration.policy import DeferralPolicy
from study.prompts import template_fingerprint


def build_fingerprint(engine: dict, template_sha256: str | None = None) -> dict:
    """The identifying fields of one engine description (a run manifest's "engine", or a live backend's)."""
    if engine.get("engine") == "mock":
        return {"engine": "mock", "config_id": engine.get("config_id")}
    versions = engine.get("versions") or {}
    return {
        "engine": engine.get("engine"),
        "repo": engine.get("repo"),
        "revision": engine.get("revision"),
        "quantization": engine.get("quantization"),
        "mlx": versions.get("mlx"),
        "mlx-lm": versions.get("mlx-lm"),
        # Manifests written before this field existed all came from builds that trim the cached prefix.
        "prefix_reuse": engine.get("prefix_reuse", "trim"),
        "prompt_template_sha256": template_sha256 or template_fingerprint(),
    }


def _short(value: object) -> str:
    """One readable value for the page and the log. A mixed-precision quantization lists a setting for every layer."""
    if isinstance(value, dict) and "bits" in value:
        layers = sum(isinstance(v, dict) for v in value.values())
        extra = f" with {layers} per-layer settings" if layers else ""
        return f"{value['bits']}-bit, group {value.get('group_size')}{extra}"
    return repr(value)


def apply_certificate(policy: DeferralPolicy, engine: dict) -> DeferralPolicy:
    """The policy the service may act on for the loaded small model.

    "verified": the fingerprints match. "mismatch": they differ, so the threshold is withdrawn (everything
    escalates). "unverified": there is nothing to compare (an uncalibrated policy, a policy file without a
    fingerprint, or mock models standing in for real ones); the policy is left as it is and says so.
    """
    running = build_fingerprint(engine)
    recorded = policy.build
    if not policy.calibrated or recorded is None or (running["engine"] == "mock" and recorded.get("engine") != "mock"):
        return policy.model_copy(update={"certificate": "unverified", "certificate_differences": []})
    differences = [
        f"{key}: calibrated on {_short(recorded.get(key))}, running {_short(running.get(key))}"
        for key in sorted(set(recorded) | set(running))
        if recorded.get(key) != running.get(key)
    ]
    if not differences:
        return policy.model_copy(update={"certificate": "verified", "certificate_differences": []})
    return policy.model_copy(
        update={"certificate": "mismatch", "certificate_differences": differences, "threshold": None, "calibrated": False}
    )
