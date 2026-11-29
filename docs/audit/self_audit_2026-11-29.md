# Self-audit of the compression study, 29 Nov 2026

**Reviewers: form your own findings before reading this file.** Use `handoff_prompt.md`.

* **Method:** the "Review previous work" section of
  [LeonardSEO/do-not-sabotage](https://github.com/LeonardSEO/do-not-sabotage), commit `e6ed4ee`. It is Markdown
  only. It was read and followed, not installed.
* **Limit:** the assistant that did the work also wrote this audit. It is not an independent review.
* **Scope:** the compression study, the re-split correction and commit `96b9866` against `ef2ccb3`.

## Verdict

The main compression counts reproduce, and this audit found no altered raw logs or loosened tests.
**The headline claim was worded more strongly than the evidence supports.** The conclusion about claim D rests
heavily on one build.

## What was checked and held

| Check | Result |
|---|---|
| Fresh run of `study.quant_audit --reuse` into an empty output file | 0 differences from the committed JSON |
| `independent_check.py` (no project imports, new seed) | 9 of 12 again; same broken-target count in all 7 cases; point estimates within 0.2 points |
| Seven pairs of raw logs | no duplicate or unmatched questions within the pair's shared set; gold answers agree; same prompt template. The 3B MMLU 4-bit log has 1,000 extra questions, outside the pair |
| Existing raw logs against the earlier commit | not modified; only four files under `runs/main/analysis/` changed |
| Tests against the earlier commit | the two removed assertion lines are a rename ("Ours" to "Learn-then-Test"); no added skips seen |
| Protocol change (new split every repetition, 300 to 2,000 repetitions) | made after old results were seen; disclosed |
| `prefix_reuse` differs for 3B BF16 on MMLU (absent) and mixed 3/6-bit (`trim`) | the 14 Oct engine refused models it could not trim, so absent means `trim` |
| Record timestamps against the rules file | 140 Qwen 4-bit records predate it, as the file says; the other new logs checked (Qwen BF16, ARC BF16, mixed 3/6 MMLU) postdate its first version |

## Findings

### 1. High, confirmed: claim D depends on the mixed 3/6-bit build
This check was chosen after the results were known.

| New cases used | Significantly wrong | Too optimistic / too pessimistic | After Bonferroni over 12 |
|---|---|---|---|
| All four | 9 of 12 | 3 / 6 | 7 of 12 |
| Without mixed 3/6-bit | **3 of 6** | **3 / 0** | **1 of 6** |
| Mixed 3/6-bit only | 6 of 6 | 0 / 6 | 6 of 6 |

* The written rule needs *more than* half. Without this build, 3 of 6 would not meet it.
* Among the new cases, every pessimistic error comes from this build, so "in either direction" depends on it.
  Qwen on MMLU also erred pessimistically, but it prompted claim D and cannot count as a test of it.
* It is one recipe on one model, tested on two benchmarks. It replaced the AWQ build that did not fit. The
  replacement was recorded before it was built, but its weight in the result was never reported.
* **Impact:** slides 17 and 18, the pitch, the report abstract and chapter 7, and the paper overstate claim D.
* **Next check:** more compressed builds from other models and real quantization methods, rules fixed first.

### 2. Medium, confirmed: "unreliable" has no baseline, and DoC beats the simplest one
Mean absolute error in the four new cases, in accuracy points: DoC **3.7**, predicting "no change" **5.6**,
ATC 7.9, ATC-entropy 9.3. On average DoC was closer than assuming nothing changed, though it still got the sign
wrong on 3B ARC. "Statistically different from the truth" is not the same as "useless". This comparison was also
added after the results.

### 3. Medium, confirmed: promised secondary results were not reported
The rules say temperature-scaled variants and plain average confidence are reported as secondary. They are in
`quant_audit.json` but not in the results file, report, paper or slides. In the four new cases, significantly
wrong: temperature-scaled DoC 4 of 4, temperature-scaled ATC 2 of 4, average confidence 3 of 4. They do not
reverse claim D.

### 4. Medium, confirmed: "holds" does not mean the old threshold was safe
"Broke" needs a miss rate above 10% and at least 10 points above recalibration. Three results marked as holding
still missed more than the 10% allowed: mixed 3/6-bit on MMLU at targets 0.25 (about 10 to 11%) and 0.30 (14%),
and on ARC at 0.20 (11 to 12%). "0 of 4 broke" and "safe in some cases" should say "did not meet our rule for
broken". Only Qwen on MMLU stayed within 10% at all four targets.

### 5. Medium, confirmed: the documented command can reuse old threshold results
`study/quant_audit.py` keeps a saved claim C result whenever the question count matches, even with `--reuse`.
It does not check that the logs or code are unchanged. Today's numbers are unaffected (fresh run above).
Until fixed, reproduce with `--out <new file>`.

### 6. Medium, confirmed: git cannot prove the rules came before the results
Rules and results are in the same commit. The evidence for the order is local file times and record timestamps,
which can be edited. Say "written first, according to timestamps", not "preregistered" in the formal sense.

### 7. Context: how new this is
* DoC and ATC are published. So is the statement that label-free accuracy estimation can fail under shift
  (Garg et al.).
* Two searches today showed no paper testing DoC or ATC under quantization. They were short, and this does not
  show that none exists.
* [arXiv:2606.29054](https://arxiv.org/abs/2606.29054) studies certified abstention for LLMs and, per a search
  summary of the paper, links more violations to smaller or quantized models. Only its abstract page was read
  directly, and the abstract does not say this. It is in the related-work notes; no citation was seen in the
  paper or report. Check the PDF.
* [arXiv:2611.16478](https://arxiv.org/abs/2611.16478) (abstract read) studies disagreement between precisions
  as an error score. It is a neighbouring question, not this one.
* "Recalibrating stayed within its limit" is what Learn-then-Test is designed to do when calibration and test
  data are exchangeable. It is a sanity check, not a finding.

## How the claim came about
1. The first claim (estimators miss the drop) was suggested by two Llama cases and failed on the new ones.
2. Claim D was written after the Qwen MMLU result. It is exploratory in origin, as disclosed.
3. AWQ did not fit in memory. A mixed 3/6-bit build replaced it, recorded before it was built.
4. Claim D met its rule on the next four cases. Finding 1 shows how much of that came from step 3's build.

## Not checked
Models were not run again, so the raw log-probabilities are taken as logged. The cascade, latency, live-test and
sovereignty numbers were not re-verified. The earlier correction table was not independently recomputed.

## Fixes, status (29 Nov, afternoon)
The findings above describe commit `96b9866`. Applied afterwards: 1 (claim wording), 2 (baseline and secondary
estimators reported), 3 (wording of "safe") and 4 (`--reuse` recomputes; tested; a full recompute is byte-identical).
Item 5 is **open**: the paper's PDF has not been read, so no citation was added. Finding 6 cannot be repaired for
round 1.

## Proposed fixes, as first written
1. Claim D wording: "In four new cases, DoC and ATC differed significantly from the true change in 9 of 12
   estimator results (95% paired bootstrap, uncorrected). Six of the nine come from one aggressive build, mixed
   3/6-bit. Without it, 3 of 6 differed, which would not meet our majority rule, and all three errors were
   optimistic. This is an early observation, not an established pattern."
2. Report the "no change" baseline, labelled as added afterwards, and the promised secondary estimators.
3. Replace "safe" and "0 of 4 broke" with the miss rates, or "did not meet our rule for broken".
4. Make `--reuse` recompute, with a test.
5. Cite arXiv:2606.29054 after reading the PDF.

## Dated correction, 29 Nov 2026 (added after a later review)

The text above is left as written. Where it differs from this section, this section applies. The later review was also
done with AI assistance and by search; a person has not checked every cited passage against its PDF.

* **Prior work missed (finding 7).** The two short searches missed Dominguez et al.,
  [arXiv:2609.31155](https://arxiv.org/abs/2609.31155): teacher-labelled versions of ATC and DoC have already been
  tested on quantized image classifiers. In limited searches the labelled-source forms were not found tested on
  compressed language models; this does not show that no such study exists. Reuse of a calibration across precision
  and temperature settings has also been measured, for prediction-set coverage: Doula and Muhlhauser,
  [arXiv:2610.28937](https://arxiv.org/abs/2610.28937). Both are now cited in the report. No new method and no new
  general finding is claimed.
* **arXiv:2606.29054 (finding 7).** The link to quantized models attributed to a search summary is not supported. A
  text search of the HTML found a statement that violations were too rare to support a pattern about quantization
  (AWQ); the full paper has not been read. Do not cite it for a quantization effect. The "smaller models" half was not
  checked. The report cites this paper for a different result.
* **The estimators (not raised above).** DoC and ATC were designed for one fixed model facing new data. This study
  changes the model and keeps the data fixed, which is outside that design. The 8-of-9 same-direction count is partly
  built into the estimators: DoC's prediction is the change in mean confidence, and ATC uses only the compressed
  model's scores.
* **Comparison rules (outside the scope above).** Neither UCCI nor Conformal Cascade was reproduced. Earlier wording
  that they were used "as published", or that they promise a limit on kept-answer error, was wrong. See
  `study/compare.py`.
* **Fix status.** In the "Fixes, status" paragraph, the numbers do not all follow the numbering of the findings. This
  section does not re-check those fixes.
