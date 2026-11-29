"""The deferral policy: when does the small model's answer stand, and when does the large model take over?

A policy is a signal (which confidence number to look at) and a threshold on it, together with the
statistical statement it was calibrated to (alpha, delta) and where it came from. It is produced
offline from labelled collection logs (`calibrate`), saved as JSON (`PolicyRepository`) and loaded by the
service at start-up, so the numbers the service acts on are the numbers the study measured.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from pydantic import ConfigDict

from orchestration.schemas import PolicyInfo
from study.replay.rules import (
    EmpiricalRisk,
    FixedThreshold,
    IsotonicPlugIn,
    LearnThenTest,
    LearnThenTestBonferroni,
    grid_from_pilot,
)
from study.signals import SIGNALS, Scored

RULES = ("R0-fixed", "plug-in-empirical", "R1-isotonic", "R2-ltt", "R2b-ltt-bonf")
DEFAULT_THRESHOLD = 0.9


class DeferralPolicy(PolicyInfo):
    """PolicyInfo plus the one decision it exists to make."""

    model_config = ConfigDict(frozen=True)

    def accepts(self, confidence: float) -> bool:
        """True if the small model's answer stands. A null threshold means nothing is ever accepted."""
        return self.threshold is not None and confidence >= self.threshold

    def info(self) -> PolicyInfo:
        return PolicyInfo(**self.model_dump())


def default_policy() -> DeferralPolicy:
    """Used when no calibrated policy is supplied. It has no statistical backing and says so."""
    return DeferralPolicy(
        rule="R0-fixed",
        signal="msp",
        threshold=DEFAULT_THRESHOLD,
        alpha=None,
        delta=None,
        n_calibration=0,
        calibrated_on="none",
        created=_now(),
        calibrated=False,
    )


class PolicyRepository:
    """Persists one policy as a JSON file (Repository pattern: callers never touch the file format)."""

    def __init__(self, path: Path | str):
        self.path = Path(path)

    def load(self) -> DeferralPolicy:
        if not self.path.exists():
            raise FileNotFoundError(f"policy file not found: {self.path}")
        return DeferralPolicy.model_validate_json(self.path.read_text(encoding="utf-8"))

    def save(self, policy: DeferralPolicy) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        # The certificate status is decided against the model loaded at start-up, so it is never stored.
        text = policy.model_dump_json(indent=2, exclude={"certificate", "certificate_differences"})
        tmp.write_text(text + "\n", encoding="utf-8")
        tmp.replace(self.path)


def calibrate(
    scored: Scored,
    rule: str,
    signal: str,
    alpha: float,
    delta: float,
    *,
    source: str,
    seed: int = 0,
    pilot_fraction: float = 0.2,
    top_acceptance: float = 0.2,
    fixed_threshold: float = DEFAULT_THRESHOLD,
    build: dict | None = None,
) -> DeferralPolicy:
    """Fit a policy on labelled logs of the model *as it will be deployed* (same weights, same precision).

    The items are split in two: a pilot part that only places the threshold grid, and a calibration part
    on which the rule is fitted. If the rule certifies no threshold the policy accepts nothing, which is
    the safe failure: every query is escalated.
    """
    if rule not in RULES:
        raise ValueError(f"unknown rule {rule!r}; choose from {RULES}")
    if signal not in SIGNALS:
        raise ValueError(f"unknown signal {signal!r}; choose from {SIGNALS}")
    if not (0 < alpha < 1 and 0 < delta < 1):
        raise ValueError("alpha and delta must be strictly between 0 and 1")
    if len(scored) < 50:
        raise ValueError(f"only {len(scored)} labelled items; calibrating on so few is not meaningful")

    items = scored.itemset(signal)
    order = np.random.default_rng(seed).permutation(len(items))
    n_pilot = max(1, int(round(pilot_fraction * len(items))))
    pilot, cal = order[:n_pilot], order[n_pilot:]

    coarse = rule == "R2b-ltt-bonf"
    grid = grid_from_pilot(items.score[pilot], top_acceptance=top_acceptance, n=20 if coarse else 200)
    fitter = {
        "R0-fixed": FixedThreshold(fixed_threshold),
        "plug-in-empirical": EmpiricalRisk(grid),
        "R1-isotonic": IsotonicPlugIn(grid),
        "R2-ltt": LearnThenTest(grid),
        "R2b-ltt-bonf": LearnThenTestBonferroni(grid),
    }[rule]
    theta = fitter.fit(items.score[cal], items.correct[cal], alpha, delta)
    return DeferralPolicy(
        rule=rule,
        signal=signal,
        threshold=float(theta) if math.isfinite(theta) else None,
        alpha=alpha,
        delta=delta,
        n_calibration=int(len(cal)),
        calibrated_on=source,
        created=_now(),
        calibrated=rule != "R0-fixed",
        build=build,
    )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
