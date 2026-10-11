"""Run the replay machinery end to end on SYNTHETIC data and print the paper's table shapes.

    uv run python -m study.demo

These numbers validate the machinery only. They are not evidence about any real model.
"""

from __future__ import annotations

import numpy as np

from study.replay.experiment import GuaranteeResult, guarantee_experiment, k_budget_experiment
from study.replay.rules import (
    EmpiricalRisk,
    FixedThreshold,
    IsotonicPlugIn,
    LearnThenTest,
    LearnThenTestBonferroni,
    grid_from_pilot,
)
from study.synthetic import SyntheticSpec, draw_latents, generate, observe, shifted

ALPHA, DELTA, N_CAL, DRAWS = 0.30, 0.10, 1000, 300


def row(label: str, r: GuaranteeResult) -> str:
    return (
        f"  {label:<28} GVR={r.gvr:5.2f}  GVR|accepts={r.gvr_nonvacuous:5.2f}  excess={r.excess_risk:5.3f}  "
        f"accept={r.mean_acceptance:5.2f}  vacuous={r.frac_vacuous:4.2f}"
    )


def main() -> None:
    rng = np.random.default_rng(0)
    spec = SyntheticSpec()
    print(
        "SYNTHETIC DATA: validates the machinery, not evidence about real models.\n"
        f"alpha={ALPHA} delta={DELTA} n_cal={N_CAL} draws={DRAWS}; a valid rule has GVR <= delta\n"
    )

    pilot = generate(5_000, spec, "bf16", rng)  # disjoint from everything below
    grid = grid_from_pilot(pilot.score)
    rules = [
        FixedThreshold(0.9),
        EmpiricalRisk(grid),
        IsotonicPlugIn(grid),
        LearnThenTest(grid),
        LearnThenTestBonferroni(grid_from_pilot(pilot.score, n=20)),
    ]

    lat = draw_latents(50_000, spec, rng)
    cal_bf16 = observe(lat, spec, "bf16", rng)
    cal_int4 = observe(lat, spec, "int4", rng)
    test_bf16 = generate(100_000, spec, "bf16", rng)
    test_int4 = generate(100_000, spec, "int4", rng)

    print("A. Exchangeable (calibrate bf16, deploy bf16): does each rule keep its promise?")
    for rule in rules:
        print(row(rule.name, guarantee_experiment(rule, cal_bf16, test_bf16, ALPHA, DELTA, N_CAL, DRAWS, rng)))

    print("\nB. Precision transfer, rule R2-ltt (RQ1)")
    for cal_name, cal in (("bf16", cal_bf16), ("int4", cal_int4)):
        for dep_name, test in (("bf16", test_bf16), ("int4", test_int4)):
            r = guarantee_experiment(LearnThenTest(grid), cal, test, ALPHA, DELTA, N_CAL, DRAWS, rng)
            print(row(f"calibrate {cal_name} -> deploy {dep_name}", r))

    print("\nC. Domain shift, calibrate on source, rule R2-ltt (RQ2)")
    for hardness, extra_bias in ((0.0, 0.0), (0.15, 0.15), (0.3, 0.3), (0.6, 0.6)):
        target = generate(100_000, shifted(spec, hardness, extra_bias), "bf16", rng)
        r = guarantee_experiment(LearnThenTest(grid), cal_bf16, target, ALPHA, DELTA, N_CAL, DRAWS, rng)
        print(row(f"hardness={hardness} bias+{extra_bias}", r))

    print("\nD. Label budget under shift (hardness=0.3, bias+0.3), rule R2-ltt (RQ3)")
    tspec = shifted(spec, 0.3, 0.3)
    pool, target_test = generate(5_000, tspec, "bf16", rng), generate(100_000, tspec, "bf16", rng)
    for k in (0, 25, 100, 250, 500, 1000):
        for variant in ("target_only", "pooled"):
            r = k_budget_experiment(LearnThenTest(grid), cal_bf16, pool, target_test, ALPHA, DELTA, k, N_CAL, DRAWS, rng, variant)
            print(row(f"k={k:<4} {variant}", r))


if __name__ == "__main__":
    main()
