# Decision rules, written 2026-11-29 02:58 IST, before the new results exist

## What had already been seen (discovery data, not confirmation)
* Llama 3.2 3B (BF16, 4-bit) and Llama 3.1 8B (8-bit, 4-bit) on MMLU: threshold reuse, kept error, and the
  label-free accuracy estimators below. These results suggested the claims.
* Qwen 3.5 2B 4-bit: 140 MMLU items collected. No Qwen BF16 log existed, so no Qwen pair had been compared.
* No paired precision comparison on ARC-Challenge, and no AWQ build, existed.

## New (confirmation) cells
1. Qwen 3.5 2B, BF16 -> 4-bit, MMLU (n = 2000, same sample as the 3B).
2. ARC-Challenge (four-option test items): each model pair.
3. Llama 3.2 3B, BF16 -> AWQ 4-bit (built locally with mlx_lm.quant.awq), MMLU and ARC.
All cells that get run are reported. Any cell not run is listed as not run.

## Claim A (primary): label-free accuracy estimators miss a real accuracy drop after compression
H = higher-precision build, L = compressed build, same items. H is labelled; L is unlabeled.
* DoC (single-source form): acc_H + mean(score_L) - mean(score_H), score = max softmax over A-D.
* ATC: threshold t on H scores with P_H(score > t) = acc_H; estimate P_L(score > t). Scores: max softmax, and
  negative entropy.
* A cell is **testable** only if the true change acc_L - acc_H has a 95% paired-bootstrap interval below 0.
* An estimator **misses** in a testable cell if it recovers less than half of the drop
  (estimated change > 0.5 * true change) AND the 95% interval of (estimated change - true change) is above 0.
* The cell **replicates** claim A if all three estimators above miss.
* Wording: all testable new cells replicate -> "in every new case we tested"; some -> "in x of y cases";
  none -> "did not replicate; limited to two Llama pairs on MMLU".
* Temperature-scaled variants and plain average confidence are reported as secondary.
* 10,000 bootstrap resamples, seed 0.

## Claim B (secondary): kept-answer error rises at matched coverage
Each build keeps its own top 50% by max softmax. Replicates if the L - H kept-error difference has a 95%
paired-bootstrap interval above 0. No claim that this exceeds what the accuracy drop explains.

## Claim C: reusing H's Learn-then-Test threshold on L breaks the guarantee
**Protocol change, made after seeing results, and disclosed as such.** The old protocol used one fixed
split (seed 0); its violation rate varied from about 0 to 100% across split seeds.
New protocol, each repetition: a random 20% pilot places the threshold grid; n_cal = 300 calibration items are drawn
with replacement from the other 80%; the risk of the chosen threshold is computed exactly on that 80%.
2000 repetitions; 95% interval from 500 item bootstraps of 200 repetitions each; delta = 0.10;
alpha in {0.15, 0.20, 0.25, 0.30}.
The rules fixed earlier are unchanged: a cell counts only if recalibrating on L violates at most 0.15; reuse
"breaks" if its violation rate is above 0.10 and at least 0.10 above the recalibrated one.

## Addendum, 2026-11-29 03:32 IST: Claim D (exploratory origin)
Written **after** the Qwen 3.5 MMLU pair was scored and **before** any ARC pair or AWQ pair existed
(only the ARC S_bf16 log was being collected).

What prompted it: Qwen's accuracy did not fall (+0.1 point, so claim A is untestable there), yet both ATC
variants predicted a fall and were significantly wrong. The Llama estimators erred the other way.
So all three MMLU pairs, including Qwen, are discovery data for claim D.

**Claim D:** after compression, a label-free estimator can be significantly wrong in either direction.
An estimator is **wrong** in a cell if the 95% paired-bootstrap interval of (estimated change - true change)
excludes 0. This does not need a real accuracy drop. Report, for each new cell (ARC pairs, AWQ pairs), which of
DoC, ATC (max softmax) and ATC (entropy) are wrong, in which direction, and whether that direction matches the
change in mean confidence. Wording: "wrong in x of y new estimator-cell combinations", with every cell shown.
It is supported only if more than half of the new combinations are wrong; otherwise say it did not hold up.

## Deviation, 2026-11-29 03:56 IST: AWQ cells replaced
The AWQ build was attempted once and stopped by the memory watchdog (footprint 7.3 -> 9.2 GB by layer 2 of 28,
swap +1.6 GB). The 3B AWQ cells are **not run**. No AWQ output of any kind was seen.
Replacement, decided before it was built: Llama 3.2 3B BF16 -> MLX's `mixed_3_6` recipe (S_mix36), on MMLU and
ARC, scored by the same rules (claims A to D). It is a different bit-allocation recipe, **not a different
quantization algorithm**, so no result from it says anything about AWQ, GPTQ or other methods. It is the only
replacement tried.
The 8-bit Llama 3.1 8B on ARC was also stopped by the watchdog on its first attempt; it gets one retry at the end.
