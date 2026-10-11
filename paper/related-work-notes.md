# Related-work notes (evidence behind the novelty claim)

Last checked: 2026-10-03.

**How verified.** The two closest papers (Conformal Cascade, UCCI) were fetched as arXiv HTML and summarised by the fetch tool. The rest were fetched as arXiv abstract pages only. Nobody on the team has read the PDFs end to end yet. Before any claim below goes into a submitted draft, a human must confirm it against the PDF. The claims most worth re-reading are marked **[re-read]**.

## Positioning table

| Work | What it does | Models / data | Quantization? | Domain shift? | Checked via |
|---|---|---|---|---|---|
| **Conformal Cascade** (arXiv:2607.25018; authors TBD) | Defers when the conformal prediction set is not a singleton. Guarantee: accepting-tier coverage ≥ 1−Kα worst case, ≥ 1−α under a selection-preservation assumption. | 4 open-weight families, 2 tiers each (Llama 3B→8B, Gemma, Ministral, Phi). 18 MC benchmarks. 30/70 cal/test split *within* each benchmark. N=16 samples/query at τ=0.7. | Not mentioned **[re-read]** | Not evaluated. Its own text says covariate-shift deployment "needs online recalibration" | arXiv HTML |
| **UCCI** (arXiv:2605.18796; Kotte) | Token-margin uncertainty → isotonic regression → error probability. Threshold by constrained cost minimisation. | 4B→12B instruct, vLLM on H100. One task: NER on 75k enterprise photo-search queries. | Precision not stated **[re-read]** | Not tested. Lists single domain and static calibration as limitations; says online/continual recalibration needed | arXiv HTML |
| **DS-CP** (arXiv:2510.05566; Lin et al.) | Conformal prediction for LLMs under domain shift by reweighting calibration samples by proximity to the test prompt. | MMLU | Not stated | Yes, this is its subject | abstract page |
| **When Quantization Affects Confidence of LLMs?** (arXiv:2405.00632; Proskurina et al., NAACL 2024 Findings) | GPTQ 4-bit reduces confidence on true labels; quantization loss concentrates on samples where the full model had low confidence. | not captured | Yes (GPTQ 4-bit) | No | abstract page |
| **Quantisation Reshapes the Metacognitive Geometry** (arXiv:2604.08976; Cacioli) | Llama-3-8B-Instruct at Q5_K_M vs f16. Domain-level M-ratio profiles are uncorrelated between formats (ρ=0.00) while Type-2 AUROC is stable (ρ=1.00). | Llama-3-8B-Instruct, 4 knowledge domains | Yes | Domain-level only; no cascade | abstract page |
| **Efficiently Deploying LLMs with Controlled Risk** (arXiv:2410.02173; Zellinger & Thomson) | Hierarchical chains with multi-level abstention. Logistic-regression calibration needs only 50–100 labels to halve calibration error vs Platt scaling. | Llama3 405B; MMLU, TruthfulQA | Not stated | Not stated | abstract page |
| **RouteNLP** (arXiv:2604.23577; Guo et al., ACL 2026 Industry) | Conformal prediction used for threshold *initialisation* inside a closed-loop router; 8-week enterprise pilot. | not captured | Not stated | Not stated | abstract page only **[re-read]** |
| **RACER** (arXiv:2603.06616; Hao et al.) | α-VOR formulation: minimise expected set size subject to misrouting-risk control; distribution-free. | not captured | Not stated | Not stated | abstract page only **[re-read]** |
| **Calibrate-Then-Delegate** (arXiv:2604.14251; Pona et al.) | Delegation-value probe + multiple-hypothesis-testing calibration for risk/budget guarantees in safety-monitoring cascades. | 4 safety datasets, probes | Not stated | Not stated | abstract page only |
| **Unified Routing and Cascading** (arXiv:2410.10347; Dekoninck, Baader, Vechev) | Cascade routing: optimal combination of routing and cascading; quality estimator is the critical piece. | not captured | n/a | n/a | abstract page |

## What the evidence changes in our plan

1. **Our contribution is the empirical test of the two closest papers' own stated limitation.** Both Conformal Cascade and UCCI say recalibration is needed under shift and neither evaluates it. That is the cleanest honest framing for the intro.
2. **RQ1 must be a precision-transfer experiment, not just "does INT4 hurt".** Cacioli reports that discrimination (Type-2 AUROC) survives quantization while calibration structure does not. If that holds here, the guarantee breaks when we calibrate at one precision and deploy at another, and is restored by recalibrating at the deployed precision. We therefore need the full calibrate-at-A / deploy-at-B matrix. The effect may also turn out small. That would be a publishable negative result, but we must not assume a large effect.
3. **RQ3 has a direct prior to beat or confirm.** Zellinger & Thomson get calibration-error gains from 50–100 labels *without* shift. Our k-grid (see draft §5.5) should include 50 and 100, and the claim has to be about *restoring the guarantee under shift*, not calibration error.
4. **Use the Llama 3B→8B pair as primary.** Conformal Cascade used exactly that pair, so results are comparable. The plan's "7B" becomes 8B (team decision, see CLAUDE.md).
5. **Conformal Cascade's signal is expensive (16 samples/query).** Our primary signals are single-pass (option-letter logits, token logprobs). Any comparison to "CC-style" must say that we use a single-pass score, not their sample-agreement score.
6. **Neither UCCI nor Conformal Cascade provides a finite-sample guarantee for open-ended generation in the way we need.** CC needs a finite answer set (its own limitation). We therefore restrict the conformal-set-size rule to MC, and use selective-risk control on a binary correctness label elsewhere.

## Not found, but not proven absent

My searches did not surface a paper that combines calibrated cascade deferral with quantized models and domain shift and a label-budget analysis. The searches were not exhaustive. Week-1 task: a second pass with different keywords (e.g. "calibration transfer", "post-training quantization" + "selective prediction", "model cascade" + "covariate shift") and a Google Scholar forward-citation check on UCCI, Conformal Cascade and Proskurina et al.
