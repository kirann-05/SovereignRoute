# Team update, 14 October 2026 (evening before Review 2)

> **Old figures (note added 29 Nov 2026).** This update is kept as a record. Its guarantee percentages came from one data split. Do not quote them; use `docs/results_2026-11-29.md`.

## The one thing everyone must say the same way

We did **not** change the problem statement. It is still SIH26117, *Sovereign On-Premise Agentic AI Workbench Using
Open-Weight Multimodal LLMs*. Review 1 said the full breadth was too much for the time, so we went deep into its core:
deciding which local model answers a question. Every word of the title maps to something built (deck slide 2, report
Section 1.3):

| Title word | What we built |
|---|---|
| Sovereign | Offline model loading, loopback-only service, egress monitor that proves no outside connection |
| On-Premise | Both models and the whole service on one laptop, no cloud API |
| Agentic | LangGraph workflow: classify, answer, verify, escalate, finalize, with a trace |
| AI Workbench | HTTP API plus tools to collect, calibrate, evaluate, monitor and verify models |
| Open-Weight LLMs | Llama 3.2 3B and Llama 3.1 8B, full and reduced precision, pinned |
| Multimodal | Deferred on Review 1's advice; plugs into the same routing core later |

Never say "new problem statement", "we changed the topic" or "we dropped the PS". Say "narrowed on the reviewer's
advice, same statement".

## Done for Review 2

- **PowerPoint deck:** `slides/SovereignRoute_Review2.pptx` (20 slides) and a PDF copy. A Beamer version is
  `slides/main.pdf`.
- **Report:** `report/main.pdf`, which covers every Review 2 rubric row (appendix maps each row to a section).
- **Working system:** API, cascade, LangGraph workflow, calibration, sovereignty monitor and evaluation harness. Status
  is 8 of 10 modules built, 236 tests passing and 82% coverage.
- **Real data:** 3B model logged on 3,000 MMLU questions (4-bit) and 2,000 (BF16); 8B on 1,000 at both 8-bit and 4-bit.
- **End to end (average of 20 splits):** the cascade reached 63.0% against the 8B model's 63.9% while the 3B model answered 48% of questions itself.
- **Improvement over the base papers (deck slide 16):** UCCI's and Conformal Cascade's rules, deployed as published on a
  quantized model or new subjects, broke their error promise in 84-100% of calibrations; ours broke it in 1-6% (10%
  allowed). End to end, ours came within 1 point of the 8B model's accuracy (63.0% vs 63.9%, average of 20 splits) with 18% less compute.
- **First research results:**
  - Calibrating at BF16 and deploying at 4-bit breaks the certified rule's promise far more often: 0.04 → 0.77 of
    trials at target risk 0.30, where 0.10 is allowed.
  - Calibrating on non-STEM subjects and testing on STEM does the same: 0.01 → 0.53.
  - Fixing it with in-domain labels takes about 150 to 200 labels, not 50.
- **Paper draft:** IEEE conference format, `paper/ieee/main.pdf`. Every number in it is generated from the logs.
- **Q&A prep:** `docs/review2_qa.md`. Demo steps: `docs/review2_demo_script.md`.

## Needed from each of you

**Tonight, before the review**

| Who | What |
|---|---|
| Udita | Send your USN and college email. Make the GitHub repo `UditaB20/SovereignRoute` **private**, so Kiran can push the files and you both get them. |
| Laxmi | Send your USN and college email. Read `docs/review2_qa.md`, at least the questions marked for you. |
| Kiran | Guide's name; the IDE we used; the department's wording for the AI-use statement. Then rebuild the report. |
| Everyone | Read slide 2 and the first Q&A answer until you can say them without notes. |

**Next 3 to 4 weeks, until the final review**

| Who | What |
|---|---|
| Laxmi | **Process-industry question set.** Multiple choice, at least 500 items, each checked by a second person. This is the biggest risk to the paper, so start first. Also take the packet-capture proof for the sovereignty check. |
| Udita | Docker packaging (module M9). Controlled latency run of the cascade against the 8B model alone. |
| Kiran | Difficulty predictor (M10). 8B precision results, then the paper's results and discussion. |
| Everyone | Check the four references marked to verify in the report (Guo 2017, Hendrycks 2021, Gamma 1994, Fowler 2002). |

## How to get the files

Kiran can push as soon as the repo is private. Until then the files are only on Kiran's laptop.
