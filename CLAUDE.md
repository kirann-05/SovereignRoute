# Project context: SovereignRoute (+ research paper track)

Read this before doing anything else in this repo.

## What this is

Senior Design Project (7th semester, KLE Technological University, Hubballi), Team 93, for:

- **Kiran Patil** (01FE24BCI407): routing/calibration, deployment
- **Udita Banchhode** (01FE23BCS095): orchestration API, Docker packaging
- **Laxmi Bankadamani** (01FE23BCS146): evaluation harness, task taxonomy, sovereignty monitor
- **Pramod** (01FE21BCS056): role to confirm
- Guide: **Ms. Nirmala Patil**

The team also owes the mentor a **research paper**. The mentor let the team pick this PS on that promise, and expects a draft (framing + methodology, no results needed) around the halfway point.

**Schedule:** Review 2 is on **15 Oct 2026**. Review 3 (the final one) is about 3-4 weeks after that (date to confirm). The mentor's halfway draft is due around 17-24 Oct (date to confirm).

## Scope: Option A, deliberately narrow, finalized

The original brief (a broad on-premise AI workbench) was flagged by the reviewer as too broad for a 4-6 week window. The team finalized on **Option A**: calibrated model routing between two local open-weight LLMs + a sovereignty check for external calls (a polling monitor: evidence, not proof) + a thin agent wrapper.

**Explicitly excluded, on purpose**: RAG, multimodal/OCR, multi-tool agents, a vector database. Named future work. Don't reintroduce them without an explicit team decision.

**One exception already made**: a LangGraph-based agent (control-flow complexity, not scope creep: no new tools, no RAG, no vector DB). Any further "make this more complex" idea gets laid out as an option with trade-offs, not silently built.

## Research track (the paper)

Working title: *Does the Guarantee Survive Deployment? Calibrated Model Escalation Under Quantization and Domain Shift for On-Premise LLMs.*

Question studied (wording corrected 29 Nov): what happens to a calibrated escalation threshold when it is reused after quantization or a change of domain, and how it behaves as in-domain labels are added. The UCCI and Conformal Cascade papers are evaluated on splits of one workload or benchmark and do not discuss numeric precision; neither promises a limit on the error of kept answers. **We propose no new method and claim no new general finding.** The study is a small, partly exploratory measurement in one setting.

- **IEEE paper:** `paper/ieee/main.tex` (built with the `ieee-paper-generator` skill's structure; team as authors; the teammates' emails are left out until they agree to publish them). Most numbers come from `paper/ieee/make_paper_data.py` reading `runs/main`. Results so far: precision transfer, subject shift, label budget, and the end-to-end cascade with the 8B tier. Pending: process-industry set, controlled latency, packet capture.
- The earlier working draft is superseded and kept only on the author's computer, in `_set_aside/superseded/paper_draft.md`. Its claims are not current.
- Per-paper evidence for the novelty claim: `paper/related-work-notes.md`. Entries marked **[re-read]** need a human to confirm them against the PDF before they go into a submitted draft.
- Target venues (dates from search results, confirm on the CFPs): EACL 2027 Student Research Workshop (mentorship Nov 6 2026, paper Dec 15 2026, first author must be a student); NAACL 2027 SRW (mentorship Nov 16 2026, paper Jan 11 2027) as fallback.

**Design principle: collect once, replay offline.** Each model configuration is run once over the sample and logs the log-probabilities of the four answer letters. Everything else (correctness, confidence signals, calibration, shift experiments, plots) is computed from those logs on any laptop.

### Pending team sign-off (do NOT build the affected parts until Udita and Laxmi agree)

These change the existing plan. They are proposals from one session, not team decisions.

1. **Classifier target:** the trained classifier predicts "will the small model be correct" instead of task type. Task-type routing is a weak contribution; the correctness predictor becomes a baseline signal in the study.
2. **Drop summarization from the guarantee experiments** (no ground-truth correctness label). Affects the `TaskType` enum, `schemas.py`, `task_taxonomy.py`, the eval harness.
3. **Process-industry domain question set:** MCQ, target n >= 500. The current label-budget code draws k labels with replacement from all target items and measures the error on all of them (it skips k > n/2); it does not hold the drawn items out. Certified guarantees need hundreds of labels, so a larger n shows more of the curve. Each question verified by a second person; drafted by an LLM that is *not* the 3B/8B under test. Owner: Laxmi. The item most likely to become a bottleneck, so start first. Fallback if it lags: a public out-of-domain benchmark as the shift test, with the refinery set as a smaller case study.
4. **`schemas.py` change:** one optional `confidence` field on the API response. The study's own logs use `study/records.py`, so the frozen contract is barely touched.
5. **Model pair:** Llama-3.2-3B-Instruct (S) + Llama-3.1-8B-Instruct (L), instead of "3B + 7B", to match Conformal Cascade's Llama pair. Already downloaded as MLX builds (below).

## Hardware and engine

Everything runs on **Kiran's MacBook Air: Apple M5, 16 GB unified memory, no fan, macOS**. The GPU may use at most about 12.7 GB of that (MLX reports `max_recommended_working_set_size`). The RTX 4070 Super at a friend's place is now an optional extra, not a dependency.

**Engine: MLX** via `mlx-lm` (opt-in group: `uv sync --group mac`). vLLM is not used (it targets NVIDIA GPUs). Ollama 0.35.1 and llama.cpp are installed but not used for the study: the model that is scored must be the model that is deployed.

Model builds (all ungated, from `huggingface.co/mlx-community`, group-wise affine quantization with group size 64):

| Config id | Repo | Size |
|---|---|---|
| `S_bf16` | `Llama-3.2-3B-Instruct-bf16` | 6.4 GB |
| `S_4bit` | `Llama-3.2-3B-Instruct-4bit` | 1.8 GB |
| `L_8bit` | `Meta-Llama-3.1-8B-Instruct-8bit` | 8.5 GB |
| `L_4bit` | `Meta-Llama-3.1-8B-Instruct-4bit` | 4.5 GB |

The 8B in BF16 (16.1 GB) does not fit, so the ladder is S in {bf16, 4bit}, L in {8bit, 4bit}. The live cascade keeps the two 4-bit builds resident together (about 6 GB).

Practical notes, all measured on this machine:
- **Download with the Xet transfer disabled** (`HF_HUB_DISABLE_XET=1`): the default Xet path stalls on this network. The line gives about 3 MB/s, so all four builds take about two hours. Parallel streams do not help.
- **3B 4-bit:** about 6.4 MMLU questions/s with the cached five-shot prefix (150-token query), 54 tokens/s decode, peak 2.8 GB. The other three configs are not yet benchmarked.
- **No fan:** long runs will throttle. Run on AC power with the lid open, under `caffeinate -dims`. Collection is resumable, so an interruption never loses finished work.
- `study/mlx_engine.py` sets `HF_HUB_OFFLINE=1` by default (`setdefault`) and loads models with `local_files_only=True`.

## Architecture (target)

```
client -> FastAPI orchestration layer -> classifier -> tier choice -> ModelBackend -> agent (LangGraph) -> response
                                                                  |
                                       MockBackend (default) / MLX backend (S 4-bit + L 4-bit resident)
```

## Review 2 (15 Oct 2026): what is graded

The rubric (`SDP Review-2 Rubrics and Parameters.doc`) grades **software design**, not research results. Marks out of 40 per evaluator (guide and reviewer each, scaled to 20):

| Criterion | Marks | What earns the top band |
|---|---|---|
| System requirements (PI 3.1.3) | 5 | all functional and non-functional requirements and constraints, assumptions stated, design principles justified |
| Architecture and design principles (PI 3.3.1) | 5 | selection criteria (performance, scalability, reliability, maintainability) with justification; **more than 2** design patterns / UX / APIs; structure drawn in **UML** |
| Detailed design (PI 3.3.3) | 10 | all candidate algorithms identified, the suitable one selected, **pseudocode with proper input and output** |
| Tools (PI 5.2.2) | 5 | a UML tool, a testing tool, and **LaTeX for the report** |
| Module implementation and integration (PI 12.1.2) | 10 | **50-60% of the designed system** implemented (OOP), coding standards followed, **module testing performed** |
| Report and presentation (PI 9.1.2 / 9.1.3) | 5 | well-structured report with captioned figures, tables and equations; oral presentation within time, all questions answered |

Deliverables: requirements; architecture diagram; design-pattern and API pictures; algorithms and pseudocode; tools evidence; source code with a demonstration; report; presentation.

## File map

```
orchestration/   schemas.py (API contract), config.py, backend.py (ModelBackend, Adapter over engines, Factory, one dedicated
                 thread per model), policy.py (DeferralPolicy, JSON repository, calibrate), calibrate.py (CLI), router.py (Cascade),
                 graph_agent.py (the same decision as a LangGraph workflow), main.py (FastAPI: / workbench page, /health /policy
                 /answer /agent/run /subjects /results /evaluation/questions /sovereignty), static/index.html (the workbench:
                 Ask, Evaluate, Results, Policy and privacy; self-contained)
sovereignty/     egress_monitor.py (lsof-based; flags any peer that is not this machine)
evaluation/      harness.py (drives the API: accuracy, escalation, p50/p95)
study/           records, prompts, mmlu, engines (+ mock), mlx_engine, collect (resumable; --duty, PAUSE file), signals, analyze, compare, difficulty (M10),
                 verify_model, bench, check_engine, synthetic, demo, replay/ (rules, metrics, experiment)
tests/           285 tests, no model or network needed
notebooks/       results_walkthrough.ipynb (training, evaluation, tests; built by scripts/build_notebook.py)
paper/           ieee/ (IEEE paper + make_paper_data.py), related-work notes;  docs/  study, review notes, audit, UML, collection spec
runs/            collection logs and manifests (committed: the evidence behind every table)
policies/        calibrated policy files the service loads (s4bit_r2_alpha025.json for the demo)
docs/uml/        nine PlantUML diagram sources
report_final/    the final report (CSE and CSE-AI)
report/          figures, data and generated numbers still used by the tools
slides/          SovereignRoute_EndSem.pptx (+ .pdf; build_endsem.js, make_charts.py, package.json)
scripts/         setup_tools, models, archive, build_report, gen_report_tables, build_notebook, live_eval (end-to-end run + egress)
Dockerfile, compose.yaml   the service in a container (mock models: Docker on a Mac cannot reach the GPU)
```
Not built: RouterBench baselines (a credibility exercise only). Docker packaging is written (13 Nov) and runs the mock models. Two bugs from the earlier scaffold stay fixed and tested: the percentile interpolation (`evaluation/harness.py`) and answer parsing.

## Status (14 Oct, the day before Review 2)

- Review 2 deliverables were built. They and the Review 3 deck are now kept locally in `_set_aside/superseded/`.
- **Built and tested:** study pipeline, service layer, monitor, harness. 236 tests, 82% line coverage overall (95-100% on the service); `ruff` clean. (An earlier fault-injection count has no saved list or output; do not quote it.)
- **Real-model results:** the 3B 4-bit model scores 58.1% on 3,000 real MMLU questions (5-shot), mean confidence 0.702 (over-confident by 0.122), AUROC 0.769. On real data with no shift the certified rule broke its target in 7% of 2,000 re-split trials, plug-in in 45%, isotonic in 60% (corrected 29 Nov). `runs/main/S_4bit.jsonl` is complete at 3,000 questions; `runs/pilot` has 500. The other three configurations are collected with `runs/main` as well (see below).
- **Live system on real models works end to end** (3B and 8B 4-bit, calibrated policy, 30 held-out questions, 25 right, 8 escalated, monitor clean). It exposed a bug the mock could not: MLX binds GPU streams to the creating thread. Fixed with one dedicated thread per model (`EngineBackend.create`); tested.
- Its latency (mean 9 s) is **not a benchmark**: cold few-shot prefixes, background priority, a hot fanless Mac, a video playing. Do not quote it.
- Sections dated before 29 Nov are history. Where they differ from the 29 Nov sections below, the 29 Nov sections apply.
- **Comparison with rules based on published methods (`study/compare.py`; wording corrected 29 Nov):** neither UCCI nor Conformal Cascade was reproduced. An isotonic rule (UCCI-inspired) and a set-size rule (one-pass, Conformal-Cascade-inspired) are compared with Learn-then-Test; neither paper promises a limit on kept-answer error, and reusing a 16-bit calibration at 4-bit is our own scenario. With calibration reused from BF16 or from source subjects, the two simpler rules had kept-answer error above 0.25 in 92-100% of calibrations; calibrated on the deployed setting, 56-96%; Learn-then-Test on the deployed setting, 4-7% (it is the only one built to a 10% level). End to end at 0.25 (8B 4-bit, 20 splits), accuracy / kept / kept error / compute for BF16 then 4-bit calibration: isotonic 61.4/.70/.307/.60 and 62.4/.57/.254/.73; set-size 61.6/.59/.283/.71 and 62.3/.55/.260/.75; LTT 61.9/.61/.272/.69 and 63.0/.48/.213/.82; always-8B 63.9%. On the same 4-bit data LTT had the lowest kept error but kept fewer answers and used more compute. Do not claim it beats either published system.
- **First research results (paper, MMLU only, alpha 0.30, delta 0.10):** BF16-calibrated, 4-bit-deployed LTT violation 0.59 vs 0.08 matched; subject shift to STEM 0.65 vs 0.07 (corrected 29 Nov); with 300 old labels, target-only recalibration kept nothing in 89/56/33/22/7% of trials at 50/100/150/200/300 new labels (no cut-off fixed in advance); equal-weight pooling still broke the target in 51% of trials with 300 new labels (65% with none). Process-industry set still not built.

## 29 Nov 2026: the final review is the end-semester review

- **Current deck (13 slides; the user's limit is 12 to 13, set 29 Nov; the 47-slide version is in `_set_aside/deck_47/`):** `slides/SovereignRoute_EndSem.pptx` (+ .pdf), built by `node slides/build_endsem.js` after `slides/make_charts.py`; diagrams come from `report_final/images/`. It presents the finished project with no earlier-review history. The Review 2 and Review 3 decks are records only. Share copies: `scripts/make_share.sh`.

**Report length (29 Nov):** `report_final/` was shortened from 81 pages (60 after the 29 Nov corrections) at the team's request; keep it within 40 to 60. The long version is kept locally in `_set_aside/report_81_pages/`.

**No hackathon mentions (user, 29 Nov):** no project file may mention the hackathon the original brief came from, its problem-statement code or title, or its sponsor.

## 29 Nov 2026: corrections and the compression study (read this first)

- **The old 77% / 53% / "0 of 300" / 84-100% figures depended on one data split.** Every guarantee experiment now re-splits each repetition (changed after the old results were seen). Corrections table: `docs/study/results_2026-11-29.md`.
- **Compression study** (`study/quant_audit.py`, no model needed): "label-free estimators miss the drop" did **not** replicate. DoC/ATC significantly wrong in 9 of 12 new results (exploratory origin), but 6 are from the mixed 3/6-bit build: without it 3 of 6, so say "early observation". Self-audit: `docs/audit/`. Round 2 rules and runner: `scripts/round2/` (not run). Threshold reuse broke in some cases only. Pitch and Q&A: `docs/review-final/dec1_pitch_and_qa.md`.
- **Model build check** (`orchestration/certificate.py`): a threshold calibrated on a different build is withdrawn. Recalibrate with `orchestration.calibrate`, which records the build.
- The S_mix36 build lives in `.models/` (gitignored). Rebuild: `uv run python -m mlx_lm convert --hf-path <pinned 3B BF16 snapshot> --mlx-path .models/S_mix36 -q --quant-predicate mixed_3_6`. Qwen builds are not pinned in `models.lock.json`; their revisions are in `runs/*/manifest.Q_*.json`.
- `study/replicate.py` and `replication.json` are superseded by `quant_audit` and use the old single-split protocol.

## Open items

- **Left for the team:** attach the plagiarism report; teammate emails in the paper; confirm the registered title, the guide's department on the CSE-AI report and Pramod's role.
- **Heat:** the MacBook Air has no fan. Keep it on a hard surface, raised at the back, in a cool room, on AC power. Long jobs run with `--duty 0.6`, and anyone can pause one instantly with `touch runs/PAUSE` (delete the file to resume). Never run two model jobs at once. A model job and a video together stutter the video. For the demo: plug in, close other apps, start the real service before the review.
- **Collection (complete, 15 Oct):** `runs/main` holds S_4bit 3,000, S_bf16 2,000, L_4bit 1,000, L_8bit 1,000. L_8bit needs the Mac with other heavy apps closed (with Chrome open it thrashed to swap at 2 questions/min; closed, 1.7/s). `runs/main/analysis/*.json` are the `study.analyze` and `study.compare` outputs at the paper settings.
- **Report tools** are in `tools/` (pinned, checksum-verified): tectonic 0.17.0, PlantUML 1.2026.8, Temurin 21 Java. Restore with `uv run python scripts/setup_tools.py` (`--check` proves they work). To look at a PDF page without extra downloads, render it with the macOS PDFKit.
- **Model pinning:** `models.lock.json` holds the revision of all four models, verified against the hub (`scripts/models.py lock | fetch | verify`).
- **Repo:** `https://github.com/UditaB20/SovereignRoute` (Udita's; Kiran and Laxmi have write access). Private since 13 Nov. SSH keys are not set up; push over HTTPS with `git -c credential.helper= -c credential.helper='!gh auth git-credential' push -u origin main`.
- Teammates have not yet answered the five sign-off items above. Docker packaging (M9) is not built. The difficulty predictor (M10) is built (16 Oct, `study/difficulty.py`): trained on 2,100 questions it reaches held-out AUROC 0.760-0.761 vs 0.765 for the raw top probability, so the design keeps the top probability (an honest negative result; beating it needs question-text features).
- **Review 2 feedback (15 Oct):** the reviewer asked for a frontend and for training, evaluation and test results shown running in the editor. Done 16 Oct: the workbench page at `/` (FastAPI, self-contained) and `notebooks/results_walkthrough.ipynb`. 13 Nov, for Review 3 (14 Nov): an Evaluate page (live held-out run scored against the key), a live sovereignty check, a recorded 100-question end-to-end run (`runs/main/analysis/live_eval.json`), Docker files. Demo: `docs/review-final/review3_demo_script.md`.
- **Repo is private now (13 Nov)**, so pushing is allowed.

## Portability rules (the project will be archived to Drive or an external drive after the semester)

1. Everything the project needs lives inside the project folder. The only exceptions are the Python environment (`.venv/`, rebuilt from `uv.lock`) and the model weights (Hugging Face cache, rebuilt from `models.lock.json`). Never put work or data anywhere else.
2. No absolute paths in any committed file. Use paths relative to the project root, and keep scratch work out of the project.
3. Deliverables and evidence are committed: collection logs in `runs/`, report sources and the compiled PDF, diagram sources (`.puml`) and the figures made from them. Rebuildable bulk is not: `.venv/`, `tools/`, caches, weights.
4. Every external tool or model is pinned (version and checksum or revision) in a file in the repo, with a script that restores it.
5. Before the semester ends, run `uv run python scripts/archive.py --out <folder>`, check the result with `--verify`, and keep the sha256 it prints.

## Conventions

- Run tests with `uv run pytest`. They need no model, no GPU and no network.
- Mock is the default everywhere except an explicit `--engine mlx`.
- Commits end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`; PR descriptions end with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
