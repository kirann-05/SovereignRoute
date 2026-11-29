# SovereignRoute: the whole project in one file

Written 15 Oct 2026 (Review 2 day). Upload this file to a fresh Claude chat to get it up to speed. Everything here
reflects the project folder as of commit `7659683`.

---

## 1. Where we started

**Who:** Kiran Patil (01FE24BCI407), Udita Banchhode, Laxmi Bankadamani. 7th semester BE CSAIE, KLE Technological University, Hubballi.
The project counts as the **Senior Design Project (SDP)**, and the team also **owes the mentor a research paper** (the mentor
let us take this problem statement on that condition).

**Problem statement:** Smart India Hackathon 2026, **SIH26117**, set by MRPL: *"Sovereign On-Premise Agentic AI
Workbench Using Open-Weight Multimodal LLMs."* An AI workbench that runs entirely on a company's own machines, with
open-weight models and nothing sent outside.

**Review 1 feedback:** the full statement (multimodal input, retrieval/RAG, many tools, a vector database) is too broad
for the 4-6 weeks we have. Narrow it.

**What we decided (Option A):** keep the same problem statement and go deep into its core: **deciding which local
model answers a question**, a small fast one or a big accurate one, with a guarantee about how often the small one is
wrong, plus a **proof that nothing leaves the machine**, plus a thin **agent workflow**. RAG, multimodal, multiple tools
and a vector database are deliberately left as future work.

**Important:** we did **not** change the problem statement. Last time a change of problem statement cost marks. Every
word of the SIH26117 title maps to something built:

| Title word | What we built |
|---|---|
| Sovereign | Models load with no internet; the service talks only to this machine; an egress monitor proves no outside connection |
| On-Premise | Both models and the whole service run on one laptop, no cloud API |
| Agentic | LangGraph workflow: classify, answer, verify, escalate, finalize, with a trace |
| AI Workbench | A web API plus tools to collect, calibrate, evaluate, monitor and verify models |
| Open-Weight LLMs | Llama 3.2 3B (small) and Llama 3.1 8B (large), pinned by version |
| Multimodal | Deferred on Review 1's advice; the routing core accepts any model, so it plugs in later |

Never say "new problem statement" or "we changed the topic". Say "same statement, narrowed on the reviewer's advice".

---

## 2. The idea, in plain words

A **cascade** asks the small model first and only calls the large model when the small one is unsure. This saves
compute. The question is what "unsure" means. Normally it is a hand-picked confidence threshold, and models are
**over-confident** (our 3B model says it is 70% sure on average but is right only 58% of the time), so a hand-picked
threshold gives no real error guarantee.

**Our approach:** pick the threshold with a statistical procedure called **Learn-then-Test (LTT)** that comes with a
promise: *with probability at least 90%, the answers the small model keeps are wrong at most α of the time* (we use
α = 0.25, i.e. 25%). If no threshold can be certified, everything goes to the large model (fails safe).

**The research question (the paper):** existing papers that do calibrated cascades (UCCI and Conformal Cascade, the
"base papers") test their guarantees on full-precision models with calibration data from the same distribution as the
test data. A real on-premise deployment breaks both assumptions: models are **quantized** (compressed, e.g. 4-bit) to
fit the hardware, and the questions come from a **different domain**. We measure whether the guarantee survives, and
show how to keep it. We do **not** invent a new algorithm; the contribution is the measurement and the deployment
protocol (recalibrate on the deployed model and on in-domain labels).

---

## 3. What we were supposed to deliver

**Review 2 (15 Oct 2026, today, noon).** Graded on software design, out of 40 per evaluator:

| Rubric item | Marks | Where we cover it |
|---|---|---|
| System requirements | 5 | Report Section 3; deck slides 6-7 (requirements, constraints, assumptions, principles) |
| Architecture, design patterns (more than 2), UML | 5 | Report Sections 5-7; 7 patterns; 9 UML diagrams; deck slides 8-11 (incl. API structure) |
| Detailed design: candidate algorithms, pseudocode with inputs/outputs | 10 | Report Section 8 (candidates for 10 modules, 8 algorithms); deck slide 12 |
| Tools: UML tool, testing tool, LaTeX report | 5 | PlantUML, pytest, LaTeX; report Section 10; deck slide 18 |
| Implementation 50-60%, coding standards, module testing | 10 | 8 of 10 modules built (80%), 236 tests, ruff-clean; deck slides 13-14 |
| Report and presentation | 5 | The report PDF and the deck |

**Review 3 (final):** about 3-4 weeks after Review 2 (date to confirm). **Mentor's paper draft:** around 17-24 Oct
(date to confirm). **Paper venues (targets):** EACL 2027 Student Research Workshop (paper due 15 Dec 2026), NAACL 2027
SRW as a fallback.

---

## 4. Where we are now (all done and committed locally)

**Review 2 material**
- `slides/SovereignRoute_Review2.pptx`: **the deck to present**, 20 slides (PDF copy beside it). Slide 2 is the
  "same problem statement" proof; slide 16 is the comparison with the base papers; slide 19 maps every Review 2
  expectation to what we show.
- `report/main.pdf`: the LaTeX report, 43 pages, covering every rubric row (appendix maps each row to a section).
- `slides/main.pdf`: a backup Beamer version of the deck.
- `docs/review2_demo_script.md`: run of show, demo steps, fallbacks, what not to say.
- `docs/review2_qa.md`: likely questions with answers (the first one: "Did you change the problem statement?").
- `docs/team_update_2026-10-14.md`: what is done and who does what next.

**The working system** (8 of 10 designed modules)

| Module | Status |
|---|---|
| M1 API (FastAPI: `/health`, `/policy`, `/answer`, `/agent/run`) | Built |
| M2 Cascade router | Built |
| M3 Policy and calibration | Built |
| M4 Model backends (MLX on the Mac, plus a mock for testing) | Built |
| M5 Agent workflow (LangGraph) | Built |
| M6 Study pipeline (collect, analyse, compare) | Built |
| M7 Sovereignty (egress) monitor | Built |
| M8 Evaluation harness | Built |
| M9 Docker packaging | Planned (Udita) |
| M10 Difficulty predictor | Built (trained and evaluated; does not beat raw confidence, so the design keeps raw confidence) |

Quality: 236 automated tests passing, 82% line coverage (95-100% on the service), lint-clean, 22 deliberately
injected bugs all caught by the tests. A live run on the real models worked end to end (30 questions, 25 right, 8
escalated, monitor clean); it exposed one real bug (MLX GPU threads), which is fixed and tested.

**Hardware:** everything runs on Kiran's MacBook Air (Apple M5, 16 GB, no fan). The friend's RTX 4070 is no longer
needed.

**Data collected** (MMLU multiple-choice questions, each model run once, answers logged in `runs/main/`):

| Model | Precision | Questions |
|---|---|---|
| 3B (small) | 4-bit | 3,000 |
| 3B (small) | BF16 (full) | 2,000 |
| 8B (large) | 8-bit | 1,000 |
| 8B (large) | 4-bit | 1,000 |

**Research paper:** `paper/ieee/main.pdf`, IEEE conference format, 7 pages, with real results. Every number in it is
generated from the logs by `paper/ieee/make_paper_data.py`. An older text draft is `paper/draft.md`.

---

## 5. The results (all real, measured)

*Corrected 29 Nov 2026: earlier figures depended on one data split. The newer compression study is in
`docs/results_2026-11-29.md`; "label-free budget" statements below come from the older analysis.*

**Models are over-confident.** 3B 4-bit: 58.1% accurate, 0.70 average confidence. Quantizing makes it worse: on the
same 2,000 questions, going from BF16 to 4-bit raises calibration error by 43% (0.085 to 0.123). The 8B shows the same
pattern (8-bit to 4-bit: calibration error 0.071 to 0.103).

**The guarantee breaks under deployment changes** (target error 0.30, allowed to break in 10% of calibrations):
- Calibrated at full precision, deployed at 4-bit: broke in 59% of calibrations (vs 8% when calibrated at 4-bit).
- Calibrated on non-STEM subjects, used on STEM: broke in 65% (vs 7% without the shift).
- Fixing it with in-domain labels needs about 150-200 labelled questions, more than the 50-100 often assumed.

**Head-to-head with the base papers** (slide 16; target error 0.25). Their rules re-implemented on our data, deployed
the way they publish them:

| Situation | UCCI-style | Conformal Cascade-style | Ours |
|---|---|---|---|
| Model quantized (full precision to 4-bit) | broke in 97% | 98% | **7%** |
| Subjects changed (to STEM) | 92% | 100% | **4%** |

End to end with the 8B model (average of 20 random splits, 400 test questions each): ours 63.0% accuracy against
63.9% for the 8B model alone (within 1 point), at 82% of its compute (18% saved), and its kept answers were wrong 21% of
the time (promise: 25%). The base methods reached 61.4-61.6%, and their kept answers were wrong 28-31% of the time.
Trade-off: ours keeps fewer questions on the small model, so it saves less compute than they do.

**Caveats to state honestly:**
- We re-implemented the base methods (same single-pass scores), not their original code.
- The end-to-end numbers are averages over 20 random splits (switched from a single split, which happened to show a
  tie with the 8B model; the average is the honest figure).
- Running more experiments to "improve" the numbers would be cherry-picking; the models are deterministic. Real
  improvement needs a better confidence signal. The trained difficulty predictor (M10) matched but did not beat the
  model's own confidence (held-out AUROC 0.760 vs 0.765); question-text features are the next step.

---

## 5b. After Review 2 (15 Oct): what the reviewer asked for, and what now exists

Review 2 went smoothly. The reviewer asked (1) whether there is a frontend, and (2) to see the training, evaluation and
test results running in the code editor. Both are built (16 Oct), to show at Review 3:

- **Workbench web page** at `http://localhost:8000/` (served by the same FastAPI app; self-contained, loads nothing from
  the internet): ask a question, see which model answered and why (confidence against the threshold, both models'
  probabilities, the agent workflow's trace), the session history, the policy in force, and a results dashboard.
- **`notebooks/results_walkthrough.ipynb`** in VS Code: the data, over-confidence, fitting and evaluating the threshold,
  the 300-calibration check, the head-to-head with the base papers, **training the difficulty predictor (M10)** with ROC
  and learning curves, and the full test suite (244 passing). Saved with its outputs.
- Note for the room: the language models are pretrained and are not retrained. What is trained and evaluated is the
  decision layer: the calibrated threshold and the difficulty predictor.

## 6. What is still left

**Before the review (Kiran):** fill in the red placeholders (guide's name, Udita's and Laxmi's USNs and emails, the IDE
used, the department's wording for the AI-use statement), rebuild the report (`uv run python scripts/build_report.py`),
rehearse slides 2 and 16. For the demo: plugged in, other apps closed.

**By Review 3 (3-4 weeks):**

| Who | Task |
|---|---|
| Laxmi | Process-industry (refinery) question set: at least 500 multiple-choice questions, each checked by a second person. Biggest risk to the paper; start first. Also the packet-capture proof for sovereignty. |
| Udita | Make the GitHub repo private (so the code can be pushed and shared); Docker packaging (M9); controlled latency test. |
| Kiran | Paper results and discussion; re-run the head-to-head on the refinery set; show the workbench page and the results notebook (reviewer requests from Review 2). |
| Everyone | Check four references marked to verify in the report (Guo 2017, Hendrycks 2021, Gamma 1994, Fowler 2002). |

**Waiting on a team decision** (proposals, not agreed yet): the five sign-off items in `CLAUDE.md` (classifier target,
dropping summarization, the refinery question set, a small API change, the Llama 3B/8B pair).

**Repo:** `github.com/UditaB20/SovereignRoute` is public and empty. Nothing has been pushed; push only after Udita makes
it private. Teammates do not have the files yet.

---

## 7. Where to find things

| What | File |
|---|---|
| This summary | `docs/PROJECT_CONTEXT.md` |
| Detailed working notes (for Claude Code) | `CLAUDE.md` |
| How to set up and run | `README.md` |
| Deck / report / paper | `slides/SovereignRoute_Review2.pptx`, `report/main.pdf`, `paper/ieee/main.pdf` |
| Demo script / Q&A / team tasks | `docs/review2_demo_script.md`, `docs/review2_qa.md`, `docs/team_update_2026-10-14.md` |
| Literature evidence | `paper/related-work-notes.md` |
| Code | `orchestration/` (service), `study/` (experiments), `sovereignty/`, `evaluation/`, `tests/` |
| Data | `runs/main/*.jsonl` (model outputs), `runs/main/analysis/*.json` (results) |
