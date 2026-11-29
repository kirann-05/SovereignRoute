# Novelty: final position for the 1 December review

Updated 29 Nov 2026 after all runs. Full numbers: `docs/study/results_2026-11-29.md`. What to say:
`docs/review-final/dec1_pitch_and_qa.md`. No result here guarantees that a reviewer will count the project as novel.

## What is not new (say so first)
* The cascade, Learn-then-Test, the workbench, and recalibrating on the compressed model (already advised in
  published work).
* Reusing a calibration across precision and temperature settings: already measured for prediction-set coverage (Doula
  and Muhlhauser, arXiv:2610.28937), with effects that differ across models and datasets.
* Do not argue that "Claude can't do this". An agent with access to the files can redo the analysis.

## What did not work
* The first candidate, "label-free estimators miss the accuracy drop", **did not replicate** (0 of 4 testable new
  cases). Do not present it as the finding.

## What we can claim
* In four new compression cases, DoC and ATC estimates were significantly wrong in 9 of 12 results. Six come from
  the mixed 3/6-bit build; without it, 3 of 6, all optimistic. An early observation only. The idea arose after the first
  Qwen result; its rule was written before those four cases existed. The results share models and benchmarks.
* Reusing the old threshold broke in some cases and not in others.
* Re-running the labelled questions on the compressed build stayed within its limit in all seven cases.
* Teacher-labelled versions of ATC and DoC have already been tested on quantized image classifiers (Dominguez et al.,
  arXiv:2609.31155). In our limited searches we did not find the labelled-source forms tested on compressed language
  models. This does not show that no such study exists.
* DoC and ATC are used outside their design setting (fixed model, changing data), and the 8-of-9 same-direction count
  is partly built into the estimators.
* No new method and no new general finding: a small, partly exploratory measurement in one setting.

## Roadmap status
1. Qwen, ARC and mixed 3/6-bit runs: done. AWQ and the 8B 8-bit on ARC: did not fit in memory.
2. Judged by `docs/study/preregistration_2026-11-29.md`: done.
3. All results reported, including failures: done.
4. Report, paper, slides, notebook: corrected.
5. Pitch and answers: done.
6. Safeguard that withdraws a threshold calibrated on a different model build: done (engineering).

## Related work to cite
Garg et al. 2022 (ATC, arXiv:2201.04234); Guillory et al. 2021 (DoC, arXiv:2107.03315); Salem et al. 2026
(arXiv:2607.24562); Kurz et al. 2026 (arXiv:2602.13289); arXiv:2607.27275; arXiv:2405.00632; arXiv:2610.28937;
arXiv:2611.16478; Dominguez et al. 2026 (arXiv:2609.31155). The report cites 2610.28937 and 2609.31155; not every ID
in this list is cited. Check authors, titles and the cited passages against each PDF before submitting.
