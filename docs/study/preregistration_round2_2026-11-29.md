# Round 2 decision rules, written 29 Nov 2026, before any round 2 build exists

## What has already been seen
All round 1 results and the self-audit (`docs/audit/self_audit_2026-11-29.md`). The audit found that claim D rests
heavily on the mixed 3/6-bit build: without it, 3 of 6 new results were significantly wrong. Round 2 tests
whether claim D holds on other builds. These rules were chosen knowing that.

## Fixed list: four builds, two benchmarks, eight cases
Each is made locally with `mlx_lm convert` from the same BF16 snapshot that produced the higher-precision log.

| Id | Model | Recipe |
|---|---|---|
| S_q3 | Llama 3.2 3B | uniform 3-bit |
| S_mix46 | Llama 3.2 3B | mixed 4/6-bit (`mixed_4_6`) |
| Q_q3 | Qwen 3.5 2B | uniform 3-bit |
| Q_mix46 | Qwen 3.5 2B | mixed 4/6-bit (`mixed_4_6`) |

Benchmarks: MMLU (2,000 questions) and ARC-Challenge (1,165), the same items as round 1.
The mixed 3/6-bit build is not part of round 2.

## Primary verdict (claim D2)
The estimators are DoC, ATC (max softmax) and ATC (entropy). One is **wrong** in a case if the 95% paired-bootstrap
interval of (predicted change - true change) excludes 0 (10,000 resamples, seed 0).

* **Supported** only if more than half of all results are wrong **and** it is still more than half after removing
  any one build (both of its cases).
* **Either direction** is claimed only if, in each direction, at least 3 results are wrong and they come from at
  least 2 different builds.
* Otherwise the report says it did not hold.

## Always reported, whatever the verdict
Every case and estimator; the secondary estimators (temperature-scaled DoC and ATC, average confidence); mean
absolute error against predicting "no change"; the count after Bonferroni over all results (bootstrap two-sided
level 0.05 / number of results); claims A, B and C scored by the round 1 rules, with each reuse miss rate.

## Stopping rule
These eight cases, each once. No replacement builds, extra recipes or changed rules after any result is seen.
A job stopped for memory or heat may be **resumed** from its log; finished questions are never collected again.
A build that cannot be made or run is listed as not run. With fewer than four cases run, there is no verdict.
Round 1 results are not pooled into the round 2 verdict.

## Limits known in advance
Same two base models and same questions as part of round 1, so this tests other compression levels, not new model
families or data. All recipes are MLX affine quantization; nothing here speaks about AWQ or GPTQ.

## Not part of round 2
The comparison with the base-paper methods is not re-run or re-tuned.
