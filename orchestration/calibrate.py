"""Turn collection logs into the policy file the service loads.

    uv run python -m orchestration.calibrate --run-dir runs/main --config S_4bit \\
        --rule R2-ltt --signal msp --alpha 0.25 --delta 0.1 --out policies/s4bit_ltt.json

Calibrate on the model as deployed: the logs of the 4-bit small model for a service that runs the
4-bit small model. The study's central finding is what happens when you do not.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from orchestration.certificate import build_fingerprint
from orchestration.policy import RULES, PolicyRepository, calibrate
from study.analyze import load
from study.signals import SIGNALS


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--config", required=True, help="configuration whose logs to calibrate on, e.g. S_4bit")
    ap.add_argument("--rule", choices=RULES, default="R2-ltt")
    ap.add_argument("--signal", choices=SIGNALS, default="msp")
    ap.add_argument("--alpha", type=float, required=True, help="target error rate among accepted answers")
    ap.add_argument("--delta", type=float, default=0.10, help="allowed probability of missing the target")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--top-acceptance", type=float, default=0.2)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    scored = load(a.run_dir, a.config)
    manifest = a.run_dir / f"manifest.{a.config}.json"
    build = None
    if manifest.exists():
        m = json.loads(manifest.read_text(encoding="utf-8"))
        if "engine" in m:
            build = build_fingerprint(m["engine"], m.get("prompt_template_sha256"))
    policy = calibrate(
        scored,
        a.rule,
        a.signal,
        a.alpha,
        a.delta,
        source=f"{a.run_dir}/{a.config}.jsonl",
        seed=a.seed,
        top_acceptance=a.top_acceptance,
        build=build,
    )
    PolicyRepository(a.out).save(policy)
    if build is None:
        print(f"  warning: no {manifest.name}, so the service cannot check which model build this threshold belongs to")
    kept = None if policy.threshold is None else float((scored.signal(a.signal) >= policy.threshold).mean())
    print(
        f"{policy.rule} on {a.config} ({policy.n_calibration} calibration items): "
        f"threshold {policy.threshold if policy.threshold is None else round(policy.threshold, 4)} on {policy.signal}"
    )
    if kept is None:
        print("  no threshold could be certified at this alpha and delta: the service will escalate every query")
    else:
        print(f"  the small model would keep {kept:.0%} of these logged queries")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
