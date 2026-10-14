# Does the Guarantee Survive Deployment? Calibrated Model Escalation Under Quantization and Domain Shift for On-Premise LLMs

> **Superseded for writing by `paper/ieee/main.tex`** (IEEE format, with measured results generated from the logs). This file keeps the full methodology and the hypotheses as first written.

*Working title. Draft v0, halfway-review version: framing and methodology complete, results pending. `[TBD]` marks anything that depends on data we have not collected. Citations are keyed to `related-work-notes.md`; bibliographic details to be verified before submission.*

**Authors:** Kiran Patil, Udita B, Laxmi B (KLE Technological University, Hubballi). Mentor: [TBD]

---

## Abstract

Model cascades cut inference cost by answering easy queries with a small model and escalating hard ones to a larger one. Recent work makes the escalation rule *calibrated*, with isotonic regression or conformal prediction giving a target error rate. These guarantees are established on clean setups: full-precision models and calibration data drawn from the test distribution. On-premise deployments break both assumptions. Models are quantized to fit commodity hardware, and user queries come from a domain unlike public benchmarks. We study how far calibrated escalation guarantees degrade when (i) the small model is calibrated at one numeric precision and deployed at another, and (ii) the deployment domain differs from the calibration domain, and how many labeled in-domain queries are needed to restore them. Using a Llama 3B→8B cascade on a 16 GB Apple M5 laptop, public benchmarks, and a new expert-written process-industry question set, we compare fixed-threshold, isotonic, and risk-controlled (Learn-then-Test) deferral rules across single-pass confidence signals. [TBD: headline results.] The whole study runs in a verified zero-egress environment, and we release the protocol and logged model outputs.

## 1 Introduction

Serving every query with the largest available model is wasteful, and serving every query with a small model is unreliable. Cascades and routers sit between the two [FrugalGPT; RouteLLM; AutoMix; Hybrid LLM; Dekoninck et al. 2024; RouterBench]. The hard part is the escalation decision. Raw LLM confidence is miscalibrated, so a fixed threshold gives no error guarantee and has to be re-tuned per model pair and workload.

Two recent lines of work address this. UCCI [Kotte 2026] maps token-margin uncertainty to an error probability with isotonic regression and picks the escalation threshold by constrained cost minimization. Conformal Cascade [2607.25018] defers when a conformal prediction set is not a singleton, giving a distribution-free coverage guarantee at the accepting tier. Related risk-controlled routers include RACER, RouteNLP, and Calibrate-Then-Delegate.

Both closest works evaluate under the conditions their guarantees assume. Conformal Cascade splits each benchmark 30/70 into calibration and test, so the two are exchangeable by construction. UCCI evaluates a single production task. Neither reports experiments on quantized models, and both state that distribution shift would require online or continual recalibration without evaluating it.

That gap matters for the setting that motivates cascades. A team that serves LLMs on its own hardware, for data-sovereignty or cost reasons, has two facts that are hard to avoid. First, the models are post-training-quantized to fit the GPU. Prior work shows quantization lowers confidence unevenly across inputs [Proskurina et al. 2024] and reshapes domain-level calibration structure even when discrimination is preserved [Cacioli 2026]. Second, the queries come from an enterprise domain, and no labeled calibration set from that domain exists on day one.

**This paper asks whether calibrated escalation guarantees survive those two conditions, and what it costs to restore them.**

Our contributions are empirical and protocol-level. We do **not** propose a new calibration algorithm.

1. **A precision-transfer study** of calibrated deferral: calibrate the small model at precision A, deploy at precision B, and measure guarantee violation against the nominal level.
2. **A domain-shift study** with a controlled subject-shift condition on public data and a real-domain condition on a new expert-written process-industry question set.
3. **A label-budget analysis**: the number of in-domain labels required to bring violation back to nominal, for each deferral rule.
4. **A sovereignty-verified, reproducible protocol**: the entire study runs under default-deny egress with connection logging, and we release the logged outputs so that every routing experiment can be replayed without a GPU.

## 2 Related Work

**Cascades and routers.** FrugalGPT, AutoMix, Hybrid LLM, RouteLLM and RouterBench study when to send a query to which model; Dekoninck et al. give an optimal unification of routing and cascading and identify the quality estimator as the critical component. We take the cascade structure as given and study the reliability of its escalation rule.

**Calibrated and risk-controlled escalation.** UCCI (isotonic calibration, 4B→12B, one enterprise NER task), Conformal Cascade (conformal set size, four 2-tier open-weight families, 18 multiple-choice benchmarks), RACER (misrouting-risk control via model sets), RouteNLP (conformal threshold initialization in a production router), Calibrate-Then-Delegate (multiple-testing calibration for safety-monitoring cascades), and Zellinger & Thomson (hierarchical abstention; 50–100 labels halve calibration error). None of these, as far as we have checked, evaluates quantized models or a calibration/test domain mismatch.

**Quantization and confidence.** Proskurina et al. show 4-bit GPTQ lowers confidence on true labels, disproportionately on samples where the full-precision model was already uncertain. Cacioli reports, for Llama-3-8B-Instruct at Q5_K_M versus f16, that domain-level calibration structure is uncorrelated across formats while discrimination (Type-2 AUROC) is preserved. Neither studies cascades or escalation guarantees. Our precision-transfer matrix (§5.1) is designed to separate the two effects: if discrimination survives, recalibration at the deployed precision should suffice.

**Conformal prediction under shift.** Exchangeability between calibration and test data is the core assumption of split conformal prediction; covariate-shift weighting [Tibshirani et al. 2019] and online adaptation [Gibbs & Candès 2021] relax it. DS-CP adapts conformal prediction for LLMs under domain shift by reweighting calibration samples by proximity to the test prompt, evaluated on MMLU, but not in a cascade. We use recalibration with a labeled in-domain budget as the practical remedy and treat the weighted and online variants as extensions (§5.5).

## 3 Problem Formulation

Let **S** be the small model and **L** the large model. For a query *x* with ground truth *y*, S returns an answer ŷ_S(x) and a scalar confidence signal *s(x)* (higher means more confident). A deferral rule is a threshold θ: accept ŷ_S(x) if *s(x) ≥ θ*, otherwise invoke L.

- **Acceptance rate** a(θ) = P(s(x) ≥ θ).
- **Selective risk** R(θ) = P(ŷ_S(x) ≠ y | s(x) ≥ θ): the error rate among queries S keeps.

A calibration procedure takes a labeled calibration sample D_cal and returns θ̂. The target guarantee, for a user-chosen risk level α and confidence 1−δ, is

> P over D_cal [ R_test(θ̂) ≤ α ] ≥ 1 − δ.

This holds when (A1) calibration and test queries are exchangeable, and (A2) the model that produced the scores on D_cal is the model deployed at test time, with the same weights *and* the same numeric precision. We study the two realistic violations:

- **Precision mismatch** (A2 fails): S is calibrated at precision p_cal and deployed at p_dep ≠ p_cal.
- **Domain shift** (A1 fails): P_cal ≠ P_test.

End-to-end error is reported but not controlled: it equals a·R(θ) plus the error of L on the deferred queries, which are, by construction, the hard ones.

## 4 Research Questions and Hypotheses

Hypotheses are fixed before any shifted-condition data is examined (§5.6).

**RQ1 (precision).** If S is calibrated at BF16 and deployed at 4-bit, does selective-risk violation exceed that of calibrating at the deployed precision?
*H1:* Yes. The discrimination of the confidence signal (AUROC of correctness) is approximately preserved across precisions, but calibration is not, so recalibrating at the deployed precision removes the gap. *If H1 is false because the effect is negligible, that is a reportable result.*

**RQ2 (domain shift).** At nominal (α, δ), how large is the guarantee-violation rate of isotonic and risk-controlled deferral when calibrated on source data and tested under (a) subject shift and (b) the process-industry domain?
*H2:* Violation exceeds δ under both shifts and grows with shift magnitude, with the process-industry set the largest.

**RQ3 (label budget).** How many in-domain labels *k* restore violation to ≤ δ, per rule?
*H3 (revised after a synthetic-data pilot of the replay code; no real model data had been examined):* Restoring a *certified* guarantee costs far more than restoring calibration error. Zellinger & Thomson's 50–100 labels concern calibration error without shift. A finite-sample risk certificate needs on the order of ln(1/δ)/KL(r‖α) accepted calibration points, where r is the true accepted risk (about 90 points for r = 0.20, α = 0.30, δ = 0.10), so the label budget scales as that number divided by the acceptance rate. We therefore expect k* in the hundreds to low thousands at moderate acceptance, and unweighted source+target pooling to stay violated when the source sample is large, because the source dominates. We also report the smallest α certifiable at each k and the plug-in rules' violation against k, as the label-cheap alternatives.

**RQ4 (system).** At the restored operating point, what latency and cost saving over always-L does a cascade achieve on the target machine (a 16 GB Apple M5 laptop), and are there zero external connections during the run?
*H4:* Meaningful saving at moderate acceptance rates, with zero non-loopback connections once default telemetry is disabled.

## 5 Methodology

### 5.1 Models and precision ladder

- **Primary pair:** Llama-3.2-3B-Instruct (S) and Llama-3.1-8B-Instruct (L), chosen to match the Llama pair used by Conformal Cascade so results are comparable.
- **Precisions:** S ∈ {BF16, 4-bit}; L ∈ {8-bit, 4-bit}. The test machine is a 16 GB Apple M5 laptop whose GPU may use at most about 12.7 GB, so BF16 for L (16.1 GB) does not fit; L is never run at BF16 and its reference precision is 8-bit. All four configurations are the publicly released MLX conversions from the `mlx-community` organisation, which use MLX's built-in group-wise affine quantization (group size 64; 4 or 8 bits), not AWQ or GPTQ. We did not quantize the models ourselves, so the conversion recipe is the publisher's; we record each repository's revision hash. The same scheme is used for both models, so the method is not confounded with precision.
- **Precision-transfer matrix (S only):** calibrate at {BF16, 4-bit} × deploy at {BF16, 4-bit}. The diagonal cells are the matched baselines.
- **Stretch:** a second family (Qwen2.5 3B/7B) to check that findings are not Llama-specific.
- Weights are downloaded once, pinned by repository revision hash (recorded in every run manifest), and loaded from the local cache with the hub client forced offline.

### 5.2 Data and shift conditions

| Condition | Calibration data | Test data | Purpose |
|---|---|---|---|
| **D0 (in-distribution)** | MMLU, random stratified split | disjoint MMLU split | Reproduces the clean setting of prior work |
| **D1 (subject shift)** | MMLU subject groups A (e.g. humanities + social sciences) | MMLU group B (e.g. STEM), and the reverse | Controlled shift on public data |
| **D2 (domain shift)** | MMLU (all) | Process-industry set (below) | The deployment-realistic condition |

**Open-ended tasks (secondary).** GSM8K (exact-match final answer) and HumanEval/MBPP (unit-test pass@1) are evaluated under D0 and the precision-transfer matrix only. The conformal set-size rule needs a finite answer set (a limitation Conformal Cascade states itself), and we have no domain-shifted open-ended set.

**Summarization is excluded.** It has no ground-truth correctness label, so no risk guarantee can be calibrated or checked on it.

**Process-industry question set (new).** Multiple-choice, four options, covering refining and process-plant topics (e.g. distillation, heat exchange, hydroprocessing, process safety, instrumentation and control, corrosion, crude assay). Construction protocol:
1. Target n ≥ 500. For each k, a random k-subset is the recalibration sample and the remaining n − k items are the test set, repeated over many draws, so k ≤ n/2. A certified guarantee needs hundreds of labels at moderate acceptance (H3), so the larger n is, the more of the label-budget curve we can show.
2. Items are written or adapted from team knowledge and public references, never copied from copyrighted question banks.
3. If an LLM drafts items, it must not be S or L (leakage), and every item is verified by a second team member who answers it independently. Agreement on a subsample is reported.
4. Report per-model accuracy and difficulty distribution, to expose ceiling effects from LLM-drafted items.
5. The item set is frozen before any model is run on it.

### 5.3 Confidence signals (single-pass)

- **MC tasks:** softmax restricted to the four option-letter logits at the answer position; signals are max probability (MSP), top-1/top-2 margin, and entropy. We log the unrestricted probability mass on valid letters as a validity check. Prompt template and few-shot exemplars are fixed and identical across precisions.
- **Open-ended tasks:** mean token log-probability and minimum token margin over greedy-decoded output.
- **Learned difficulty predictor:** a small local sentence-embedding model + logistic regression predicting 1[S correct]. This is a baseline, not the contribution; it also determines whether the task-type classifier in the original plan is needed at all.
- **Excluded for budget:** sample-agreement signals (Conformal Cascade uses 16 samples/query). Where we compare to a "CC-style" rule we state that it uses a single-pass score.

### 5.4 Deferral rules

- **R0, fixed threshold** on raw confidence (the uncalibrated baseline).
- **R1, isotonic** (UCCI-style): isotonic regression from signal to error probability; threshold chosen on a validation split to meet the target.
- **R2, risk-controlled threshold:** Learn-then-Test fixed-sequence testing over a grid of thresholds. For each θ, test H_θ: R(θ) > α with an exact binomial tail on the accepted calibration points, scanning from the most conservative threshold downward, stopping at the first non-rejection. This gives the finite-sample guarantee of §3 under exchangeability, for any pre-specified ordering.
- **R2b, Bonferroni variant of R2:** the same binomial tests corrected over a coarse grid. It needs no ordering and no good starting point, so it checks that R2's results do not hinge on where its fixed sequence starts.
- **R3, conformal set size (MC only, CC-style):** split-conformal prediction sets from the option-letter softmax; accept when the set is a singleton.

### 5.5 Recalibration protocol (RQ3)

Given *k* labeled target-domain queries, drawn at random from the domain set (the remaining items are the test set), with k ∈ {0, 10, 25, 50, 100, 200, 250}:
- **(a) Target-only:** recalibrate R1/R2/R3 on the *k* labels only.
- **(b) Pooled:** recalibrate on the source calibration set plus the *k* labels.
- **Extensions if time permits:** covariate-shift-weighted calibration [Tibshirani et al. 2019]; online adaptive update [Gibbs & Candès 2021].
Each (rule, k, variant) cell is repeated over 1,000 random draws of the *k* labels.

### 5.6 Metrics, statistics, protocol freeze

**Metrics.**
- *Guarantee-violation rate* GVR_δ: fraction of repeated calibration draws for which R_test(θ̂) > α. Nominal value ≤ δ.
- *Excess risk*: E[(R_test(θ̂) − α)₊].
- *Acceptance rate* a(θ̂) at the controlled risk level (efficiency; higher is better).
- *Signal quality* per precision: AUROC of correctness (discrimination) and ECE (calibration).
- *End-to-end* accuracy and relative cost, where cost = c_S + (1 − a)·c_L from measured latencies, relative to always-L.
- *Label efficiency*: k* = smallest k with GVR ≤ δ among non-vacuous draws, with a bootstrap CI; plus the smallest α certifiable at each k.
- *Vacuity*: the fraction of draws in which the rule accepts nothing. Such draws satisfy the guarantee trivially, so GVR is always reported together with vacuity and with GVR among non-vacuous draws.

Because R2 certifies at the boundary (risk ≈ α at the chosen threshold), GVR behaves like a cliff under any adverse shift: a small shift pushes it from about δ to near 1. Excess risk is therefore the primary measure and GVR a secondary one.

**Settings.** δ = 0.10; α ∈ {0.10, 0.20, 0.30} (adjusted only during the pilot below, which also reports the feasible range: below the best selective risk any threshold achieves, every rule is vacuous by necessity); n_cal = 1,000 (sensitivity: 250, 4,000); threshold grid built from the pilot split, starting where n_cal × top-acceptance ≳ 100; B = 1,000 repeated draws; 95% bootstrap CIs; fixed seeds.

**Protocol freeze.** Rule definitions, α grid, splits, and metrics are fixed using a pilot run on a held-out 10% of in-distribution MMLU only. No shifted-condition result is inspected before the freeze. Any later deviation is reported as a deviation. This is what lets a negative result be trusted.

### 5.7 System and sovereignty protocol (RQ4)

- **Collect once, replay offline.** Each model configuration is run once over all prompts, logging the log-probabilities of the four answer letters from the full-vocabulary softmax. Correctness and confidence signals are computed offline from those logs, so a scoring change never requires re-running a model. Per-query latency is not recorded during collection, because the few-shot prefix is cached and the numbers would not reflect deployment. All calibration and shift experiments replay the logs on any laptop. Specification: `docs/collection-harness-spec.md`.
- **Latency run.** The deployed cascade (S and L both 4-bit, resident together, about 6 GB) runs end to end on the same laptop, reporting p50/p95 latency and acceptance rate against always-L under the recalibrated rule. The laptop has no fan, so we report a cold run and a sustained run after ten minutes of load to expose thermal throttling.
- **Egress control.** (i) Preventive: offline flags (`HF_HUB_OFFLINE=1`, hub telemetry disabled, no tracing) and, where available, a default-deny outbound packet-filter rule. (ii) Detective: connection logging (`lsof`, `nettop`) during every collection and latency run, with a packet capture (`tcpdump`, run with administrator rights) on the final run as ground truth. We report the count of non-loopback connections. A polling-based monitor can miss short-lived connections, so it is not used as the sole evidence.
- **Pre-run telemetry audit.** Before the study, we enumerate each component's default outbound behavior (serving engine, model hub client, agent framework) and record what had to be disabled.

### 5.8 Reproducibility

Pinned library versions, hash-pinned weights and quantized checkpoints, fixed prompts and seeds, and the logged per-query outputs released with the code. Because routing experiments are replays, third parties can reproduce every table from the logs alone, and rerun collection on any Apple Silicon Mac with 16 GB.

## 6 Threats to Validity

- **Contamination.** MMLU, GSM8K and HumanEval are public and likely seen in training. This inflates absolute accuracy but not the *relative* guarantee behavior we study; the process-industry set is unseen.
- **Small target set.** With n ≈ 500 domain items the test set is n − k, so it shrinks to about 250 at the largest k. That gives wide intervals on accepted-set risk when acceptance is low. We report CIs and do not claim differences inside them.
- **LLM-drafted items** can be easier than expert items (ceiling effect). Mitigated by verification and by reporting difficulty.
- **One family, one hardware class.** Generality is limited to Llama on an Apple M5 laptop with MLX. We do not know whether CUDA kernels (vLLM, AWQ, GPTQ) change the calibration effects; a replication on an NVIDIA GPU is planned only if time allows.
- **Quantization recipe.** Post-training quantization depends on its method. We use MLX's group-wise affine quantization as released by its publisher (group size 64; the publisher's exact conversion recipe is not recorded in the model files) and make no claim about AWQ or GPTQ, which prior work on quantization and confidence studied.
- **Marginal guarantee.** All guarantees are marginal over queries, not conditional on difficulty or subgroup.
- **Exchangeability inside D0** is by construction; that is the point of D0 as a control.

## 7 Expected Contributions and Results `[TBD]`

Placeholders for: Table 1 (precision-transfer matrix of GVR and excess risk, per rule and α); Table 2 (shift conditions D0/D1/D2); Figure 1 (GVR vs. k per rule, with k* marked); Table 3 (end-to-end latency, acceptance, cost, and egress count); Figure 2 (risk-coverage curves, BF16 vs 4-bit).

## References (to verify before submission)

*Verified against arXiv pages this session (see `related-work-notes.md`):* Conformal Cascade (2607.25018); UCCI (2605.18796); DS-CP (2510.05566); Proskurina et al. 2024 (2405.00632); Cacioli 2026 (2604.08976); Zellinger & Thomson 2024 (2410.02173); RouteNLP (2604.23577); RACER (2603.06616); Calibrate-Then-Delegate (2604.14251); Dekoninck et al. 2024 (2410.10347); RouterBench (2403.12031).

*Cited from memory, bibliographic details and IDs must be checked:* FrugalGPT (2305.05176); RouteLLM (2406.18665); AutoMix (2310.12963); Hybrid LLM (2404.14618); Learn then Test (2110.01052); Conformal Risk Control (2208.02814); Tibshirani et al. 2019, conformal prediction under covariate shift (1904.06019); Gibbs & Candès 2021, adaptive conformal inference (2106.00170); Geifman & El-Yaniv 2017, selective classification (1705.08500); Guo et al. 2017, calibration of modern neural nets (1706.04599); vLLM (2309.06180); GPTQ (2210.17323); AWQ (2306.00978); MMLU (2009.03300); GSM8K (2110.14168); HumanEval (2107.03374).
